"""Capa RGPD: consentimiento/baja, derechos, export, supresión, aislamiento."""
import pytest
from fastapi.testclient import TestClient

from firm import privacy, seed, store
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


def _ana(client, headers):
    parties = client.get("/api/v2/parties", headers=headers).json()
    return next(p for p in parties if "Ana" in p["name"])


def _matter_of(client, headers, party_id):
    matters = client.get("/api/v2/matters", headers=headers).json()
    return next(m for m in matters if m["client_party_id"] == party_id)


def test_treatments_seeded_and_roles(client):
    abogado = _login(client, "abogado@demo.lawlab")
    admin = _login(client, "admin@demo.lawlab")
    equipo = _login(client, "equipo@demo.lawlab")
    cliente = _login(client, "cliente@demo.lawlab")
    ov = client.get("/api/v2/privacy/overview", headers=abogado)
    assert ov.status_code == 200
    codes = {t["code"] for t in ov.json()["treatments"]}
    assert codes == {"triaje", "expediente", "comunicaciones", "documentos",
                     "ia_jurisprudencia"}
    assert all(t["legal_basis"] and t["retention_days"] > 0
               for t in ov.json()["treatments"])
    assert client.get("/api/v2/privacy/overview", headers=admin).status_code == 200
    assert client.get("/api/v2/privacy/overview", headers=equipo).status_code == 403
    assert client.get("/api/v2/privacy/overview", headers=cliente).status_code == 403
    me = client.get("/api/v2/privacy/me", headers=cliente).json()
    assert me["notice_version"] == privacy.NOTICE_VERSION
    assert "Agencia Española" in me["notice"]
    assert {c["channel"] for c in me["consents"]["current"]} == set(privacy.CHANNELS)


def test_consent_proof_and_withdrawal_blocks_portal(client):
    abogado = _login(client, "abogado@demo.lawlab")
    cliente = _login(client, "cliente@demo.lawlab")
    ana = _ana(client, abogado)
    matter = _matter_of(client, abogado, ana["id"])
    ok = client.post(f"/api/v2/matters/{matter['id']}/messages/template",
                     headers=abogado, json={"template": "acuse"})
    assert ok.status_code == 201
    assert privacy.NOTICE_VERSION in ok.json()["message"]["body"]
    baja = client.post("/api/v2/privacy/consents", headers=cliente, json={
        "party_id": ana["id"], "channel": "portal", "action": "withdrawn",
        "proof_channel": "portal"})
    assert baja.status_code == 201
    assert baja.json()["text_snapshot"] == privacy.CONSENT_TEXTS["portal"]
    assert baja.json()["created_at"] and baja.json()["proof_channel"] == "portal"
    blocked = client.post(f"/api/v2/matters/{matter['id']}/messages/template",
                          headers=abogado, json={"template": "acuse"})
    assert blocked.status_code == 403
    blocked2 = client.post(f"/api/v2/matters/{matter['id']}/messages",
                           headers=abogado, json={"body": "Hola"})
    assert blocked2.status_code == 403
    # El cliente sigue pudiendo escribir al despacho.
    assert client.post(f"/api/v2/matters/{matter['id']}/messages",
                       headers=cliente, json={"body": "Sigo aquí"}).status_code == 201


def test_rights_request_due_one_month_and_opposition_withdraws(client):
    cliente = _login(client, "cliente@demo.lawlab")
    abogado = _login(client, "abogado@demo.lawlab")
    ana = _ana(client, abogado)
    req = client.post("/api/v2/privacy/requests", headers=cliente, json={
        "kind": "oposicion", "detail": "No más mensajes"})
    assert req.status_code == 201, req.text
    body = req.json()
    assert body["status"] == "pendiente" and body["due_at"] > body["created_at"]
    me = client.get("/api/v2/privacy/me", headers=cliente).json()
    assert all(c["status"] == "withdrawn" for c in me["consents"]["current"])
    equipo = _login(client, "equipo@demo.lawlab")
    assert client.patch(f"/api/v2/privacy/requests/{body['id']}",
                        headers=equipo, json={"status": "completada"}).status_code == 403
    done = client.patch(f"/api/v2/privacy/requests/{body['id']}",
                        headers=abogado, json={"status": "completada"})
    assert done.json()["status"] == "completada" and done.json()["completed_at"]


