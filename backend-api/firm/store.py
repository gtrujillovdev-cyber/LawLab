"""Núcleo del despacho (fase 1 arquitectura v2): persistencia y dominio.

Despacho (tenant), usuarios con roles, clientes/partes contrarias,
expedientes con estado procesal, actuaciones (cronología), documentos
versionados, cálculos auditables y registro de auditoría.

Persistencia: SQLite local en fase 1 con esquema portable a PostgreSQL
(ids TEXT, timestamps ISO TEXT, sin tipos exclusivos de SQLite); la
migración a Postgres queda documentada en docs/ARQUITECTURA-V2.md.
La ruta se configura con LAWLAB_FIRM_DB_PATH.
"""
import hashlib
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

ROLES = ("abogado", "equipo", "administracion", "cliente")
MATTER_STATUSES = ("intake", "estudio", "revision", "conciliacion", "demanda", "cerrado")
MATTER_TYPES = ("despido", "cantidad", "incapacidad", "convenio", "otro")

_DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "firm.sqlite3"


def db_path() -> Path:
    return Path(os.environ.get("LAWLAB_FIRM_DB_PATH", str(_DEFAULT_DB)))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _id() -> str:
    return uuid.uuid4().hex[:16]


SCHEMA = """
CREATE TABLE IF NOT EXISTS firms (
    id TEXT PRIMARY KEY, slug TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS parties (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL REFERENCES firms(id),
    kind TEXT NOT NULL CHECK (kind IN ('cliente','contraria')),
    name TEXT NOT NULL, email TEXT DEFAULT '', phone TEXT DEFAULT '',
    notes TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL REFERENCES firms(id),
    email TEXT NOT NULL, name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('abogado','equipo','administracion','cliente')),
    password_hash TEXT NOT NULL, party_id TEXT REFERENCES parties(id),
    active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL,
    UNIQUE (firm_id, email)
);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
    token_hash TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS matters (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL REFERENCES firms(id),
    reference TEXT NOT NULL, title TEXT NOT NULL,
    matter_type TEXT NOT NULL DEFAULT 'despido',
    status TEXT NOT NULL DEFAULT 'intake',
    client_party_id TEXT REFERENCES parties(id),
    opposing_party_id TEXT REFERENCES parties(id),
    responsible_user_id TEXT REFERENCES users(id),
    summary TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS matter_team (
    matter_id TEXT NOT NULL REFERENCES matters(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    PRIMARY KEY (matter_id, user_id)
);
CREATE TABLE IF NOT EXISTS activities (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, matter_id TEXT NOT NULL REFERENCES matters(id),
    user_id TEXT, kind TEXT NOT NULL DEFAULT 'nota', title TEXT NOT NULL,
    detail TEXT DEFAULT '', occurred_at TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS matter_documents (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, matter_id TEXT NOT NULL REFERENCES matters(id),
    title TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'otro',
    created_by TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS document_versions (
    id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES matter_documents(id),
    version INTEGER NOT NULL, filename TEXT DEFAULT '', content_text TEXT DEFAULT '',
    sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL DEFAULT 0,
    created_by TEXT, created_at TEXT NOT NULL,
    UNIQUE (document_id, version)
);
CREATE TABLE IF NOT EXISTS calculations (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, matter_id TEXT NOT NULL REFERENCES matters(id),
    kind TEXT NOT NULL, inputs_json TEXT NOT NULL, result_json TEXT NOT NULL,
    confirmed_by TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, user_id TEXT,
    action TEXT NOT NULL, entity TEXT NOT NULL, entity_id TEXT DEFAULT '',
    detail TEXT DEFAULT '', created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS holidays (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL REFERENCES firms(id),
    date TEXT NOT NULL, name TEXT NOT NULL, scope TEXT NOT NULL DEFAULT 'despacho',
    source TEXT DEFAULT '', created_at TEXT NOT NULL,
    UNIQUE (firm_id, date, name)
);
CREATE TABLE IF NOT EXISTS deadlines (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, matter_id TEXT NOT NULL REFERENCES matters(id),
    kind TEXT NOT NULL DEFAULT 'caducidad_despido',
    effects_date TEXT NOT NULL, papeleta_date TEXT, conciliation_date TEXT,
    confirmed INTEGER NOT NULL DEFAULT 0, confirmed_by TEXT, confirmed_at TEXT,
    result_json TEXT NOT NULL, rule_version TEXT NOT NULL,
    created_by TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    UNIQUE (firm_id, matter_id, kind)
);
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, matter_id TEXT NOT NULL REFERENCES matters(id),
    title TEXT NOT NULL, detail TEXT DEFAULT '',
    assignee_user_id TEXT REFERENCES users(id), assignee_role TEXT DEFAULT 'equipo',
    status TEXT NOT NULL DEFAULT 'pendiente' CHECK (status IN ('pendiente','hecha')),
    due_date TEXT, source TEXT DEFAULT 'manual', created_by TEXT,
    completed_by TEXT, completed_at TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, matter_id TEXT NOT NULL REFERENCES matters(id),
    requested_by TEXT, note TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pendiente'
        CHECK (status IN ('pendiente','aprobada','devuelta')),
    decided_by TEXT, decision_note TEXT DEFAULT '',
    created_at TEXT NOT NULL, decided_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_firm ON tasks(firm_id, status, due_date);
CREATE INDEX IF NOT EXISTS idx_reviews_firm ON reviews(firm_id, status);
CREATE INDEX IF NOT EXISTS idx_deadlines_firm ON deadlines(firm_id, matter_id);
CREATE INDEX IF NOT EXISTS idx_matters_firm ON matters(firm_id, status);
CREATE INDEX IF NOT EXISTS idx_activities_matter ON activities(matter_id, occurred_at);
CREATE INDEX IF NOT EXISTS idx_audit_firm ON audit_log(firm_id, created_at);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, matter_id TEXT NOT NULL REFERENCES matters(id),
    sender_user_id TEXT NOT NULL REFERENCES users(id), sender_role TEXT NOT NULL,
    body TEXT NOT NULL, template_key TEXT DEFAULT '', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS message_reads (
    message_id TEXT NOT NULL REFERENCES messages(id), user_id TEXT NOT NULL REFERENCES users(id),
    read_at TEXT NOT NULL, PRIMARY KEY (message_id, user_id)
);
CREATE TABLE IF NOT EXISTS document_requests (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, matter_id TEXT NOT NULL REFERENCES matters(id),
    title TEXT NOT NULL, detail TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pendiente' CHECK (status IN ('pendiente','recibido')),
    requested_by TEXT, fulfilled_document_id TEXT, created_at TEXT NOT NULL, fulfilled_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_messages_matter ON messages(firm_id, matter_id, created_at);
CREATE INDEX IF NOT EXISTS idx_doc_requests ON document_requests(firm_id, matter_id, status);
CREATE TABLE IF NOT EXISTS fee_entries (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, matter_id TEXT NOT NULL REFERENCES matters(id),
    user_id TEXT, kind TEXT NOT NULL DEFAULT 'honorarios'
        CHECK (kind IN ('honorarios','tiempo')),
    concept TEXT NOT NULL, minutes INTEGER NOT NULL DEFAULT 0,
    amount_cents INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pendiente'
        CHECK (status IN ('pendiente','facturado','cobrado')),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_parties_firm ON parties(firm_id, kind, name);
CREATE INDEX IF NOT EXISTS idx_users_firm ON users(firm_id, role);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_documents_matter ON matter_documents(firm_id, matter_id);
CREATE INDEX IF NOT EXISTS idx_versions_doc ON document_versions(document_id, version);
CREATE INDEX IF NOT EXISTS idx_fees_firm ON fee_entries(firm_id, matter_id, status);
CREATE TABLE IF NOT EXISTS triages (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL REFERENCES firms(id),
    matter_id TEXT REFERENCES matters(id),
    client_party_id TEXT REFERENCES parties(id), created_by TEXT,
    source TEXT NOT NULL DEFAULT 'equipo',
    status TEXT NOT NULL DEFAULT 'pendiente_revision'
        CHECK (status IN ('pendiente_revision','aprobado','rechazado','convertido')),
    category TEXT NOT NULL DEFAULT 'otro', urgency TEXT NOT NULL DEFAULT 'media',
    input_json TEXT NOT NULL DEFAULT '{}', analysis_json TEXT NOT NULL DEFAULT '{}',
    decision_note TEXT DEFAULT '', decided_by TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_triages_firm ON triages(firm_id, status, urgency);
"""


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    # Migraciones aditivas fase 4 (compatibles con BD existentes).
    for table, col, ddl in (
        ("matter_documents", "visibility",
         "ALTER TABLE matter_documents ADD COLUMN visibility TEXT NOT NULL DEFAULT 'interno'"),
        ("document_versions", "storage_path",
         "ALTER TABLE document_versions ADD COLUMN storage_path TEXT DEFAULT ''"),
        ("document_versions", "content_type",
         "ALTER TABLE document_versions ADD COLUMN content_type TEXT DEFAULT ''"),
        ("users", "is_platform_admin",
         "ALTER TABLE users ADD COLUMN is_platform_admin INTEGER NOT NULL DEFAULT 0"),
    ):
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            conn.execute(ddl)
    conn.commit()
    return conn


