"""API v2 del núcleo del despacho: auth, tablero, partes, expedientes.

Permisos por rol (fase 1):
- abogado: todo dentro de su despacho.
- equipo: prepara (crea/edita expedientes, actuaciones, documentos, cálculos).
- administracion: lectura y gestión de partes; no calcula ni cambia estados.
- cliente: solo ve sus expedientes, aporta documentos; sin consejo directo.
Todo acceso queda filtrado por firm_id: otro despacho no ve nada (404).
"""
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from services.calculator import calculate_spanish_severance
from services.confirmation import validate_confirmed_case

from . import store
from .security import hash_token, new_session_token, verify_password

router = APIRouter(tags=["Despacho v2"])

WRITE_ROLES = ("abogado", "equipo")
SESSION_DAYS = 7


class LoginRequest(BaseModel):
    email: str
    password: str


class PartyRequest(BaseModel):
    kind: str
    name: str
    email: str = ""
    phone: str = ""
    notes: str = ""


class MatterRequest(BaseModel):
    title: str
    matter_type: str = "despido"
    status: str = "intake"
    client_party_id: Optional[str] = None
    opposing_party_id: Optional[str] = None
    responsible_user_id: Optional[str] = None
    summary: str = ""
    team_user_ids: List[str] = Field(default_factory=list)


class MatterPatch(BaseModel):
    title: Optional[str] = None
    matter_type: Optional[str] = None
    status: Optional[str] = None
    client_party_id: Optional[str] = None
    opposing_party_id: Optional[str] = None
    responsible_user_id: Optional[str] = None
    summary: Optional[str] = None


class ActivityRequest(BaseModel):
    kind: str = "nota"
    title: str
    detail: str = ""
    occurred_at: Optional[str] = None


class DocumentRequest(BaseModel):
    title: str
    kind: str = "otro"
    filename: str = ""
    content_text: str = ""


class DocumentVersionRequest(BaseModel):
    filename: str = ""
    content_text: str = ""


class SeveranceRequest(BaseModel):
    start_date: date
    end_date: date
    monthly_salary: float
    confirmed: bool = False


def _public_user(user: dict) -> dict:
    return {k: user.get(k) for k in
            ("id", "firm_id", "firm_name", "firm_slug", "email", "name", "role", "party_id")}


def current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Falta sesión. Inicia sesión.")
    conn = store.connect()
    try:
        user = store.user_for_token(conn, hash_token(authorization[7:].strip()))
    finally:
        conn.close()
    if not user:
        raise HTTPException(401, "Sesión no válida o caducada.")
    return user


def _require(user: dict, roles) -> None:
    if user["role"] not in roles:
        raise HTTPException(403, "Tu rol no permite esta acción.")


def _visible_matter(conn, user: dict, matter_id: str) -> dict:
    matter = store.get_matter(conn, user["firm_id"], matter_id)
    if not matter:
        raise HTTPException(404, "Expediente no encontrado.")
    if user["role"] == "cliente" and matter["client_party_id"] != user.get("party_id"):
        raise HTTPException(404, "Expediente no encontrado.")
    return matter


@router.post("/auth/login")
def login(payload: LoginRequest):
    conn = store.connect()
    try:
        user = store.get_user_by_email(conn, payload.email)
        if not user or not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(401, "Correo o contraseña incorrectos.")
        token = new_session_token()
        expires = (datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)).isoformat()
        store.create_session(conn, user["id"], hash_token(token), expires)
        store.audit(conn, user["firm_id"], user["id"], "login", "user", user["id"])
        conn.commit()
        return {"token": token, "user": _public_user(user)}
    finally:
        conn.close()


@router.post("/auth/logout")
def logout(user: dict = Depends(current_user),
           authorization: Optional[str] = Header(default=None)):
    conn = store.connect()
    try:
        store.delete_session(conn, hash_token(authorization[7:].strip()))
        store.audit(conn, user["firm_id"], user["id"], "logout", "user", user["id"])
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@router.get("/auth/me")
def me(user: dict = Depends(current_user)):
    return {"user": _public_user(user),
            "statuses": store.MATTER_STATUSES, "matter_types": store.MATTER_TYPES}


