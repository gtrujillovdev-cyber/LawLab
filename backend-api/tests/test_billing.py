"""Billing Bizum simulado: triaje gratuito, cobro al contacto, desbloqueo."""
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
    other = store.create_firm(conn, "otro", "Otro Despacho (ficticio)")
    store.create_user(conn, other["id"], "abogado@otro.lawlab", "Otro (demo)",
                      "abogado", hash_password("demo1234"))
    conn.commit(); conn.close()
    return TestClient(app)


def _login(client, email):
    res = client.post("/api/v2/auth/login",
                      json={"email": email, "password": "demo1234"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def _matter(client, headers):
    matters = client.get("/api/v2/matters", headers=headers).json()
    return next(m for m in matters if m["status"] == "intake")


def test_free_triage_then_bizum_unlocks(client):
    abogado = _login(client, "abogado@demo.lawlab")
    cliente = _login(client, "cliente@demo.lawlab")
    matter = _matter(client, abogado)
    summary = client.get(f"/api/v2/matters/{matter['id']}/billing",
                         headers=abogado).json()
    assert summary["first_consultation_free"] and summary["triage_free"]
    assert not summary["unlocked"] and summary["active_payment"] is None
    # Sin contacto real no hay cobro; el cliente no puede crear solicitudes.
    bad = client.post(f"/api/v2/matters/{matter['id']}/billing/request",
                      headers=abogado, json={"amount_cents": 6000,
                                             "contact_channel": "portal"})
    assert bad.status_code == 422
    assert client.post(f"/api/v2/matters/{matter['id']}/billing/request",
                       headers=cliente, json={"amount_cents": 6000,
                                              "contact_channel": "whatsapp"}
                       ).status_code == 403
    created = client.post(f"/api/v2/matters/{matter['id']}/billing/request",
                          headers=abogado, json={"amount_cents": 6000,
                                                 "contact_channel": "whatsapp"})
    assert created.status_code == 201, created.text
    payment = created.json()
    assert payment["status"] == "pendiente" and payment["method"] == "bizum"
    dup = client.post(f"/api/v2/matters/{matter['id']}/billing/request",
                      headers=abogado, json={"amount_cents": 6000,
                                             "contact_channel": "telefono"})
    assert dup.status_code == 422
    sent = client.post(f"/api/v2/billing/{payment['id']}/send", headers=abogado)
    assert sent.json()["status"] == "enviado"
    assert sent.json()["sent_external"] is False
    assert payment["reference"] in sent.json()["proposed_message"]
    reminder = client.post(f"/api/v2/billing/{payment['id']}/reminder",
                           headers=abogado)
    assert reminder.json()["sent_external"] is False
    assert reminder.json()["reminder_count"] == 1
    invoice = client.patch(f"/api/v2/billing/{payment['id']}/invoice",
                           headers=abogado,
                           json={"invoice_name": "Cliente Demo",
                                 "invoice_tax_id": "00000000T",
                                 "invoice_email": "demo@example.invalid"})
    assert invoice.json()["invoice_name"] == "Cliente Demo"
    admin = _login(client, "admin@demo.lawlab")
    assert client.post(f"/api/v2/billing/{payment['id']}/confirm",
                       headers=admin).status_code == 403
    equipo = _login(client, "equipo@demo.lawlab")
    confirmed = client.post(f"/api/v2/billing/{payment['id']}/confirm",
                            headers=equipo)
    assert confirmed.status_code == 200, confirmed.text
    body = confirmed.json()
    assert body["status"] == "recibido" and body["receipt_number"]
    assert body["unlocked_at"] and body["confirmed_by"]
    detail = client.get(f"/api/v2/matters/{matter['id']}",
                        headers=abogado).json()
    assert detail["billing"]["unlocked"] is True
    assert detail["status"] == "estudio"
    audit = client.get("/api/v2/audit", headers=abogado).json()
    actions = {a["action"] for a in audit}
    assert {"billing_request", "billing_sent", "billing_received"} <= actions


def test_expire_and_isolation(client):
    abogado = _login(client, "abogado@demo.lawlab")
    otro = _login(client, "abogado@otro.lawlab")
    matter = _matter(client, abogado)
    payment = client.post(f"/api/v2/matters/{matter['id']}/billing/request",
                          headers=abogado, json={"amount_cents": 4500,
                                                 "contact_channel": "persona"}
                          ).json()
    assert client.get(f"/api/v2/matters/{matter['id']}/billing",
                      headers=otro).status_code == 404
    assert client.post(f"/api/v2/billing/{payment['id']}/confirm",
                       headers=otro).status_code == 404
    expired = client.post(f"/api/v2/billing/{payment['id']}/expire",
                          headers=abogado)
    assert expired.json()["status"] == "expirado"
    assert client.post(f"/api/v2/billing/{payment['id']}/confirm",
                       headers=abogado).status_code == 422
    summary = client.get(f"/api/v2/matters/{matter['id']}/billing",
                         headers=abogado).json()
    assert summary["unlocked"] is False and summary["active_payment"] is None
