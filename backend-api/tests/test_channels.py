"""Vías de entrada: pegado, .eml clasificado y webhook WhatsApp firmado."""
import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from firm import channels, seed, store
from main import app


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LAWLAB_FIRM_DB_PATH", str(tmp_path / "firm.sqlite3"))
    monkeypatch.setenv("LAWLAB_KNOWLEDGE_DB_PATH", str(tmp_path / "k.sqlite3"))
    monkeypatch.setenv("LAWLAB_UPLOAD_DIR", str(tmp_path / "uploads"))
    conn = store.connect(); seed.seed_demo(conn); conn.commit(); conn.close()
    return TestClient(app)


def _login(client):
    res = client.post("/api/v2/auth/login", json={
        "email": "abogado@demo.lawlab", "password": "demo1234"})
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_paste_whatsapp_dedupe_y_triaje(client):
    h = _login(client)
    text = ("[11/12/26, 10:32] Ana Ficticia: Me han despedido estando de "
            "baja y me deben salarios. ¿Qué puedo hacer?")
    res = client.post("/api/v2/inbox/paste", headers=h,
                      json={"text": text, "channel": "whatsapp", "consent_confirmed": True})
    assert res.status_code == 201, res.text
    item = res.json()
    assert item["channel"] == "whatsapp" and item["triage_id"]
    assert item["proposal"]["sent_external"] is False
    again = client.post("/api/v2/inbox/paste", headers=h,
                        json={"text": text, "channel": "whatsapp", "consent_confirmed": True})
    assert again.json()["duplicate"] is True


EML_CONSULTA = """From: Luis Ficticio <luis@ejemplo.invalid>
Subject: Despido y finiquito
Message-ID: <ficticio-1@ejemplo.invalid>
Content-Type: text/plain; charset="utf-8"

Hola, la empresa me ha despedido y no me pagan el finiquito ni la
última nómina. Necesito un abogado laboralista. Gracias.
"""

EML_RUIDO = """From: Boletín <no-reply@ejemplo.invalid>
Subject: Oferta: 50% de descuento
Message-ID: <ficticio-2@ejemplo.invalid>
Content-Type: text/plain; charset="utf-8"

Aprovecha la oferta. Unsubscribe para darte de baja.
"""


def test_email_consulta_triaje_y_ruido_descartable(client):
    h = _login(client)
    ok = client.post("/api/v2/inbox/email/import", headers=h,
                     json={"raw": EML_CONSULTA, "consent_confirmed": True})
    assert ok.status_code == 201, ok.text
    assert ok.json()["classification"]["is_client_query"] is True
    assert ok.json()["triage_id"]
    noise = client.post("/api/v2/inbox/email/import", headers=h,
                        json={"raw": EML_RUIDO})
    assert noise.json()["status"] == "descartable"
    assert noise.json()["classification"]["reasons"]
    assert not noise.json()["triage_id"]
    restored = client.post(
        f"/api/v2/inbox/{noise.json()['id']}/restore", headers=h)
    assert restored.json()["status"] == "para_firmar"
    cfg = client.get("/api/v2/inbox/email/config", headers=h).json()
    assert cfg["mode"] == "sin_conectar"


def test_whatsapp_webhook_verificacion_y_firma(client, monkeypatch):
    monkeypatch.setenv("LAWLAB_WHATSAPP_VERIFY_TOKEN", "token-ficticio")
    monkeypatch.setenv("LAWLAB_WHATSAPP_APP_SECRET", "secreto-ficticio")
    monkeypatch.setenv("LAWLAB_WHATSAPP_FIRM_SLUG", "demo")
    ok = client.get("/api/v2/webhooks/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "token-ficticio",
        "hub.challenge": "12345"})
    assert ok.status_code == 200 and ok.text == "12345"
    bad = client.get("/api/v2/webhooks/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "mal",
        "hub.challenge": "12345"})
    assert bad.status_code == 403
    payload = {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": "34600000000",
                      "profile": {"name": "Marta Ficticia"}}],
        "messages": [{"from": "34600000000", "id": "wamid.ficticio",
                      "type": "text", "timestamp": "1765450000",
                      "text": {"body": "Me han despedido hoy y estoy de "
                                       "baja. ¿Me podéis ayudar?"}}]}}]}]}
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(b"secreto-ficticio", raw,
                               hashlib.sha256).hexdigest()
    res = client.post("/api/v2/webhooks/whatsapp", content=raw, headers={
        "Content-Type": "application/json", "X-Hub-Signature-256": sig})
    assert res.status_code == 201 or res.status_code == 200, res.text
    assert res.json()["received"] == 1
    assert res.json()["sent_external"] is False
    unsigned = client.post("/api/v2/webhooks/whatsapp", content=raw,
                           headers={"Content-Type": "application/json"})
    assert unsigned.status_code == 403


def test_clasificador_motivos():
    assert channels.classify_email(
        "a@ejemplo.invalid", "Despido", "Me han despedido")[0]
    assert not channels.classify_email(
        "no-reply@ejemplo.invalid", "Oferta", "descuento")[0]