def upload_dir() -> Path:
    return Path(os.environ.get(
        "LAWLAB_UPLOAD_DIR", str(db_path().parent / "uploads")))


def audit(conn, firm_id, user_id, action, entity, entity_id="", detail=""):
    conn.execute(
        "INSERT INTO audit_log VALUES (?,?,?,?,?,?,?,?)",
        (_id(), firm_id, user_id, action, entity, entity_id, detail, _now()),
    )


def _rows(cursor) -> list:
    return [dict(r) for r in cursor.fetchall()]


def _one(cursor) -> Optional[dict]:
    row = cursor.fetchone()
    return dict(row) if row else None


# --- Despacho y usuarios -------------------------------------------------

def create_firm(conn, slug: str, name: str) -> dict:
    firm = {"id": _id(), "slug": slug, "name": name, "created_at": _now()}
    conn.execute("INSERT INTO firms VALUES (:id,:slug,:name,:created_at)", firm)
    return firm


def get_firm_by_slug(conn, slug: str) -> Optional[dict]:
    return _one(conn.execute("SELECT * FROM firms WHERE slug=?", (slug,)))


def create_user(conn, firm_id, email, name, role, password_hash, party_id=None, is_platform_admin=0) -> dict:
    user = {
        "id": _id(), "firm_id": firm_id, "email": email.lower(), "name": name,
        "role": role, "party_id": party_id, "created_at": _now(),
        "is_platform_admin": int(is_platform_admin),
    }
    conn.execute(
        "INSERT INTO users (id,firm_id,email,name,role,password_hash,party_id,created_at,is_platform_admin)"
        " VALUES (:id,:firm_id,:email,:name,:role,:ph,:party_id,:created_at,:is_platform_admin)",
        {**user, "ph": password_hash},
    )
    return user


def get_user_by_email(conn, email: str) -> Optional[dict]:
    return _one(conn.execute(
        "SELECT u.*, f.name AS firm_name, f.slug AS firm_slug FROM users u"
        " JOIN firms f ON f.id=u.firm_id WHERE u.email=? AND u.active=1",
        (email.lower(),),
    ))


def get_user(conn, user_id: str) -> Optional[dict]:
    return _one(conn.execute(
        "SELECT u.id,u.firm_id,u.email,u.name,u.role,u.party_id,u.active,u.is_platform_admin,"
        " f.name AS firm_name, f.slug AS firm_slug FROM users u"
        " JOIN firms f ON f.id=u.firm_id WHERE u.id=?", (user_id,),
    ))


def list_users(conn, firm_id: str) -> list:
    return _rows(conn.execute(
        "SELECT id,email,name,role,party_id FROM users WHERE firm_id=? AND active=1"
        " ORDER BY role,name", (firm_id,),
    ))


def create_session(conn, user_id: str, token_hash: str, expires_at: str) -> None:
    conn.execute("INSERT INTO sessions VALUES (?,?,?,?,?)",
                 (_id(), user_id, token_hash, _now(), expires_at))


def user_for_token(conn, token_hash: str) -> Optional[dict]:
    row = _one(conn.execute(
        "SELECT user_id FROM sessions WHERE token_hash=? AND expires_at>?",
        (token_hash, _now()),
    ))
    return get_user(conn, row["user_id"]) if row else None


def delete_session(conn, token_hash: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash,))


# --- Partes (clientes y contrarias) --------------------------------------

def create_party(conn, firm_id, kind, name, email="", phone="", notes="") -> dict:
    now = _now()
    party = {"id": _id(), "firm_id": firm_id, "kind": kind, "name": name,
             "email": email, "phone": phone, "notes": notes,
             "created_at": now, "updated_at": now}
    conn.execute(
        "INSERT INTO parties VALUES (:id,:firm_id,:kind,:name,:email,:phone,"
        ":notes,:created_at,:updated_at)", party)
    return party


