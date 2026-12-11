"""Bienvenida/consentimiento previo, cumplimiento y formato juzgado."""
import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from firm import drafting, seed, store, welcome
from main import app

NARRATIVE = ("Me han despedido estando de baja médica y me deben salarios "
             "impagados. Recibí la carta ayer y tengo las nóminas.")


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LAWLAB_FIRM_DB_PATH", str(tmp_path / "firm.sqlite3"))
    monkeypatch.setenv("LAWLAB_KNOWLEDGE_DB_PATH", str(tmp_path / "k.sqlite3"))
    monkeypatch.setenv("LAWLAB_UPLOAD_DIR", str(tmp_path / "uploads"))
    conn = store.connect(); seed.seed_demo(conn); conn.commit(); conn.close()
    return TestClient(app)


def _login(client, email):
    res = client.post("/api/v2/auth/login",
                      json={"email": email, "password": "demo1234"})
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_welcome_text_and_compliance_blockers():
    text = welcome.welcome_text("Bores y Cía (demo)", "whatsapp")
    for needle in ("Responsable", "Finalidad", "Base jurídica", "Derechos",
                   "Conservación", "ACEPTO", "BAJA", "abogado"):
        assert needle in text
    comp = welcome.compliance()
    assert comp["ready_for_real_data"] is False
    assert "dpa_encargados" in comp["blocking_pending"]
    assert "cumplimiento absoluto" in comp["notice"]


def test_triage_blocked_without_consent_then_ok(client):
    cliente = _login(client, "cliente@demo.lawlab")
    blocked = client.post("/api/v2/triage", headers=cliente,
                          json={"narrative": NARRATIVE})
    assert blocked.status_code == 403, blocked.text
    assert "ACEPTO" in blocked.text
    ok = client.post("/api/v2/triage", headers=cliente, json={
        "narrative": NARRATIVE, "consent_accepted": True})
    assert ok.status_code == 201, ok.text
    # Segunda vez: consentimiento registrado, no hace falta repetir.
    again = client.post("/api/v2/triage", headers=cliente,
                        json={"narrative": NARRATIVE})
    assert again.status_code == 201, again.text
    abogado = _login(client, "abogado@demo.lawlab")
    assert client.get("/api/v2/compliance", headers=abogado).json()[
        "ready_for_real_data"] is False
    assert client.get("/api/v2/welcome?channel=whatsapp",
                      headers=cliente).json()["version"] == welcome.VERSION


def test_paste_blocked_without_consent(client):
    h = _login(client, "abogado@demo.lawlab")
    res = client.post("/api/v2/inbox/paste", headers=h, json={
        "text": "Me han despedido en baja, necesito ayuda urgente.",
        "channel": "whatsapp"})
    assert res.status_code == 403


def test_whatsapp_welcome_before_triage_then_acepto(client):
    h = _login(client, "abogado@demo.lawlab")
    first = client.post("/api/v2/whatsapp/simulate", headers=h, json={
        "wa_id": "34600000099", "display_name": "Cliente Ficticio",
        "body": NARRATIVE, "opt_in": False})
    assert first.status_code in (200, 201), first.text
    conv = first.json()
    assert not conv.get("matter_id")
    bodies = " ".join(m.get("body", "") for m in conv.get("messages", []))
    assert "ACEPTO" in bodies
    second = client.post("/api/v2/whatsapp/simulate", headers=h, json={
        "wa_id": "34600000099", "display_name": "Cliente Ficticio",
        "body": "ACEPTO", "opt_in": False})
    assert second.status_code in (200, 201), second.text
    assert second.json().get("matter_id")


def test_court_format_pdf_docx():
    body = ("# DEMANDA POR DESPIDO — BORRADOR\n\n"
            "**AL JUZGADO DE LO SOCIAL DE SEVILLA QUE POR TURNO DE REPARTO CORRESPONDA**\n\n"
            "D./Dña. Cliente Ficticio comparezco y DIGO:\n\n## HECHOS\n\n"
            "1. Relación laboral [PENDIENTE: confirmar].\n\n"
            "## FUNDAMENTOS DE DERECHO\n\n1. ET art. 59 [cita verificada].\n\n"
            "## PRUEBA QUE SE ACOMPAÑA\n\n1. Carta de despido.\n\n"
            "## SUPLICO\n\nSUPLICO AL JUZGADO estime la demanda.\n\n"
            "## OTROSÍ DIGO\n\nDomicilio a efectos de notificaciones.\n\n"
            "En Sevilla, a 2026-12-11.\n\nFdo.: [PENDIENTE: abogado colegiado]")
    pdf = drafting.export_pdf(body)
    assert pdf.startswith(b"%PDF") and b"Times-Roman" in pdf
    assert b"Times-Bold" in pdf and b"/MediaBox [0 0 595 842]" in pdf
    assert "Página 1 de".encode("latin-1") in pdf
    docx = drafting.export_docx(body)
    with zipfile.ZipFile(io.BytesIO(docx)) as z:
        document = z.read("word/document.xml").decode()
        footer = z.read("word/footer1.xml").decode()
    assert "Times New Roman" in document and 'w:pgSz w:w="11906"' in document
    assert 'w:jc w:val="both"' in document and "PAGE" in footer
