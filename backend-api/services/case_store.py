"""Expedientes por caso en SQLite (stdlib, sin servidor).

Sustituye la colección global de evidencia: cada caso tiene sus documentos,
sus datos confirmados, su cálculo y su borrador. Nada se mezcla entre
clientes y borrar un caso no toca los demás.
"""
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

DB_PATH = Path(os.getenv("LAWLAB_DB_PATH", Path(__file__).resolve().parent.parent / "data" / "lawlab.sqlite3"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# Columnas añadidas tras la primera versión del esquema. La migración es
# aditiva (ALTER TABLE ADD COLUMN) para no perder expedientes ya guardados
# en una base creada por una versión anterior de LawLab.
_CASE_COLUMNS = {
    "client_name": "TEXT NOT NULL DEFAULT ''",
    "company_name": "TEXT NOT NULL DEFAULT ''",
    "matter_type": "TEXT NOT NULL DEFAULT 'despido'",
    "status": "TEXT NOT NULL DEFAULT 'triaje'",
    "start_date": "TEXT",
    "end_date": "TEXT",
    "salary": "REAL",
    "dismissal_reason": "TEXT",
    "is_disciplinary": "INTEGER",
    "calculations_json": "TEXT",
    "draft": "TEXT",
}


def _migrate(conn: sqlite3.Connection) -> None:
    existing = {row[1] for row in conn.execute("PRAGMA table_info(cases)")}
    for column, definition in _CASE_COLUMNS.items():
        if column not in existing:
            conn.execute(f"ALTER TABLE cases ADD COLUMN {column} {definition}")


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS cases (
            id TEXT PRIMARY KEY,
            client_name TEXT NOT NULL DEFAULT '',
            company_name TEXT NOT NULL DEFAULT '',
            matter_type TEXT NOT NULL DEFAULT 'despido',
            status TEXT NOT NULL DEFAULT 'triaje',
            start_date TEXT, end_date TEXT, salary REAL,
            dismissal_reason TEXT, is_disciplinary INTEGER,
            calculations_json TEXT, draft TEXT,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
            filename TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'pdf',
            text TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
        );
        """
    )
    _migrate(conn)
    return conn


def _case_dict(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["is_disciplinary"] = bool(data["is_disciplinary"]) if data["is_disciplinary"] is not None else None
    raw = data.pop("calculations_json", None)
    data["calculations"] = json.loads(raw) if raw else None
    return data


def create_case(client_name: str = "", company_name: str = "", matter_type: str = "despido") -> dict:
    case_id = uuid.uuid4().hex[:12]
    with _connect() as conn:
        conn.execute(
            "INSERT INTO cases (id, client_name, company_name, matter_type, created_at, updated_at) VALUES (?,?,?,?,?,?)",
            (case_id, client_name, company_name, matter_type, _now(), _now()),
        )
    return get_case(case_id)


def list_cases() -> List[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT cases.*,
                   (SELECT COUNT(*) FROM documents WHERE documents.case_id = cases.id)
                       AS document_count
            FROM cases ORDER BY updated_at DESC
            """
        ).fetchall()
    return [_case_dict(r) for r in rows]


def get_case(case_id: str) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
    return _case_dict(row) if row else None


def update_case(case_id: str, **fields) -> Optional[dict]:
    allowed = {
        "client_name", "company_name", "matter_type", "status", "start_date",
        "end_date", "salary", "dismissal_reason", "is_disciplinary", "draft",
    }
    updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if "calculations" in fields and fields["calculations"] is not None:
        updates["calculations_json"] = json.dumps(fields["calculations"])
    if not updates:
        return get_case(case_id)
    updates["updated_at"] = _now()
    assignments = ", ".join(f"{k}=?" for k in updates)
    with _connect() as conn:
        conn.execute(f"UPDATE cases SET {assignments} WHERE id=?", (*updates.values(), case_id))
    return get_case(case_id)


def delete_case(case_id: str) -> bool:
    with _connect() as conn:
        cur = conn.execute("DELETE FROM cases WHERE id=?", (case_id,))
    return cur.rowcount > 0


def add_document(case_id: str, filename: str, kind: str, text: str) -> dict:
    doc_id = uuid.uuid4().hex[:12]
    with _connect() as conn:
        conn.execute(
            "INSERT INTO documents (id, case_id, filename, kind, text, created_at) VALUES (?,?,?,?,?,?)",
            (doc_id, case_id, filename, kind, text, _now()),
        )
        conn.execute("UPDATE cases SET updated_at=? WHERE id=?", (_now(), case_id))
    return {"id": doc_id, "case_id": case_id, "filename": filename, "kind": kind, "chars": len(text)}


def list_documents(case_id: str, include_text: bool = False) -> List[dict]:
    cols = "*" if include_text else "id, case_id, filename, kind, created_at, length(text) AS chars"
    with _connect() as conn:
        rows = conn.execute(
            f"SELECT {cols} FROM documents WHERE case_id=? ORDER BY created_at", (case_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def case_evidence_text(case_id: str) -> str:
    docs = list_documents(case_id, include_text=True)
    return "\n\n".join(f"--- {d['filename']} ({d['kind']}) ---\n{d['text']}" for d in docs)


def clear_documents(case_id: str) -> int:
    with _connect() as conn:
        cur = conn.execute("DELETE FROM documents WHERE case_id=?", (case_id,))
        conn.execute("UPDATE cases SET updated_at=? WHERE id=?", (_now(), case_id))
    return cur.rowcount


def delete_document(case_id: str, document_id: str) -> bool:
    """Borra un documento concreto sin tocar el resto del expediente."""
    with _connect() as conn:
        cur = conn.execute(
            "DELETE FROM documents WHERE id=? AND case_id=?", (document_id, case_id)
        )
        if cur.rowcount:
            conn.execute("UPDATE cases SET updated_at=? WHERE id=?", (_now(), case_id))
    return cur.rowcount > 0
