import time
import os
import tempfile
import shutil
import logging
import base64
from io import BytesIO
from typing import Optional
from fastapi import APIRouter, HTTPException, status, UploadFile, File

from services.ollama_client import HumanMessage, SystemMessage
from services.ollama_client import ChatOllama

from models.schemas import (
    GenerateDocumentRequest, DocumentResponse, 
    AutonomousDraftRequest, AutonomousDraftResponse
)
from services.llm_service import check_ollama_status
from services.rag_service import (
    get_embeddings, check_chromadb_status, get_chroma_client
)
from services.calculator import calculate_spanish_severance
from services.case_extraction import extract_case_parameters
from services import case_store
from services.confirmation import validate_confirmed_case
from services.pdf_text import extract_pdf_text
from services.rag_service import get_retrieved_context
from core.config import (
    OLLAMA_BASE_URL, OLLAMA_MODEL, 
    CHROMA_COLLECTION_LAW
)
from templates import (
    DESPIDO_IMPROCEDENTE_TEMPLATE, 
    PAPELETA_CONCILIACION_TEMPLATE, 
    RECLAMACION_CANTIDAD_TEMPLATE
)

logger = logging.getLogger("LawLabBackend")
router = APIRouter()

# Whisper model singleton — avoids reloading ~150MB model on each audio transcription
_whisper_model_cache = None
def _get_whisper_model():
    global _whisper_model_cache
    if _whisper_model_cache is None:
        import whisper
        _whisper_model_cache = whisper.load_model("base")
    return _whisper_model_cache

@router.post("/generate", response_model=DocumentResponse)
async def generate_document(request: GenerateDocumentRequest) -> DocumentResponse:
    start_time = time.time()
    
    if not check_ollama_status():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El motor de Ollama local está desconectado."
        )
        
    t_type = request.template_type.lower()
    if t_type == "despido":
        base_template = DESPIDO_IMPROCEDENTE_TEMPLATE
    elif t_type == "conciliacion":
        base_template = PAPELETA_CONCILIACION_TEMPLATE
    elif t_type == "cantidad":
        base_template = RECLAMACION_CANTIDAD_TEMPLATE
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Tipo de plantilla desconocido: {request.template_type}."
        )
        
    formatted_template = base_template
    try:
        class SafeDict(dict):
            def __missing__(self, key):
                return f"[{key.upper()}]"
        safe_vars = SafeDict(request.variables)
        formatted_template = base_template.format_map(safe_vars)
    except Exception as e:
        logger.warning(f"Error parcial al formatear variables: {str(e)}")
        
    FORENSIC_SYSTEM_PROMPT = (
        "Eres un Abogado Laboralista Senior en España experto en redacción de escritos forenses y procesales.\n"
        "Tu tarea es pulir, formalizar y perfeccionar el borrador de documento legal provisto, asegurando "
        "una redacción jurídica impecable, citas precisas a la Ley Reguladora de la Jurisdicción Social (LRJS) "
        "y al Estatuto de los Trabajadores (ET).\n"
        "Reglas estrictas:\n"
        "- Mantén la estructura procesal tradicional (AL JUZGADO DE LO SOCIAL..., HECHOS, FUNDAMENTOS DE DERECHO, SUPLICO).\n"
        "- Sé extremadamente formal, pulcro y técnico.\n"
        "- Conserva los datos específicos proporcionados (nombres, salarios, fechas) pero dales formato formal.\n"
        "- El documento final debe estar en formato Markdown impecable."
    )
    
    prompt_content = (
        "Por favor, redacta de forma definitiva y perfecciona el siguiente escrito procesal utilizando "
        "los datos y hechos especificados en el borrador:\n\n"
        f"--- BORRADOR DE PLANTILLA ---\n{formatted_template}\n\n"
        "Asegúrate de que la redacción sea fluida, solemne y profesional según el estilo jurídico de España."
    )
    
    try:
        llm = ChatOllama(
            base_url=OLLAMA_BASE_URL,
            model=request.model or OLLAMA_MODEL,
            temperature=0.15
        )
        messages = [
            SystemMessage(content=FORENSIC_SYSTEM_PROMPT),
            HumanMessage(content=prompt_content)
        ]
        response = await llm.ainvoke(messages)
        elapsed_time = time.time() - start_time
        
        return DocumentResponse(
            document=response.content,
            template_used=t_type,
            model_used=request.model or OLLAMA_MODEL,
            duration=round(elapsed_time, 2)
        )
    except Exception as e:
        logger.error(f"Error al redactar documento: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error al generar el escrito forense: {str(e)}")