def test_export_rectify_and_audit(client):
    abogado = _login(client, "abogado@demo.lawlab")
    equipo = _login(client, "equipo@demo.lawlab")
    ana = _ana(client, abogado)
    assert client.get(f"/api/v2/privacy/parties/{ana['id']}/export",
                      headers=equipo).status_code == 403
    exp = client.get(f"/api/v2/privacy/parties/{ana['id']}/export",
                     headers=abogado)
    assert exp.status_code == 200
    data = exp.json()
    assert data["party"]["id"] == ana["id"] and data["matters"]
    assert data["matters"][0]["documents"] and data["consents"]["history"]
    matter = _matter_of(client, abogado, ana["id"])
    mexp = client.get(f"/api/v2/privacy/matters/{matter['id']}/export",
                      headers=abogado).json()
    assert [m["id"] for m in mexp["matters"]] == [matter["id"]]
    rect = client.patch(f"/api/v2/privacy/parties/{ana['id']}",
                        headers=abogado, json={"phone": "+34600111222"})
    assert rect.json()["phone"] == "+34600111222"
    audit = client.get("/api/v2/audit?limit=200", headers=abogado).json()
    actions = {a["action"] for a in audit}
    assert {"privacy_export", "privacy_rectify"} <= actions


def test_pseudonymize_unit_and_endpoint(client):
    out = privacy.pseudonymize(
        "Ana Beltrán, ana@ejemplo.invalid, 612 345 678, DNI 12345678Z, "
        "IBAN ES12 3456 7890 1234 5678 9012, despido disciplinario",
        ["Ana Beltrán"])
    for leaked in ("Ana", "Beltrán", "ana@ejemplo", "612", "12345678Z", "ES12"):
        assert leaked not in out["text"]
    assert "despido disciplinario" in out["text"]
    equipo = _login(client, "equipo@demo.lawlab")
    res = client.post("/api/v2/privacy/pseudonymize", headers=equipo,
                      json={"text": "Llamar a 612345678 por el despido"})
    assert "[TELEFONO]" in res.json()["text"]


def test_erase_without_hold_clears_texts(client):
    abogado = _login(client, "abogado@demo.lawlab")
    party = client.post("/api/v2/parties", headers=abogado, json={
        "kind": "cliente", "name": "Borrable Ficticio",
        "email": "borrable@ejemplo.invalid", "phone": "612345678"}).json()
    matter = client.post("/api/v2/matters", headers=abogado, json={
        "title": "Caso Borrable Ficticio", "client_party_id": party["id"]}).json()
    client.post(f"/api/v2/matters/{matter['id']}/documents", headers=abogado,
                json={"title": "Doc Borrable", "filename": "borrable.txt",
                      "content_text": "Datos de Borrable Ficticio 612345678"})
    assert client.post(f"/api/v2/privacy/parties/{party['id']}/erase",
                       headers=abogado, json={"confirm": "si"}).status_code == 422
    res = client.post(f"/api/v2/privacy/parties/{party['id']}/erase",
                      headers=abogado, json={"confirm": "SUPRIMIR"})
    assert res.status_code == 200, res.text
    assert res.json()["legal_hold"] is False
    exp = client.get(f"/api/v2/privacy/parties/{party['id']}/export",
                     headers=abogado).json()
    blob = str(exp)
    assert "Borrable" not in blob and "612345678" not in blob
    assert exp["party"]["email"] == "" and "anonimizada" in exp["party"]["name"]


