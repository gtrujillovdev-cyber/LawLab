"""Pipeline de despido en dos pasos con confirmación humana.

1. POST /despido          → extrae datos propuestos de los PDF. No calcula.
2. POST /despido/confirm  → con los datos confirmados por una persona,
                            calcula la indemnización y redacta el borrador.

El porqué: una fecha o un salario mal extraídos producen una cifra falsa
con apariencia de exacta. La puerta de confirmación es la diferencia entre
una herramienta de despacho y una demo.
"""
import asyncio
import json
import logging
import os
import shutil
import tempfile
import time
from typing import List

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from services.ollama_client import ChatOllama
from services.ollama_client import HumanMessage, SystemMessage

from core.config import CHROMA_COLLECTION_LAW, OLLAMA_BASE_URL, OLLAMA_MODEL
from models.pipeline import (
    CalculationsSummary,
    ConfirmCaseRequest,
    ExtractedCaseData,
    ExtractionResponse,
    PipelineResponse,
)
from services.calculator import calculate_spanish_severance
from services.confirmation import validate_confirmed_case
from services import case_store
from services.llm_service import check_ollama_status
from services.pdf_text import extract_pdf_text
from services.rag_service import check_chromadb_status, get_retrieved_context
from templates import DESPIDO_IMPROCEDENTE_TEMPLATE, PAPELETA_CONCILIACION_TEMPLATE

logger = logging.getLogger("LawLabBackend")
router = APIRouter()


def _require_ollama() -> None:
    if not check_ollama_status():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El motor de Ollama local está desconectado.",
        )


def _extract_pdf_text(files: List[UploadFile]) -> str:
    raw_text = ""
    for file in files:
        if not file.filename.lower().endswith(".pdf"):
            continue
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
            shutil.copyfileobj(file.file, tmp_file)
            tmp_path = tmp_file.name
        try:
            raw_text += f"\n--- Archivo: {file.filename} ---\n"
            raw_text += extract_pdf_text(tmp_path) + "\n"
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Error procesando PDF {file.filename}: {e}")
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
    return raw_text


async def _extract_case_data(raw_text: str) -> ExtractedCaseData:
    extraction_prompt = (
        "Analiza el siguiente texto de documentos laborales y extrae EXCLUSIVAMENTE un JSON con la siguiente estructura:\n"
        "{\n"
        '  "start_date": "YYYY-MM-DD",\n'
        '  "end_date": "YYYY-MM-DD",\n'
        '  "salary": 0.0,\n'
        '  "dismissal_reason": "causa literal del despido",\n'
        '  "is_disciplinary": true/false\n'
        "}\n"
        "Si no encuentras algún dato, ponlo como null. NO añadas texto explicativo, solo el JSON.\n\n"
        f"TEXTO: {raw_text[:4000]}"
    )
    llm = ChatOllama(
        base_url=OLLAMA_BASE_URL, model=OLLAMA_MODEL, temperature=0.0, format="json"
    )
    try:
        response_json = await llm.ainvoke([HumanMessage(content=extraction_prompt)])
        return ExtractedCaseData(**json.loads(response_json.content))
    except Exception as e:  # noqa: BLE001
        logger.error(f"Error en Extracción JSON: {e}")
        return ExtractedCaseData()


async def _law_context(dismissal_reason: str | None) -> str:
    if not check_chromadb_status():
        return ""
    try:
        chunks_sustantivos = await asyncio.to_thread(
            get_retrieved_context,
            f"Despido {dismissal_reason or 'laboral'}",
            CHROMA_COLLECTION_LAW,
            3,
        )
        chunks_procesales = await asyncio.to_thread(
            get_retrieved_context,
            "Requisitos formales y procesales demanda despido y papeleta de conciliación LRJS",
            CHROMA_COLLECTION_LAW,
            2,
        )
        chunks = (chunks_sustantivos or []) + (chunks_procesales or [])
        return "\n".join(c["text"] for c in chunks)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Error en RAG: {e}")
        return ""


@router.post("/despido", response_model=ExtractionResponse)
async def extract_despido(files: List[UploadFile] = File(...), case_id: str | None = None):
    """Fase 1: ingesta y extracción. Devuelve datos propuestos, sin calcular."""
    _require_ollama()
    raw_text = _extract_pdf_text(files)
    if not raw_text.strip():
        raise HTTPException(status_code=400, detail="No se pudo extraer texto de los PDFs.")
    if case_id:
        if not case_store.get_case(case_id):
            raise HTTPException(status_code=404, detail="Expediente no encontrado.")
        case_store.add_document(case_id, ", ".join(f.filename for f in files), "pdf", raw_text)
    extracted = await _extract_case_data(raw_text)
    errors, warnings = validate_confirmed_case(
        extracted.start_date, extracted.end_date, extracted.salary
    )
    return ExtractionResponse(
        extracted_data=extracted,
        requires_confirmation=True,
        errors=errors,
        warnings=warnings,
    )


