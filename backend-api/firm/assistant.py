"""Fase 3: asistente jurídico citado (extractivo determinista, sin memoria).

Reglas duras:
- Solo responde desde fragmentos recuperados: legislación BOE por artículo
  (firm.knowledge), conocimiento interno del despacho (manual de Rafa ingerido
  localmente fuera del repo) y jurisprudencia
  verificada en CENDOJ/Poder Judicial.
- Cada afirmación lleva cita [fuente:artículo] o [sentencia:ROJ/ECLI] enlazada.
  Sin fuente suficiente: se dice y no se responde de memoria.
- Sentencia no verificada en fuente oficial = NO VERIFICADA y no citable.
  La firmeza solo se afirma si la fuente la acredita; la ficha CENDOJ no la
  acredita, así que se marca «firmeza no acreditada en la ficha oficial».
- La consulta externa a CENDOJ sale anonimizada (sin nombres de partes,
  DNI/NIE, correos, teléfonos ni importes).
- Respuesta extractiva determinista (sin Ollama): más segura y reproducible.
  validate_citations() queda lista para validar salida de un LLM futuro:
  las citas que no estén entre las fuentes recuperadas se eliminan/marcan.
Solo stdlib. El texto BOE/manual vive en data/knowledge.sqlite3 (fuera del repo).
"""
import html as html_lib
import http.cookiejar
import re
import sqlite3
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import knowledge

REVIEW_NOTICE = ("Revisión humana obligatoria: borrador de trabajo citado; "
                 "el abogado decide y firma. Nada se envía ni se presenta solo.")
NO_SOURCE_TEXT = ("Sin fuente suficiente en las fuentes recuperadas "
                  "(legislación BOE ingerida, conocimiento interno del despacho "
                  "y jurisprudencia verificada). No respondo de memoria: "
                  "reformula la pregunta o amplía las fuentes.")

NORM_SHORT = {"BOE-A-2015-11430": "ET", "BOE-A-2011-15936": "LRJS"}

# --- Conocimiento interno por despacho (manual de Rafa: adaptador) ----------
# El manual se ingiere como texto fuera del repo (data/knowledge.sqlite3,
# ignorada por git), aislado por firm_id, con cita por página. Nunca se copia
# su texto al repo ni a docs. Ver scripts/ingest_manual.py.

INTERNAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS internal_chunks (
    firm_id TEXT NOT NULL, doc_title TEXT NOT NULL, chunk_key TEXT NOT NULL,
    body TEXT NOT NULL, ingested_at TEXT NOT NULL,
    PRIMARY KEY (firm_id, doc_title, chunk_key)
);
"""


def _ensure_internal(conn: sqlite3.Connection) -> None:
    conn.executescript(INTERNAL_SCHEMA)


def ingest_internal(conn, firm_id: str, doc_title: str, text: str) -> dict:
    """Ingiere texto interno (p. ej. manual) troceado por párrafos, por tenant.

    Idempotente por (firm_id, título): re-ingerir sustituye los fragmentos.
    El texto queda en la BD local ignorada por git, nunca en el repo.
    """
    _ensure_internal(conn)
    chunks = [c.strip() for c in re.split(r"\n\s*\n", text or "") if len(c.strip()) > 40]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute("DELETE FROM internal_chunks WHERE firm_id=? AND doc_title=?",
                 (firm_id, doc_title))
    for i, chunk in enumerate(chunks, 1):
        conn.execute("INSERT INTO internal_chunks VALUES (?,?,?,?,?)",
                     (firm_id, doc_title, f"fragmento {i}", chunk[:4000], now))
    conn.commit()
    return {"doc_title": doc_title, "chunks": len(chunks)}


def ingest_internal_pages(conn, firm_id: str, doc_title: str, pages: list) -> dict:
    """Ingiere un PDF ya extraído página a página; cita = página exacta.

    Idempotente por (firm_id, título). Fragmentos de ~1500 caracteres por
    página para que la cita «página N» sea verificable en el original.
    """
    _ensure_internal(conn)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute("DELETE FROM internal_chunks WHERE firm_id=? AND doc_title=?",
                 (firm_id, doc_title))
    chunks = 0
    for page_no, page_text in enumerate(pages, 1):
        text = re.sub(r"\s+", " ", page_text or "").strip()
        for start in range(0, max(len(text), 1), 1500):
            piece = text[start:start + 1500].strip()
            if len(piece) <= 40:
                continue
            part = start // 1500 + 1
            key = f"página {page_no}" + (f".{part}" if len(text) > 1500 else "")
            conn.execute("INSERT INTO internal_chunks VALUES (?,?,?,?,?)",
                         (firm_id, doc_title, key, piece, now))
            chunks += 1
    conn.commit()
    return {"doc_title": doc_title, "pages": len(pages), "chunks": chunks}


def internal_status(conn, firm_id: str) -> dict:
    _ensure_internal(conn)
    rows = conn.execute(
        "SELECT doc_title, COUNT(*) c FROM internal_chunks WHERE firm_id=?"
        " GROUP BY doc_title", (firm_id,)).fetchall()
    docs = [{"doc_title": r["doc_title"], "chunks": r["c"]} for r in rows]
    return {"ingested": bool(docs), "documents": docs,
            "note": ("Conocimiento interno ingerido para este despacho."
                     if docs else
                     "Manual interno NO ingerido todavía: adaptador listo; "
                     "falta aportar el texto (fuera del repo) y que Rafael "
                     "confirme su vigencia frente a reformas posteriores.")}


def search_internal(conn, firm_id: str, query: str, limit: int = 3) -> list:
    _ensure_internal(conn)
    terms = knowledge.query_terms(query)
    if not terms:
        return []
    scored = []
    for row in conn.execute(
            "SELECT * FROM internal_chunks WHERE firm_id=?", (firm_id,)):
        haystack = knowledge.normalize(row["doc_title"] + "\n" + row["body"])
        matched = [t for t in terms if t in haystack]
        if matched:
            scored.append((len(matched) * 100 + sum(haystack.count(t) for t in matched),
                           dict(row)))
    scored.sort(key=lambda item: -item[0])
    return [{
        "source_type": "interno",
        "citation": f"Conocimiento interno: {row['doc_title']}, {row['chunk_key']}",
        "citation_label": f"interno:{row['doc_title']}#{row['chunk_key']}",
        "title": row["doc_title"], "excerpt": row["body"][:600],
        "source_url": "", "score": score,
    } for score, row in scored[:limit]]


# --- Anonimización de consultas externas -------------------------------------

def anonymize_query(text: str, forbidden_terms=None) -> dict:
    """Quita datos identificables antes de salir a CENDOJ u otra fuente externa."""
    cleaned = text or ""
    removed = []
    for term in forbidden_terms or []:
        if term and len(term.strip()) > 2 and term.strip().lower() in cleaned.lower():
            cleaned = re.sub(re.escape(term.strip()), " ", cleaned, flags=re.I)
            removed.append("nombre de parte")
            # También cada palabra del nombre compuesto (apellidos sueltos).
            for word in term.split():
                if len(word) > 3:
                    cleaned = re.sub(r"\b" + re.escape(word) + r"\b", " ",
                                     cleaned, flags=re.I)
    patterns = [
        (r"\b[\w.+-]+@[\w-]+\.[\w.]+\b", "correo"),
        (r"\b[XYZxyz]?\d{7,8}[A-Za-z]\b", "DNI/NIE"),
        (r"\bES\d{2}(?:[ ]?\d{4}){5}\b", "IBAN"),
        (r"\b(?:\+34[ ]?)?[6789]\d{2}[ ]?\d{3}[ ]?\d{3}\b", "teléfono"),
        (r"\b\d{1,3}(?:\.\d{3})*(?:,\d+)?\s*(?:€|euros?\b)", "importe"),
        (r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", "fecha"),
    ]
    for pattern, label in patterns:
        cleaned, n = re.subn(pattern, " ", cleaned, flags=re.I)
        if n:
            removed.append(label)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ¿?¡!.,;:")
    return {"query": cleaned, "removed": sorted(set(removed))}


# --- Jurisprudencia CENDOJ (Poder Judicial) ----------------------------------

CENDOJ_INDEX = "https://www.poderjudicial.es/search/indexAN.jsp"
CENDOJ_SEARCH = "https://www.poderjudicial.es/search/search.action"
_USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
               "AppleWebKit/605.1.15 Safari/605.1.15")


def verify_judgment(judgment: dict) -> dict:
    """Verificada solo si consta en fuente oficial con ROJ/ECLI, órgano y fecha."""
    url = judgment.get("source_url", "")
    official = url.startswith("https://www.poderjudicial.es/search/AN/openDocument/")
    identified = bool(judgment.get("roj") or judgment.get("ecli"))
    verified = bool(official and identified and judgment.get("court")
                    and judgment.get("date"))
    judgment = dict(judgment)
    judgment["verified"] = verified
    judgment["citable"] = verified
    judgment["verification"] = (
        "Verificada en CENDOJ (Poder Judicial): órgano, fecha y ROJ/ECLI "
        "constan en la ficha oficial enlazada." if verified else
        "NO VERIFICADA: no consta verificada en fuente oficial; no citable "
        "como apoyo.")
    # La firmeza solo se afirma si la fuente la acredita; la ficha no lo hace.
    judgment.setdefault("firmness", "firmeza no acreditada en la ficha oficial")
    return judgment


def parse_cendoj_html(page: str, limit: int = 5) -> list:
    """Parsea resultados CENDOJ (bloques searchresult). Sin red: testeable."""
    results = []
    blocks = re.split(r'class="row searchresult doc"', page)[1:]
    for block in blocks[:limit]:
        title_m = re.search(
            r'data-roj="([^"]*)"[^>]*>([^<]+)</a>', block)
        link_m = re.search(
            r'href="(https://www\.poderjudicial\.es/search/AN/openDocument/[^"]+)"',
            block)
        if not title_m or not link_m:
            continue
        title = html_lib.unescape(title_m.group(2)).strip()
        roj = html_lib.unescape(title_m.group(1)).strip()
        # «STSJ Castilla-La Mancha, a 24 de noviembre de 2026 - ROJ: ...»
        court = re.split(r", a \d", title)[0].strip()
        date_m = re.search(r", a (.+?) - ROJ:", title)
        ecli_m = re.search(r"(ECLI:[A-Z0-9:]+)", block)
        res_m = re.search(r"Resoluci&oacute;n:\s*<b>([^<]+)</b>", block)
        rec_m = re.search(r"Recurso:\s*<b>([^<]+)</b>", block)
        summary_m = re.search(r'class="summary"[^>]*>(.*?)</div>', block, re.S)
        summary = ""
        if summary_m:
            summary = html_lib.unescape(
                re.sub(r"<[^>]+>", " ", summary_m.group(1)))
            summary = re.sub(r"\s+", " ", summary).strip()[:600]
        results.append(verify_judgment({
            "source_type": "jurisprudencia",
            "court": court,
            "date": date_m.group(1).strip() if date_m else "",
            "roj": roj,
            "ecli": ecli_m.group(1) if ecli_m else "",
            "resolution_no": res_m.group(1).strip() if res_m else "",
            "recurso_no": rec_m.group(1).strip() if rec_m else "",
            "summary": summary,
            "source_url": link_m.group(1),
            "source": "CENDOJ (Poder Judicial)",
        }))
    return results


def _fetch_cendoj(anonymized_query: str, limit: int) -> str:
    """Sesión real CENDOJ: portada (cookies) + búsqueda social por texto.

    Verificado 11 dic 2026 desde el m4: sin cookies/referer da 403; con
    sesión de navegador devuelve resultados. Consulta siempre anonimizada.
    """
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar))
    headers = {"User-Agent": _USER_AGENT}
    opener.open(urllib.request.Request(CENDOJ_INDEX, headers=headers), timeout=20).read()
    params = urllib.parse.urlencode({
        "action": "query", "databasematch": "AN", "TEXT": anonymized_query,
        "JURISDICCION": "SOCIAL", "recordsPerPage": str(max(limit, 10)),
        "start": "1", "sort": "IN_FECHARESOLUCION:decreasing",
    })
    request = urllib.request.Request(
        f"{CENDOJ_SEARCH}?{params}",
        headers={**headers, "Referer": CENDOJ_INDEX})
    with opener.open(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="ignore")


def search_jurisprudence(query: str, forbidden_terms=None, limit: int = 5,
                         fetcher=None) -> dict:
    """Busca en CENDOJ con consulta anonimizada. Fallo = estado honesto."""
    anon = anonymize_query(query, forbidden_terms)
    if len(anon["query"]) < 4:
        return {"status": "consulta_vacia_tras_anonimizar", "anonymized_query": anon["query"],
                "removed": anon["removed"], "results": []}
    try:
        page = (fetcher or _fetch_cendoj)(anon["query"], limit)
    except Exception as exc:  # red, 403, timeout: no se inventa nada
        return {"status": "fuente_oficial_no_disponible",
                "detail": f"CENDOJ no respondió ({type(exc).__name__}). "
                          "Sin jurisprudencia verificada en esta consulta.",
                "anonymized_query": anon["query"], "removed": anon["removed"],
                "results": []}
    results = parse_cendoj_html(page, limit=limit)
    return {"status": "ok" if results else "sin_resultados",
            "anonymized_query": anon["query"], "removed": anon["removed"],
            "results": results}


# --- Construcción de la respuesta citada --------------------------------------

def _excerpt_sentences(excerpt: str, query: str, max_chars: int = 520) -> str:
    """Extracto literal del fragmento recuperado (no se parafrasea de memoria)."""
    text = re.sub(r"\s+", " ", excerpt or "").strip()
    if len(text) <= max_chars:
        return text
    terms = knowledge.query_terms(query)
    sentences = re.split(r"(?<=[.;])\s+", text)
    ranked = sorted(sentences,
                    key=lambda s: -sum(t in knowledge.normalize(s) for t in terms))
    chosen, total = [], 0
    for sentence in ranked:
        if total + len(sentence) > max_chars and chosen:
            continue
        chosen.append(sentence)
        total += len(sentence)
        if total >= max_chars:
            break
    return " ".join(chosen)[:max_chars].strip()


def legislation_claim(hit: dict, query: str) -> dict:
    short = NORM_SHORT.get(hit.get("norm_id", ""), hit.get("norm_id", "BOE"))
    article = hit.get("article_key", "")
    label = f"{short}:{article}"
    return {
        "text": _excerpt_sentences(hit.get("excerpt", ""), query),
        "citation_label": label,
        "citation": hit.get("citation", label),
        "source_url": hit.get("source_url", ""),
        "source_type": "legislacion",
    }


def judgment_claim(judgment: dict) -> dict:
    ident = judgment.get("roj") or judgment.get("ecli")
    label = f"sentencia:{ident}"
    text = (f"{judgment.get('court', '')}, {judgment.get('date', '')}"
            + (f", recurso {judgment['recurso_no']}" if judgment.get("recurso_no") else "")
            + f" ({judgment.get('firmness', '')})."
            + (f" Resumen oficial: {judgment['summary']}" if judgment.get("summary") else ""))
    return {"text": text, "citation_label": label,
            "citation": f"{ident} ({judgment.get('ecli', '')})".strip(),
            "source_url": judgment.get("source_url", ""),
            "source_type": "jurisprudencia"}


def validate_citations(text: str, allowed_labels) -> dict:
    """Para salida LLM futura: cita no recuperada = eliminada y marcada."""
    allowed = set(allowed_labels or [])
    invalid = []

    def repl(match):
        label = match.group(1).strip()
        if label in allowed:
            return match.group(0)
        invalid.append(label)
        return "[cita no verificada eliminada]"

    cleaned = re.sub(r"\[([^\]]+)\]", repl, text or "")
    return {"text": cleaned, "invalid_citations": invalid}


def build_answer(question: str, legislation_hits=None, internal_hits=None,
                 judgments=None, confirmed_facts=None,
                 jurisprudence_status: str = "") -> dict:
    """Respuesta extractiva: cada afirmación con cita; sin fuente, rechazo."""
    claims = [legislation_claim(h, question) for h in (legislation_hits or [])]
    for hit in internal_hits or []:
        claims.append({
            "text": _excerpt_sentences(hit.get("excerpt", ""), question),
            "citation_label": hit["citation_label"],
            "citation": hit["citation"] + " (orienta; si discrepa del BOE, manda el BOE)",
            "source_url": hit.get("source_url", ""), "source_type": "interno"})
    verified, unverified = [], []
    for judgment in judgments or []:
        checked = verify_judgment(judgment)
        (verified if checked["citable"] else unverified).append(checked)
    claims.extend(judgment_claim(j) for j in verified)
    claims = [c for c in claims if c["text"].strip()]

    sources = [{"citation_label": c["citation_label"], "citation": c["citation"],
                "source_url": c["source_url"], "source_type": c["source_type"]}
               for c in claims]
    if not claims:
        return {
            "answered": False, "question": question, "text": NO_SOURCE_TEXT,
            "claims": [], "sources": [],
            "confirmed_facts": confirmed_facts or [],
            "unverified_judgments": unverified,
            "jurisprudence_status": jurisprudence_status,
            "review_notice": REVIEW_NOTICE, "method": "extractivo_citado",
        }
    lines = [f"{c['text']} [{c['citation_label']}]" for c in claims]
    # Autovalidación: ninguna cita fuera de las fuentes recuperadas.
    checked = validate_citations("\n".join(lines),
                                 [c["citation_label"] for c in claims])
    return {
        "answered": True, "question": question, "text": checked["text"],
        "claims": claims, "sources": sources,
        "confirmed_facts": confirmed_facts or [],
        "interpretation_note": ("Interpretación = extractos citados de las "
                                "fuentes; los hechos confirmados del expediente "
                                "van separados y no los afirma la IA."),
        "unverified_judgments": unverified,
        "jurisprudence_status": jurisprudence_status,
        "review_notice": REVIEW_NOTICE, "method": "extractivo_citado",
    }


def ask(conn, firm_id: str, question: str, confirmed_facts=None,
        forbidden_terms=None, include_jurisprudence: bool = False,
        jurisprudence_fetcher=None) -> dict:
    """Recupera fuentes y construye la respuesta. Jurisprudencia opt-in."""
    legislation = knowledge.search(conn, question, limit=3)
    internal = search_internal(conn, firm_id, question, limit=2)
    judgments, status = [], "no_solicitada"
    if include_jurisprudence:
        found = search_jurisprudence(question, forbidden_terms,
                                     fetcher=jurisprudence_fetcher)
        judgments, status = found["results"], found["status"]
    answer = build_answer(question, legislation, internal, judgments,
                          confirmed_facts, jurisprudence_status=status)
    answer["internal_status"] = internal_status(conn, firm_id)
    answer["legislation_index"] = knowledge.stats(conn)
    return answer