def test_erase_closed_matter_keeps_minimum_metadata(client):
    abogado = _login(client, "abogado@demo.lawlab")
    parties = client.get("/api/v2/parties", headers=abogado).json()
    marta = next(p for p in parties if "Marta" in p["name"])
    res = client.post(f"/api/v2/privacy/parties/{marta['id']}/erase",
                      headers=abogado, json={"confirm": "SUPRIMIR"})
    assert res.json()["legal_hold"] is True  # expediente cerrado demo
    exp = client.get(f"/api/v2/privacy/parties/{marta['id']}/export",
                     headers=abogado).json()
    closed = [m for m in exp["matters"] if m["status"] == "cerrado"]
    assert closed and closed[0]["reference"]  # metadato mínimo conservado
    assert "Marta Ibáñez" not in str(exp)


def test_tenant_isolation_privacy(client):
    abogado = _login(client, "abogado@demo.lawlab")
    otro = _login(client, "abogado@otro.lawlab")
    ana = _ana(client, abogado)
    assert client.get(f"/api/v2/privacy/parties/{ana['id']}/export",
                      headers=otro).status_code == 404
    assert client.post(f"/api/v2/privacy/parties/{ana['id']}/erase",
                       headers=otro, json={"confirm": "SUPRIMIR"}).status_code == 404
    ov = client.get("/api/v2/privacy/overview", headers=otro).json()
    assert ov["consents"]["history"] == [] and len(ov["treatments"]) == 5


def test_retention_candidates_dry_run_and_manual_execute(client):
    abogado = _login(client, "abogado@demo.lawlab")
    party = client.post("/api/v2/parties", headers=abogado, json={
        "kind": "cliente", "name": "Antiguo Ficticio"}).json()
    conn = store.connect()
    conn.execute("UPDATE parties SET created_at='2020-01-01T00:00:00+00:00' "
                 "WHERE id=?", (party["id"],))
    conn.commit(); conn.close()
    cands = client.get("/api/v2/privacy/retention", headers=abogado).json()
    assert any(c["party_id"] == party["id"] for c in cands["candidates"])
    dry = client.post("/api/v2/privacy/retention/execute", headers=abogado,
                      json={"dry_run": True}).json()
    assert dry["executed"] == [] and "Simulación" in dry["notice"]
    assert client.post("/api/v2/privacy/retention/execute", headers=abogado,
                       json={"dry_run": False}).status_code == 422
    done = client.post("/api/v2/privacy/retention/execute", headers=abogado,
                       json={"dry_run": False, "confirm": "EJECUTAR"}).json()
    assert any(e["party_id"] == party["id"] for e in done["executed"])
    parties = client.get("/api/v2/parties", headers=abogado).json()
    assert "Antiguo" not in str(parties)


def test_incidents_and_legal_hold(client):
    abogado = _login(client, "abogado@demo.lawlab")
    equipo = _login(client, "equipo@demo.lawlab")
    ana = _ana(client, abogado)
    matter = _matter_of(client, abogado, ana["id"])
    hold = client.post(f"/api/v2/privacy/matters/{matter['id']}/legal-hold",
                       headers=abogado,
                       json={"hold": True, "reason": "Reclamación en curso"})
    assert hold.json()["legal_hold"] is True
    inc = client.post("/api/v2/privacy/incidents", headers=abogado, json={
        "title": "Acceso indebido (simulado)", "severity": "alta"})
    assert inc.status_code == 201
    assert client.get("/api/v2/privacy/incidents",
                      headers=equipo).status_code == 403
    patched = client.patch(f"/api/v2/privacy/incidents/{inc.json()['id']}",
                           headers=abogado,
                           json={"status": "notificado",
                                 "authority_notified_at": "2026-12-11T10:00:00+00:00"})
    assert patched.json()["status"] == "notificado"
    audit = client.get("/api/v2/audit?limit=200", headers=abogado).json()
    assert {"privacy_incident_create", "privacy_legal_hold"} <= {
        a["action"] for a in audit}
