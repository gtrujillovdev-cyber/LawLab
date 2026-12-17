"""API v2 del despacho: auth, tablero, expedientes, plazos/tareas/revisión (fase 2).

Permisos por rol (fase 1):
- abogado: todo dentro de su despacho.
- equipo: prepara (crea/edita expedientes, actuaciones, documentos, cálculos).
- administracion: lectura y gestión de partes; no calcula ni cambia estados.
- cliente: solo ve sus expedientes, aporta documentos; sin consejo directo.
Todo acceso queda filtrado por firm_id: otro despacho no ve nada (404).
"""
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import (APIRouter, Depends, File, Form, Header, HTTPException,
                     Query, Request, Response, UploadFile)
from pydantic import BaseModel, Field

from services.calculator import calculate_spanish_severance
from services.confirmation import validate_confirmed_case

from . import billing as _billing
from . import privacy as _privacy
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
    visibility: str = "interno"


class MessageRequest(BaseModel):
    body: str


class TemplateMessageRequest(BaseModel):
    template: str  # peticion_documentos | acuse
    document: str = ""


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
            ("id", "firm_id", "firm_name", "firm_slug", "email", "name", "role", "party_id",
             "is_platform_admin")}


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


def _client_next_steps(safe: dict) -> list:
    steps = []
    pending = [r for r in safe.get("document_requests", []) if r["status"] == "pendiente"]
    if pending:
        steps.append(f"Subir {len(pending)} documento(s) que faltan desde su portal.")
    for d in safe.get("deadlines", []):
        if d.get("demanda_deadline"):
            steps.append(f"Fecha límite procesal registrada: {d['demanda_deadline']}. "
                         "Su despacho le confirmará cualquier actuación.")
    if not steps:
        steps.append("Su despacho está trabajando en el expediente y le avisará "
                     "por mensajes de cualquier novedad.")
    return steps


