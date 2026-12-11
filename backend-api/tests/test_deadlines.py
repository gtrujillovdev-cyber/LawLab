"""Fase 2: motor de plazos determinista, tareas, revisión, permisos, BOE.

Reglas: ET 59.3/LRJS 103.1 (20 días hábiles) y LRJS 65.1 (suspensión por
papeleta, reanudación tras acto o 15 días hábiles sin celebración).
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from firm import deadlines as dl
from firm import knowledge, seed, store
from firm.security import hash_password
from main import app

FRI = date(2026, 12, 11)  # viernes


def test_twenty_business_days_skip_weekends_and_holidays():
    result = dl.compute_dismissal_deadline(FRI, today=FRI)
    # 14-18,21-24,28-31 dic, 4,5,7,8,11,12,13 ene (25 dic y 1/6 ene festivos)
    assert result["papeleta_deadline"] == "2027-01-13"
    assert result["demanda_deadline"] == "2027-01-13"
    assert result["state"] == "sin_papeleta"
    assert result["semaphore"]["business_days_remaining"] == 20
    assert any("59.3" in c for c in result["citations"])
    assert any("Rafael" in w for w in result["warnings"])


def test_effects_on_weekend_and_august_counts():
    # Efectos sábado: el día 1 es el lunes siguiente.
    assert dl.add_business_days(date(2026, 12, 12), 1) == date(2026, 12, 14)
    # Agosto hábil para despido (LRJS 43.4): 3-7,10-14,17-21,24-28 ago = 20.
    result = dl.compute_dismissal_deadline(date(2026, 7, 31), today=date(2026, 7, 31))
    assert result["demanda_deadline"] == "2026-08-28"


def test_custom_holiday_shifts_deadline():
    holidays = [{"date": "2026-12-14", "name": "Local de prueba"}]
    result = dl.compute_dismissal_deadline(FRI, holidays=holidays, today=FRI)
    # Sin semilla: solo ese festivo; 20 hábiles desde el lunes 14 saltándolo.
    assert result["demanda_deadline"] == "2027-01-11"


def test_suspension_with_act_celebrated():
    # Papeleta el primer día hábil (no consume), acto viernes 18 dic.
    result = dl.compute_dismissal_deadline(
        FRI, papeleta_date=date(2026, 12, 14),
        conciliation_date=date(2026, 12, 18), today=FRI)
    assert result["business_days_consumed"] == 0
    assert result["business_days_remaining_at_suspension"] == 20
    assert result["resume_date"] == "2026-12-19"
    assert result["state"] == "reanudado_tras_acto"
    assert result["demanda_deadline"] == "2027-01-20"


def test_suspension_without_act_resumes_after_15_business_days():
    result = dl.compute_dismissal_deadline(
        FRI, papeleta_date=date(2026, 12, 14), today=date(2026, 12, 15))
    assert result["suspension_cap_date"] == "2027-01-07"  # 15 hábiles
    assert result["resume_date"] == "2027-01-08"
    assert result["state"] == "suspendido"
    assert result["demanda_deadline"] == "2027-02-04"
    # Semáforo por días procesales que quedan, no por distancia en calendario.
    assert result["semaphore"]["business_days_remaining"] == 20
    later = dl.compute_dismissal_deadline(
        FRI, papeleta_date=date(2026, 12, 14), today=date(2027, 1, 20))
    assert later["state"] == "reanudado_sin_acto"


def test_late_act_does_not_extend_beyond_cap():
    result = dl.compute_dismissal_deadline(
        FRI, papeleta_date=date(2026, 12, 14),
        conciliation_date=date(2027, 2, 1), today=FRI)
    assert result["resume_date"] == "2027-01-08"  # manda el tope de 15 hábiles


def test_papeleta_on_last_day_and_late_papeleta():
    on_time = dl.compute_dismissal_deadline(
        FRI, papeleta_date=date(2027, 1, 13),
        conciliation_date=date(2027, 1, 15), today=FRI)
    assert on_time["business_days_consumed"] == 19
    assert on_time["business_days_remaining_at_suspension"] == 1
    assert on_time["demanda_deadline"] == "2027-01-18"  # lunes tras el acto
    late = dl.compute_dismissal_deadline(
        FRI, papeleta_date=date(2027, 1, 14), today=date(2027, 1, 14))
    assert late["state"] == "papeleta_fuera_de_plazo"
    assert late["semaphore"]["level"] == "vencido"


def test_semaphore_levels_and_invalid_dates():
    deadline = date(2026, 12, 18)
    assert dl.semaphore(deadline, date(2026, 12, 21))["level"] == "vencido"
    assert dl.semaphore(deadline, date(2026, 12, 18))["level"] == "critico"
    assert dl.semaphore(deadline, date(2026, 12, 14))["level"] == "proximo"
    assert dl.semaphore(deadline, date(2026, 12, 1))["level"] == "ok"
    with pytest.raises(ValueError):
        dl.compute_dismissal_deadline(FRI, conciliation_date=FRI)
    with pytest.raises(ValueError):
        dl.compute_dismissal_deadline(FRI, papeleta_date=date(2026, 12, 14),
                                      conciliation_date=date(2026, 12, 13))


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LAWLAB_FIRM_DB_PATH", str(tmp_path / "firm.sqlite3"))
    conn = store.connect()
    seed.seed_demo(conn)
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


def test_seed_phase2_dashboard_and_deadlines(client):
    headers = _login(client, "equipo@demo.lawlab")
    dash = client.get("/api/v2/dashboard", headers=headers).json()
    assert len(dash["upcoming_deadlines"]) == 3
    levels = {d["semaphore"]["level"] for d in dash["upcoming_deadlines"]}
    assert levels <= {"vencido", "critico", "proximo", "ok"} and "ok" not in levels
    assert dash["pending_tasks"] and dash["my_pending_tasks"]
    assert len(dash["review_queue"]) == 1
    states = {d["state"] for d in dash["upcoming_deadlines"]}
    assert states == {"sin_papeleta", "suspendido", "reanudado_tras_acto"}


def test_deadline_requires_human_confirmation_and_roles(client):
    equipo = _login(client, "equipo@demo.lawlab")
    mid = client.get("/api/v2/matters", headers=equipo).json()[0]["id"]
    payload = {"effects_date": "2026-12-11", "confirmed": False}
    assert client.post(f"/api/v2/matters/{mid}/deadlines/despido",
                       headers=equipo, json=payload).status_code == 422
    payload["confirmed"] = True
    res = client.post(f"/api/v2/matters/{mid}/deadlines/despido",
                      headers=equipo, json=payload)
    assert res.status_code == 201, res.text
    assert res.json()["demanda_deadline"] == "2027-01-13"
    admin = _login(client, "admin@demo.lawlab")
    assert client.post(f"/api/v2/matters/{mid}/deadlines/despido",
                       headers=admin, json=payload).status_code == 403
    cliente = _login(client, "cliente@demo.lawlab")
    assert client.post(f"/api/v2/matters/{mid}/deadlines/despido",
                       headers=cliente, json=payload).status_code == 403
    # El cliente solo ve plazos de sus expedientes.
    mine = client.get("/api/v2/deadlines", headers=cliente).json()
    assert mine and all("Ana Beltrán" in d["matter_title"] for d in mine)


def test_tasks_checklist_and_tenant_isolation(client):
    equipo = _login(client, "equipo@demo.lawlab")
    matter = client.post("/api/v2/matters", headers=equipo,
                         json={"title": "Despido checklist (ficticio)"}).json()
    mid = matter["id"]
    res = client.post(f"/api/v2/matters/{mid}/tasks/checklist-despido",
                      headers=equipo, json={})
    assert res.status_code == 201 and res.json()["created"] == len(store.DISMISSAL_CHECKLIST)
    again = client.post(f"/api/v2/matters/{mid}/tasks/checklist-despido",
                        headers=equipo, json={})
    assert again.json()["created"] == 0  # no duplica
    task = res.json()["tasks"][0]
    done = client.patch(f"/api/v2/tasks/{task['id']}", headers=equipo,
                        json={"status": "hecha"})
    assert done.json()["status"] == "hecha" and done.json()["completed_by"]
    # Otro despacho: ni ve ni toca tareas/plazos ajenos.
    other = _login(client, "abogado@otro.lawlab")
    assert client.get("/api/v2/tasks", headers=other).json() == []
    assert client.get("/api/v2/deadlines", headers=other).json() == []
    assert client.patch(f"/api/v2/tasks/{task['id']}", headers=other,
                        json={"status": "pendiente"}).status_code == 404
    assert client.post(f"/api/v2/matters/{mid}/tasks", headers=other,
                       json={"title": "Intrusión"}).status_code == 404


def test_review_queue_flow_and_permissions(client):
    equipo = _login(client, "equipo@demo.lawlab")
    abogado = _login(client, "abogado@demo.lawlab")
    matter = client.post("/api/v2/matters", headers=equipo,
                         json={"title": "Para revisión (ficticio)"}).json()
    review = client.post(f"/api/v2/matters/{matter['id']}/reviews",
                         headers=equipo, json={"note": "Listo (demo)"})
    assert review.status_code == 201, review.text
    rid = review.json()["id"]
    detail = client.get(f"/api/v2/matters/{matter['id']}", headers=equipo).json()
    assert detail["status"] == "revision" and detail["reviews"]
    # El equipo no se aprueba a sí mismo; devolver exige nota.
    assert client.post(f"/api/v2/reviews/{rid}/decision", headers=equipo,
                       json={"decision": "aprobada"}).status_code == 403
    assert client.post(f"/api/v2/reviews/{rid}/decision", headers=abogado,
                       json={"decision": "devuelta"}).status_code == 422
    returned = client.post(f"/api/v2/reviews/{rid}/decision", headers=abogado,
                           json={"decision": "devuelta", "note": "Faltan nóminas"})
    assert returned.json()["status"] == "devuelta"
    detail = client.get(f"/api/v2/matters/{matter['id']}", headers=abogado).json()
    assert detail["status"] == "estudio"
    # Segunda vuelta: aprobada. Cliente fuera de la cola; otro despacho 404.
    rid2 = client.post(f"/api/v2/matters/{matter['id']}/reviews",
                       headers=equipo, json={}).json()["id"]
    cliente = _login(client, "cliente@demo.lawlab")
    assert client.get("/api/v2/reviews", headers=cliente).status_code == 403
    other = _login(client, "abogado@otro.lawlab")
    assert client.post(f"/api/v2/reviews/{rid2}/decision", headers=other,
                       json={"decision": "aprobada"}).status_code == 404
    approved = client.post(f"/api/v2/reviews/{rid2}/decision", headers=abogado,
                           json={"decision": "aprobada", "note": "Conforme"})
    assert approved.json()["status"] == "aprobada"


def test_holidays_editable_by_firm(client):
    abogado = _login(client, "abogado@demo.lawlab")
    data = client.get("/api/v2/holidays", headers=abogado).json()
    assert len(data["holidays"]) == len(dl.SEED_HOLIDAYS)
    assert "Confirmar cada año" in data["note"]
    created = client.post("/api/v2/holidays", headers=abogado, json={
        "date": "2026-12-14", "name": "Festivo local de prueba"})
    assert created.status_code == 201
    equipo = _login(client, "equipo@demo.lawlab")
    assert client.post("/api/v2/holidays", headers=equipo, json={
        "date": "2026-12-15", "name": "No"}).status_code == 403
    assert client.delete(f"/api/v2/holidays/{created.json()['id']}",
                         headers=abogado).status_code == 200


BOE_FIXTURE = b"""<?xml version="1.0" encoding="UTF-8"?>
<documento><texto>
<p class="articulo">Art\xc3\xadculo 59. Prescripci\xc3\xb3n y caducidad.</p>
<p>La acci\xc3\xb3n contra el despido caducar\xc3\xa1 a los veinte d\xc3\xadas.</p>
<p class="articulo">Art\xc3\xadculo 60. Prescripci\xc3\xb3n de faltas.</p>
<p>Las faltas prescriben seg\xc3\xban su gravedad.</p>
</texto></documento>"""


def test_knowledge_ingest_idempotent_and_cited_search(tmp_path):
    conn = knowledge.connect(tmp_path / "knowledge.sqlite3")
    articles = knowledge.parse_boe_xml(BOE_FIXTURE, "BOE-A-2015-11430")
    assert [a["article_key"] for a in articles] == ["Artículo 59", "Artículo 60"]
    assert knowledge.ingest(conn, articles) == {
        "inserted": 2, "updated": 0, "unchanged": 0}
    assert knowledge.ingest(conn, articles)["unchanged"] == 2  # no duplica
    hits = knowledge.search(conn, "caducidad despido veinte días")
    assert hits and "Artículo 59" in hits[0]["citation"]
    assert hits[0]["source_url"].endswith("BOE-A-2015-11430")
    assert knowledge.search(conn, "inexistente zzz") == []
