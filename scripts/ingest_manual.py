"""Ingiere un PDF interno (manual del despacho) en data/knowledge.sqlite3.

Uso: backend-api/.venv/bin/python scripts/ingest_manual.py RUTA_PDF [TITULO]
El texto queda SOLO en la BD local ignorada por git, aislado por despacho,
citado por página. Borra el PDF temporal tras ingerir si era una descarga.
"""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend-api"))
from firm import assistant, knowledge  # noqa: E402
from pypdf import PdfReader  # noqa: E402

def main() -> None:
    pdf = Path(sys.argv[1])
    title = sys.argv[2] if len(sys.argv) > 2 else pdf.stem
    firm_db = ROOT / "backend-api" / "data" / "firm.sqlite3"
    firm_id = sqlite3.connect(firm_db).execute(
        "SELECT id FROM firms ORDER BY created_at LIMIT 1").fetchone()[0]
    pages = [(page.extract_text() or "") for page in PdfReader(str(pdf)).pages]
    conn = knowledge.connect()
    print(assistant.ingest_internal_pages(conn, firm_id, title, pages))
    print(assistant.internal_status(conn, firm_id))

if __name__ == "__main__":
    main()