@router.get("/dashboard")
def dashboard(user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        scope = user.get("party_id") if user["role"] == "cliente" else None
        return store.dashboard(conn, user["firm_id"], scope)
    finally:
        conn.close()


@router.get("/users")
def users(user: dict = Depends(current_user)):
    _require(user, ("abogado", "equipo", "administracion"))
    conn = store.connect()
    try:
        return store.list_users(conn, user["firm_id"])
    finally:
        conn.close()


@router.get("/parties")
def parties(kind: Optional[str] = None, user: dict = Depends(current_user)):
    _require(user, ("abogado", "equipo", "administracion"))
    conn = store.connect()
    try:
        return store.list_parties(conn, user["firm_id"], kind)
    finally:
        conn.close()


@router.post("/parties", status_code=201)
def create_party(payload: PartyRequest, user: dict = Depends(current_user)):
    _require(user, ("abogado", "equipo", "administracion"))
    if payload.kind not in ("cliente", "contraria") or not payload.name.strip():
        raise HTTPException(422, "Tipo de parte o nombre no válido.")
    conn = store.connect()
    try:
        party = store.create_party(conn, user["firm_id"], payload.kind,
                                   payload.name.strip(), payload.email,
                                   payload.phone, payload.notes)
        store.audit(conn, user["firm_id"], user["id"], "create", "party", party["id"])
        conn.commit()
        return party
    finally:
        conn.close()


@router.get("/matters")
def matters(user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        scope = user.get("party_id") if user["role"] == "cliente" else None
        return store.list_matters(conn, user["firm_id"], scope)
    finally:
        conn.close()


@router.post("/matters", status_code=201)
def create_matter(payload: MatterRequest, user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES)
    if payload.status not in store.MATTER_STATUSES:
        raise HTTPException(422, "Estado procesal no válido.")
    if payload.matter_type not in store.MATTER_TYPES:
        raise HTTPException(422, "Materia no válida.")
    conn = store.connect()
    try:
        for party_id in (payload.client_party_id, payload.opposing_party_id):
            if party_id and not store.get_party(conn, user["firm_id"], party_id):
                raise HTTPException(422, "Parte no encontrada en tu despacho.")
        matter = store.create_matter(
            conn, user["firm_id"], payload.title.strip(), payload.matter_type,
            payload.status, payload.client_party_id, payload.opposing_party_id,
            payload.responsible_user_id or user["id"], payload.summary,
            payload.team_user_ids)
        store.add_activity(conn, user["firm_id"], matter["id"], user["id"],
                           "intake", "Expediente creado")
        store.audit(conn, user["firm_id"], user["id"], "create", "matter", matter["id"])
        conn.commit()
        return matter
    finally:
        conn.close()


@router.get("/matters/{matter_id}")
def matter_detail(matter_id: str, user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        matter = _visible_matter(conn, user, matter_id)
        matter["activities"] = store.list_activities(conn, matter_id)
        matter["documents"] = store.list_documents(conn, matter_id)
        matter["calculations"] = store.list_calculations(conn, matter_id)
        return matter
    finally:
        conn.close()


@router.patch("/matters/{matter_id}")
def patch_matter(matter_id: str, payload: MatterPatch,
                 user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES)
    if payload.status and payload.status not in store.MATTER_STATUSES:
        raise HTTPException(422, "Estado procesal no válido.")
    conn = store.connect()
    try:
        before = _visible_matter(conn, user, matter_id)
        matter = store.update_matter(conn, user["firm_id"], matter_id,
                                     **payload.model_dump(exclude_unset=True))
        if payload.status and payload.status != before["status"]:
            store.add_activity(conn, user["firm_id"], matter_id, user["id"],
                               "estado", f"Estado: {before['status']} → {payload.status}")
        store.audit(conn, user["firm_id"], user["id"], "update", "matter", matter_id,
                    payload.model_dump_json(exclude_unset=True))
        conn.commit()
        return matter
    finally:
        conn.close()


@router.post("/matters/{matter_id}/activities", status_code=201)
def add_activity(matter_id: str, payload: ActivityRequest,
                 user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES)
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        activity = store.add_activity(conn, user["firm_id"], matter_id, user["id"],
                                      payload.kind, payload.title.strip(),
                                      payload.detail, payload.occurred_at)
        store.audit(conn, user["firm_id"], user["id"], "create", "activity", activity["id"])
        conn.commit()
        return activity
    finally:
        conn.close()


@router.post("/matters/{matter_id}/documents", status_code=201)
def add_document(matter_id: str, payload: DocumentRequest,
                 user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        doc = store.create_document(conn, user["firm_id"], matter_id, user["id"],
                                    payload.title.strip(), payload.kind,
                                    payload.filename, payload.content_text)
        store.add_activity(conn, user["firm_id"], matter_id, user["id"],
                           "documento", f"Documento añadido: {payload.title.strip()}")
        store.audit(conn, user["firm_id"], user["id"], "create", "document", doc["id"])
        conn.commit()
        return doc
    finally:
        conn.close()


@router.post("/documents/{document_id}/versions", status_code=201)
def add_version(document_id: str, payload: DocumentVersionRequest,
                user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("cliente",))
    conn = store.connect()
    try:
        version = store.add_document_version(conn, user["firm_id"], document_id,
                                             user["id"], payload.filename,
                                             payload.content_text)
        if not version:
            raise HTTPException(404, "Documento no encontrado.")
        store.audit(conn, user["firm_id"], user["id"], "new_version",
                    "document", document_id, f"v{version['version']}")
        conn.commit()
        return version
    finally:
        conn.close()


@router.post("/matters/{matter_id}/calculations/despido", status_code=201)
def severance_calculation(matter_id: str, payload: SeveranceRequest,
                          user: dict = Depends(current_user)):
    """Cálculo determinista con puerta de confirmación humana (se conserva)."""
    _require(user, WRITE_ROLES)
    if not payload.confirmed:
        raise HTTPException(422, "Confirma los datos antes de calcular.")
    errors, warnings = validate_confirmed_case(
        payload.start_date, payload.end_date, payload.monthly_salary)
    if errors:
        raise HTTPException(422, "; ".join(errors))
    result = calculate_spanish_severance(
        payload.start_date, payload.end_date, payload.monthly_salary)
    result["warnings"] = warnings
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        calc = store.add_calculation(
            conn, user["firm_id"], matter_id, user["id"], "despido",
            {"start_date": str(payload.start_date), "end_date": str(payload.end_date),
             "monthly_salary": payload.monthly_salary, "confirmed": True}, result)
        store.add_activity(conn, user["firm_id"], matter_id, user["id"], "calculo",
                           "Cálculo de indemnización confirmado y guardado")
        store.audit(conn, user["firm_id"], user["id"], "calculate", "matter", matter_id)
        conn.commit()
        return calc
    finally:
        conn.close()


@router.get("/audit")
def audit_log(user: dict = Depends(current_user)):
    _require(user, ("abogado", "administracion"))
    conn = store.connect()
    try:
        return store.list_audit(conn, user["firm_id"])
    finally:
        conn.close()
