"""Fase 3: asistente citado — citación obligatoria, rechazo sin fuente,
sentencia no verificada no citable, aislamiento tenant, anonimización.

Fixtures 100% ficticios (BOE de juguete y HTML tipo CENDOJ marcado ficticio);
la búsqueda real CENDOJ se verifica en smoke, no en tests (sin red en pytest).
"""
import pytest
from fastapi.testclient import TestClient

from firm import assistant, knowledge, seed, store
from firm.security import hash_password
from main import app

BOE_FIXTURE = b"""<?xml version="1.0" encoding="UTF-8"?>
<documento><texto>
<p class="articulo">Art\xc3\xadculo 56. Despido improcedente.</p>
<p>Cuando el despido sea declarado improcedente, el empresario podr\xc3\xa1
optar entre la readmisi\xc3\xb3n o el abono de una indemnizaci\xc3\xb3n
equivalente a treinta y tres d\xc3\xadas de salario por a\xc3\xb1o de servicio.</p>
<p class="articulo">Art\xc3\xadculo 59. Prescripci\xc3\xb3n y caducidad.</p>
<p>La acci\xc3\xb3n contra el despido caducar\xc3\xa1 a los veinte d\xc3\xadas.</p>
</texto></documento>"""

# HTML con la forma real de CENDOJ pero sentencia FICTICIA de test.
CENDOJ_FIXTURE = """
<div class="row searchresult doc" data-fechares="20260115">
 <div class="title"><a href="https://www.poderjudicial.es/search/AN/openDocument/abc123/20260115"
  data-roj="STS 1/2026">Tribunal Supremo, a 15 de enero de 2026 - ROJ: STS 1/2026</a></div>
 <div class="metadatos"><ul><li><b>ECLI:ES:TS:2026:1</b></li>
 <li>N&ordm; de Resoluci&oacute;n: <b>1/2026</b></li>
 <li>N&ordm; Recurso: <b>123/2025</b></li></ul></div>
 <div class="summary" id="jur-summary-1">RESUMEN FICTICIO de test: despido improcedente.</div>
</div>"""


@pytest.fixture()
def kconn(tmp_path):
    conn = knowledge.connect(tmp_path / "knowledge.sqlite3")
    knowledge.ingest(conn, knowledge.parse_boe_xml(BOE_FIXTURE, "BOE-A-2015-11430"))
    return conn


def test_answer_only_from_retrieved_sources_with_citations(kconn):
    answer = assistant.ask(kconn, "firm-a",
                           "¿Qué indemnización por despido improcedente?")
    assert answer["answered"] is True
    assert answer["claims"], "sin afirmaciones no hay respuesta"
    for claim in answer["claims"]:
        assert claim["citation_label"] in answer["text"]
        assert f"[{claim['citation_label']}]" in answer["text"]
        assert claim["source_url"].startswith("https://www.boe.es/")
    assert any(c["citation_label"] == "ET:Artículo 56" for c in answer["claims"])
    assert "Revisión humana obligatoria" in answer["review_notice"]


def test_refusal_without_sufficient_source(kconn):
    answer = assistant.ask(kconn, "firm-a",
                           "¿Cuál es la receta de la tortilla de patatas?")
    assert answer["answered"] is False
    assert answer["claims"] == [] and answer["sources"] == []
    assert "Sin fuente suficiente" in answer["text"]
    assert "No respondo de memoria" in answer["text"]


def test_unverified_judgment_is_marked_and_not_citable(kconn):
    invented = {"court": "Tribunal Supremo", "date": "1 de enero de 2026",
                "roj": "STS 9999/2026", "ecli": "ECLI:ES:TS:2026:9999",
                "source_url": "https://ejemplo.invalid/sentencia",
                "summary": "Sentencia inventada de test."}
    checked = assistant.verify_judgment(invented)
    assert checked["verified"] is False and checked["citable"] is False
    assert "NO VERIFICADA" in checked["verification"]
    answer = assistant.build_answer(
        "despido improcedente indemnización",
        legislation_hits=knowledge.search(kconn, "despido improcedente indemnización"),
        judgments=[invented])
    assert all(c["source_type"] != "jurisprudencia" for c in answer["claims"])
    assert "STS 9999/2026" not in answer["text"]
    assert len(answer["unverified_judgments"]) == 1


