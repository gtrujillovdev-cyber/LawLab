"""Redacción primera instancia: [PENDIENTE], sin inventar, permisos, export."""
import pytest
from fastapi.testclient import TestClient

from firm import assistant, knowledge, seed, store
from firm.security import hash_password
from main import app


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LAWLAB_FIRM_DB_PATH", str(tmp_path / "firm.sqlite3"))
    monkeypatch.setenv("LAWLAB_KNOWLEDGE_DB_PATH", str(tmp_path / "k.sqlite3"))
    monkeypatch.setenv("LAWLAB_UPLOAD_DIR", str(tmp_path / "uploads"))
    conn = store.connect(); seed.seed_demo(conn)
    firm_id = store.get_firm_by_slug(conn, "demo")["id"]
    other = store.create_firm(conn, "otro-draft", "Otro (ficticio)")
    store.create_user(conn, other["id"], "abogado@otro-draft.lawlab",
                      "Otro (demo)", "abogado", hash_password("demo1234"))
    conn.commit(); conn.close()
    kconn = knowledge.connect()
    knowledge.ingest(kconn, [{
        "norm_id": "BOE-A-2015-11430",
        "norm_name": "Estatuto de los Trabajadores (ET)",
        "article_key": "Artículo 59",
        "title": "Artículo 59. Prescripción y caducidad.",
        "body": "La acción contra el despido caduca a los veinte días hábiles.",
        "sha256": "x", "source_url": "https://www.boe.es/",
    }])
    assistant.ingest_internal_pages(
        kconn, firm_id, "Manual laboral básico (Rafa)",
        ["Despido y caducidad: veinte días hábiles y papeleta."])
    kconn.close()
    return TestClient(app)


def _login(client, email):
    res = client.post("/api/v2/auth/login",
                      json={"email": email, "password": "demo1234"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_inbox_generates_drafts_without_inventing(client):
    abogado = _login(client, "abogado@demo.lawlab")
    items = client.post("/api/v2/inbox/simulate",
                        headers=abogado).json()["items"]
    matter_id = items[0]["matter_id"]
    drafts = client.get(f"/api/v2/matters/{matter_id}/drafts",
                        headers=abogado).json()
    assert {d["kind"] for d in drafts} == {
        "papeleta_conciliacion", "demanda_despido", "reclamacion_cantidad"}
    demanda = next(d for d in drafts if d["kind"] == "demanda_despido")
    assert "[PENDIENTE" in demanda["body"]
    assert "sin datos confirmados no se cifra" in demanda["body"]
    assert "SUPLICO" in demanda["body"]
    assert "PRUEBA QUE SE ACOMPAÑA" in demanda["body"]
    assert "Artículo 59" in demanda["body"] or "Manual" in demanda["body"]
    again = client.post(f"/api/v2/matters/{matter_id}/drafts/generate",
                        headers=abogado).json()
    assert again == []


def test_decide_permissions_version_export_isolation(client):
    abogado = _login(client, "abogado@demo.lawlab")
    equipo = _login(client, "equipo@demo.lawlab")
    cliente = _login(client, "cliente@demo.lawlab")
    otro = _login(client, "abogado@otro-draft.lawlab")
    client.post("/api/v2/inbox/simulate", headers=abogado)
    drafts = client.get("/api/v2/drafts", headers=abogado).json()
    draft = drafts[0]
    assert client.get("/api/v2/drafts", headers=cliente).status_code == 403
    assert client.get("/api/v2/drafts", headers=otro).json() == []
    edited = client.post(f"/api/v2/drafts/{draft['id']}/decision",
                         headers=equipo,
                         json={"decision": "editar",
                               "edited_body": draft["body"] + "\nNota equipo."})
    assert edited.status_code == 200
    assert edited.json()["current_version"] == 2
    assert client.post(f"/api/v2/drafts/{draft['id']}/decision",
                       headers=equipo,
                       json={"decision": "aprobar"}).status_code == 403
    approved = client.post(f"/api/v2/drafts/{draft['id']}/decision",
                           headers=abogado, json={"decision": "aprobar"})
    assert approved.json()["status"] == "aprobado"
    for fmt, magic in (("md", None), ("docx", b"PK"), ("pdf", b"%PDF")):
        res = client.get(f"/api/v2/drafts/{draft['id']}/export?format={fmt}",
                         headers=abogado)
        assert res.status_code == 200
        if magic:
            assert res.content.startswith(magic)


def test_draft_renders_confirmed_severance_amounts_and_numbered_facts(client):
    abogado = _login(client, "abogado@demo.lawlab")
    matter = client.post("/api/v2/matters", headers=abogado, json={
        "title": "Despido con cálculo confirmado (ficticio)",
        "matter_type": "despido",
    }).json()
    calc_res = client.post(
        f"/api/v2/matters/{matter['id']}/calculations/despido",
        headers=abogado,
        json={"start_date": "2010-01-01", "end_date": "2026-01-01",
              "monthly_salary": 2250, "confirmed": True})
    assert calc_res.status_code == 201, calc_res.text
    calc = calc_res.json()
    expected_unfair = f"{calc['result']['improcedente']['final']:,.2f} €" \
        .replace(",", "X").replace(".", ",").replace("X", ".")
    expected_obj = f"{calc['result']['objetivo']['final']:,.2f} €" \
        .replace(",", "X").replace(".", ",").replace("X", ".")

    created = client.post(f"/api/v2/matters/{matter['id']}/drafts/generate",
                          headers=abogado)
    assert created.status_code == 201, created.text
    demanda = next(d for d in created.json() if d["kind"] == "demanda_despido")
    body = demanda["body"]
    assert f"Indemnización improcedente: {expected_unfair}" in body
    assert f"Indemnización objetivo: {expected_obj}" in body
    assert "tramo 45 días/año" in body and "tramo 33 días/año" in body
    assert f"indemnizar con {expected_unfair}" in body
    assert "3. Conciliación previa:" in body