def list_parties(conn, firm_id: str, kind: Optional[str] = None, limit: int = 200, offset: int = 0) -> list:
    sql = ("SELECT p.*, (SELECT COUNT(*) FROM matters m WHERE m.client_party_id=p.id"
           " OR m.opposing_party_id=p.id) AS matter_count FROM parties p WHERE p.firm_id=?")
    args = [firm_id]
    if kind:
        sql += " AND p.kind=?"
        args.append(kind)
    return _rows(conn.execute(sql + " ORDER BY p.kind,p.name LIMIT ? OFFSET ?", args + [limit, offset]))


def get_party(conn, firm_id: str, party_id: str) -> Optional[dict]:
    return _one(conn.execute(
        "SELECT * FROM parties WHERE firm_id=? AND id=?", (firm_id, party_id)))


# --- Expedientes ----------------------------------------------------------

_MATTER_SELECT = """
SELECT m.*, cp.name AS client_name, op.name AS opposing_name,
       ru.name AS responsible_name,
       (SELECT COUNT(*) FROM matter_documents d WHERE d.matter_id=m.id) AS document_count,
       (SELECT COUNT(*) FROM activities a WHERE a.matter_id=m.id) AS activity_count
FROM matters m
LEFT JOIN parties cp ON cp.id=m.client_party_id
LEFT JOIN parties op ON op.id=m.opposing_party_id
LEFT JOIN users ru ON ru.id=m.responsible_user_id
"""


def _matter_dict(conn, matter: dict) -> dict:
    matter["team"] = _rows(conn.execute(
        "SELECT u.id,u.name,u.role FROM matter_team t JOIN users u ON u.id=t.user_id"
        " WHERE t.matter_id=?", (matter["id"],)))
    return matter


def create_matter(conn, firm_id, title, matter_type="despido", status="intake",
                  client_party_id=None, opposing_party_id=None,
                  responsible_user_id=None, summary="", team_user_ids=None) -> dict:
    now = _now()
    count = conn.execute("SELECT COUNT(*) c FROM matters WHERE firm_id=?",
                         (firm_id,)).fetchone()["c"]
    matter = {
        "id": _id(), "firm_id": firm_id,
        "reference": f"EXP-{datetime.now().year}-{count + 1:04d}",
        "title": title, "matter_type": matter_type, "status": status,
        "client_party_id": client_party_id, "opposing_party_id": opposing_party_id,
        "responsible_user_id": responsible_user_id, "summary": summary,
        "created_at": now, "updated_at": now,
    }
    conn.execute(
        "INSERT INTO matters VALUES (:id,:firm_id,:reference,:title,:matter_type,"
        ":status,:client_party_id,:opposing_party_id,:responsible_user_id,:summary,"
        ":created_at,:updated_at)", matter)
    for uid in team_user_ids or []:
        conn.execute("INSERT OR IGNORE INTO matter_team VALUES (?,?)", (matter["id"], uid))
    return get_matter(conn, firm_id, matter["id"])


def list_matters(conn, firm_id: str, client_party_id: Optional[str] = None, limit: int = 200, offset: int = 0) -> list:
    sql = _MATTER_SELECT + " WHERE m.firm_id=?"
    args = [firm_id]
    if client_party_id:
        sql += " AND m.client_party_id=?"
        args.append(client_party_id)
    matters = _rows(conn.execute(sql + " ORDER BY m.updated_at DESC LIMIT ? OFFSET ?", args + [limit, offset]))
    return [_matter_dict(conn, m) for m in matters]


def get_matter(conn, firm_id: str, matter_id: str) -> Optional[dict]:
    matter = _one(conn.execute(
        _MATTER_SELECT + " WHERE m.firm_id=? AND m.id=?", (firm_id, matter_id)))
    return _matter_dict(conn, matter) if matter else None


def update_matter(conn, firm_id: str, matter_id: str, **fields) -> Optional[dict]:
    allowed = {"title", "matter_type", "status", "client_party_id",
               "opposing_party_id", "responsible_user_id", "summary"}
    updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not updates:
        return get_matter(conn, firm_id, matter_id)
    updates["updated_at"] = _now()
    sets = ", ".join(f"{k}=:{k}" for k in updates)
    conn.execute(f"UPDATE matters SET {sets} WHERE firm_id=:firm_id AND id=:id",
                 {**updates, "firm_id": firm_id, "id": matter_id})
    return get_matter(conn, firm_id, matter_id)


# --- Actuaciones, documentos, cálculos, auditoría -------------------------

def add_activity(conn, firm_id, matter_id, user_id, kind, title, detail="",
                 occurred_at=None) -> dict:
    now = _now()
    activity = {"id": _id(), "firm_id": firm_id, "matter_id": matter_id,
                "user_id": user_id, "kind": kind, "title": title, "detail": detail,
                "occurred_at": occurred_at or now, "created_at": now}
    conn.execute(
        "INSERT INTO activities VALUES (:id,:firm_id,:matter_id,:user_id,:kind,"
        ":title,:detail,:occurred_at,:created_at)", activity)
    conn.execute("UPDATE matters SET updated_at=? WHERE id=?", (now, matter_id))
    return activity


def list_activities(conn, matter_id: str) -> list:
    return _rows(conn.execute(
        "SELECT a.*, u.name AS user_name FROM activities a"
        " LEFT JOIN users u ON u.id=a.user_id WHERE a.matter_id=?"
        " ORDER BY a.occurred_at DESC, a.created_at DESC", (matter_id,)))


def _add_version(conn, document_id, filename, content_text, user_id,
                 content_bytes=None, content_type="") -> dict:
    current = conn.execute(
        "SELECT COALESCE(MAX(version),0) v FROM document_versions WHERE document_id=?",
        (document_id,)).fetchone()["v"]
    content = content_text or ""
    raw = content_bytes if content_bytes is not None else content.encode()
    digest = hashlib.sha256(raw).hexdigest()
    storage_path = ""
    if content_bytes is not None:
        ext = Path(filename or "").suffix[:10]
        rel = Path(document_id) / f"v{current + 1}-{digest[:16]}{ext}"
        dest = upload_dir() / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        storage_path = str(rel)
    version = {
        "id": _id(), "document_id": document_id, "version": current + 1,
        "filename": filename or "", "content_text": content if content_bytes is None else "",
        "sha256": digest, "size_bytes": len(raw), "created_by": user_id,
        "created_at": _now(), "storage_path": storage_path,
        "content_type": content_type or "",
    }
    conn.execute(
        "INSERT INTO document_versions (id,document_id,version,filename,content_text,"
        "sha256,size_bytes,created_by,created_at,storage_path,content_type) VALUES "
        "(:id,:document_id,:version,:filename,:content_text,:sha256,:size_bytes,"
        ":created_by,:created_at,:storage_path,:content_type)", version)
    return {k: v for k, v in version.items() if k not in ("content_text", "storage_path")}


