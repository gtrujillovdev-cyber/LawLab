"""Expedientes: CRUD de casos y sus documentos (SQLite local)."""
import os
import shutil
import tempfile
from typing import Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from services import case_store
from services.pdf_text import extract_pdf_text

router = APIRouter()


class CreateCaseRequest(BaseModel):
    client_name: str = ""
    company_name: str = ""
    matter_type: str = "despido"


class UpdateCaseRequest(BaseModel):
    client_name: Optional[str] = None
    company_name: Optional[str] = None
    matter_type: Optional[str] = None
    status: Optional[str] = None


def _require_case(case_id: str) -> dict:
    case = case_store.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Expediente no encontrado.")
    return case


@router.post("")
async def create_case(request: CreateCaseRequest):
    return case_store.create_case(request.client_name, request.company_name, request.matter_type)


@router.get("")
async def list_cases():
    return case_store.list_cases()


@router.get("/{case_id}")
async def get_case(case_id: str):
    case = _require_case(case_id)
    case["documents"] = case_store.list_documents(case_id)
    return case


@router.patch("/{case_id}")
async def update_case(case_id: str, request: UpdateCaseRequest):
    _require_case(case_id)
    return case_store.update_case(case_id, **request.model_dump())


@router.delete("/{case_id}")
async def delete_case(case_id: str):
    _require_case(case_id)
    case_store.delete_case(case_id)
    return {"status": "SUCCESS", "deleted": case_id}


@router.post("/{case_id}/documents")
async def upload_document(case_id: str, file: UploadFile = File(...)):
    _require_case(case_id)
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Solo PDF por ahora.")
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name
    try:
        text = extract_pdf_text(tmp_path)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    return case_store.add_document(case_id, file.filename, "pdf", text)


@router.delete("/{case_id}/documents")
async def clear_documents(case_id: str):
    _require_case(case_id)
    return {"status": "SUCCESS", "deleted_count": case_store.clear_documents(case_id)}


@router.delete("/{case_id}/documents/{document_id}")
async def delete_document(case_id: str, document_id: str):
    _require_case(case_id)
    if not case_store.delete_document(case_id, document_id):
        raise HTTPException(status_code=404, detail="Documento no encontrado en este expediente.")
    return {"status": "SUCCESS", "deleted": document_id}