def test_cendoj_fixture_parsed_verified_firmness_not_claimed():
    results = assistant.parse_cendoj_html(CENDOJ_FIXTURE)
    assert len(results) == 1
    judgment = results[0]
    assert judgment["verified"] is True and judgment["citable"] is True
    assert judgment["roj"] == "STS 1/2026"
    assert judgment["ecli"] == "ECLI:ES:TS:2026:1"
    assert judgment["recurso_no"] == "123/2025"
    # La ficha no acredita firmeza: no se afirma.
    assert "no acreditada" in judgment["firmness"]
    answer = assistant.build_answer("despido improcedente", judgments=results)
    assert "[sentencia:STS 1/2026]" in answer["text"]


def test_anonymize_external_query():
    anon = assistant.anonymize_query(
        "despido improcedente de Ana Beltrán (demo), DNI 12345678Z, "
        "ana@ejemplo.invalid, 612345678, indemnización 12.345,67 €",
        forbidden_terms=["Ana Beltrán (demo)"])
    query = anon["query"].lower()
    for leaked in ("ana", "beltrán", "12345678z", "ejemplo.invalid",
                   "612345678", "12.345"):
        assert leaked not in query
    assert "despido improcedente" in query
    assert anon["removed"]


def test_jurisprudence_search_anonymizes_before_fetch():
    seen = {}

    def fake_fetcher(query, limit):
        seen["query"] = query
        return CENDOJ_FIXTURE

    result = assistant.search_jurisprudence(
        "despido improcedente Ana Beltrán 12345678Z",
        forbidden_terms=["Ana Beltrán"], fetcher=fake_fetcher)
    assert "Beltrán" not in seen["query"] and "12345678Z" not in seen["query"]
    assert result["status"] == "ok" and result["results"][0]["verified"]


def test_jurisprudence_unavailable_is_honest():
    def broken(query, limit):
        raise OSError("sin red (test)")

    result = assistant.search_jurisprudence("despido improcedente",
                                            fetcher=broken)
    assert result["status"] == "fuente_oficial_no_disponible"
    assert result["results"] == []


def test_validate_citations_removes_invented():
    checked = assistant.validate_citations(
        "Vale [ET:Artículo 56] pero no [ET:Artículo 999] ni [sentencia:STS 0/2026].",
        ["ET:Artículo 56"])
    assert "[ET:Artículo 56]" in checked["text"]
    assert "999" not in checked["text"]
    assert checked["invalid_citations"] == ["ET:Artículo 999", "sentencia:STS 0/2026"]


def test_internal_knowledge_tenant_isolation(kconn):
    assistant.ingest_internal(
        kconn, "firm-a", "Manual interno (ficticio)",
        "Criterio interno ficticio sobre despido improcedente: revisar siempre "
        "la carta de despido y la papeleta de conciliación antes de demandar.\n\n"
        "Otro fragmento interno ficticio sobre triaje documental del despacho.")
    hits_a = assistant.search_internal(kconn, "firm-a", "despido improcedente carta")
    hits_b = assistant.search_internal(kconn, "firm-b", "despido improcedente carta")
    assert hits_a and hits_a[0]["source_type"] == "interno"
    assert hits_b == [], "el conocimiento interno no cruza despachos"
    assert assistant.internal_status(kconn, "firm-b")["ingested"] is False
    assert "NO ingerido" in assistant.internal_status(kconn, "firm-b")["note"]


