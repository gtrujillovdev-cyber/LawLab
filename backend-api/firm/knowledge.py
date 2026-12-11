"""Conocimiento jurídico público (BOE) — esqueleto fase 2/3.

Ingesta idempotente por artículos desde el XML consolidado del BOE
(ET BOE-A-2015-11430, LRJS BOE-A-2011-15936) a SQLite local separada
(data/knowledge.sqlite3, ignorada por git: el texto no va al repo).
Búsqueda citada básica por términos: cada resultado lleva norma, artículo,
id BOE y enlace. Sin embeddings ni IA todavía (fase 3). Solo stdlib.
Uso: python -m firm.knowledge sync|search <términos>|stats
"""
import hashlib
import os
import re
import sqlite3
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

NORMS = {
    "BOE-A-2015-11430": "Estatuto de los Trabajadores (ET)",
    "BOE-A-2011-15936": "Ley Reguladora de la Jurisdicción Social (LRJS)",
}
_DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "knowledge.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS knowledge_articles (
    norm_id TEXT NOT NULL, norm_name TEXT NOT NULL, article_key TEXT NOT NULL,
    title TEXT NOT NULL, body TEXT NOT NULL, sha256 TEXT NOT NULL,
    source_url TEXT NOT NULL, ingested_at TEXT NOT NULL,
    PRIMARY KEY (norm_id, article_key)
);
"""


def db_path() -> Path:
    return Path(os.environ.get("LAWLAB_KNOWLEDGE_DB_PATH", str(_DEFAULT_DB)))


def connect(path=None) -> sqlite3.Connection:
    path = Path(path) if path else db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def parse_boe_xml(xml_bytes: bytes, norm_id: str) -> list:
    """XML consolidado BOE -> artículos (p class=articulo abre artículo)."""
    root = ET.fromstring(xml_bytes)
    texto = root.find("texto")
    if texto is None:
        return []
    articles, title, body = [], None, []

    def flush():
        if title:
            key = title.split(".")[0].strip()
            text = "\n".join(body).strip()
            articles.append({
                "norm_id": norm_id, "norm_name": NORMS.get(norm_id, norm_id),
                "article_key": key, "title": title, "body": text,
                "sha256": hashlib.sha256((title + "\n" + text).encode()).hexdigest(),
                "source_url": f"https://www.boe.es/buscar/act.php?id={norm_id}",
            })

    for p in texto.findall("p"):
        text = "".join(p.itertext()).strip()
        if p.attrib.get("class") == "articulo":
            flush()
            title, body = text, []
        elif title is not None and text:
            body.append(text)
    flush()
    return articles


def ingest(conn, articles: list) -> dict:
    """Idempotente: re-ingerir no duplica; actualiza solo si cambia el hash."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    inserted = updated = unchanged = 0
    for art in articles:
        row = conn.execute(
            "SELECT sha256 FROM knowledge_articles WHERE norm_id=? AND article_key=?",
            (art["norm_id"], art["article_key"])).fetchone()
        if row is None:
            conn.execute("INSERT INTO knowledge_articles VALUES (?,?,?,?,?,?,?,?)",
                         (art["norm_id"], art["norm_name"], art["article_key"],
                          art["title"], art["body"], art["sha256"],
                          art["source_url"], now))
            inserted += 1
        elif row["sha256"] != art["sha256"]:
            conn.execute(
                "UPDATE knowledge_articles SET title=?,body=?,sha256=?,ingested_at=?"
                " WHERE norm_id=? AND article_key=?",
                (art["title"], art["body"], art["sha256"], now,
                 art["norm_id"], art["article_key"]))
            updated += 1
        else:
            unchanged += 1
    conn.commit()
    return {"inserted": inserted, "updated": updated, "unchanged": unchanged}


def normalize(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", (text or "").lower())
                   if unicodedata.category(c) != "Mn")


_norm = normalize

_STOPWORDS = {
    "que", "qué", "como", "cuando", "donde", "quien", "cual", "para", "por",
    "con", "sin", "una", "uno", "los", "las", "del", "des", "este", "esta",
    "esto", "hay", "ser", "son", "tiene", "puede", "debe", "segun", "sobre",
    "entre", "desde", "hasta", "articulo", "art", "ley", "norma", "dice",
}


def query_terms(query: str) -> list:
    """Términos de contenido de la consulta (sin stopwords, normalizados)."""
    terms = []
    for term in re.split(r"\W+", normalize(query)):
        if len(term) > 2 and term not in _STOPWORDS and term not in terms:
            terms.append(term)
    return terms


def search(conn, query: str, limit: int = 5) -> list:
    """Búsqueda por términos con cita. Sin fuente no hay resultado inventado.

    Fase 3: puntúa por cobertura de términos (no solo frecuencia) y exige
    coincidencia mínima para no «responder» con artículos tangenciales:
    con 3+ términos de contenido hacen falta al menos 2 en el artículo.
    Si la consulta cita un artículo concreto («art. 56 ET») ese va primero.
    """
    terms = query_terms(query)
    if not terms:
        return []
    article_m = re.search(r"art(?:ículo|iculo|\.)?\s*(\d+)", normalize(query))
    wanted_article = f"articulo {article_m.group(1)}" if article_m else None
    min_matched = 2 if len(terms) >= 3 else 1
    scored = []
    for row in conn.execute("SELECT * FROM knowledge_articles"):
        haystack = normalize(row["title"] + "\n" + row["body"])
        matched = [t for t in terms if t in haystack]
        exact = wanted_article and normalize(row["article_key"]) == wanted_article
        if len(matched) < min_matched and not exact:
            continue
        title_terms = [t for t in terms if t in normalize(row["title"])]
        score = (len(matched) * 100 + len(title_terms) * 50
                 + min(sum(haystack.count(t) for t in matched), 30)
                 + (1000 if exact else 0))
        scored.append((score, dict(row)))
    scored.sort(key=lambda item: -item[0])
    results = []
    for score, row in scored[:limit]:
        results.append({
            "source_type": "legislacion",
            "norm_id": row["norm_id"], "norm_name": row["norm_name"],
            "article_key": row["article_key"],
            "citation": f"{row['norm_name']}, {row['article_key']} ({row['norm_id']})",
            "title": row["title"], "excerpt": row["body"][:900],
            "source_url": row["source_url"], "score": score,
        })
    return results


def fetch_boe_xml(norm_id: str) -> bytes:
    url = f"https://www.boe.es/buscar/xml.php?id={norm_id}"
    request = urllib.request.Request(url, headers={"User-Agent": "LawLab/0.2 (local)"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def sync(norm_ids=None, conn=None) -> dict:
    own = conn is None
    conn = conn or connect()
    try:
        report = {}
        for norm_id in norm_ids or list(NORMS):
            articles = parse_boe_xml(fetch_boe_xml(norm_id), norm_id)
            report[norm_id] = {"articles": len(articles), **ingest(conn, articles)}
        return report
    finally:
        if own:
            conn.close()


def stats(conn=None) -> dict:
    own = conn is None
    conn = conn or connect()
    try:
        return {r["norm_id"]: r["c"] for r in conn.execute(
            "SELECT norm_id, COUNT(*) c FROM knowledge_articles GROUP BY norm_id")}
    finally:
        if own:
            conn.close()


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "stats"
    if command == "sync":
        print(sync())
    elif command == "search":
        for hit in search(connect(), " ".join(sys.argv[2:])):
            print(f"- {hit['citation']}\n  {hit['title']}\n  {hit['source_url']}")
    else:
        print(stats())