@router.post("/autonomous-draft", response_model=AutonomousDraftResponse)
async def generate_autonomous_draft(request: AutonomousDraftRequest) -> AutonomousDraftResponse:
    start_time = time.time()
    
    if not check_ollama_status():
        raise HTTPException(status_code=503, detail="Ollama desconectado.")
    if not request.case_id or not case_store.get_case(request.case_id):
        raise HTTPException(status_code=422, detail="Falta case_id de un expediente existente.")
    try:
        evidence_context = case_store.case_evidence_text(request.case_id)
        if not evidence_context.strip():
            raise HTTPException(status_code=400, detail="El expediente no tiene documentos.")
        # La heurística solo propone; el cálculo exige datos confirmados.
        proposed = extract_case_parameters(evidence_context)
        from datetime import date as _date
        def _parse(v):
            return _date.fromisoformat(v) if v else None
        confirmed = {
            "start_date": _parse(request.confirmed_start_date),
            "end_date": _parse(request.confirmed_end_date),
            "salary": request.confirmed_salary,
        }
        errors, _warnings = validate_confirmed_case(
            confirmed["start_date"], confirmed["end_date"], confirmed["salary"]
        )
        if errors:
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "Datos sin confirmar: no se calcula ninguna cifra.",
                    "errors": errors,
                    "proposed": {
                        k: (str(v) if v is not None else None)
                        for k, v in proposed.items()
                    },
                },
            )
        extracted = confirmed
        calc_breakdown = ""

        if extracted["start_date"] and extracted["end_date"] and extracted["salary"]:
            try:
                calc = calculate_spanish_severance(
                    extracted["start_date"], extracted["end_date"], extracted["salary"]
                )
                calc_breakdown = (
                    "=== CÁLCULO DE INDEMNIZACIONES ===\n"
                    f"- Antigüedad: {extracted['start_date']} a {extracted['end_date']}\n"
                    f"- Salario: {extracted['salary']} €\n"
                    f"- Improcedente Total: {calc['improcedente']['final']:.2f} €\n"
                    f"- Objetivo Total: {calc['objetivo']['final']:.2f} €\n"
                )
            except Exception:
                pass
                
        law_chunks = get_retrieved_context(evidence_context[:1000], CHROMA_COLLECTION_LAW, 6)
        law_context = "\n\n".join(f"[Artículo]: {c['text']}" for c in law_chunks)
        
        AUTONOMOUS_LAW_PROMPT = (
            "Actúas como un Abogado Laboralista Senior en España. Tu objetivo es redactar un escrito procesal definitivo "
            "(DEMANDA o PAPELETA) analizando evidencias y ley aplicable.\n"
            "FORMATO DE SALIDA:\n"
            "### 📈 ANÁLISIS DE ESTRATEGIA Y VIABILIDAD\n"
            "---\n"
            "### ⚖️ PROPUESTA DE ESCRITO JURÍDICO"
        )
        
        prompt_content = f"EVIDENCIAS:\n{evidence_context}\n\n{calc_breakdown}\nLEYES:\n{law_context}"
        
        llm = ChatOllama(base_url=OLLAMA_BASE_URL, model=request.model or OLLAMA_MODEL, temperature=0.15)
        messages = [SystemMessage(content=AUTONOMOUS_LAW_PROMPT), HumanMessage(content=prompt_content)]
        response = await llm.ainvoke(messages)
        elapsed_time = time.time() - start_time
        
        full_response = response.content
        if "---" in full_response:
            parts = full_response.split("---", 1)
            analysis = parts[0].strip()
            draft = parts[1].strip()
        else:
            analysis = "Análisis integrado en la respuesta."
            draft = full_response
            
        return AutonomousDraftResponse(
            analysis=analysis, draft=draft, model_used=request.model or OLLAMA_MODEL, duration=round(elapsed_time, 2)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error autónomo: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/evidence/pdf")
async def analyze_pdf_evidence(case_id: str, file: UploadFile = File(...)):
    """Guarda el PDF como documento del expediente (SQLite), no global."""
    if not case_store.get_case(case_id):
        raise HTTPException(status_code=404, detail="Expediente no encontrado.")
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Solo PDF.")
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
        shutil.copyfileobj(file.file, tmp_file)
        tmp_path = tmp_file.name
    try:
        text = extract_pdf_text(tmp_path)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    doc = case_store.add_document(case_id, file.filename, "pdf", text)
    return {"filename": file.filename, "status": "SUCCESS", **doc}


@router.post("/evidence/vision")
async def analyze_vision_evidence(case_id: str, file: UploadFile = File(...), model: Optional[str] = "llama3.2-vision"):
    if not case_store.get_case(case_id):
        raise HTTPException(status_code=404, detail="Expediente no encontrado.")
    if not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="No es una imagen válida.")
    if not check_ollama_status():
        raise HTTPException(status_code=503, detail="Ollama desconectado.")
    try:
        from PIL import Image
        import requests
        image = Image.open(BytesIO(await file.read()))
        if image.mode in ("RGBA", "P"):
            image = image.convert("RGB")
        buffered = BytesIO()
        image.save(buffered, format="JPEG")
        img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
        payload = {
            "model": model or "llama3.2-vision",
            "messages": [
                {"role": "system", "content": "Actúas como Perito Judicial. Transcribe el texto de la imagen y analiza los hechos laborales demostrados."},
                {"role": "user", "content": "Analiza esto.", "images": [img_str]},
            ],
            "stream": False,
        }
        res = requests.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload, timeout=120)
        if res.status_code != 200:
            raise HTTPException(status_code=500, detail="Error de Ollama Vision")
        analysis_text = res.json()["message"]["content"]
        case_store.add_document(case_id, file.filename, "vision", analysis_text)
        return {"status": "SUCCESS", "filename": file.filename, "analysis": analysis_text}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error visión: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/evidence/audio")
