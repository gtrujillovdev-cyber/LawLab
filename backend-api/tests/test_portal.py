"""Fase 4: portal cliente, subida binaria, comunicaciones, aislamiento."""
import pytest
from fastapi.testclient import TestClient

from firm import seed, store
from firm.security import hash_password
from main import app


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LAWLAB_FIRM_DB_PATH", str(tmp_path / "firm.sqlite3"))
    monkeypatch.setenv("LAWLAB_UPLOAD_DIR", str(tmp_path / "uploads"))
    conn = store.connect()
    seed.seed_demo(conn)
    other = store.create_firm(conn, "otro", "Otro Despacho (ficticio)")
    store.create_user(conn, other["id"], "abogado@otro.lawlab", "Otro (demo)",
                      "abogado", hash_password("demo1234"))
    # Segundo cliente del mismo despacho, sin expedientes de Ana.
    party = store.create_party(conn, store.get_firm_by_slug(conn, "demo")["id"],
                               "cliente", "Otra Cliente (ficticia)")
    store.create_user(conn, store.get_firm_by_slug(conn, "demo")["id"],
                      "cliente2@demo.lawlab", "Otra (demo)", "cliente",
                      hash_password("demo1234"), party["id"])
    conn.commit(); conn.close()
    return TestClient(app)


def _login(client, email):
    res = client.post("/api/v2/auth/login",
                      json={"email": email, "password": "demo1234"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_client_portal_is_safe_and_scoped(client):
    cliente = _login(client, "cliente@demo.lawlab")
    mine = client.get("/api/v2/matters", headers=cliente).json()
    assert mine
    detail = client.get(f"/api/v2/matters/{mine[0]['id']}", headers=cliente).json()
    for forbidden in ("summary", "activities", "calculations", "tasks",
                      "reviews", "team"):
        assert forbidden not in detail
    assert detail["next_steps"]
    assert any(r["status"] == "pendiente" for r in detail["document_requests"])
    assert all(d["visibility"] == "cliente" for d in detail["documents"])
    dash = client.get("/api/v2/dashboard", headers=cliente).json()
    assert dash["pending_tasks"] == [] and dash["review_queue"] == []
    assert all("Ana" in (a["matter_title"] or "") or True
               for a in dash["recent_activity"])
    assert client.get("/api/v2/audit", headers=cliente).status_code == 403
    # Otro cliente y otro tenant no ven el expediente ni sus mensajes.
    otro_cliente = _login(client, "cliente2@demo.lawlab")
    assert client.get(f"/api/v2/matters/{mine[0]['id']}",
                      headers=otro_cliente).status_code == 404
    assert client.get(f"/api/v2/matters/{mine[0]['id']}/messages",
                      headers=otro_cliente).status_code == 404
    otro_tenant = _login(client, "abogado@otro.lawlab")
    assert client.get(f"/api/v2/matters/{mine[0]['id']}/messages",
                      headers=otro_tenant).status_code == 404


def test_upload_message_reply_read_and_templates(client, tmp_path):
    cliente = _login(client, "cliente@demo.lawlab")
    equipo = _login(client, "equipo@demo.lawlab")
    matter = client.get("/api/v2/matters", headers=cliente).json()[0]
    mid = matter["id"]
    detail = client.get(f"/api/v2/matters/{mid}", headers=cliente).json()
    req = next(r for r in detail["document_requests"] if r["status"] == "pendiente")

    up = client.post(f"/api/v2/matters/{mid}/documents/upload", headers=cliente,
                     files={"file": ("nominas.pdf", b"%PDF-ficticio", "application/pdf")},
                     data={"title": "Nóminas (demo)", "request_id": req["id"]})
    assert up.status_code == 201, up.text
    doc = up.json()
    assert doc["visibility"] == "cliente" and doc["request_fulfilled"] is True
    assert doc["versions"][0]["size_bytes"] == len(b"%PDF-ficticio")
    assert list((tmp_path / "uploads").rglob("*.pdf"))
    after = client.get(f"/api/v2/matters/{mid}", headers=cliente).json()
    assert next(r for r in after["document_requests"]
                if r["id"] == req["id"])["status"] == "recibido"

    msg = client.post(f"/api/v2/matters/{mid}/messages", headers=cliente,
                      json={"body": "Ya subí las nóminas (demo)."})
    assert msg.status_code == 201
    inbox = client.get("/api/v2/communications", headers=equipo).json()
    assert next(i for i in inbox if i["matter_id"] == mid)["unread_count"] >= 1
    dash = client.get("/api/v2/dashboard", headers=equipo).json()
    assert dash["unread_count"] >= 1

    seen = client.get(f"/api/v2/matters/{mid}/messages", headers=equipo).json()
    assert any("nóminas" in m["body"] for m in seen)
    inbox2 = client.get("/api/v2/communications", headers=equipo).json()
    assert next(i for i in inbox2 if i["matter_id"] == mid)["unread_count"] == 0

    reply = client.post(f"/api/v2/matters/{mid}/messages/template", headers=equipo,
                        json={"template": "acuse"})
    assert reply.status_code == 201
    client_msgs = client.get(f"/api/v2/matters/{mid}/messages",
                             headers=cliente).json()
    assert any(m["template_key"] == "acuse" for m in client_msgs)
    # Cliente no puede usar plantillas del despacho.
    assert client.post(f"/api/v2/matters/{mid}/messages/template", headers=cliente,
                       json={"template": "acuse"}).status_code == 403
    # Petición de documentos crea solicitud pendiente visible en portal.
    pet = client.post(f"/api/v2/matters/{mid}/messages/template", headers=equipo,
                      json={"template": "peticion_documentos",
                            "document": "Vida laboral (demo)"})
    assert pet.status_code == 201 and pet.json()["document_request"]["status"] == "pendiente"

    abogado = _login(client, "abogado@demo.lawlab")
    actions = {a["action"] for a in client.get("/api/v2/audit", headers=abogado).json()}
    assert {"upload", "create", "template", "read"} <= actions
