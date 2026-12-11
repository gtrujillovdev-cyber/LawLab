"""Expedientes SQLite: aislamiento entre casos y persistencia del cálculo."""
import os
import tempfile

os.environ["LAWLAB_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.sqlite3")

from services import case_store  # noqa: E402


def test_cases_are_isolated():
    a = case_store.create_case("Cliente A", "Empresa A")
    b = case_store.create_case("Cliente B", "Empresa B")
    case_store.add_document(a["id"], "carta.pdf", "pdf", "Despido de A")
    case_store.add_document(b["id"], "carta.pdf", "pdf", "Despido de B")
    assert "Despido de A" in case_store.case_evidence_text(a["id"])
    assert "Despido de B" not in case_store.case_evidence_text(a["id"])
    case_store.clear_documents(a["id"])
    assert case_store.case_evidence_text(a["id"]) == ""
    assert "Despido de B" in case_store.case_evidence_text(b["id"])


def test_case_persists_confirmed_calculation():
    case = case_store.create_case("Cliente C", "Empresa C")
    updated = case_store.update_case(
        case["id"], start_date="2015-05-15", end_date="2026-05-20", salary=2250.0,
        status="calculado", calculations={"improcedente_final": 12345.6}, draft="Borrador",
    )
    assert updated["salary"] == 2250.0
    assert updated["calculations"]["improcedente_final"] == 12345.6
    assert case_store.delete_case(case["id"]) is True
    assert case_store.get_case(case["id"]) is None