@router.post("/despido/confirm", response_model=PipelineResponse)
async def confirm_despido(request: ConfirmCaseRequest):
    """Fase 2: con datos confirmados, cálculo determinista y borrador."""
    start_time = time.time()
    errors, warnings = validate_confirmed_case(
        request.start_date, request.end_date, request.salary
    )
    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors, "warnings": warnings})

    calc = calculate_spanish_severance(request.start_date, request.end_date, request.salary)
    calc_summary = CalculationsSummary(
        daily_salary=round(calc["daily_salary"], 2),
        total_days_worked=calc["total_days_worked"],
        improcedente_final=round(calc["improcedente"]["final"], 2),
        objetivo_final=round(calc["objetivo"]["final"], 2),
        months_pre_reform=calc["months_pre_reform"],
        months_post_reform=calc["months_post_reform"],
        improcedente_uncapped=round(calc["improcedente"]["uncapped"], 2),
        improcedente_cap=round(calc["improcedente"]["cap_applied"], 2),
        improcedente_capped=calc["improcedente"]["is_capped"],
        objetivo_uncapped=round(calc["objetivo"]["uncapped"], 2),
        objetivo_cap=round(calc["objetivo"]["cap_applied"], 2),
        objetivo_capped=calc["objetivo"]["is_capped"],
    )
    calc_breakdown = (
        "CÁLCULOS DETERMINISTAS APLICABLES:\n"
        f"- Salario diario: {calc_summary.daily_salary} €\n"
        f"- Antigüedad: {calc_summary.total_days_worked} días "
        f"({calc_summary.months_pre_reform} meses antes de la reforma de 2012, "
        f"{calc_summary.months_post_reform} después)\n"
        f"- Indemnización Improcedente: {calc_summary.improcedente_final} €"
        + (" (tope legal aplicado)" if calc_summary.improcedente_capped else "") + "\n"
        f"- Indemnización Objetivo: {calc_summary.objetivo_final} €"
        + (" (tope legal aplicado)" if calc_summary.objetivo_capped else "") + "\n"
    )

    draft_text = ""
    if request.generate_draft:
        _require_ollama()
        law_context = await _law_context(request.dismissal_reason)
        draft_prompt = (
            "Redacta un borrador formal de papeleta de conciliación o demanda de despido basado en los siguientes datos.\n"
            "Debes seguir estrictamente la estructura procesal tradicional española.\n\n"
            "--- MODELOS DE REFERENCIA (USA ESTA ESTRUCTURA COMO GUÍA) ---\n"
            f"MODELO PAPELETA SMAC:\n{PAPELETA_CONCILIACION_TEMPLATE}\n\n"
            f"MODELO DEMANDA:\n{DESPIDO_IMPROCEDENTE_TEMPLATE}\n\n"
            "--- DATOS DEL CASO (CONFIRMADOS) ---\n"
            f"Fecha inicio: {request.start_date}\n"
            f"Fecha fin: {request.end_date}\n"
            f"Motivo empresa: {request.dismissal_reason}\n\n"
            f"{calc_breakdown}\n\n"
            "--- MARCO LEGAL (Sustantivo y Procesal) ---\n"
            f"{law_context}\n\n"
            "Escribe únicamente el texto formal del borrador, rellenando el modelo adecuado con los datos y aplicando los fundamentos de derecho recuperados."
        )
        try:
            llm_draft = ChatOllama(
                base_url=OLLAMA_BASE_URL, model=OLLAMA_MODEL, temperature=0.15
            )
            sys_msg = SystemMessage(
                content="Eres un Abogado Laboralista Senior en España experto en litigios. Tu objetivo es redactar demandas y papeletas impecables, aplicando rigurosamente la Ley Reguladora de la Jurisdicción Social (LRJS) y el Estatuto de los Trabajadores (ET), respetando siempre los modelos formales provistos."
            )
            draft_response = await llm_draft.ainvoke(
                [sys_msg, HumanMessage(content=draft_prompt)]
            )
            draft_text = draft_response.content
        except Exception as e:  # noqa: BLE001
            draft_text = f"Error generando borrador: {e}"

    if request.case_id:
        if not case_store.get_case(request.case_id):
            raise HTTPException(status_code=404, detail="Expediente no encontrado.")
        case_store.update_case(
            request.case_id,
            start_date=str(request.start_date), end_date=str(request.end_date),
            salary=request.salary, dismissal_reason=request.dismissal_reason,
            is_disciplinary=request.is_disciplinary, status="calculado",
            calculations=calc_summary.model_dump(), draft=draft_text,
        )
    elapsed = round(time.time() - start_time, 2)
    return PipelineResponse(
        summary=f"Cálculo con datos confirmados ejecutado en {elapsed}s.",
        extracted_data=ExtractedCaseData(
            start_date=request.start_date,
            end_date=request.end_date,
            salary=request.salary,
            dismissal_reason=request.dismissal_reason,
            is_disciplinary=request.is_disciplinary,
        ),
        calculations=calc_summary,
        draft=draft_text,
    )
