"""Fase 5: segundo despacho, informes, honorarios, paginación, plataforma."""
import pytest
from fastapi.testclient import TestClient

from firm import seed, store
from main import app


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LAWLAB_FIRM_DB_PATH", str(tmp_path / "firm.sqlite3"))
    monkeypatch.setenv("LAWLAB_KNOWLEDGE_DB_PATH", str(tmp_path / "knowledge.sqlite3"))
    monkeypatch.setenv("LAWLAB_UPLOAD_DIR", str(tmp_path / "uploads"))
    conn = store.connect()
    seed.seed_demo(conn)
    conn.close()
    return TestClient(app)


def _login(client, email):
    res = client.post("/api/v2/auth/login",
                      json={"email": email, "password": "demo1234"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_second_firm_isolation_reports_and_knowledge(client):
    demo = _login(client, "abogado@demo.lawlab")
    demo2 = _login(client, "abogado2@demo.lawlab")
    matters1 = client.get("/api/v2/matters", headers=demo).json()
    matters2 = client.get("/api/v2/matters", headers=demo2).json()
    assert len(matters1) == 6 and len(matters2) == 2
    assert not ({m["id"] for m in matters1} & {m["id"] for m in matters2})
    # Expediente, mensajes e informe ajenos: 404 / solo lo propio.
    assert client.get(f"/api/v2/matters/{matters1[0]['id']}",
                      headers=demo2).status_code == 404
    assert client.get(f"/api/v2/matters/{matters1[0]['id']}/messages",
                      headers=demo2).status_code == 404
    report2 = client.get("/api/v2/reports", headers=demo2).json()
    assert report2["total_matters"] == 2
    assert report2["fees"]["minutes_total"] == 90
    # Conocimiento interno aislado por despacho.
    hits2 = client.get("/api/v2/knowledge/search?q=triaje carta nóminas",
                       headers=demo2).json()["internal"]
    hits1 = client.get("/api/v2/knowledge/search?q=triaje carta nóminas",
                       headers=demo).json()["internal"]
    assert hits2 and not hits1
    # Cliente no entra en informes.
    cliente = _login(client, "cliente2@demo.lawlab")
    assert client.get("/api/v2/reports", headers=cliente).status_code == 403


def test_reports_export_fees_and_pagination(client):
    headers = _login(client, "abogado@demo.lawlab")
    report = client.get("/api/v2/reports", headers=headers).json()
    assert report["total_matters"] == 6
    assert set(report["by_status"]) == set(store.MATTER_STATUSES)
    csv_res = client.get("/api/v2/reports/export?format=csv", headers=headers)
    assert csv_res.status_code == 200 and "by_status" in csv_res.text
    json_res = client.get("/api/v2/reports/export?format=json", headers=headers)
    assert json_res.json()["total_matters"] == 6
    assert client.get("/api/v2/reports/export?format=xml",
                      headers=headers).status_code == 422
    matter = client.get("/api/v2/matters?limit=2&offset=0", headers=headers).json()
    assert len(matter) == 2
    assert client.get("/api/v2/matters?limit=999",
                      headers=headers).status_code == 422
    fee = client.post(f"/api/v2/matters/{matter[0]['id']}/fees", headers=headers,
                      json={"kind": "honorarios", "concept": "Provisión (demo)",
                            "amount_cents": 15000, "status": "pendiente"})
    assert fee.status_code == 201, fee.text
    fees = client.get(f"/api/v2/matters/{matter[0]['id']}/fees",
                      headers=headers).json()
    assert fees[0]["amount_cents"] == 15000
    bad = client.post(f"/api/v2/matters/{matter[0]['id']}/fees", headers=headers,
                      json={"kind": "honorarios", "concept": "x",
                            "amount_cents": -5})
    assert bad.status_code == 422
    cliente = _login(client, "cliente@demo.lawlab")
    assert client.get(f"/api/v2/matters/{matter[0]['id']}/fees",
                      headers=cliente).status_code == 403


def test_platform_admin_creates_isolated_firm(client):
    abogado = _login(client, "abogado@demo.lawlab")
    payload = {"slug": "nuevo-demo", "name": "Despacho Nuevo (ficticio)",
               "admin_email": "admin@nuevo.lawlab", "admin_name": "Admin Nuevo",
               "admin_password": "demo1234"}
    assert client.post("/api/v2/platform/firms", headers=abogado,
                       json=payload).status_code == 403
    platform = _login(client, "plataforma@demo.lawlab")
    created = client.post("/api/v2/platform/firms", headers=platform, json=payload)
    assert created.status_code == 201, created.text
    assert client.post("/api/v2/platform/firms", headers=platform,
                       json=payload).status_code == 409
    nuevo = _login(client, "admin@nuevo.lawlab")
    assert client.get("/api/v2/matters", headers=nuevo).json() == []
    assert client.get("/api/v2/reports", headers=nuevo).json()["total_matters"] == 0


def test_health_and_ready(client):
    assert client.get("/health").json()["status"] == "ok"
    ready = client.get("/ready")
    assert ready.status_code == 200 and ready.json()["ready"] is True
