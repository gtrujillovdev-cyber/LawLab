"""Alfa v0.1: migración aditiva de SQLite y borrado de un documento.

La migración importa porque una base creada por una versión anterior no
debe perder expedientes al abrirla con el esquema nuevo.
"""
import sqlite3

from services import case_store


def _use_db(monkeypatch, tmp_path):
    monkeypatch.setattr(case_store, "DB_PATH", tmp_path / "lawlab.sqlite3")


def test_migration_adds_columns_without_losing_cases(monkeypatch, tmp_path):
    db = tmp_path / "lawlab.sqlite3"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        CREATE TABLE cases (
            id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        INSERT INTO cases VALUES ('viejo1', '2026-01-01', '2026-01-01');
        """
    )
    conn.commit()
    conn.close()

    _use_db(monkeypatch, tmp_path)
    case = case_store.get_case("viejo1")
    assert case is not None
    assert case["client_name"] == ""
    assert case["matter_type"] == "despido"
    assert case["status"] == "triaje"
    updated = case_store.update_case("viejo1", client_name="Cliente Ficticio", status="en_revision")
    assert updated["client_name"] == "Cliente Ficticio"
    assert updated["status"] == "en_revision"


def test_delete_single_document_keeps_the_rest(monkeypatch, tmp_path):
    _use_db(monkeypatch, tmp_path)
    case = case_store.create_case("Cliente Ficticio", "Empresa Ficticia")
    keep = case_store.add_document(case["id"], "nomina.pdf", "pdf", "Nómina ficticia")
    drop = case_store.add_document(case["id"], "carta.pdf", "pdf", "Carta ficticia")

    assert case_store.delete_document(case["id"], drop["id"]) is True
    assert case_store.delete_document(case["id"], drop["id"]) is False
    docs = case_store.list_documents(case["id"])
    assert [d["id"] for d in docs] == [keep["id"]]
    assert case_store.list_cases()[0]["document_count"] == 1
