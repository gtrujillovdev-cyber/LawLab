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
CREATE INDEX IF NOT EXISTS idx_matters_firm ON matters(firm_id, status);
CREATE INDEX IF NOT EXISTS idx_activities_matter ON activities(matter_id, occurred_at);
CREATE INDEX IF NOT EXISTS idx_audit_firm ON audit_log(firm_id, created_at);
"""


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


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


def create_user(conn, firm_id, email, name, role, password_hash, party_id=None) -> dict:
    user = {
        "id": _id(), "firm_id": firm_id, "email": email.lower(), "name": name,
        "role": role, "party_id": party_id, "created_at": _now(),
    }
    conn.execute(
        "INSERT INTO users (id,firm_id,email,name,role,password_hash,party_id,created_at)"
        " VALUES (:id,:firm_id,:email,:name,:role,:ph,:party_id,:created_at)",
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
        "SELECT u.id,u.firm_id,u.email,u.name,u.role,u.party_id,u.active,"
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


def list_parties(conn, firm_id: str, kind: Optional[str] = None) -> list:
    sql = ("SELECT p.*, (SELECT COUNT(*) FROM matters m WHERE m.client_party_id=p.id"
           " OR m.opposing_party_id=p.id) AS matter_count FROM parties p WHERE p.firm_id=?")
    args = [firm_id]
    if kind:
        sql += " AND p.kind=?"
        args.append(kind)
    return _rows(conn.execute(sql + " ORDER BY p.kind,p.name", args))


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


def list_matters(conn, firm_id: str, client_party_id: Optional[str] = None) -> list:
    sql = _MATTER_SELECT + " WHERE m.firm_id=?"
    args = [firm_id]
    if client_party_id:
        sql += " AND m.client_party_id=?"
        args.append(client_party_id)
    matters = _rows(conn.execute(sql + " ORDER BY m.updated_at DESC", args))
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


def _add_version(conn, document_id, filename, content_text, user_id) -> dict:
    current = conn.execute(
        "SELECT COALESCE(MAX(version),0) v FROM document_versions WHERE document_id=?",
        (document_id,)).fetchone()["v"]
    content = content_text or ""
    version = {
        "id": _id(), "document_id": document_id, "version": current + 1,
        "filename": filename or "", "content_text": content,
        "sha256": hashlib.sha256(content.encode()).hexdigest(),
        "size_bytes": len(content.encode()), "created_by": user_id,
        "created_at": _now(),
    }
    conn.execute(
        "INSERT INTO document_versions VALUES (:id,:document_id,:version,:filename,"
        ":content_text,:sha256,:size_bytes,:created_by,:created_at)", version)
    return {k: v for k, v in version.items() if k != "content_text"}


def create_document(conn, firm_id, matter_id, user_id, title, kind="otro",
                    filename="", content_text="") -> dict:
    now = _now()
    doc = {"id": _id(), "firm_id": firm_id, "matter_id": matter_id, "title": title,
           "kind": kind, "created_by": user_id, "created_at": now, "updated_at": now}
    conn.execute(
        "INSERT INTO matter_documents VALUES (:id,:firm_id,:matter_id,:title,:kind,"
        ":created_by,:created_at,:updated_at)", doc)
    doc["versions"] = [_add_version(conn, doc["id"], filename, content_text, user_id)]
    return doc


def add_document_version(conn, firm_id, document_id, user_id, filename="",
                         content_text="") -> Optional[dict]:
    doc = _one(conn.execute(
        "SELECT * FROM matter_documents WHERE firm_id=? AND id=?", (firm_id, document_id)))
    if not doc:
        return None
    version = _add_version(conn, document_id, filename, content_text, user_id)
    conn.execute("UPDATE matter_documents SET updated_at=? WHERE id=?", (_now(), document_id))
    return version


def list_documents(conn, matter_id: str) -> list:
    docs = _rows(conn.execute(
        "SELECT * FROM matter_documents WHERE matter_id=? ORDER BY updated_at DESC",
        (matter_id,)))
    for doc in docs:
        doc["versions"] = _rows(conn.execute(
            "SELECT id,document_id,version,filename,sha256,size_bytes,created_by,created_at"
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


def list_audit(conn, firm_id: str, limit: int = 50) -> list:
    return _rows(conn.execute(
        "SELECT a.*, u.name AS user_name FROM audit_log a"
        " LEFT JOIN users u ON u.id=a.user_id WHERE a.firm_id=?"
        " ORDER BY a.created_at DESC LIMIT ?", (firm_id, limit)))


def dashboard(conn, firm_id: str, client_party_id: Optional[str] = None) -> dict:
    matters = list_matters(conn, firm_id, client_party_id)
    by_status = {status: 0 for status in MATTER_STATUSES}
    for matter in matters:
        by_status[matter["status"]] = by_status.get(matter["status"], 0) + 1
    return {
        "by_status": by_status,
        "total_matters": len(matters),
        "waiting_review": [m for m in matters if m["status"] == "revision"],
        "recent_matters": matters[:6],
        "recent_activity": _rows(conn.execute(
            "SELECT a.*, m.reference, m.title AS matter_title, u.name AS user_name"
            " FROM activities a JOIN matters m ON m.id=a.matter_id"
            " LEFT JOIN users u ON u.id=a.user_id WHERE a.firm_id=?"
            " ORDER BY a.created_at DESC LIMIT 8", (firm_id,))),
    }
