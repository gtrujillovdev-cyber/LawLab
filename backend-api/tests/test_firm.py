"""Fase 1 v2: auth, roles, aislamiento por despacho, versionado, auditoría."""
import pytest
from fastapi.testclient import TestClient

from firm import seed, store
from firm.security import hash_password
from main import app


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LAWLAB_FIRM_DB_PATH", str(tmp_path / "firm.sqlite3"))
    conn = store.connect()
    seed.seed_demo(conn)
    # Segundo despacho para comprobar aislamiento entre tenants.
    other = store.create_firm(conn, "otro", "Otro Despacho (ficticio)")
    store.create_user(conn, other["id"], "abogado@otro.lawlab", "Otro (demo)",
                      "abogado", hash_password("demo1234"))
    store.create_matter(conn, other["id"], "Expediente ajeno (ficticio)")
    conn.commit()
    conn.close()
    return TestClient(app)


def _login(client, email):
    res = client.post("/api/v2/auth/login",
                      json={"email": email, "password": "demo1234"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_login_me_logout_and_bad_password(client):
    bad = client.post("/api/v2/auth/login",
                      json={"email": "abogado@demo.lawlab", "password": "mal"})
    assert bad.status_code == 401
    headers = _login(client, "abogado@demo.lawlab")
    me = client.get("/api/v2/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["user"]["role"] == "abogado"
    assert client.post("/api/v2/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/v2/auth/me", headers=headers).status_code == 401
    assert client.get("/api/v2/matters").status_code == 401


def test_dashboard_and_board_seed(client):
    headers = _login(client, "equipo@demo.lawlab")
    dash = client.get("/api/v2/dashboard", headers=headers).json()
    assert dash["total_matters"] == 6
    assert dash["by_status"]["revision"] == 1
    assert len(dash["waiting_review"]) == 1
    matters = client.get("/api/v2/matters", headers=headers).json()
    assert {m["status"] for m in matters} == set(store.MATTER_STATUSES)
    assert all(m["client_name"] for m in matters)


def test_tenant_isolation(client):
    demo = _login(client, "abogado@demo.lawlab")
    other = _login(client, "abogado@otro.lawlab")
    demo_ids = {m["id"] for m in client.get("/api/v2/matters", headers=demo).json()}
    other_matters = client.get("/api/v2/matters", headers=other).json()
    assert len(other_matters) == 1
    assert other_matters[0]["id"] not in demo_ids
    # Un expediente de otro despacho no existe para ti (404, no 403).
    res = client.get(f"/api/v2/matters/{other_matters[0]['id']}", headers=demo)
    assert res.status_code == 404


def test_role_permissions_and_client_scope(client):
    admin = _login(client, "admin@demo.lawlab")
    assert client.post("/api/v2/matters", headers=admin,
                       json={"title": "No debería"}).status_code == 403
    assert client.get("/api/v2/audit", headers=admin).status_code == 200

    cliente = _login(client, "cliente@demo.lawlab")
    mine = client.get("/api/v2/matters", headers=cliente).json()
    assert mine and all("Ana Beltrán" in m["client_name"] for m in mine)
    assert client.get("/api/v2/parties", headers=cliente).status_code == 403
    assert client.post("/api/v2/matters", headers=cliente,
                       json={"title": "No"}).status_code == 403


def test_matter_activity_document_versions_and_audit(client):
    headers = _login(client, "equipo@demo.lawlab")
    party = client.post("/api/v2/parties", headers=headers, json={
        "kind": "cliente", "name": "Cliente Nuevo (ficticio)"}).json()
    matter = client.post("/api/v2/matters", headers=headers, json={
        "title": "Despido de prueba (ficticio)", "client_party_id": party["id"],
    }).json()
    mid = matter["id"]
    act = client.post(f"/api/v2/matters/{mid}/activities", headers=headers,
                      json={"kind": "llamada", "title": "Primera llamada"})
    assert act.status_code == 201

    doc = client.post(f"/api/v2/matters/{mid}/documents", headers=headers, json={
        "title": "Carta de despido", "kind": "carta", "filename": "carta.txt",
        "content_text": "versión uno ficticia"}).json()
    v2 = client.post(f"/api/v2/documents/{doc['id']}/versions", headers=headers,
                     json={"filename": "carta.txt",
                           "content_text": "versión dos ficticia"})
    assert v2.status_code == 201 and v2.json()["version"] == 2

    detail = client.get(f"/api/v2/matters/{mid}", headers=headers).json()
    versions = detail["documents"][0]["versions"]
    assert [v["version"] for v in versions] == [2, 1]  # v1 no se sobrescribe
    assert versions[0]["sha256"] != versions[1]["sha256"]
    assert any(a["title"] == "Primera llamada" for a in detail["activities"])

    moved = client.patch(f"/api/v2/matters/{mid}", headers=headers,
                         json={"status": "revision"})
    assert moved.json()["status"] == "revision"

    abogado = _login(client, "abogado@demo.lawlab")
    audit = client.get("/api/v2/audit", headers=abogado).json()
    actions = {a["action"] for a in audit}
    assert {"login", "create", "new_version", "update"} <= actions


def test_severance_requires_confirmation_and_is_stored(client):
    headers = _login(client, "abogado@demo.lawlab")
    mid = client.get("/api/v2/matters", headers=headers).json()[0]["id"]
    payload = {"start_date": "2015-01-01", "end_date": "2026-01-01",
               "monthly_salary": 2250, "confirmed": False}
    assert client.post(f"/api/v2/matters/{mid}/calculations/despido",
                       headers=headers, json=payload).status_code == 422
    payload["confirmed"] = True
    res = client.post(f"/api/v2/matters/{mid}/calculations/despido",
                      headers=headers, json=payload)
    assert res.status_code == 201, res.text
    assert round(res.json()["result"]["improcedente"]["final"], 2) == 27055.48
    detail = client.get(f"/api/v2/matters/{mid}", headers=headers).json()
    assert len(detail["calculations"]) == 1
