"""Bandeja asistente: ingesta, dedupe, intenciones, firma, aislamiento."""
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
    other = store.create_firm(conn, "otro-inbox", "Otro (ficticio)")
    store.create_user(conn, other["id"], "abogado@otro-inbox.lawlab",
                      "Otro (demo)", "abogado", hash_password("demo1234"))
    conn.commit(); conn.close()
    kconn = knowledge.connect()
    knowledge.ingest(kconn, [{
        "norm_id": "BOE-A-2015-11430",
        "norm_name": "Estatuto de los Trabajadores (ET)",
        "article_key": "Artículo 59",
        "title": "Artículo 59. Prescripción y caducidad.",
        "body": "La acción contra el despido caduca a los veinte días "
                "hábiles siguientes a aquel en que se hubiera producido.",
        "sha256": "x", "source_url": "https://www.boe.es/buscar/act.php?id=BOE-A-2015-11430",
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


def test_simulate_three_intents_dedupe_and_digest(client):
    abogado = _login(client, "abogado@demo.lawlab")
    res = client.post("/api/v2/inbox/simulate", headers=abogado)
    assert res.status_code == 201, res.text
    items = res.json()["items"]
    assert {i["intent"] for i in items} == {
        "consulta_nueva", "aporta_documento", "pregunta_estado"}
    despido = next(i for i in items if i["intent"] == "consulta_nueva")
    assert despido["matter_id"] and despido["triage_id"]
    assert despido["proposal"]["analysis"]["legal"]["claims"]
    assert len(despido["proposal"]["summary_lines"]) == 3
    assert despido["proposal"]["sent_external"] is False
    again = client.post("/api/v2/inbox/simulate", headers=abogado)
    assert all(i["duplicate"] for i in again.json()["items"])
    digest = client.get("/api/v2/inbox/digest", headers=abogado).json()
    assert digest["para_firmar"] == 3
    assert digest["top"][0]["urgency"] in ("alta", "critica")


def test_sign_edit_reject_permissions_and_isolation(client):
    abogado = _login(client, "abogado@demo.lawlab")
    equipo = _login(client, "equipo@demo.lawlab")
    cliente = _login(client, "cliente@demo.lawlab")
    otro = _login(client, "abogado@otro-inbox.lawlab")
    items = client.post("/api/v2/inbox/simulate",
                        headers=abogado).json()["items"]
    target = items[0]
    assert client.get("/api/v2/inbox", headers=cliente).status_code == 403
    assert client.get("/api/v2/inbox", headers=otro).json() == []
    edited = client.post(f"/api/v2/inbox/{target['id']}/decision",
                         headers=equipo,
                         json={"decision": "editar",
                               "edited_reply": "Respuesta editada (demo)."})
    assert edited.status_code == 200
    assert client.post(f"/api/v2/inbox/{target['id']}/decision",
                       headers=equipo,
                       json={"decision": "firmar"}).status_code == 403
    signed = client.post(f"/api/v2/inbox/{target['id']}/decision",
                         headers=abogado, json={"decision": "firmar"})
    assert signed.status_code == 200, signed.text
    assert signed.json()["status"] == "firmado"
    assert signed.json()["proposal"]["approved_reply"] == \
        "Respuesta editada (demo)."
    assert signed.json()["proposal"]["sent_external"] is False
    assert client.post(f"/api/v2/inbox/{target['id']}/decision",
                       headers=abogado,
                       json={"decision": "firmar"}).status_code == 409
    rejected = client.post(f"/api/v2/inbox/{items[1]['id']}/decision",
                           headers=abogado, json={"decision": "rechazar"})
    assert rejected.json()["status"] == "rechazado"