async def analyze_audio_evidence(case_id: str, file: UploadFile = File(...)):
    if not case_store.get_case(case_id):
        raise HTTPException(status_code=404, detail="Expediente no encontrado.")
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=500, detail="Se requiere ffmpeg.")
    try:
        suffix = os.path.splitext(file.filename)[1] if file.filename else ".wav"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_file:
            shutil.copyfileobj(file.file, tmp_file)
            tmp_path = tmp_file.name
        result = _get_whisper_model().transcribe(tmp_path, language="es")
        transcription_text = result.get("text", "").strip()
        os.remove(tmp_path)
        if not transcription_text:
            return {"status": "EMPTY", "transcription": "Sin voz."}
        if check_ollama_status():
            llm = ChatOllama(base_url=OLLAMA_BASE_URL, model=OLLAMA_MODEL, temperature=0.1)
            analysis_text = (await llm.ainvoke([HumanMessage(content=f"Resume y extrae hechos laborales de esta transcripción:\n{transcription_text}")])).content
        else:
            analysis_text = f"Transcripción:\n{transcription_text}"
        case_store.add_document(case_id, file.filename, "audio", f"{transcription_text}\nANÁLISIS:\n{analysis_text}")
        return {"status": "SUCCESS", "filename": file.filename, "transcription": transcription_text, "analysis": analysis_text}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error audio: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/evidence/clear")
async def clear_evidence(case_id: str):
    """Borra solo los documentos de este expediente."""
    if not case_store.get_case(case_id):
        raise HTTPException(status_code=404, detail="Expediente no encontrado.")
    return {"status": "SUCCESS", "deleted_count": case_store.clear_documents(case_id)}