def create_document(conn, firm_id, matter_id, user_id, title, kind="otro",
                    filename="", content_text="", visibility="interno",
                    content_bytes=None, content_type="") -> dict:
    now = _now()
    doc = {"id": _id(), "firm_id": firm_id, "matter_id": matter_id, "title": title,
           "kind": kind, "created_by": user_id, "created_at": now, "updated_at": now,
           "visibility": visibility if visibility in ("interno", "cliente") else "interno"}
    conn.execute(
        "INSERT INTO matter_documents (id,firm_id,matter_id,title,kind,created_by,"
        "created_at,updated_at,visibility) VALUES (:id,:firm_id,:matter_id,:title,"
        ":kind,:created_by,:created_at,:updated_at,:visibility)", doc)
    doc["versions"] = [_add_version(conn, doc["id"], filename, content_text, user_id,
                                    content_bytes, content_type)]
    return doc


def get_document(conn, firm_id, document_id) -> Optional[dict]:
    return _one(conn.execute(
        "SELECT * FROM matter_documents WHERE firm_id=? AND id=?",
        (firm_id, document_id)))


def get_document_version(conn, firm_id: str, document_id: str,
                         version: int) -> Optional[dict]:
    return _one(conn.execute(
        "SELECT v.*, d.matter_id, d.visibility, d.title "
        "FROM document_versions v "
        "JOIN matter_documents d ON d.id=v.document_id "
        "WHERE d.firm_id=? AND v.document_id=? AND v.version=?",
        (firm_id, document_id, version)))


def _safe_download_name(name: str, default: str = "documento.txt") -> str:
    raw = Path((name or "").replace("\r", "").replace("\n", "")).name.strip()
    cleaned = "".join(c if c.isalnum() or c in "._- " else "_" for c in raw).strip(" .")
    return cleaned[:120] or default


def read_document_version_bytes(version_row: dict) -> tuple[bytes, str, str]:
    """Lee bytes seguros de una versión (archivo binario o texto) evitando path traversal."""
    storage_path = (version_row.get("storage_path") or "").strip()
    if storage_path:
        base = upload_dir().resolve()
        target = (base / storage_path).resolve()
        if not target.is_relative_to(base) or not target.is_file():
            raise FileNotFoundError("Archivo de versión no encontrado.")
        raw = target.read_bytes()
        media_type = (version_row.get("content_type") or "").strip() or "application/octet-stream"
        filename = _safe_download_name(version_row.get("filename") or "", f"doc-v{version_row['version']}.bin")
        return raw, media_type, filename
    raw = (version_row.get("content_text") or "").encode("utf-8")
    media_type = (version_row.get("content_type") or "").strip() or "text/plain; charset=utf-8"
    filename = _safe_download_name(version_row.get("filename") or "", f"doc-v{version_row['version']}.txt")
    return raw, media_type, filename


def add_document_version(conn, firm_id, document_id, user_id, filename="",
                         content_text="", content_bytes=None,
                         content_type="") -> Optional[dict]:
    doc = get_document(conn, firm_id, document_id)
    if not doc:
        return None
    version = _add_version(conn, document_id, filename, content_text, user_id,
                           content_bytes, content_type)
    conn.execute("UPDATE matter_documents SET updated_at=? WHERE id=?", (_now(), document_id))
    return version


def list_documents(conn, matter_id: str) -> list:
    docs = _rows(conn.execute(
        "SELECT * FROM matter_documents WHERE matter_id=? ORDER BY updated_at DESC",
        (matter_id,)))
    for doc in docs:
        doc["versions"] = _rows(conn.execute(
            "SELECT id,document_id,version,filename,sha256,size_bytes,created_by,created_at,content_type"
            " FROM document_versions WHERE document_id=? ORDER BY version DESC", (doc["id"],)))
    return docs


def add_calculation(conn, firm_id, matter_id, user_id, kind, inputs, result) -> dict:
    calc = {"id": _id(), "firm_id": firm_id, "matter_id": matter_id, "kind": kind,
            "inputs": inputs, "result": result, "confirmed_by": user_id,
            "created_at": _now()}
    conn.execute(
        "INSERT INTO calculations VALUES (?,?,?,?,?,?,?,?)",
        (calc["id"], firm_id, matter_id, kind, json.dumps(inputs),
         json.dumps(result), user_id, calc["created_at"]))
    return calc


def list_calculations(conn, matter_id: str) -> list:
    calcs = _rows(conn.execute(
        "SELECT * FROM calculations WHERE matter_id=? ORDER BY created_at DESC",
        (matter_id,)))
    for calc in calcs:
        calc["inputs"] = json.loads(calc.pop("inputs_json"))
        calc["result"] = json.loads(calc.pop("result_json"))
    return calcs


def list_audit(conn, firm_id: str, limit: int = 50, offset: int = 0) -> list:
    return _rows(conn.execute(
        "SELECT a.*, u.name AS user_name FROM audit_log a"
        " LEFT JOIN users u ON u.id=a.user_id WHERE a.firm_id=?"
        " ORDER BY a.created_at DESC LIMIT ? OFFSET ?", (firm_id, limit, offset)))


def dashboard(conn, firm_id: str, client_party_id: Optional[str] = None,
              user_id: Optional[str] = None) -> dict:
    matters = list_matters(conn, firm_id, client_party_id)
    by_status = {status: 0 for status in MATTER_STATUSES}
    for matter in matters:
        by_status[matter["status"]] = by_status.get(matter["status"], 0) + 1
    return {
        "by_status": by_status,
        "total_matters": len(matters),
        "waiting_review": [m for m in matters if m["status"] == "revision"],
        "recent_matters": matters[:6],
        "upcoming_deadlines": list_deadlines(conn, firm_id,
                                             client_party_id=client_party_id)[:10],
        "pending_tasks": ([] if client_party_id else list_tasks(
            conn, firm_id, only_pending=True)[:10]),
        "my_pending_tasks": (list_tasks(conn, firm_id, assignee_user_id=user_id,
                                        only_pending=True)[:10] if user_id else []),
        "review_queue": ([] if client_party_id else
                         list_reviews(conn, firm_id, only_pending=True)),
        "holidays_note": "Festivos semilla Sevilla/Andalucía: confirmar cada año.",
        "recent_activity": _rows(conn.execute(
            "SELECT a.*, m.reference, m.title AS matter_title, u.name AS user_name"
            " FROM activities a JOIN matters m ON m.id=a.matter_id"
            " LEFT JOIN users u ON u.id=a.user_id WHERE a.firm_id=?"
            + (" AND m.client_party_id=?" if client_party_id else "")
            + " ORDER BY a.created_at DESC LIMIT 8",
            (firm_id, client_party_id) if client_party_id else (firm_id,))),
        "unread_messages": (unread_messages(conn, firm_id, user_id,
                                            client_party_id) if user_id else []),
        "unread_count": (len(unread_messages(conn, firm_id, user_id,
                                             client_party_id)) if user_id else 0),
    }


