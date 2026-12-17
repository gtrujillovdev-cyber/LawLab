"""Triaje de entrada: clasificación, plazo, banderas, citas, permisos."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from firm import assistant, knowledge, seed, store, triage
from firm.security import hash_password
from main import app

NARRATIVE = ("Me han despedido estando de baja médica. Recibí la carta de "
             "despido disciplinario y además me deben dos meses de salarios "
             "impagados. Cobro 1.800 euros y tengo las nóminas.")


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LAWLAB_FIRM_DB_PATH", str(tmp_path / "firm.sqlite3"))
    monkeypatch.setenv("LAWLAB_KNOWLEDGE_DB_PATH", str(tmp_path / "k.sqlite3"))
    monkeypatch.setenv("LAWLAB_UPLOAD_DIR", str(tmp_path / "uploads"))
    conn = store.connect(); seed.seed_demo(conn)
    firm_id = store.get_firm_by_slug(conn, "demo")["id"]
    other = store.create_firm(conn, "otro-triaje", "Otro (ficticio)")
    store.create_user(conn, other["id"], "abogado@otro-triaje.lawlab",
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
        ["Despido y caducidad: veinte días hábiles, papeleta de conciliación "
         "y banderas de nulidad por baja médica."])
    kconn.close()
    return TestClient(app)


def _login(client, email):
    res = client.post("/api/v2/auth/login",
                      json={"email": email, "password": "demo1234"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_engine_classifies_flags_and_potential_deadline():
    effects = date.today() - timedelta(days=3)
    result = triage.analyze(NARRATIVE, {"company": "Empresa Ficticia SL",
                                        "event_date": effects.isoformat(),
                                        "available_documents": ["nóminas"]})
    assert result["category"] == "despido"
    keys = {f["key"] for f in result["flags"]}
    assert {"baja_it", "salarios_impagados"} <= keys
    assert result["deadline_potential"]["confirmed"] is False
    assert result["deadline_potential"]["demanda_deadline"] > effects.isoformat()
    assert result["urgency"] in ("alta", "critica")
    assert result["facts"]["monthly_salary_proposed"] == 1800.0
    assert any("Carta de despido" in d for d in result["missing_documents"])
    assert result["next_questions"] and result["legal_queries"]
    assert "valoración jurídica" in result["client_ack"]


def test_client_triage_is_safe_and_lawyer_sees_cited_file(client):
    cliente = _login(client, "cliente@demo.lawlab")
    effects = (date.today() - timedelta(days=2)).isoformat()
    created = client.post("/api/v2/triage", headers=cliente, json={
        "narrative": NARRATIVE, "company": "Empresa Ficticia SL",
        "event_date": effects, "available_documents": ["nóminas"], "consent_accepted": True})
    assert created.status_code == 201, created.text
    safe = created.json()
    for forbidden in ("analysis", "flags", "deadline_potential", "legal"):
        assert forbidden not in safe
    assert safe["missing_documents"] and safe["client_ack"]

    abogado = _login(client, "abogado@demo.lawlab")
    queue = client.get("/api/v2/triage", headers=abogado).json()
    row = next(r for r in queue if r["id"] == safe["id"])
    assert row["status"] == "pendiente_revision"
    assert row["analysis"]["category"] == "despido"
    assert row["analysis"]["legal"]["status"] == "citado"
    citations = [c["citation"] for c in row["analysis"]["legal"]["claims"]]
    assert any("Artículo 59" in c for c in citations)
    assert any("Manual laboral" in c for c in citations)
    assert row["analysis"]["deadline_potential"]["confirmed"] is False

    # Aislamiento tenant y decisión/conversión con tareas.
    otro = _login(client, "abogado@otro-triaje.lawlab")
    assert client.get(f"/api/v2/triage/{safe['id']}",
                      headers=otro).status_code == 404
    assert client.post(f"/api/v2/triage/{safe['id']}/decision",
                       headers=cliente,
                       json={"decision": "aprobar"}).status_code == 403
    converted = client.post(f"/api/v2/triage/{safe['id']}/decision",
                            headers=abogado,
                            json={"decision": "convertir",
                                  "note": "Revisado (demo)"})
    assert converted.status_code == 200, converted.text
    assert converted.json()["status"] == "convertido"
    matter = client.get(f"/api/v2/matters/{safe['matter_id']}",
                        headers=abogado).json()
    assert matter["status"] == "estudio"
    assert any(t["source"] == "triaje" for t in matter["tasks"])
    assert matter["document_requests"]


def test_triage_cross_review_regressions():
    # "derecho"/"quiere"/"referencia" no deben activar la clave "ere" de despido.
    res = triage.classify(
        "Quiero saber si tengo derecho a pedir copia de mi contrato y "
        "referencia de convenio aplicable.")
    assert res["category"] == "convenio_contrato"
    assert "despido" not in res["scores"]

    # "ere" como palabra completa sí cuenta para despido.
    res_ere = triage.classify("La empresa ha anunciado un ERE en la planta.")
    assert res_ere["category"] == "despido"

    # missing_documents reconoce "parte de baja" (4 letras) y no se engaña con "estaba".
    missing_with_baja = triage.missing_documents("despido", ["parte de baja"])
    assert not any("baja/alta" in d for d in missing_with_baja)
    missing_with_noise = triage.missing_documents("despido", ["estaba en casa"])
    assert any("baja/alta" in d for d in missing_with_noise)

    # Salario con símbolo € al final de frase o con decimales.
    facts1 = triage.extract_facts("Cobro 1.850,50 €.", {})
    assert facts1["monthly_salary_proposed"] == 1850.5
    facts2 = triage.extract_facts("Salario mensual 1900€ netos", {})
    assert facts2["monthly_salary_proposed"] == 1900.0

    # Cronología propuesta sin fechas duplicadas cuando event_date aparece en el texto.
    facts3 = triage.extract_facts(
        "El 10/12/2026 me entregaron la carta y el 12/12/2026 firmé no conforme.",
        {"event_date": "2026-12-10"})
    dates = [c["date"] for c in facts3["chronology_proposed"]]
    assert dates.count("2026-12-10") == 1
    assert "2026-12-12" in dates
