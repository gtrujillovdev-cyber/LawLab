"""WhatsApp oficial simulado: conversación, checklist y firma humana."""
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from firm import seed, store, whatsapp
from main import app


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LAWLAB_FIRM_DB_PATH", str(tmp_path / "firm.sqlite3"))
    monkeypatch.setenv("LAWLAB_KNOWLEDGE_DB_PATH", str(tmp_path / "k.sqlite3"))
    monkeypatch.setenv("LAWLAB_UPLOAD_DIR", str(tmp_path / "uploads"))
    for key in ("LAWLAB_WHATSAPP_PHONE_NUMBER_ID",
                "LAWLAB_WHATSAPP_ACCESS_TOKEN", "LAWLAB_WHATSAPP_WABA_ID"):
        monkeypatch.delenv(key, raising=False)
    conn = store.connect(); seed.seed_demo(conn); conn.commit(); conn.close()
    return TestClient(app)


def _login(client, email="abogado@demo.lawlab"):
    res = client.post("/api/v2/auth/login", json={
        "email": email, "password": "demo1234"})
    return {"Authorization": f"Bearer {res.json()['token']}"}


def _simulate(client, h, body=None, wa_id="34600000001"):
    res = client.post("/api/v2/whatsapp/simulate", headers=h, json={
        "wa_id": wa_id, "display_name": "Ana Ficticia", "opt_in": True,
        "company": "Empresa Ficticia SL",
        "body": body or ("Hola, recibí la carta de despido disciplinario estando de baja y me "
                         "deben dos meses de salarios. Cobro 1.800 euros. "
                         "¿Qué puedo hacer?")})
    assert res.status_code == 201, res.text
    return res.json()


def test_conversacion_triaje_checklist_y_ventana(client):
    h = _login(client)
    conv = _simulate(client, h)
    assert conv["state"] == "esperando_documentos"
    assert conv["matter_id"] and conv["category"] == "despido"
    assert conv["window"]["open"] is True
    assert conv["checklist"] and conv["checklist_progress"]["pending"]
    assert conv["sent_external"] is False
    drafts = [m for m in conv["messages"]
              if m["direction"] == "out" and m["status"] == "borrador"]
    assert drafts and all(m["automation_kind"] in whatsapp.AUTOMATABLE
                          for m in drafts)
    cfg = client.get("/api/v2/whatsapp/config", headers=h).json()
    assert cfg["enabled"] is False and cfg["mode"] == "simulacion"
    assert cfg["templates"]


def test_adjunto_autocompleta_y_confirmacion_humana(client):
    h = _login(client)
    conv = _simulate(client, h)
    first = conv["checklist"][0]
    res = client.post(
        f"/api/v2/whatsapp/conversations/{conv['id']}/attachment",
        headers=h, json={
            "filename": "carta-despido-10-12-2026.pdf",
            "checklist_title": first["title"],
            "text": "Empresa: Empresa Ficticia SL. Salario 1.800 euros. "
                    "Fecha 10/12/2026."})
    assert res.status_code == 201, res.text
    conv = res.json()
    done = next(c for c in conv["checklist"] if c["id"] == first["id"])
    assert done["status"] == "recibido" and done["document_id"]
    assert done["proposed"]["fecha_documento"] == "2026-12-10"
    assert done["confirmed"] == {}  # propuesto no es confirmado
    media = [m for m in conv["messages"] if m["kind"] == "document"]
    assert media and media[0]["media"]["sha256"]
    res = client.post(
        f"/api/v2/whatsapp/conversations/{conv['id']}/checklist/"
        f"{first['id']}/confirm", headers=h,
        json={"fields": {"fecha_documento": "2026-12-10",
                         "empresa": "Empresa Ficticia SL"}})
    assert res.status_code == 200, res.text
    done = next(c for c in res.json()["checklist"]
                if c["id"] == first["id"])
    assert done["confirmed"]["empresa"] == "Empresa Ficticia SL"


def test_respuesta_aprobada_no_envia_y_payload_meta(client):
    h = _login(client)
    conv = _simulate(client, h)
    draft = next(m for m in conv["messages"] if m["status"] == "borrador")
    send = client.post(
        f"/api/v2/whatsapp/conversations/{conv['id']}/replies/"
        f"{draft['id']}/send", headers=h)
    assert send.status_code == 409  # sin aprobar no hay envío
    ok = client.post(
        f"/api/v2/whatsapp/conversations/{conv['id']}/replies/"
        f"{draft['id']}/decision", headers=h,
        json={"decision": "aprobar"})
    assert ok.status_code == 200, ok.text
    send = client.post(
        f"/api/v2/whatsapp/conversations/{conv['id']}/replies/"
        f"{draft['id']}/send", headers=h)
    assert send.status_code == 200, send.text
    assert send.json()["sent_external"] is False
    assert send.json()["payload"]["messaging_product"] == "whatsapp"
    assert send.json()["payload"]["type"] == "text"
    tpl = whatsapp.build_send_payload("34600000001",
                                      template_key="acuse_consulta",
                                      params=["Ana", "Bores y Cía"])
    assert tpl["type"] == "template"
    assert tpl["template"]["language"]["code"] == "es"


def test_ventana_cerrada_exige_plantilla_y_baja_bloquea(client):
    h = _login(client)
    old = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()
    res = client.post("/api/v2/whatsapp/simulate", headers=h, json={
        "wa_id": "34600000002", "display_name": "Luis Ficticio",
        "opt_in": True, "received_at": old,
        "body": "Me han despedido y no me pagan el finiquito."})
    assert res.status_code == 201, res.text
    conv = res.json()
    assert conv["window"]["open"] is False
    assert conv["window"]["requires_template"] is True
    baja = _simulate(client, h, body="Baja, no quiero mensajes.",
                     wa_id="34600000002")
    assert baja["opted_out"] is True and baja["state"] == "cerrado"
    reminder = client.post(
        f"/api/v2/whatsapp/conversations/{baja['id']}/reminder", headers=h)
    assert reminder.status_code == 409


def test_webhook_crea_conversacion_y_cliente_no_accede(client, monkeypatch):
    monkeypatch.setenv("LAWLAB_WHATSAPP_VERIFY_TOKEN", "token-ficticio")
    monkeypatch.setenv("LAWLAB_WHATSAPP_APP_SECRET", "secreto-ficticio")
    monkeypatch.setenv("LAWLAB_WHATSAPP_FIRM_SLUG", "demo")
    payload = {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": "34600000003",
                      "profile": {"name": "Marta Ficticia"}}],
        "messages": [{"from": "34600000003", "id": "wamid.ficticio2",
                      "type": "text", "timestamp": "1765450000",
                      "text": {"body": "Me han despedido hoy estando de "
                                       "baja. ¿Me ayudáis?"}}]}}]}]}
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(b"secreto-ficticio", raw,
                               hashlib.sha256).hexdigest()
    res = client.post("/api/v2/webhooks/whatsapp", content=raw, headers={
        "Content-Type": "application/json", "X-Hub-Signature-256": sig})
    assert res.status_code == 200, res.text
    assert res.json()["received"] == 1
    assert res.json()["items"][0]["state"] == "nuevo"  # bienvenida: sin ACEPTO no hay triaje
    h = _login(client)
    convs = client.get("/api/v2/whatsapp/conversations", headers=h).json()
    assert convs and convs[0]["checklist"] == []  # sin consentimiento no se pide documentación
    hc = _login(client, "cliente@demo.lawlab")
    assert client.get("/api/v2/whatsapp/conversations",
                      headers=hc).status_code == 403