def test_confirmed_facts_separated_from_interpretation(kconn):
    answer = assistant.ask(
        kconn, "firm-a", "indemnización despido improcedente",
        confirmed_facts=["Plazo confirmado por humano: demanda hasta 2027-01-13."])
    assert answer["confirmed_facts"]
    assert "2027-01-13" not in answer["text"], "el hecho no se mezcla en la interpretación"
    assert "hechos confirmados" in answer["interpretation_note"]


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LAWLAB_FIRM_DB_PATH", str(tmp_path / "firm.sqlite3"))
    monkeypatch.setenv("LAWLAB_KNOWLEDGE_DB_PATH", str(tmp_path / "knowledge.sqlite3"))
    conn = store.connect()
    seed.seed_demo(conn)
    other = store.create_firm(conn, "otro", "Otro Despacho (ficticio)")
    store.create_user(conn, other["id"], "abogado@otro.lawlab", "Otro (demo)",
                      "abogado", hash_password("demo1234"))
    conn.commit()
    conn.close()
    kconn = knowledge.connect()
    knowledge.ingest(kconn, knowledge.parse_boe_xml(BOE_FIXTURE, "BOE-A-2015-11430"))
    kconn.close()
    return TestClient(app)


def _login(client, email):
    res = client.post("/api/v2/auth/login",
                      json={"email": email, "password": "demo1234"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_api_assistant_cited_roles_and_tenant(client):
    equipo = _login(client, "equipo@demo.lawlab")
    res = client.post("/api/v2/assistant/ask", headers=equipo, json={
        "question": "¿Qué indemnización corresponde por despido improcedente?"})
    assert res.status_code == 200, res.text
    answer = res.json()
    assert answer["answered"] is True
    assert "[ET:Artículo 56]" in answer["text"]
    assert answer["sources"][0]["source_url"].startswith("https://www.boe.es/")
    # Sin fuente: rechazo honesto, no invención.
    res = client.post("/api/v2/assistant/ask", headers=equipo, json={
        "question": "¿Cuál es la receta de la tortilla de patatas?"})
    assert res.json()["answered"] is False
    # Cliente y administración fuera del asistente (sin consejo directo).
    for email in ("cliente@demo.lawlab", "admin@demo.lawlab"):
        headers = _login(client, email)
        assert client.post("/api/v2/assistant/ask", headers=headers, json={
            "question": "indemnización despido improcedente"}).status_code == 403
    # Expediente de otro despacho: 404, no se filtra contexto.
    matter_id = client.get("/api/v2/matters", headers=equipo).json()[0]["id"]
    other = _login(client, "abogado@otro.lawlab")
    assert client.post("/api/v2/assistant/ask", headers=other, json={
        "question": "indemnización despido improcedente",
        "matter_id": matter_id}).status_code == 404
    # Buscador de legislación citado.
    hits = client.get("/api/v2/knowledge/search",
                      params={"q": "caducidad despido veinte días"},
                      headers=equipo).json()
    assert hits["legislation"] and "Artículo 59" in hits["legislation"][0]["citation"]
    assert hits["internal_status"]["ingested"] is False


def test_internal_pages_cited_by_page_and_isolated(tmp_path):
    from firm import assistant, knowledge
    conn = knowledge.connect(tmp_path / "k.sqlite3")
    pages = ["Contenido ficticio sobre caducidad del despido y conciliación previa obligatoria.",
             "Otro contenido ficticio sobre salario regulador e indemnización por despido."]
    report = assistant.ingest_internal_pages(conn, "firm-a", "Manual ficticio", pages)
    assert report == {"doc_title": "Manual ficticio", "pages": 2, "chunks": 2}
    hits = assistant.search_internal(conn, "firm-a", "caducidad despido conciliación")
    assert hits and hits[0]["source_type"] == "interno"
    assert "página 1" in hits[0]["citation"]
    assert assistant.search_internal(conn, "firm-b", "caducidad despido") == []
    # Idempotente: re-ingerir no duplica.
    assistant.ingest_internal_pages(conn, "firm-a", "Manual ficticio", pages)
    assert assistant.internal_status(conn, "firm-a")["documents"][0]["chunks"] == 2