# --- Fase 2: festivos, plazos, tareas/checklists, cola de revisión --------
from datetime import date as _date  # noqa: E402

from . import deadlines as _deadlines  # noqa: E402

TASK_STATUSES = ("pendiente", "hecha")
REVIEW_STATUSES = ("pendiente", "aprobada", "devuelta")

# Checklist documental de triaje de despido (docs/CASOS-REALES-ESTRUCTURA.md §5).
DISMISSAL_CHECKLIST = [
    "Carta(s) de despido y justificante de recepción; alegaciones previas si las hubo",
    "Contrato(s), incluida etapa ETT/sucesión, y vida laboral",
    "Nóminas recientes y del periodo reclamado; convenio colectivo aplicable",
    "Finiquito/liquidación, justificantes de pago, dietas y variables",
    "Partes de baja/alta médica y de accidente; informes de mutua/prevención",
    "Acreditación de representación de los trabajadores, si aplica",
    "Papeleta de conciliación y acta/resultado",
    "Expediente disciplinario/audiencia previa, si la empresa lo tramitó",
    "Denuncia e informe/resolución de la Inspección de Trabajo, si existe",
    "Decreto de admisión y señalamiento; requerimientos judiciales",
    "Testigos: identidad y qué hecho acredita cada uno",
    "Confirmar con el abogado: fecha de efectos y plazo de caducidad (20 días hábiles)",
]