@router.get("/dashboard")
def dashboard(user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        scope = user.get("party_id") if user["role"] == "cliente" else None
        return store.dashboard(conn, user["firm_id"], scope, user_id=user["id"])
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
def parties(kind: Optional[str] = None,
            limit: int = Query(200, ge=1, le=200), offset: int = Query(0, ge=0),
            user: dict = Depends(current_user)):
    _require(user, ("abogado", "equipo", "administracion"))
    conn = store.connect()
    try:
        return store.list_parties(conn, user["firm_id"], kind, limit, offset)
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
def matters(limit: int = Query(200, ge=1, le=200), offset: int = Query(0, ge=0),
            user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        scope = user.get("party_id") if user["role"] == "cliente" else None
        return store.list_matters(conn, user["firm_id"], scope, limit, offset)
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
        if user["role"] == "cliente":
            # Portal seguro: sin notas internas, cálculos, borradores ni auditoría.
            safe = {k: matter.get(k) for k in (
                "id", "reference", "title", "matter_type", "status",
                "client_name", "opposing_name", "responsible_name",
                "created_at", "updated_at")}
            safe["documents"] = [d for d in store.list_documents(conn, matter_id)
                                 if d.get("visibility") == "cliente"]
            safe["deadlines"] = [{k: d.get(k) for k in (
                "id", "matter_id", "demanda_deadline", "papeleta_deadline",
                "state", "semaphore")}
                for d in store.list_deadlines(conn, user["firm_id"], matter_id)]
            safe["document_requests"] = store.list_document_requests(
                conn, user["firm_id"], matter_id)
            safe["billing"] = _billing.summary(conn, user["firm_id"], matter_id)
            safe["next_steps"] = _client_next_steps(safe)
            safe["unread_count"] = sum(
                1 for m in store.unread_messages(conn, user["firm_id"], user["id"],
                                                 user.get("party_id"))
                if m["matter_id"] == matter_id)
            return safe
        matter["activities"] = store.list_activities(conn, matter_id)
        matter["documents"] = store.list_documents(conn, matter_id)
        matter["calculations"] = store.list_calculations(conn, matter_id)
        matter["deadlines"] = store.list_deadlines(conn, user["firm_id"], matter_id)
        matter["tasks"] = store.list_tasks(conn, user["firm_id"], matter_id)
        matter["reviews"] = store.list_reviews(conn, user["firm_id"], matter_id)
        matter["document_requests"] = store.list_document_requests(
            conn, user["firm_id"], matter_id)
        matter["unread_count"] = sum(
            1 for m in store.unread_messages(conn, user["firm_id"], user["id"])
            if m["matter_id"] == matter_id)
        matter["billing"] = _billing.summary(conn, user["firm_id"], matter_id)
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
        visibility = "cliente" if user["role"] == "cliente" else payload.visibility
        doc = store.create_document(conn, user["firm_id"], matter_id, user["id"],
                                    payload.title.strip(), payload.kind,
                                    payload.filename, payload.content_text,
                                    visibility=visibility)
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
        doc = store.get_document(conn, user["firm_id"], document_id)
        if not doc:
            raise HTTPException(404, "Documento no encontrado.")
        _visible_matter(conn, user, doc["matter_id"])
        if user["role"] == "cliente" and doc.get("visibility") != "cliente":
            raise HTTPException(404, "Documento no encontrado.")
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
def audit_log(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
              user: dict = Depends(current_user)):
    _require(user, ("abogado", "administracion"))
    conn = store.connect()
    try:
        return store.list_audit(conn, user["firm_id"], limit, offset)
    finally:
        conn.close()


# --- Fase 2: plazos, tareas/checklists, cola de revisión, festivos --------
# Permisos: abogado/equipo escriben; administracion lee plazos/tareas y
# gestiona festivos; cliente solo ve plazos/tareas de sus expedientes y no
# entra en la cola de revisión. Todo filtrado por firm_id (404 si es ajeno).

class DismissalDeadlineRequest(BaseModel):
    effects_date: date
    papeleta_date: Optional[date] = None
    conciliation_date: Optional[date] = None
    confirmed: bool = False  # fechas confirmadas por humano; la IA no calcula


class TaskRequest(BaseModel):
    title: str
    detail: str = ""
    assignee_user_id: Optional[str] = None
    assignee_role: str = "equipo"
    due_date: Optional[date] = None


class TaskPatch(BaseModel):
    status: Optional[str] = None
    assignee_user_id: Optional[str] = None
    assignee_role: Optional[str] = None
    due_date: Optional[date] = None


class ChecklistRequest(BaseModel):
    assignee_user_id: Optional[str] = None


class ReviewRequest(BaseModel):
    note: str = ""


class ReviewDecision(BaseModel):
    decision: str  # aprobada | devuelta
    note: str = ""


class HolidayRequest(BaseModel):
    date: date
    name: str
    scope: str = "despacho"


def _client_scope(user: dict):
    return user.get("party_id") if user["role"] == "cliente" else None


@router.get("/deadlines")
def deadlines_list(user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        return store.list_deadlines(conn, user["firm_id"],
                                    client_party_id=_client_scope(user))
    finally:
        conn.close()


@router.post("/matters/{matter_id}/deadlines/despido", status_code=201)
def dismissal_deadline(matter_id: str, payload: DismissalDeadlineRequest,
                       user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES)
    if not payload.confirmed:
        raise HTTPException(422, "Confirma las fechas antes de calcular el plazo. "
                                 "Las fechas las confirma una persona, no la IA.")
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        try:
            deadline = store.upsert_dismissal_deadline(
                conn, user["firm_id"], matter_id, user["id"], payload.effects_date,
                payload.papeleta_date, payload.conciliation_date)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        store.add_activity(
            conn, user["firm_id"], matter_id, user["id"], "plazo",
            f"Plazo de caducidad calculado: demanda hasta {deadline['demanda_deadline']}",
            "Fechas confirmadas por humano; motor determinista "
            f"{deadline['rule_version']}. Pendiente de validación por el abogado.")
        store.audit(conn, user["firm_id"], user["id"], "deadline", "matter",
                    matter_id, deadline["demanda_deadline"])
        conn.commit()
        return deadline
    finally:
        conn.close()


@router.get("/tasks")
def tasks_list(mine: bool = False, limit: int = Query(200, ge=1, le=200),
               offset: int = Query(0, ge=0), user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        return store.list_tasks(
            conn, user["firm_id"],
            assignee_user_id=user["id"] if mine else None,
            client_party_id=_client_scope(user))[offset:offset + limit]
    finally:
        conn.close()


@router.post("/matters/{matter_id}/tasks", status_code=201)
def create_task(matter_id: str, payload: TaskRequest,
                user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    if payload.assignee_role not in store.ROLES:
        raise HTTPException(422, "Rol responsable no válido.")
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        task = store.create_task(
            conn, user["firm_id"], matter_id, user["id"], payload.title.strip(),
            payload.detail, payload.assignee_user_id, payload.assignee_role,
            payload.due_date)
        store.audit(conn, user["firm_id"], user["id"], "create", "task", task["id"])
        conn.commit()
        return task
    finally:
        conn.close()


@router.patch("/tasks/{task_id}")
def patch_task(task_id: str, payload: TaskPatch,
               user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    if payload.status and payload.status not in store.TASK_STATUSES:
        raise HTTPException(422, "Estado de tarea no válido.")
    conn = store.connect()
    try:
        task = store.update_task(
            conn, user["firm_id"], task_id, user["id"], status=payload.status,
            assignee_user_id=payload.assignee_user_id,
            assignee_role=payload.assignee_role, due_date=payload.due_date)
        if not task:
            raise HTTPException(404, "Tarea no encontrada.")
        store.audit(conn, user["firm_id"], user["id"], "update", "task", task_id,
                    payload.status or "")
        conn.commit()
        return task
    finally:
        conn.close()


@router.post("/matters/{matter_id}/tasks/checklist-despido", status_code=201)
def dismissal_checklist(matter_id: str, payload: ChecklistRequest,
                        user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES)
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        created = store.apply_dismissal_checklist(
            conn, user["firm_id"], matter_id, user["id"], payload.assignee_user_id)
        store.audit(conn, user["firm_id"], user["id"], "checklist", "matter",
                    matter_id, f"{len(created)} tareas")
        conn.commit()
        return {"created": len(created), "tasks": created}
    finally:
        conn.close()


@router.get("/reviews")
def reviews_list(user: dict = Depends(current_user)):
    _require(user, ("abogado", "equipo", "administracion"))
    conn = store.connect()
    try:
        return store.list_reviews(conn, user["firm_id"])
    finally:
        conn.close()


@router.post("/matters/{matter_id}/reviews", status_code=201)
def request_review(matter_id: str, payload: ReviewRequest,
                   user: dict = Depends(current_user)):
    """El equipo marca listo para revisión; el expediente pasa a revisión."""
    _require(user, WRITE_ROLES)
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        review = store.create_review(conn, user["firm_id"], matter_id,
                                     user["id"], payload.note)
        store.add_activity(conn, user["firm_id"], matter_id, user["id"], "revision",
                           "Listo para revisión del abogado", payload.note)
        store.audit(conn, user["firm_id"], user["id"], "review_request",
                    "matter", matter_id)
        conn.commit()
        return review
    finally:
        conn.close()


@router.post("/reviews/{review_id}/decision")
def decide_review(review_id: str, payload: ReviewDecision,
                  user: dict = Depends(current_user)):
    """Solo el abogado aprueba o devuelve con nota."""
    _require(user, ("abogado",))
    if payload.decision not in ("aprobada", "devuelta"):
        raise HTTPException(422, "Decisión no válida: aprobada o devuelta.")
    if payload.decision == "devuelta" and not payload.note.strip():
        raise HTTPException(422, "Devuelve con una nota para el equipo.")
    conn = store.connect()
    try:
        review = store.decide_review(conn, user["firm_id"], review_id, user["id"],
                                     payload.decision, payload.note)
        if not review:
            raise HTTPException(404, "Revisión no encontrada o ya decidida.")
        store.add_activity(
            conn, user["firm_id"], review["matter_id"], user["id"], "revision",
            f"Revisión {payload.decision} por el abogado", payload.note)
        store.audit(conn, user["firm_id"], user["id"], "review_decision",
                    "matter", review["matter_id"], payload.decision)
        conn.commit()
        return review
    finally:
        conn.close()


@router.get("/holidays")
def holidays_list(user: dict = Depends(current_user)):
    _require(user, ("abogado", "equipo", "administracion"))
    conn = store.connect()
    try:
        holidays = store.list_holidays(conn, user["firm_id"])
        conn.commit()
        return {"note": "Semilla Sevilla/Andalucía/nacionales editable. "
                        "Confirmar cada año contra BOJA/BOE.",
                "holidays": holidays}
    finally:
        conn.close()


@router.post("/holidays", status_code=201)
def create_holiday(payload: HolidayRequest, user: dict = Depends(current_user)):
    _require(user, ("abogado", "administracion"))
    conn = store.connect()
    try:
        holiday = store.add_holiday(conn, user["firm_id"], payload.date,
                                    payload.name.strip(), payload.scope)
        store.audit(conn, user["firm_id"], user["id"], "create", "holiday",
                    holiday["id"], str(payload.date))
        conn.commit()
        return holiday
    except Exception:
        conn.rollback()
        raise HTTPException(422, "Festivo duplicado o no válido.")
    finally:
        conn.close()


@router.delete("/holidays/{holiday_id}")
def delete_holiday(holiday_id: str, user: dict = Depends(current_user)):
    _require(user, ("abogado", "administracion"))
    conn = store.connect()
    try:
        if not store.delete_holiday(conn, user["firm_id"], holiday_id):
            raise HTTPException(404, "Festivo no encontrado.")
        store.audit(conn, user["firm_id"], user["id"], "delete", "holiday", holiday_id)
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


# --- Fase 3: asistente jurídico citado, legislación y jurisprudencia --------
# Responde solo desde fuentes recuperadas (BOE por artículo, interno del
# despacho, CENDOJ verificado). Cliente sin acceso (sin consejo directo).
# La pregunta no se guarda en auditoría (puede contener datos del caso):
# solo se audita la acción y el número de fuentes citadas.

from . import assistant as _assistant
from . import knowledge as _knowledge


class AssistantRequest(BaseModel):
    question: str
    matter_id: Optional[str] = None
    include_jurisprudence: bool = False


class JurisprudenceRequest(BaseModel):
    query: str
    matter_id: Optional[str] = None


class InternalKnowledgeRequest(BaseModel):
    title: str
    text: str


def _matter_context(conn, user: dict, matter_id: Optional[str]):
    """Hechos confirmados del expediente + nombres a anonimizar fuera."""
    if not matter_id:
        return [], []
    matter = _visible_matter(conn, user, matter_id)
    facts = [f"Materia registrada: {matter['matter_type']}; "
             f"estado procesal registrado: {matter['status']}."]
    for deadline in store.list_deadlines(conn, user["firm_id"], matter_id):
        facts.append(
            f"Plazo confirmado por humano: demanda hasta "
            f"{deadline['demanda_deadline']} (fechas de efectos "
            f"{deadline['effects_date']}, motor {deadline['rule_version']}).")
    for calc in store.list_calculations(conn, matter_id):
        facts.append(
            f"Cálculo confirmado guardado ({calc['kind']}): "
            f"{calc['inputs'].get('start_date')} → "
            f"{calc['inputs'].get('end_date')}.")
    forbidden = _privacy.known_identifiers(conn, user["firm_id"], matter_id)
    return facts, forbidden


@router.get("/knowledge/status")
def knowledge_status(user: dict = Depends(current_user)):
    _require(user, ("abogado", "equipo", "administracion"))
    conn = _knowledge.connect()
    try:
        return {"legislation_index": _knowledge.stats(conn),
                "norms": _knowledge.NORMS,
                "internal": _assistant.internal_status(conn, user["firm_id"]),
                "review_notice": _assistant.REVIEW_NOTICE}
    finally:
        conn.close()


@router.get("/knowledge/search")
def knowledge_search(q: str, user: dict = Depends(current_user)):
    """Buscador de legislación BOE citada + interno del propio despacho."""
    _require(user, ("abogado", "equipo", "administracion"))
    if not q.strip():
        raise HTTPException(422, "Escribe qué buscar en la legislación.")
    conn = _knowledge.connect()
    try:
        return {"query": q,
                "legislation": _knowledge.search(conn, q, limit=8),
                "internal": _assistant.search_internal(
                    conn, user["firm_id"], q, limit=4),
                "internal_status": _assistant.internal_status(
                    conn, user["firm_id"])}
    finally:
        conn.close()


@router.post("/knowledge/internal", status_code=201)
def ingest_internal_knowledge(payload: InternalKnowledgeRequest,
                              user: dict = Depends(current_user)):
    """Ingiere conocimiento interno (manual) fuera del repo, por despacho."""
    _require(user, ("abogado",))
    if not payload.title.strip() or len(payload.text.strip()) < 100:
        raise HTTPException(422, "Título y texto interno (mín. 100 caracteres).")
    conn = _knowledge.connect()
    try:
        result = _assistant.ingest_internal(
            conn, user["firm_id"], payload.title.strip(), payload.text)
    finally:
        conn.close()
    firm_conn = store.connect()
    try:
        store.audit(firm_conn, user["firm_id"], user["id"],
                    "knowledge_internal_ingest", "firm", user["firm_id"],
                    f"{result['doc_title']}: {result['chunks']} fragmentos")
        firm_conn.commit()
    finally:
        firm_conn.close()
    return result


@router.post("/assistant/ask")
def assistant_ask(payload: AssistantRequest,
                  user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES)
    if len(payload.question.strip()) < 8:
        raise HTTPException(422, "Formula una pregunta jurídica concreta.")
    conn = store.connect()
    try:
        facts, forbidden = _matter_context(conn, user, payload.matter_id)
    finally:
        conn.close()
    kconn = _knowledge.connect()
    try:
        answer = _assistant.ask(
            kconn, user["firm_id"],
            _privacy.pseudonymize(payload.question.strip(), forbidden)["text"],
            confirmed_facts=facts, forbidden_terms=forbidden,
            include_jurisprudence=payload.include_jurisprudence)
    finally:
        kconn.close()
    conn = store.connect()
    try:
        store.audit(conn, user["firm_id"], user["id"], "assistant_ask",
                    "matter", payload.matter_id or "-",
                    f"fuentes citadas: {len(answer['sources'])}; "
                    f"jurisprudencia: {answer['jurisprudence_status']}")
        conn.commit()
    finally:
        conn.close()
    return answer


@router.post("/jurisprudence/search")
def jurisprudence_search(payload: JurisprudenceRequest,
                         user: dict = Depends(current_user)):
    """CENDOJ oficial con consulta anonimizada; firmeza no acreditada si no consta."""
    _require(user, WRITE_ROLES)
    if len(payload.query.strip()) < 4:
        raise HTTPException(422, "Escribe términos jurídicos genéricos.")
    conn = store.connect()
    try:
        _facts, forbidden = _matter_context(conn, user, payload.matter_id)
    finally:
        conn.close()
    clean = _privacy.pseudonymize(payload.query.strip(), forbidden)["text"]
    result = _assistant.search_jurisprudence(clean, forbidden)
    conn = store.connect()
    try:
        store.audit(conn, user["firm_id"], user["id"], "jurisprudence_search",
                    "matter", payload.matter_id or "-",
                    f"consulta anonimizada: {result['anonymized_query'][:120]}; "
                    f"resultados: {len(result['results'])}")
        conn.commit()
    finally:
        conn.close()
    result["review_notice"] = _assistant.REVIEW_NOTICE
    return result


# --- Fase 4: portal cliente y comunicaciones ------------------------------
# Cliente: solo sus expedientes, documentos visibles/subidos, plazos seguros,
# documentos que faltan y mensajes. Sin notas internas/cálculos/borradores/
# auditoría ni consejo jurídico directo. Todo auditado, aislado por tenant.

MAX_UPLOAD_BYTES = 15 * 1024 * 1024


@router.get("/communications")
def communications(user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        return store.communications_inbox(conn, user["firm_id"], user["id"],
                                          _client_scope(user))
    finally:
        conn.close()


@router.get("/matters/{matter_id}/messages")
def list_messages(matter_id: str, user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        messages = store.list_messages(conn, user["firm_id"], matter_id, user["id"])
        marked = store.mark_messages_read(conn, user["firm_id"], matter_id, user["id"])
        if marked:
            store.audit(conn, user["firm_id"], user["id"], "read", "message",
                        matter_id, f"{marked} mensaje(s)")
        conn.commit()
        return messages
    finally:
        conn.close()


@router.post("/matters/{matter_id}/messages", status_code=201)
def create_message(matter_id: str, payload: MessageRequest,
                   user: dict = Depends(current_user)):
    if not payload.body.strip():
        raise HTTPException(422, "El mensaje no puede estar vacío.")
    conn = store.connect()
    try:
        matter = _visible_matter(conn, user, matter_id)
        if user["role"] != "cliente" and matter.get("client_party_id") and \
                not _privacy.can_send(conn, user["firm_id"],
                                      matter["client_party_id"], "portal"):
            raise HTTPException(403, "Sin consentimiento vigente del cliente "
                                "para mensajes por portal (baja u opt-in ausente).")
        msg = store.create_message(conn, user["firm_id"], matter_id, user, payload.body)
        store.audit(conn, user["firm_id"], user["id"], "create", "message", msg["id"],
                    f"matter={matter_id}")
        conn.commit()
        return msg
    finally:
        conn.close()


@router.post("/matters/{matter_id}/messages/template", status_code=201)
def template_message(matter_id: str, payload: TemplateMessageRequest,
                     user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    template = store.MESSAGE_TEMPLATES.get(payload.template)
    if not template:
        raise HTTPException(422, "Plantilla no válida.")
    if payload.template == "peticion_documentos" and not payload.document.strip():
        raise HTTPException(422, "Indica el documento que se pide.")
    conn = store.connect()
    try:
        matter = _visible_matter(conn, user, matter_id)
        if matter.get("client_party_id") and not _privacy.can_send(
                conn, user["firm_id"], matter["client_party_id"], "portal"):
            raise HTTPException(403, "Sin consentimiento vigente del cliente "
                                "para mensajes por portal (baja u opt-in ausente).")
        request = None
        if payload.template == "peticion_documentos":
            request = store.create_document_request(
                conn, user["firm_id"], matter_id, user["id"], payload.document)
        body = template.format(document=payload.document.strip())
        msg = store.create_message(conn, user["firm_id"], matter_id, user, body,
                                   template_key=payload.template)
        store.audit(conn, user["firm_id"], user["id"], "template", "message", msg["id"],
                    payload.template)
        conn.commit()
        return {"message": msg, "document_request": request}
    finally:
        conn.close()


@router.post("/matters/{matter_id}/documents/upload", status_code=201)
async def upload_document(matter_id: str, file: UploadFile = File(...),
                          title: str = Form(""), kind: str = Form("otro"),
                          request_id: str = Form(""),
                          visibility: str = Form("cliente"),
                          user: dict = Depends(current_user)):
    raw = await file.read()
    if not raw:
        raise HTTPException(422, "El archivo está vacío.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Archivo demasiado grande (máx. 15 MB).")
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        doc_title = title.strip() or (file.filename or "Documento")
        effective_visibility = "cliente" if user["role"] == "cliente" else (
            visibility if visibility in ("interno", "cliente") else "interno")
        doc = store.create_document(
            conn, user["firm_id"], matter_id, user["id"], doc_title, kind,
            file.filename or "", visibility=effective_visibility,
            content_bytes=raw, content_type=file.content_type or "")
        fulfilled = bool(request_id and store.fulfill_document_request(
            conn, user["firm_id"], matter_id, request_id, doc["id"]))
        store.add_activity(conn, user["firm_id"], matter_id, user["id"], "documento",
                           f"Documento subido: {doc_title}")
        store.audit(conn, user["firm_id"], user["id"], "upload", "document", doc["id"],
                    f"bytes={len(raw)} request_fulfilled={fulfilled}")
        conn.commit()
        doc["request_fulfilled"] = fulfilled
        return doc
    finally:
        conn.close()


@router.get("/documents/{document_id}/versions/{version}/download")
def download_document_version(document_id: str, version: int,
                              user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        ver = store.get_document_version(conn, user["firm_id"], document_id, version)
        if not ver:
            raise HTTPException(404, "Documento o versión no encontrados.")
        _visible_matter(conn, user, ver["matter_id"])
        if user["role"] == "cliente" and ver.get("visibility") != "cliente":
            raise HTTPException(404, "Documento o versión no encontrados.")
        try:
            raw, media_type, filename = store.read_document_version_bytes(ver)
        except FileNotFoundError:
            raise HTTPException(404, "Archivo no disponible en almacenamiento.")
        store.audit(conn, user["firm_id"], user["id"], "download",
                    "document", document_id, f"v{version}")
        conn.commit()
        return Response(
            raw,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    finally:
        conn.close()


@router.post("/documents/{document_id}/versions/upload", status_code=201)
async def upload_version(document_id: str, file: UploadFile = File(...),
                         user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("cliente",))
    raw = await file.read()
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(422, "Archivo vacío o demasiado grande (máx. 15 MB).")
    conn = store.connect()
    try:
        doc = store.get_document(conn, user["firm_id"], document_id)
        if not doc:
            raise HTTPException(404, "Documento no encontrado.")
        _visible_matter(conn, user, doc["matter_id"])
        if user["role"] == "cliente" and doc.get("visibility") != "cliente":
            raise HTTPException(404, "Documento no encontrado.")
        version = store.add_document_version(
            conn, user["firm_id"], document_id, user["id"], file.filename or "",
            content_bytes=raw, content_type=file.content_type or "")
        store.audit(conn, user["firm_id"], user["id"], "upload_version",
                    "document", document_id, f"v{version['version']}")
        conn.commit()
        return version
    finally:
        conn.close()


# --- Fase 5: informes, honorarios/tiempo, alta de despacho ----------------
class FeeRequest(BaseModel):
    kind: str = "honorarios"
    concept: str
    minutes: int = 0
    amount_cents: int = 0
    status: str = "pendiente"


class FirmCreateRequest(BaseModel):
    slug: str
    name: str
    admin_email: str
    admin_name: str
    admin_password: str


@router.get("/reports")
def reports(user: dict = Depends(current_user)):
    _require(user, ("abogado", "equipo", "administracion"))
    conn = store.connect()
    try:
        return store.firm_report(conn, user["firm_id"])
    finally:
        conn.close()


@router.get("/reports/export")
def reports_export(format: str = "json", user: dict = Depends(current_user)):
    _require(user, ("abogado", "administracion"))
    if format not in ("json", "csv"):
        raise HTTPException(422, "Formato json o csv.")
    conn = store.connect()
    try:
        report = store.firm_report(conn, user["firm_id"])
        store.audit(conn, user["firm_id"], user["id"], "report_export", "firm",
                    user["firm_id"], format)
        conn.commit()
    finally:
        conn.close()
    if format == "json":
        import json as _json
        return Response(_json.dumps(report, ensure_ascii=False, indent=2),
                        media_type="application/json",
                        headers={"Content-Disposition":
                                 "attachment; filename=lawlab-informe.json"})
    import csv as _csv
    import io as _io
    buf = _io.StringIO()
    writer = _csv.writer(buf)
    writer.writerow(["seccion", "clave", "valor"])
    for section in ("by_status", "by_responsible", "cycle_days_avg",
                    "audit_last_30d"):
        for key, value in (report.get(section) or {}).items():
            writer.writerow([section, key, value])
    for key in ("total_matters", "tasks_pending", "tasks_overdue",
                "reviews_pending", "document_requests_pending"):
        writer.writerow(["resumen", key, report[key]])
    for key, value in report["fees"]["amount_cents_by_status"].items():
        writer.writerow(["honorarios_cents", key, value])
    writer.writerow(["honorarios", "minutes_total", report["fees"]["minutes_total"]])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition":
                             "attachment; filename=lawlab-informe.csv"})


@router.get("/matters/{matter_id}/fees")
def list_fees(matter_id: str, user: dict = Depends(current_user)):
    _require(user, ("abogado", "equipo", "administracion"))
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        return store.list_fee_entries(conn, user["firm_id"], matter_id)
    finally:
        conn.close()


@router.post("/matters/{matter_id}/fees", status_code=201)
def create_fee(matter_id: str, payload: FeeRequest,
               user: dict = Depends(current_user)):
    _require(user, ("abogado", "equipo", "administracion"))
    if payload.kind not in store.FEE_KINDS or payload.status not in store.FEE_STATUSES:
        raise HTTPException(422, "Tipo o estado de honorarios no válido.")
    if not payload.concept.strip() or payload.minutes < 0 or payload.amount_cents < 0:
        raise HTTPException(422, "Concepto obligatorio; importes no negativos.")
    if payload.minutes > 100000 or payload.amount_cents > 100000000:
        raise HTTPException(422, "Importe fuera de rango.")
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        entry = store.create_fee_entry(
            conn, user["firm_id"], matter_id, user["id"], payload.kind,
            payload.concept, payload.minutes, payload.amount_cents, payload.status)
        store.audit(conn, user["firm_id"], user["id"], "create", "fee_entry",
                    entry["id"], payload.kind)
        conn.commit()
        return entry
    finally:
        conn.close()


@router.post("/platform/firms", status_code=201)
def create_firm_platform(payload: FirmCreateRequest,
                         user: dict = Depends(current_user)):
    """Alta de despacho: solo administración de plataforma, tenant nuevo aislado."""
    if not user.get("is_platform_admin"):
        raise HTTPException(403, "Solo administración de plataforma.")
    slug = payload.slug.strip().lower()
    if not slug.replace("-", "").isalnum() or len(payload.admin_password) < 8:
        raise HTTPException(422, "Slug alfanumérico y contraseña mín. 8 caracteres.")
    from .security import hash_password
    conn = store.connect()
    try:
        if store.get_firm_by_slug(conn, slug):
            raise HTTPException(409, "Ese despacho ya existe.")
        if store.get_user_by_email(conn, payload.admin_email):
            raise HTTPException(409, "Ese correo ya tiene acceso.")
        firm = store.create_firm(conn, slug, payload.name.strip())
        admin = store.create_user(conn, firm["id"], payload.admin_email.strip(),
                                  payload.admin_name.strip(), "abogado",
                                  hash_password(payload.admin_password))
        store.ensure_seed_holidays(conn, firm["id"])
        store.audit(conn, firm["id"], admin["id"], "firm_created", "firm",
                    firm["id"], "Alta por administración de plataforma")
        conn.commit()
        return {"firm": firm, "admin": {k: admin.get(k) for k in
                ("id", "email", "name", "role")}}
    finally:
        conn.close()


# --- Triaje de entrada ----------------------------------------------------
# Cliente nuevo con una pregunta -> ficha interna citada para revisión.
# Al cliente: solo acuse, documentos pedidos y próximos pasos.

from . import triage as _triage
from . import welcome as _welcome


class TriageRequest(BaseModel):
    narrative: str
    category: str = ""
    company: str = ""
    client_name: str = ""
    client_party_id: Optional[str] = None
    event_date: Optional[str] = None
    start_date: Optional[str] = None
    monthly_salary: Optional[float] = None
    available_documents: List[str] = Field(default_factory=list)
    consent_accepted: bool = False
    channel: str = "portal"


class TriageDecision(BaseModel):
    decision: str  # aprobar | rechazar | convertir
    note: str = ""
    responsible_user_id: Optional[str] = None
    edits: dict = Field(default_factory=dict)


def _triage_citations(firm_id, analysis):
    legislation, internal, seen = [], [], set()
    kconn = _knowledge.connect()
    try:
        for query in analysis.get("legal_queries", []):
            for hit in _knowledge.search(kconn, query, limit=2):
                if hit["citation"] not in seen:
                    seen.add(hit["citation"]); legislation.append(hit)
            for hit in _assistant.search_internal(kconn, firm_id, query, limit=2):
                if hit["citation"] not in seen:
                    seen.add(hit["citation"]); internal.append(hit)
    finally:
        kconn.close()
    claims = [{"text": f"Fuente recuperada para el triaje de "
                       f"{analysis['category_label'].lower()}: {h['title']}",
               "citation": h["citation"], "source_url": h.get("source_url", ""),
               "source_type": h["source_type"]}
              for h in legislation[:6] + internal[:4]]
    return {"legislation": legislation[:6], "internal": internal[:4],
            "claims": claims,
            "status": "citado" if claims else "sin fuente suficiente"}


def _safe_triage(row):
    analysis = row.get("analysis") or {}
    return {"id": row["id"], "status": row["status"],
            "matter_id": row.get("matter_id"), "reference": row.get("reference"),
            "matter_title": row.get("matter_title"),
            "client_ack": (analysis.get("client_ack", "") + " " +
                           _privacy.NOTICE_TEXT).strip(),
            "privacy_notice_version": _privacy.NOTICE_VERSION,
            "missing_documents": analysis.get("missing_documents", []),
            "next_steps": ["El despacho revisará su consulta.",
                           "Suba la documentación pedida en su portal.",
                           "Le escribiremos por mensajes de su expediente."],
            "created_at": row["created_at"]}


@router.get("/welcome")
def welcome(channel: str = "portal", user: dict = Depends(current_user)):
    return _welcome.payload(user.get("firm_name") or "el despacho", channel)


@router.get("/compliance")
def compliance(user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    return _welcome.compliance()


@router.post("/triage", status_code=201)
def create_triage(payload: TriageRequest, user: dict = Depends(current_user)):
    if len(payload.narrative.strip()) < 20:
        raise HTTPException(422, "Cuéntenos qué ha pasado (mín. 20 caracteres).")
    conn = store.connect()
    try:
        party_hint = user.get("party_id") if user["role"] == "cliente" else payload.client_party_id
        if not payload.consent_accepted and not _welcome.has_consent(
                conn, user["firm_id"], payload.channel, party_hint):
            raise HTTPException(403, {"error": "consentimiento_previo_requerido",
                "welcome": _welcome.payload(user.get("firm_name") or "el despacho", payload.channel)})
        store.ensure_seed_holidays(conn, user["firm_id"])
        holidays = store.list_holidays(conn, user["firm_id"])
        data = payload.model_dump()
        analysis = _triage.analyze(payload.narrative.strip(), data,
                                   holidays=holidays)
        analysis["legal"] = _triage_citations(user["firm_id"], analysis)
        if user["role"] == "cliente":
            client_party_id = user.get("party_id")
            source = "portal_cliente"
            if not client_party_id:
                raise HTTPException(422, "Su usuario no está vinculado a un cliente.")
        else:
            _require(user, WRITE_ROLES + ("administracion",))
            source = "equipo"
            client_party_id = payload.client_party_id
            if client_party_id and not store.get_party(
                    conn, user["firm_id"], client_party_id):
                raise HTTPException(422, "Cliente no encontrado en tu despacho.")
            if not client_party_id and payload.client_name.strip():
                client_party_id = store.create_party(
                    conn, user["firm_id"], "cliente",
                    payload.client_name.strip())["id"]
        opposing_id = None
        if payload.company.strip():
            opposing_id = store.create_party(
                conn, user["firm_id"], "contraria", payload.company.strip())["id"]
        title = f"Triaje: {analysis['category_label']}"
        matter = store.create_matter(
            conn, user["firm_id"], title, analysis["matter_type"], "intake",
            client_party_id, opposing_id, None,
            "Consulta nueva en triaje; análisis interno pendiente de revisión.")
        if payload.consent_accepted:
            _welcome.record(conn, user, payload.channel, client_party_id,
                            proof="aceptacion_expresa_" + payload.channel,
                            firm_name=user.get("firm_name") or "el despacho")
        row = store.create_triage(conn, user["firm_id"], matter["id"],
                                  client_party_id, user["id"], source,
                                  data, analysis)
        store.add_activity(conn, user["firm_id"], matter["id"], user["id"],
                           "triaje", "Consulta recibida y triada",
                           f"{analysis['category_label']} · urgencia "
                           f"{analysis['urgency']} · {analysis['legal']['status']}")
        for doc in analysis["missing_documents"]:
            store.create_document_request(conn, user["firm_id"], matter["id"],
                                          user["id"], doc,
                                          "Pedida en el triaje de entrada")
        store.create_task(conn, user["firm_id"], matter["id"], user["id"],
                          "Revisar ficha de triaje y responder al cliente",
                          analysis["summary"], assignee_role="abogado",
                          source="triaje")
        store.audit(conn, user["firm_id"], user["id"], "triage_create",
                    "triage", row["id"],
                    f"{analysis['category']}/{analysis['urgency']}/{source}")
        conn.commit()
        return _safe_triage(row) if user["role"] == "cliente" else row
    finally:
        conn.close()


@router.get("/triage")
def list_triage(status: Optional[str] = None,
                user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        scope = user.get("party_id") if user["role"] == "cliente" else None
        rows = store.list_triages(conn, user["firm_id"], status, scope)
        return [_safe_triage(r) for r in rows] if scope else rows
    finally:
        conn.close()


@router.get("/triage/{triage_id}")
def get_triage(triage_id: str, user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        row = store.get_triage(conn, user["firm_id"], triage_id)
        if not row or (user["role"] == "cliente"
                       and row.get("client_party_id") != user.get("party_id")):
            raise HTTPException(404, "Triaje no encontrado.")
        return _safe_triage(row) if user["role"] == "cliente" else row
    finally:
        conn.close()


@router.post("/triage/{triage_id}/decision")
def decide_triage(triage_id: str, payload: TriageDecision,
                  user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES)
    if payload.decision not in ("aprobar", "rechazar", "convertir", "editar"):
        raise HTTPException(422, "Decisión: aprobar, rechazar, convertir o editar.")
    conn = store.connect()
    try:
        row = store.get_triage(conn, user["firm_id"], triage_id)
        if not row:
            raise HTTPException(404, "Triaje no encontrado.")
        analysis = dict(row["analysis"])
        for key in ("summary", "next_questions", "missing_documents",
                    "draft_reply", "urgency", "category", "category_label"):
            if key in payload.edits:
                analysis[key] = payload.edits[key]
        status = {"aprobar": "aprobado", "rechazar": "rechazado",
                  "convertir": "convertido",
                  "editar": row["status"]}[payload.decision]
        row = store.decide_triage(conn, user["firm_id"], triage_id, user["id"],
                                  status, payload.note, analysis)
        if payload.decision == "convertir" and row.get("matter_id"):
            responsible = payload.responsible_user_id or user["id"]
            store.update_matter(conn, user["firm_id"], row["matter_id"],
                                status="estudio",
                                responsible_user_id=responsible,
                                summary=analysis.get("summary", ""))
            existing = {t["title"] for t in store.list_tasks(
                conn, user["firm_id"], row["matter_id"])}
            for doc in analysis.get("missing_documents", []):
                title = f"Conseguir documento: {doc}"
                if title not in existing:
                    store.create_task(conn, user["firm_id"], row["matter_id"],
                                      user["id"], title, assignee_role="equipo",
                                      source="triaje")
            for question in analysis.get("next_questions", [])[:5]:
                title = f"Preguntar al cliente: {question}"
                if title not in existing:
                    store.create_task(conn, user["firm_id"], row["matter_id"],
                                      user["id"], title, assignee_role="equipo",
                                      source="triaje")
            store.add_activity(conn, user["firm_id"], row["matter_id"],
                               user["id"], "triaje",
                               "Triaje convertido en expediente asignado",
                               payload.note)
        store.audit(conn, user["firm_id"], user["id"], "triage_decision",
                    "triage", triage_id, payload.decision)
        conn.commit()
        return row
    finally:
        conn.close()


# --- Bandeja asistente -----------------------------------------------------
# Ingesta de mensajes -> filtro/triaje -> propuesta -> firma del abogado.
# Nada se envía solo; firmar deja la respuesta en el expediente.

from . import inbox as _inbox


class InboxImportRequest(BaseModel):
    channel: str = "email"  # email | portal | webhook | import
    external_id: str = ""
    sender_name: str = ""
    sender_email: str = ""
    subject: str = ""
    body: str
    received_at: Optional[str] = None
    matter_id: Optional[str] = None
    company: str = ""
    event_date: Optional[str] = None
    available_documents: List[str] = Field(default_factory=list)
    consent_confirmed: bool = False


class InboxDecision(BaseModel):
    decision: str  # firmar | editar | rechazar
    edited_reply: str = ""


def _ingest(payload: InboxImportRequest, user: dict):
    _require(user, WRITE_ROLES + ("administracion",))
    if len(payload.body.strip()) < 5:
        raise HTTPException(422, "Mensaje vacío.")
    if payload.channel not in ("email", "portal", "webhook", "import", "whatsapp"):
        raise HTTPException(422, "Canal no válido.")
    if not payload.consent_confirmed:
        raise HTTPException(403, {"error": "consentimiento_previo_requerido",
            "welcome": _welcome.payload(user.get("firm_name") or "el despacho",
                payload.channel if payload.channel in _welcome.CHANNELS else "portal")})
    conn = store.connect()
    try:
        _welcome.record(conn, user,
            payload.channel if payload.channel in _welcome.CHANNELS else "portal",
            contact=payload.sender_email or payload.sender_name,
            proof="consentimiento_confirmado_en_ingesta",
            firm_name=user.get("firm_name") or "el despacho")
        item, duplicate = _inbox.ingest(conn, user, payload.model_dump(),
                                        citations_fn=_triage_citations)
        conn.commit()
        return {**item, "duplicate": duplicate}
    finally:
        conn.close()


@router.post("/inbox/import", status_code=201)
def inbox_import(payload: InboxImportRequest,
                 user: dict = Depends(current_user)):
    return _ingest(payload, user)


@router.post("/inbox/webhook", status_code=201)
def inbox_webhook(payload: InboxImportRequest,
                  user: dict = Depends(current_user)):
    # En producción: token de webhook por despacho + firma del proveedor.
    payload.channel = "webhook"
    return _ingest(payload, user)


@router.post("/inbox/simulate", status_code=201)
def inbox_simulate(user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    conn = store.connect()
    try:
        items = []
        for payload in _inbox.SIMULATED:
            item, duplicate = _inbox.ingest(conn, user, {**payload, "consent_confirmed": True},
                                            citations_fn=_triage_citations)
            items.append({**item, "duplicate": duplicate})
        conn.commit()
        return {"items": items, "digest": _inbox.digest(conn, user["firm_id"])}
    finally:
        conn.close()


@router.get("/inbox")
def inbox_list(status: Optional[str] = None,
               user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    conn = store.connect()
    try:
        return _inbox.list_items(conn, user["firm_id"], status)
    finally:
        conn.close()


@router.get("/inbox/digest")
def inbox_digest(user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    conn = store.connect()
    try:
        return _inbox.digest(conn, user["firm_id"])
    finally:
        conn.close()


@router.post("/inbox/{item_id}/decision")
def inbox_decision(item_id: str, payload: InboxDecision,
                   user: dict = Depends(current_user)):
    if payload.decision not in ("firmar", "editar", "rechazar"):
        raise HTTPException(422, "Decisión: firmar, editar o rechazar.")
    if payload.decision == "editar":
        _require(user, WRITE_ROLES)
    else:
        _require(user, ("abogado",))
    conn = store.connect()
    try:
        try:
            item = _inbox.decide(conn, user, item_id, payload.decision,
                                 payload.edited_reply)
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        if not item:
            raise HTTPException(404, "Mensaje no encontrado.")
        conn.commit()
        return item
    finally:
        conn.close()


# --- Vías de entrada: pegado, correo y WhatsApp oficial -------------------
from . import channels as _channels


class PasteRequest(BaseModel):
    text: str
    channel: str = "whatsapp"
    sender_name: str = ""
    consent_confirmed: bool = False


class EmailImportRequest(BaseModel):
    raw: str
    consent_confirmed: bool = False


@router.post("/inbox/paste", status_code=201)
def inbox_paste(payload: PasteRequest, user: dict = Depends(current_user)):
    parsed = _channels.parse_paste(payload.text, payload.channel,
                                   payload.sender_name)
    return _ingest(InboxImportRequest(**parsed, consent_confirmed=payload.consent_confirmed), user)


@router.post("/inbox/email/import", status_code=201)
def inbox_email_import(payload: EmailImportRequest,
                       user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    parsed = _channels.parse_eml(payload.raw)
    if len(parsed["body"].strip()) < 5:
        raise HTTPException(422, "Correo vacío.")
    is_query, reasons = _channels.classify_email(
        parsed.get("sender_email", ""), parsed.get("subject", ""),
        parsed["body"])
    if not is_query:
        conn = store.connect()
        try:
            item, duplicate = _inbox.ingest_noise(conn, user, parsed, reasons)
            conn.commit()
            return {**item, "duplicate": duplicate,
                    "classification": {"is_client_query": False,
                                       "reasons": reasons}}
        finally:
            conn.close()
    item = _ingest(InboxImportRequest(**parsed, consent_confirmed=payload.consent_confirmed), user)
    return {**item, "classification": {"is_client_query": True,
                                       "reasons": reasons}}


@router.get("/inbox/email/config")
def inbox_email_config(user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    return _channels.email_config_status()


@router.post("/inbox/{item_id}/restore")
def inbox_restore(item_id: str, user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    conn = store.connect()
    try:
        try:
            item = _inbox.restore_noise(conn, user, item_id)
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        if not item:
            raise HTTPException(404, "Mensaje no encontrado.")
        conn.commit()
        return item
    finally:
        conn.close()


@router.get("/webhooks/whatsapp")
def whatsapp_webhook_verify(
        hub_mode: str = Query("", alias="hub.mode"),
        hub_token: str = Query("", alias="hub.verify_token"),
        hub_challenge: str = Query("", alias="hub.challenge")):
    challenge = _channels.whatsapp_verify(hub_mode, hub_token, hub_challenge)
    if challenge is None:
        raise HTTPException(403, "Verificación rechazada.")
    return Response(challenge, media_type="text/plain")


@router.post("/webhooks/whatsapp")
async def whatsapp_webhook(request: Request):
    import json as _json
    import os as _os
    raw = await request.body()
    if not _channels.whatsapp_signature_ok(
            raw, request.headers.get("x-hub-signature-256", "")):
        raise HTTPException(403, "Firma no válida.")
    try:
        payload = _json.loads(raw or b"{}")
    except ValueError:
        raise HTTPException(422, "JSON no válido.")
    slug = _os.getenv("LAWLAB_WHATSAPP_FIRM_SLUG", "demo")
    conn = store.connect()
    try:
        firm = store.get_firm_by_slug(conn, slug)
        if not firm:
            raise HTTPException(404, "Despacho no configurado.")
        actor = store._one(conn.execute(
            "SELECT * FROM users WHERE firm_id=? AND role='abogado' "
            "ORDER BY created_at LIMIT 1", (firm["id"],)))
        if not actor:
            raise HTTPException(404, "Sin abogado en el despacho.")
        from . import whatsapp as _wa_hook
        items = []
        for parsed in _channels.parse_whatsapp_payload(payload):
            conv, created = _wa_hook.start_or_update(conn, dict(actor), {
                "wa_id": parsed.get("wa_id", ""),
                "display_name": parsed.get("sender_name", ""),
                "body": parsed["body"],
                "external_id": parsed.get("external_id", ""),
                "received_at": parsed.get("received_at"),
                "opt_in": False}, citations_fn=_triage_citations)
            if parsed.get("kind") in ("document", "image", "audio",
                                      "video"):
                media = parsed.get("media") or {}
                conv = _wa_hook.receive_attachment(conn, dict(actor),
                                                   conv["id"], {
                    "filename": media.get("filename") or "adjunto-whatsapp",
                    "content_type": media.get("content_type") or "",
                    "text": media.get("caption") or "",
                    "external_id": parsed.get("external_id", "")})
            items.append({"id": conv["id"], "created": created,
                          "state": conv["state"],
                          "matter_id": conv.get("matter_id")})
        conn.commit()
        return {"received": len(items), "items": items,
                "sent_external": False}
    finally:
        conn.close()


# --- Redacción de primera instancia ---------------------------------------
# Plantillas limpias, [PENDIENTE] sin confirmar, cola para leer y dar OK.

from . import drafting as _drafting


class DraftDecision(BaseModel):
    decision: str  # aprobar | editar | rechazar
    edited_body: str = ""


@router.post("/matters/{matter_id}/drafts/generate", status_code=201)
def generate_drafts(matter_id: str, user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES)
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        created = _drafting.generate_for_matter(conn, user, matter_id)
        if created is None:
            raise HTTPException(404, "Expediente no encontrado.")
        conn.commit()
        return created
    finally:
        conn.close()


@router.get("/drafts")
def drafts_queue(status: Optional[str] = None,
                 user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    conn = store.connect()
    try:
        return _drafting.list_drafts(conn, user["firm_id"], status=status)
    finally:
        conn.close()


@router.get("/matters/{matter_id}/drafts")
def matter_drafts(matter_id: str, user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        return _drafting.list_drafts(conn, user["firm_id"], matter_id)
    finally:
        conn.close()


@router.post("/drafts/{draft_id}/decision")
def decide_draft(draft_id: str, payload: DraftDecision,
                 user: dict = Depends(current_user)):
    if payload.decision not in ("aprobar", "editar", "rechazar"):
        raise HTTPException(422, "Decisión: aprobar, editar o rechazar.")
    if payload.decision == "editar":
        _require(user, WRITE_ROLES)
    else:
        _require(user, ("abogado",))
    conn = store.connect()
    try:
        try:
            draft = _drafting.decide(conn, user, draft_id, payload.decision,
                                     payload.edited_body)
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        if not draft:
            raise HTTPException(404, "Escrito no encontrado.")
        conn.commit()
        return draft
    finally:
        conn.close()


@router.get("/drafts/{draft_id}/export")
def export_draft(draft_id: str, format: str = "md",
                 user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    if format not in ("md", "docx", "pdf"):
        raise HTTPException(422, "Formato md, docx o pdf.")
    conn = store.connect()
    try:
        draft = _drafting.get_draft(conn, user["firm_id"], draft_id)
        if not draft:
            raise HTTPException(404, "Escrito no encontrado.")
        store.audit(conn, user["firm_id"], user["id"], "draft_export",
                    "draft", draft_id, format)
        conn.commit()
    finally:
        conn.close()
    filename = f"{draft['kind']}-{draft_id[:8]}.{format}"
    if format == "md":
        return Response(draft["body"], media_type="text/markdown",
                        headers={"Content-Disposition":
                                 f"attachment; filename={filename}"})
    if format == "docx":
        return Response(
            _drafting.export_docx(draft["body"]),
            media_type="application/vnd.openxmlformats-officedocument."
                       "wordprocessingml.document",
            headers={"Content-Disposition":
                     f"attachment; filename={filename}"})
    return Response(_drafting.export_pdf(draft["body"]),
                    media_type="application/pdf",
                    headers={"Content-Disposition":
                             f"attachment; filename={filename}"})


# --- WhatsApp oficial: conversación, checklist y simulador ----------------
from . import whatsapp as _wa


class WhatsAppSimulateRequest(BaseModel):
    wa_id: str = "34600000001"
    display_name: str = "Cliente Ficticio WhatsApp"
    body: str
    opt_in: bool = True
    company: str = ""
    event_date: Optional[str] = None
    received_at: Optional[str] = None


class WhatsAppAttachmentRequest(BaseModel):
    filename: str = "carta-despido.pdf"
    content_type: str = "application/pdf"
    text: str = ""
    checklist_title: str = ""


class WhatsAppConfirmRequest(BaseModel):
    fields: dict = Field(default_factory=dict)


class WhatsAppReplyDecision(BaseModel):
    decision: str  # aprobar | editar | rechazar
    edited_body: str = ""


def _wa_conn(user):
    _require(user, WRITE_ROLES + ("administracion",))
    return store.connect()


@router.get("/whatsapp/config")
def whatsapp_config(user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES + ("administracion",))
    return {**_wa.sender_config(), "templates": _wa.TEMPLATES,
            "states": _wa.STATE_LABELS, "opt_in_text": _wa.OPT_IN_TEXT,
            "automation": {"default": "asistido",
                           "automatable": list(_wa.AUTOMATABLE),
                           "never": ["consejo jurídico", "escritos",
                                     "plazos confirmados"]}}


@router.get("/whatsapp/conversations")
def whatsapp_conversations(state: Optional[str] = None,
                           user: dict = Depends(current_user)):
    conn = _wa_conn(user)
    try:
        return _wa.list_conversations(conn, user["firm_id"], state)
    finally:
        conn.close()


@router.post("/whatsapp/simulate", status_code=201)
def whatsapp_simulate(payload: WhatsAppSimulateRequest,
                      user: dict = Depends(current_user)):
    conn = _wa_conn(user)
    try:
        try:
            conv, created = _wa.start_or_update(
                conn, user, payload.model_dump(),
                citations_fn=_triage_citations)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        conn.commit()
        return {**conv, "created": created, "sent_external": False}
    finally:
        conn.close()


@router.get("/whatsapp/conversations/{conv_id}")
def whatsapp_conversation(conv_id: str,
                          user: dict = Depends(current_user)):
    conn = _wa_conn(user)
    try:
        conv = _wa.get_conversation(conn, user["firm_id"], conv_id)
        if not conv:
            raise HTTPException(404, "Conversación no encontrada.")
        return conv
    finally:
        conn.close()


@router.post("/whatsapp/conversations/{conv_id}/attachment", status_code=201)
def whatsapp_attachment(conv_id: str, payload: WhatsAppAttachmentRequest,
                        user: dict = Depends(current_user)):
    conn = _wa_conn(user)
    try:
        try:
            conv = _wa.receive_attachment(conn, user, conv_id,
                                          payload.model_dump())
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        if not conv:
            raise HTTPException(404, "Conversación no encontrada.")
        conn.commit()
        return conv
    finally:
        conn.close()


@router.post("/whatsapp/conversations/{conv_id}/checklist/{item_id}/confirm")
def whatsapp_confirm(conv_id: str, item_id: str,
                     payload: WhatsAppConfirmRequest,
                     user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES)
    conn = store.connect()
    try:
        try:
            conv = _wa.confirm_checklist_data(conn, user, conv_id, item_id,
                                              payload.fields)
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        if not conv:
            raise HTTPException(404, "Conversación no encontrada.")
        conn.commit()
        return conv
    finally:
        conn.close()


@router.post("/whatsapp/conversations/{conv_id}/reminder")
def whatsapp_reminder(conv_id: str, user: dict = Depends(current_user)):
    conn = _wa_conn(user)
    try:
        try:
            conv = _wa.propose_reminder(conn, user, conv_id)
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        if not conv:
            raise HTTPException(404, "Conversación no encontrada.")
        conn.commit()
        return conv
    finally:
        conn.close()


@router.post("/whatsapp/conversations/{conv_id}/replies/{message_id}/decision")
def whatsapp_reply_decision(conv_id: str, message_id: str,
                            payload: WhatsAppReplyDecision,
                            user: dict = Depends(current_user)):
    if payload.decision == "aprobar":
        _require(user, ("abogado",))
    else:
        _require(user, WRITE_ROLES)
    conn = store.connect()
    try:
        try:
            conv = _wa.decide_reply(conn, user, conv_id, message_id,
                                    payload.decision, payload.edited_body)
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        if not conv:
            raise HTTPException(404, "Conversación no encontrada.")
        conn.commit()
        return conv
    finally:
        conn.close()


@router.post("/whatsapp/conversations/{conv_id}/replies/{message_id}/send")
def whatsapp_send_simulated(conv_id: str, message_id: str,
                            user: dict = Depends(current_user)):
    _require(user, ("abogado",))
    conn = store.connect()
    try:
        try:
            result = _wa.send_approved(conn, user, conv_id, message_id)
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        if not result:
            raise HTTPException(404, "Conversación no encontrada.")
        conn.commit()
        return result
    finally:
        conn.close()


# --- Privacidad RGPD ---------------------------------------------------------
# Solo abogado/administracion gestiona; el cliente ve lo suyo, pide derechos
# y se da de baja. Exportación/supresión auditadas. Ver docs/RGPD.md.

class ConsentRequest(BaseModel):
    party_id: str
    channel: str  # whatsapp | email | portal
    action: str  # granted | withdrawn
    proof_channel: str = "portal"


class RightsRequest(BaseModel):
    party_id: Optional[str] = None
    kind: str
    detail: str = ""
    matter_id: Optional[str] = None


class RightsPatch(BaseModel):
    status: str
    note: str = ""


class RectifyRequest(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    notes: Optional[str] = None


class EraseRequest(BaseModel):
    confirm: str = ""
    legal_hold: bool = False
    reason: str = ""


class HoldRequest(BaseModel):
    hold: bool
    reason: str = ""


class RetentionRequest(BaseModel):
    confirm: str = ""
    dry_run: bool = True


class IncidentRequest(BaseModel):
    title: str
    description: str = ""
    severity: str = "media"


class IncidentPatch(BaseModel):
    status: Optional[str] = None
    severity: Optional[str] = None
    description: Optional[str] = None
    authority_notified_at: Optional[str] = None
    subjects_notified_at: Optional[str] = None


class TreatmentPatch(BaseModel):
    legal_basis: Optional[str] = None
    retention_days: Optional[int] = None
    retention_note: Optional[str] = None
    recipients: Optional[str] = None
    data_categories: Optional[str] = None
    purpose: Optional[str] = None


class PseudonymizeRequest(BaseModel):
    text: str
    matter_id: Optional[str] = None
    party_id: Optional[str] = None


def _privacy_conn(fn):
    conn = store.connect()
    try:
        result = fn(conn)
        conn.commit()
        return result
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    finally:
        conn.close()


def _own_party(user, party_id):
    if user["role"] == "cliente":
        if not user.get("party_id") or (party_id and party_id != user["party_id"]):
            raise HTTPException(403, "Solo puedes gestionar tus propios datos.")
        return user["party_id"]
    if not party_id:
        raise HTTPException(422, "Falta party_id.")
    return party_id


@router.get("/privacy/overview")
def privacy_overview(user: dict = Depends(current_user)):
    _require(user, _privacy.PRIVACY_ROLES)
    return _privacy_conn(lambda c: _privacy.overview(c, user))


@router.get("/privacy/me")
def privacy_me(user: dict = Depends(current_user)):
    def fn(conn):
        base = {"notice_version": _privacy.NOTICE_VERSION,
                "notice": _privacy.NOTICE_TEXT,
                "consent_texts": _privacy.CONSENT_TEXTS}
        if user["role"] == "cliente" and user.get("party_id"):
            base["consents"] = _privacy.list_consents(
                conn, user["firm_id"], user["party_id"])
            base["requests"] = _privacy.list_requests(
                conn, user["firm_id"], user["party_id"])
        return base
    return _privacy_conn(fn)


@router.post("/privacy/consents", status_code=201)
def privacy_consent(payload: ConsentRequest,
                    user: dict = Depends(current_user)):
    if user["role"] != "cliente":
        _require(user, _privacy.PRIVACY_ROLES)
    party_id = _own_party(user, payload.party_id)
    return _privacy_conn(lambda c: _privacy.record_consent(
        c, user, party_id, payload.channel, payload.action,
        payload.proof_channel))


@router.post("/privacy/requests", status_code=201)
def privacy_request_create(payload: RightsRequest,
                           user: dict = Depends(current_user)):
    if user["role"] != "cliente":
        _require(user, _privacy.PRIVACY_ROLES)
    party_id = _own_party(user, payload.party_id)
    return _privacy_conn(lambda c: _privacy.create_request(
        c, user, party_id, payload.kind, payload.detail, payload.matter_id))


@router.get("/privacy/requests")
def privacy_request_list(user: dict = Depends(current_user)):
    if user["role"] == "cliente":
        return _privacy_conn(lambda c: _privacy.list_requests(
            c, user["firm_id"], user.get("party_id")))
    _require(user, _privacy.PRIVACY_ROLES)
    return _privacy_conn(lambda c: _privacy.list_requests(c, user["firm_id"]))


@router.patch("/privacy/requests/{request_id}")
def privacy_request_patch(request_id: str, payload: RightsPatch,
                          user: dict = Depends(current_user)):
    _require(user, _privacy.PRIVACY_ROLES)
    result = _privacy_conn(lambda c: _privacy.update_request(
        c, user, request_id, payload.status, payload.note))
    if not result:
        raise HTTPException(404, "Solicitud no encontrada.")
    return result


@router.get("/privacy/parties/{party_id}/export")
def privacy_export_party(party_id: str, user: dict = Depends(current_user)):
    _require(user, _privacy.PRIVACY_ROLES)
    return _privacy_conn(lambda c: _privacy.export_party(c, user, party_id))


@router.get("/privacy/matters/{matter_id}/export")
def privacy_export_matter(matter_id: str, user: dict = Depends(current_user)):
    _require(user, _privacy.PRIVACY_ROLES)
    def fn(conn):
        matter = store.get_matter(conn, user["firm_id"], matter_id)
        if not matter or not matter.get("client_party_id"):
            raise LookupError("Expediente no encontrado.")
        return _privacy.export_party(conn, user, matter["client_party_id"],
                                     matter_id)
    return _privacy_conn(fn)


@router.patch("/privacy/parties/{party_id}")
def privacy_rectify(party_id: str, payload: RectifyRequest,
                    user: dict = Depends(current_user)):
    if user["role"] != "cliente":
        _require(user, _privacy.PRIVACY_ROLES)
    _own_party(user, party_id)
    return _privacy_conn(lambda c: _privacy.rectify_party(
        c, user, party_id, payload.model_dump()))


@router.post("/privacy/parties/{party_id}/erase")
def privacy_erase(party_id: str, payload: EraseRequest,
                  user: dict = Depends(current_user)):
    _require(user, _privacy.PRIVACY_ROLES)
    if payload.confirm != "SUPRIMIR":
        raise HTTPException(422, "Confirma escribiendo SUPRIMIR.")
    return _privacy_conn(lambda c: _privacy.erase_party(
        c, user, party_id, payload.legal_hold, payload.reason))


@router.post("/privacy/matters/{matter_id}/legal-hold")
def privacy_hold(matter_id: str, payload: HoldRequest,
                 user: dict = Depends(current_user)):
    _require(user, _privacy.PRIVACY_ROLES)
    return _privacy_conn(lambda c: _privacy.set_matter_hold(
        c, user, matter_id, payload.hold, payload.reason))


@router.get("/privacy/retention")
def privacy_retention(user: dict = Depends(current_user)):
    _require(user, _privacy.PRIVACY_ROLES)
    return _privacy_conn(lambda c: {
        "candidates": _privacy.retention_candidates(c, user["firm_id"])})


@router.post("/privacy/retention/execute")
def privacy_retention_execute(payload: RetentionRequest,
                              user: dict = Depends(current_user)):
    _require(user, _privacy.PRIVACY_ROLES)
    if not payload.dry_run and payload.confirm != "EJECUTAR":
        raise HTTPException(422, "Confirma escribiendo EJECUTAR o deja la simulación.")
    return _privacy_conn(lambda c: _privacy.execute_retention(
        c, user, payload.dry_run))


@router.get("/privacy/incidents")
def privacy_incidents(user: dict = Depends(current_user)):
    _require(user, _privacy.PRIVACY_ROLES)
    return _privacy_conn(lambda c: _privacy.list_incidents(c, user["firm_id"]))


@router.post("/privacy/incidents", status_code=201)
def privacy_incident_create(payload: IncidentRequest,
                            user: dict = Depends(current_user)):
    _require(user, _privacy.PRIVACY_ROLES)
    return _privacy_conn(lambda c: _privacy.create_incident(
        c, user, payload.title, payload.description, payload.severity))


@router.patch("/privacy/incidents/{incident_id}")
def privacy_incident_patch(incident_id: str, payload: IncidentPatch,
                           user: dict = Depends(current_user)):
    _require(user, _privacy.PRIVACY_ROLES)
    result = _privacy_conn(lambda c: _privacy.update_incident(
        c, user, incident_id, payload.model_dump()))
    if not result:
        raise HTTPException(404, "Incidente no encontrado.")
    return result


@router.patch("/privacy/treatments/{code}")
def privacy_treatment_patch(code: str, payload: TreatmentPatch,
                            user: dict = Depends(current_user)):
    _require(user, _privacy.PRIVACY_ROLES)
    result = _privacy_conn(lambda c: _privacy.update_treatment(
        c, user, code, payload.model_dump()))
    if not result:
        raise HTTPException(404, "Tratamiento no encontrado.")
    return result


@router.post("/privacy/pseudonymize")
def privacy_pseudonymize(payload: PseudonymizeRequest,
                         user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES)
    def fn(conn):
        known = _privacy.known_identifiers(
            conn, user["firm_id"], payload.matter_id, payload.party_id)
        result = _privacy.pseudonymize(payload.text, known)
        store.audit(conn, user["firm_id"], user["id"],
                    "privacy_pseudonymize", "matter", payload.matter_id or "-",
                    "sustituidos: " + ",".join(result["replaced"]))
        return result
    return _privacy_conn(fn)


# --- Billing simulado Bizum (primera consulta/triaje gratuita) ---
class BillingRequest(BaseModel):
    amount_cents: int = Field(gt=0)
    contact_channel: str
    concept: str = "Consulta con abogado"
    expiry_days: int = 7


class InvoiceDataRequest(BaseModel):
    invoice_name: str = ""
    invoice_tax_id: str = ""
    invoice_address: str = ""
    invoice_email: str = ""


def _billing_action(user, payment_id, action, fn):
    _require(user, ("abogado", "equipo", "administracion"))
    conn = store.connect()
    try:
        try:
            result = fn(conn)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        if not result:
            raise HTTPException(404, "Solicitud de pago no encontrada.")
        store.audit(conn, user["firm_id"], user["id"], action,
                    "billing_payment", payment_id,
                    f"estado={result.get('status')} ref={result.get('reference')}")
        conn.commit()
        return result
    finally:
        conn.close()


@router.get("/matters/{matter_id}/billing")
def billing_summary(matter_id: str, user: dict = Depends(current_user)):
    conn = store.connect()
    try:
        _visible_matter(conn, user, matter_id)
        result = _billing.summary(conn, user["firm_id"], matter_id)
        conn.commit()
        return result
    finally:
        conn.close()


@router.post("/matters/{matter_id}/billing/request", status_code=201)
def billing_create(matter_id: str, payload: BillingRequest,
                   user: dict = Depends(current_user)):
    _require(user, ("abogado", "equipo", "administracion"))
    conn = store.connect()
    try:
        matter = _visible_matter(conn, user, matter_id)
        try:
            payment = _billing.create_request(
                conn, user, matter, payload.amount_cents,
                payload.contact_channel, payload.concept, payload.expiry_days)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        store.add_activity(conn, user["firm_id"], matter_id, user["id"],
                           "billing", "Solicitud Bizum creada tras contacto "
                           f"({payload.contact_channel}); triaje gratuito")
        store.audit(conn, user["firm_id"], user["id"], "billing_request",
                    "billing_payment", payment["id"],
                    f"ref={payment['reference']} canal={payload.contact_channel}")
        conn.commit()
        return payment
    finally:
        conn.close()


@router.post("/billing/{payment_id}/send")
def billing_send(payment_id: str, user: dict = Depends(current_user)):
    return _billing_action(user, payment_id, "billing_sent",
                           lambda c: _billing.mark_sent(c, user, payment_id))


@router.post("/billing/{payment_id}/confirm")
def billing_confirm(payment_id: str, user: dict = Depends(current_user)):
    _require(user, WRITE_ROLES)  # confirma equipo/abogado, no administración
    return _billing_action(user, payment_id, "billing_received",
                           lambda c: _billing.confirm_received(c, user, payment_id))


@router.post("/billing/{payment_id}/expire")
def billing_expire(payment_id: str, user: dict = Depends(current_user)):
    return _billing_action(user, payment_id, "billing_expired",
                           lambda c: _billing.expire(c, user, payment_id))


@router.post("/billing/{payment_id}/reminder")
def billing_reminder(payment_id: str, user: dict = Depends(current_user)):
    return _billing_action(user, payment_id, "billing_reminder_proposed",
                           lambda c: _billing.propose_reminder(c, user, payment_id))


@router.patch("/billing/{payment_id}/invoice")
def billing_invoice(payment_id: str, payload: InvoiceDataRequest,
                    user: dict = Depends(current_user)):
    return _billing_action(
        user, payment_id, "billing_invoice_data",
        lambda c: _billing.update_invoice_data(c, user, payment_id,
                                               payload.model_dump()))