def ensure_seed_holidays(conn, firm_id: str) -> int:
    """Semilla Sevilla/Andalucía editable por despacho. Idempotente."""
    created = 0
    for h in _deadlines.SEED_HOLIDAYS:
        cur = conn.execute(
            "INSERT OR IGNORE INTO holidays (id,firm_id,date,name,scope,source,created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (_id(), firm_id, h["date"], h["name"], h["scope"], h["source"], _now()))
        created += cur.rowcount
    return created


def list_holidays(conn, firm_id: str) -> list:
    ensure_seed_holidays(conn, firm_id)
    return _rows(conn.execute(
        "SELECT * FROM holidays WHERE firm_id=? ORDER BY date", (firm_id,)))


def add_holiday(conn, firm_id, day, name, scope="despacho", source="Manual") -> dict:
    holiday = {"id": _id(), "firm_id": firm_id, "date": str(day), "name": name,
               "scope": scope, "source": source, "created_at": _now()}
    conn.execute("INSERT INTO holidays VALUES (:id,:firm_id,:date,:name,:scope,"
                 ":source,:created_at)", holiday)
    return holiday


def delete_holiday(conn, firm_id: str, holiday_id: str) -> bool:
    cur = conn.execute("DELETE FROM holidays WHERE firm_id=? AND id=?",
                       (firm_id, holiday_id))
    return cur.rowcount > 0


def _deadline_dict(conn, row: dict) -> dict:
    """Recalcula semáforo/estado a hoy con los festivos actuales del despacho."""
    holidays = list_holidays(conn, row["firm_id"])
    result = _deadlines.compute_dismissal_deadline(
        _date.fromisoformat(row["effects_date"]),
        _date.fromisoformat(row["papeleta_date"]) if row["papeleta_date"] else None,
        _date.fromisoformat(row["conciliation_date"]) if row["conciliation_date"] else None,
        holidays=holidays)
    row["result"] = result
    row["semaphore"] = result["semaphore"]
    row["demanda_deadline"] = result["demanda_deadline"]
    row["papeleta_deadline"] = result["papeleta_deadline"]
    row["state"] = result["state"]
    return row


def upsert_dismissal_deadline(conn, firm_id, matter_id, user_id, effects_date,
                              papeleta_date=None, conciliation_date=None) -> dict:
    """Un plazo de caducidad por expediente; fechas confirmadas por humano."""
    holidays = list_holidays(conn, firm_id)
    result = _deadlines.compute_dismissal_deadline(
        effects_date, papeleta_date, conciliation_date, holidays=holidays)
    now = _now()
    existing = _one(conn.execute(
        "SELECT * FROM deadlines WHERE firm_id=? AND matter_id=? AND kind='caducidad_despido'",
        (firm_id, matter_id)))
    values = (str(effects_date), str(papeleta_date) if papeleta_date else None,
              str(conciliation_date) if conciliation_date else None,
              user_id, now, json.dumps(result), _deadlines.RULE_VERSION)
    if existing:
        conn.execute(
            "UPDATE deadlines SET effects_date=?,papeleta_date=?,conciliation_date=?,"
            "confirmed=1,confirmed_by=?,confirmed_at=?,result_json=?,rule_version=?,"
            "updated_at=? WHERE id=?", values + (now, existing["id"]))
        deadline_id = existing["id"]
    else:
        deadline_id = _id()
        conn.execute(
            "INSERT INTO deadlines (id,firm_id,matter_id,kind,effects_date,papeleta_date,"
            "conciliation_date,confirmed,confirmed_by,confirmed_at,result_json,"
            "rule_version,created_by,created_at,updated_at)"
            " VALUES (?,?,?,'caducidad_despido',?,?,?,1,?,?,?,?,?,?,?)",
            (deadline_id, firm_id, matter_id) + values[:3] + values[3:] +
            (user_id, now, now))
    row = _one(conn.execute("SELECT * FROM deadlines WHERE id=?", (deadline_id,)))
    row.pop("result_json", None)
    return _deadline_dict(conn, row)


_DEADLINE_SELECT = """
SELECT d.*, m.reference, m.title AS matter_title, m.client_party_id
FROM deadlines d JOIN matters m ON m.id=d.matter_id
"""


def list_deadlines(conn, firm_id: str, matter_id: Optional[str] = None,
                   client_party_id: Optional[str] = None) -> list:
    sql, args = _DEADLINE_SELECT + " WHERE d.firm_id=?", [firm_id]
    if matter_id:
        sql += " AND d.matter_id=?"; args.append(matter_id)
    if client_party_id:
        sql += " AND m.client_party_id=?"; args.append(client_party_id)
    rows = _rows(conn.execute(sql, args))
    for row in rows:
        row.pop("result_json", None)
        _deadline_dict(conn, row)
    rows.sort(key=lambda r: (r["demanda_deadline"], r["reference"]))
    return rows


def create_task(conn, firm_id, matter_id, user_id, title, detail="",
                assignee_user_id=None, assignee_role="equipo", due_date=None,
                source="manual") -> dict:
    now = _now()
    task = {"id": _id(), "firm_id": firm_id, "matter_id": matter_id,
            "title": title, "detail": detail,
            "assignee_user_id": assignee_user_id, "assignee_role": assignee_role,
            "status": "pendiente", "due_date": str(due_date) if due_date else None,
            "source": source, "created_by": user_id, "completed_by": None,
            "completed_at": None, "created_at": now, "updated_at": now}
    conn.execute(
        "INSERT INTO tasks VALUES (:id,:firm_id,:matter_id,:title,:detail,"
        ":assignee_user_id,:assignee_role,:status,:due_date,:source,:created_by,"
        ":completed_by,:completed_at,:created_at,:updated_at)", task)
    return get_task(conn, firm_id, task["id"])


_TASK_SELECT = """
SELECT t.*, m.reference, m.title AS matter_title, m.client_party_id,
       au.name AS assignee_name
FROM tasks t JOIN matters m ON m.id=t.matter_id
LEFT JOIN users au ON au.id=t.assignee_user_id
"""


def get_task(conn, firm_id: str, task_id: str) -> Optional[dict]:
    return _one(conn.execute(_TASK_SELECT + " WHERE t.firm_id=? AND t.id=?",
                             (firm_id, task_id)))


def list_tasks(conn, firm_id: str, matter_id: Optional[str] = None,
               assignee_user_id: Optional[str] = None,
               client_party_id: Optional[str] = None,
               only_pending: bool = False) -> list:
    sql, args = _TASK_SELECT + " WHERE t.firm_id=?", [firm_id]
    if matter_id:
        sql += " AND t.matter_id=?"; args.append(matter_id)
    if assignee_user_id:
        sql += " AND t.assignee_user_id=?"; args.append(assignee_user_id)
    if client_party_id:
        sql += " AND m.client_party_id=?"; args.append(client_party_id)
    if only_pending:
        sql += " AND t.status='pendiente'"
    return _rows(conn.execute(
        sql + " ORDER BY (t.status='hecha'), t.due_date IS NULL, t.due_date,"
              " t.created_at", args))


def update_task(conn, firm_id, task_id, user_id, status=None,
                assignee_user_id=None, assignee_role=None, due_date=None) -> Optional[dict]:
    task = get_task(conn, firm_id, task_id)
    if not task:
        return None
    now = _now()
    if status is not None:
        conn.execute(
            "UPDATE tasks SET status=?,completed_by=?,completed_at=?,updated_at=?"
            " WHERE firm_id=? AND id=?",
            (status, user_id if status == "hecha" else None,
             now if status == "hecha" else None, now, firm_id, task_id))
    for field, value in (("assignee_user_id", assignee_user_id),
                         ("assignee_role", assignee_role), ("due_date", due_date)):
        if value is not None:
            conn.execute(f"UPDATE tasks SET {field}=?,updated_at=? WHERE firm_id=? AND id=?",
                         (str(value), now, firm_id, task_id))
    return get_task(conn, firm_id, task_id)


def apply_dismissal_checklist(conn, firm_id, matter_id, user_id,
                              assignee_user_id=None) -> list:
    """Plantilla §5: no duplica ítems ya presentes en el expediente."""
    existing = {t["title"] for t in list_tasks(conn, firm_id, matter_id)}
    created = []
    for item in DISMISSAL_CHECKLIST:
        if item not in existing:
            created.append(create_task(
                conn, firm_id, matter_id, user_id, item,
                assignee_user_id=assignee_user_id, assignee_role="equipo",
                source="checklist_despido"))
    return created


def create_review(conn, firm_id, matter_id, user_id, note="") -> dict:
    now = _now()
    review = {"id": _id(), "firm_id": firm_id, "matter_id": matter_id,
              "requested_by": user_id, "note": note, "status": "pendiente",
              "decided_by": None, "decision_note": "", "created_at": now,
              "decided_at": None}
    conn.execute("INSERT INTO reviews VALUES (:id,:firm_id,:matter_id,"
                 ":requested_by,:note,:status,:decided_by,:decision_note,"
                 ":created_at,:decided_at)", review)
    conn.execute("UPDATE matters SET status='revision',updated_at=? WHERE id=?",
                 (now, matter_id))
    return get_review(conn, firm_id, review["id"])


_REVIEW_SELECT = """
SELECT r.*, m.reference, m.title AS matter_title, m.status AS matter_status,
       ru.name AS requested_by_name, du.name AS decided_by_name
FROM reviews r JOIN matters m ON m.id=r.matter_id
LEFT JOIN users ru ON ru.id=r.requested_by
LEFT JOIN users du ON du.id=r.decided_by
"""


def get_review(conn, firm_id: str, review_id: str) -> Optional[dict]:
    return _one(conn.execute(_REVIEW_SELECT + " WHERE r.firm_id=? AND r.id=?",
                             (firm_id, review_id)))


def list_reviews(conn, firm_id: str, matter_id: Optional[str] = None,
                 only_pending: bool = False) -> list:
    sql, args = _REVIEW_SELECT + " WHERE r.firm_id=?", [firm_id]
    if matter_id:
        sql += " AND r.matter_id=?"; args.append(matter_id)
    if only_pending:
        sql += " AND r.status='pendiente'"
    return _rows(conn.execute(sql + " ORDER BY r.created_at DESC", args))


def decide_review(conn, firm_id, review_id, user_id, decision, note="") -> Optional[dict]:
    review = get_review(conn, firm_id, review_id)
    if not review or review["status"] != "pendiente":
        return None
    now = _now()
    conn.execute(
        "UPDATE reviews SET status=?,decided_by=?,decision_note=?,decided_at=?"
        " WHERE firm_id=? AND id=?", (decision, user_id, note, now, firm_id, review_id))
    if decision == "devuelta":
        conn.execute("UPDATE matters SET status='estudio',updated_at=? WHERE id=?",
                     (now, review["matter_id"]))
    return get_review(conn, firm_id, review_id)


# --- Fase 4: portal cliente y comunicaciones ------------------------------

MESSAGE_TEMPLATES = {
    "peticion_documentos": "Hola, para seguir con su expediente necesitamos que suba: {document}. "
                           "Puede hacerlo desde su portal, en «Documentos que faltan». Gracias.",
    "acuse": "Hemos recibido su mensaje/documentación y queda registrado en su expediente. "
             "Le avisaremos por este mismo canal de los próximos pasos. "
             "Protección de datos (2026-12-11.v1): tratamos sus datos para "
             "gestionar su expediente; puede ejercer acceso, rectificación, "
             "supresión y oposición, y darse de baja, desde su portal o "
             "escribiendo al despacho.",
}


def create_message(conn, firm_id, matter_id, user, body, template_key="") -> dict:
    msg = {"id": _id(), "firm_id": firm_id, "matter_id": matter_id,
           "sender_user_id": user["id"], "sender_role": user["role"],
           "body": body.strip(), "template_key": template_key, "created_at": _now()}
    conn.execute("INSERT INTO messages VALUES (:id,:firm_id,:matter_id,"
                 ":sender_user_id,:sender_role,:body,:template_key,:created_at)", msg)
    conn.execute("INSERT OR IGNORE INTO message_reads VALUES (?,?,?)",
                 (msg["id"], user["id"], msg["created_at"]))
    conn.execute("UPDATE matters SET updated_at=? WHERE id=?", (msg["created_at"], matter_id))
    msg["sender_name"] = user["name"]
    msg["read"] = True
    return msg


def list_messages(conn, firm_id, matter_id, user_id) -> list:
    return _rows(conn.execute(
        "SELECT msg.*, u.name AS sender_name, "
        "EXISTS(SELECT 1 FROM message_reads r WHERE r.message_id=msg.id AND r.user_id=?) AS read "
        "FROM messages msg JOIN users u ON u.id=msg.sender_user_id "
        "WHERE msg.firm_id=? AND msg.matter_id=? ORDER BY msg.created_at",
        (user_id, firm_id, matter_id)))


def mark_messages_read(conn, firm_id, matter_id, user_id) -> int:
    cur = conn.execute(
        "INSERT OR IGNORE INTO message_reads SELECT id, ?, ? FROM messages "
        "WHERE firm_id=? AND matter_id=? AND sender_user_id<>?",
        (user_id, _now(), firm_id, matter_id, user_id))
    return cur.rowcount


def unread_messages(conn, firm_id, user_id, client_party_id=None) -> list:
    sql = ("SELECT msg.*, u.name AS sender_name, m.reference, m.title AS matter_title "
           "FROM messages msg JOIN users u ON u.id=msg.sender_user_id "
           "JOIN matters m ON m.id=msg.matter_id "
           "WHERE msg.firm_id=? AND msg.sender_user_id<>? AND NOT EXISTS "
           "(SELECT 1 FROM message_reads r WHERE r.message_id=msg.id AND r.user_id=?)")
    args = [firm_id, user_id, user_id]
    if client_party_id:
        sql += " AND m.client_party_id=?"
        args.append(client_party_id)
    return _rows(conn.execute(sql + " ORDER BY msg.created_at DESC LIMIT 50", args))


def communications_inbox(conn, firm_id, user_id, client_party_id=None) -> list:
    unread = {}
    for msg in unread_messages(conn, firm_id, user_id, client_party_id):
        unread[msg["matter_id"]] = unread.get(msg["matter_id"], 0) + 1
    matters = list_matters(conn, firm_id, client_party_id)
    inbox = []
    for m in matters:
        last = _one(conn.execute(
            "SELECT body, created_at, sender_role FROM messages WHERE firm_id=? "
            "AND matter_id=? ORDER BY created_at DESC LIMIT 1", (firm_id, m["id"])))
        if last or unread.get(m["id"]):
            inbox.append({"matter_id": m["id"], "reference": m["reference"],
                          "title": m["title"], "status": m["status"],
                          "client_name": m["client_name"],
                          "unread_count": unread.get(m["id"], 0), "last_message": last})
    return sorted(inbox, key=lambda x: (x["last_message"] or {}).get("created_at", ""),
                  reverse=True)


def create_document_request(conn, firm_id, matter_id, user_id, title, detail="") -> dict:
    req = {"id": _id(), "firm_id": firm_id, "matter_id": matter_id,
           "title": title.strip(), "detail": detail, "status": "pendiente",
           "requested_by": user_id, "fulfilled_document_id": None,
           "created_at": _now(), "fulfilled_at": None}
    conn.execute("INSERT INTO document_requests VALUES (:id,:firm_id,:matter_id,:title,"
                 ":detail,:status,:requested_by,:fulfilled_document_id,:created_at,"
                 ":fulfilled_at)", req)
    return req


def list_document_requests(conn, firm_id, matter_id, only_pending=False) -> list:
    sql = "SELECT * FROM document_requests WHERE firm_id=? AND matter_id=?"
    if only_pending:
        sql += " AND status='pendiente'"
    return _rows(conn.execute(sql + " ORDER BY created_at", (firm_id, matter_id)))


def fulfill_document_request(conn, firm_id, matter_id, request_id, document_id) -> bool:
    cur = conn.execute(
        "UPDATE document_requests SET status='recibido', fulfilled_document_id=?, "
        "fulfilled_at=? WHERE firm_id=? AND matter_id=? AND id=? AND status='pendiente'",
        (document_id, _now(), firm_id, matter_id, request_id))
    return cur.rowcount > 0


# --- Fase 5: informes, honorarios/tiempo, escala --------------------------
FEE_KINDS = ("honorarios", "tiempo")
FEE_STATUSES = ("pendiente", "facturado", "cobrado")


def create_fee_entry(conn, firm_id, matter_id, user_id, kind, concept,
                     minutes=0, amount_cents=0, status="pendiente") -> dict:
    entry = {"id": _id(), "firm_id": firm_id, "matter_id": matter_id,
             "user_id": user_id, "kind": kind, "concept": concept.strip(),
             "minutes": int(minutes), "amount_cents": int(amount_cents),
             "status": status, "created_at": _now()}
    conn.execute("INSERT INTO fee_entries VALUES (:id,:firm_id,:matter_id,:user_id,"
                 ":kind,:concept,:minutes,:amount_cents,:status,:created_at)", entry)
    return entry


def list_fee_entries(conn, firm_id, matter_id=None) -> list:
    sql = ("SELECT f.*, m.reference, u.name AS user_name FROM fee_entries f "
           "JOIN matters m ON m.id=f.matter_id LEFT JOIN users u ON u.id=f.user_id "
           "WHERE f.firm_id=?")
    args = [firm_id]
    if matter_id:
        sql += " AND f.matter_id=?"; args.append(matter_id)
    return _rows(conn.execute(sql + " ORDER BY f.created_at DESC", args))


def _days_between(a: str, b: str):
    try:
        from datetime import datetime as _dt
        return max(0, (_dt.fromisoformat(b) - _dt.fromisoformat(a)).days)
    except Exception:
        return None


def firm_report(conn, firm_id: str) -> dict:
    """Informe del despacho: solo datos de su tenant, agregados auditables."""
    from datetime import date as _d, timedelta as _td
    today = _d.today()
    matters = list_matters(conn, firm_id, limit=1000)
    by_status = {st: 0 for st in MATTER_STATUSES}
    by_responsible = {}
    cycle = {"demanda": [], "cerrado": []}
    for m in matters:
        by_status[m["status"]] = by_status.get(m["status"], 0) + 1
        name = m.get("responsible_name") or "Sin responsable"
        by_responsible[name] = by_responsible.get(name, 0) + 1
        if m["status"] in cycle:
            days = _days_between(m["created_at"], m["updated_at"])
            if days is not None:
                cycle[m["status"]].append(days)
    deadlines = list_deadlines(conn, firm_id)
    overdue, upcoming = [], []
    for d in deadlines:
        item = {k: d.get(k) for k in ("reference", "matter_title",
                "demanda_deadline", "state", "semaphore")}
        try:
            limit = _d.fromisoformat(d["demanda_deadline"])
        except Exception:
            continue
        if limit < today:
            overdue.append(item)
        elif limit <= today + _td(days=14):
            upcoming.append(item)
    tasks = list_tasks(conn, firm_id, only_pending=True)
    fees = list_fee_entries(conn, firm_id)
    return {
        "firm_id": firm_id, "generated_at": _now(),
        "total_matters": len(matters), "by_status": by_status,
        "by_responsible": by_responsible,
        "deadlines_overdue": overdue, "deadlines_upcoming_14d": upcoming,
        "tasks_pending": len(tasks),
        "tasks_overdue": sum(1 for t in tasks if t.get("due_date")
                             and t["due_date"] < today.isoformat()),
        "reviews_pending": len(list_reviews(conn, firm_id, only_pending=True)),
        "document_requests_pending": conn.execute(
            "SELECT COUNT(*) c FROM document_requests WHERE firm_id=? "
            "AND status='pendiente'", (firm_id,)).fetchone()["c"],
        "cycle_days_avg": {k: (round(sum(v) / len(v), 1) if v else None)
                           for k, v in cycle.items()},
        "cycle_note": "Aproximado: alta del expediente → última actualización "
                      "en estado demanda/cerrado.",
        "audit_last_30d": {r["action"]: r["c"] for r in conn.execute(
            "SELECT action, COUNT(*) c FROM audit_log WHERE firm_id=? "
            "AND created_at>=datetime('now','-30 days') GROUP BY action",
            (firm_id,))},
        "fees": {
            "entries": len(fees),
            "minutes_total": sum(f["minutes"] for f in fees),
            "amount_cents_by_status": {
                st: sum(f["amount_cents"] for f in fees if f["status"] == st)
                for st in FEE_STATUSES},
        },
    }


# --- Triaje de entrada ----------------------------------------------------
# Ficha interna por consulta nueva; el cliente nunca ve el análisis.

def create_triage(conn, firm_id, matter_id, client_party_id, created_by,
                  source, input_data, analysis) -> dict:
    now = _now()
    row = {"id": _id(), "firm_id": firm_id, "matter_id": matter_id,
           "client_party_id": client_party_id, "created_by": created_by,
           "source": source, "status": "pendiente_revision",
           "category": analysis.get("category", "otro"),
           "urgency": analysis.get("urgency", "media"),
           "input_json": json.dumps(input_data, ensure_ascii=False),
           "analysis_json": json.dumps(analysis, ensure_ascii=False),
           "decision_note": "", "decided_by": None,
           "created_at": now, "updated_at": now}
    conn.execute(
        "INSERT INTO triages VALUES (:id,:firm_id,:matter_id,:client_party_id,"
        ":created_by,:source,:status,:category,:urgency,:input_json,"
        ":analysis_json,:decision_note,:decided_by,:created_at,:updated_at)", row)
    return get_triage(conn, firm_id, row["id"])


_TRIAGE_SELECT = """
SELECT t.*, m.reference, m.title AS matter_title, m.status AS matter_status,
       cp.name AS client_name, cu.name AS created_by_name
FROM triages t
LEFT JOIN matters m ON m.id=t.matter_id
LEFT JOIN parties cp ON cp.id=t.client_party_id
LEFT JOIN users cu ON cu.id=t.created_by
"""


def _triage_dict(row):
    if not row:
        return None
    row["input"] = json.loads(row.pop("input_json") or "{}")
    row["analysis"] = json.loads(row.pop("analysis_json") or "{}")
    return row


def get_triage(conn, firm_id, triage_id):
    return _triage_dict(_one(conn.execute(
        _TRIAGE_SELECT + " WHERE t.firm_id=? AND t.id=?", (firm_id, triage_id))))


def list_triages(conn, firm_id, status=None, client_party_id=None):
    sql, args = _TRIAGE_SELECT + " WHERE t.firm_id=?", [firm_id]
    if status:
        sql += " AND t.status=?"; args.append(status)
    if client_party_id:
        sql += " AND t.client_party_id=?"; args.append(client_party_id)
    rows = _rows(conn.execute(
        sql + " ORDER BY CASE t.urgency WHEN 'critica' THEN 0 WHEN 'alta' "
              "THEN 1 WHEN 'media' THEN 2 ELSE 3 END, t.created_at DESC", args))
    return [_triage_dict(r) for r in rows]


def decide_triage(conn, firm_id, triage_id, user_id, status, note="",
                  analysis=None):
    triage = get_triage(conn, firm_id, triage_id)
    if not triage:
        return None
    now = _now()
    if analysis is not None:
        conn.execute(
            "UPDATE triages SET analysis_json=?,category=?,urgency=?,"
            "updated_at=? WHERE firm_id=? AND id=?",
            (json.dumps(analysis, ensure_ascii=False),
             analysis.get("category", triage["category"]),
             analysis.get("urgency", triage["urgency"]), now, firm_id, triage_id))
    conn.execute(
        "UPDATE triages SET status=?,decision_note=?,decided_by=?,updated_at=? "
        "WHERE firm_id=? AND id=?", (status, note, user_id, now, firm_id, triage_id))
    return get_triage(conn, firm_id, triage_id)
