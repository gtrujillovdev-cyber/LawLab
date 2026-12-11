"""Redacción automática de primera instancia laboral.

Desde plantillas limpias del despacho: hechos confirmados o
[PENDIENTE], cálculos solo si hay cálculo confirmado, fundamentos
citados (BOE/manual/jurisprudencia verificada si se aporta), prueba
numerada y suplico. Cola «para leer y dar OK»: aprobar/editar/rechazar
con versionado. Nada se presenta ni se envía solo.
"""
import io
import json
import zipfile
from datetime import date
from xml.sax.saxutils import escape

from . import store

KINDS = {
    "papeleta_conciliacion": "Papeleta de conciliación",
    "demanda_despido": "Demanda por despido",
    "reclamacion_cantidad": "Demanda de reclamación de cantidad",
    "escrito_general": "Escrito de primera instancia",
}
PEND = "[PENDIENTE: {}]"


def ensure_tables(conn):
    conn.execute(
        """CREATE TABLE IF NOT EXISTS drafts (
        id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, matter_id TEXT NOT NULL,
        kind TEXT NOT NULL, title TEXT NOT NULL, status TEXT DEFAULT 'para_ok',
        current_version INTEGER DEFAULT 1, created_by TEXT,
        decided_by TEXT, decided_at TEXT, created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS draft_versions (
        id TEXT PRIMARY KEY, draft_id TEXT NOT NULL, version INTEGER NOT NULL,
        body TEXT NOT NULL, note TEXT DEFAULT '', created_by TEXT,
        created_at TEXT NOT NULL, UNIQUE(draft_id, version))""")


def _eur(value):
    return f"{float(value):,.2f} €".replace(",", "X").replace(".", ",") \
        .replace("X", ".")


def _kinds_for(matter, analysis):
    category = (analysis or {}).get("category") or matter.get("matter_type")
    flags = {f.get("key") for f in (analysis or {}).get("flags", [])}
    if category == "despido":
        kinds = ["papeleta_conciliacion", "demanda_despido"]
        if "salarios_impagados" in flags:
            kinds.append("reclamacion_cantidad")
        return kinds
    if category == "cantidad":
        return ["papeleta_conciliacion", "reclamacion_cantidad"]
    return ["papeleta_conciliacion", "escrito_general"]


def _render(kind, matter, analysis, calc, documents, citations):
    client = matter.get("client_name") or PEND.format("nombre del cliente")
    opposing = matter.get("opposing_name") or PEND.format("empresa demandada")
    facts = (analysis or {}).get("facts") or {}
    flags = (analysis or {}).get("flags") or []
    missing = (analysis or {}).get("missing_documents") or []
    title = KINDS[kind]
    lines = [f"# {title.upper()} — BORRADOR PARA LEER Y DAR OK",
             "", f"Expediente: {matter.get('reference', '')} · "
                 f"Generado: {date.today().isoformat()} · "
                 "Sin presentar: revisión y firma del abogado obligatorias.",
             ""]
    if kind == "papeleta_conciliacion":
        lines += ["**AL SERVICIO DE MEDIACIÓN, ARBITRAJE Y CONCILIACIÓN "
                  f"(SMAC) DE {PEND.format('provincia')}**", ""]
    else:
        lines += ["**AL JUZGADO DE LO SOCIAL DE "
                  f"{PEND.format('ciudad')} QUE POR TURNO DE REPARTO "
                  "CORRESPONDA**", ""]
    lines += [f"D./Dña. {client}, con DNI {PEND.format('DNI')}, domicilio a "
              f"efectos de notificaciones en {PEND.format('domicilio')}, "
              "comparezco y como mejor proceda en Derecho, DIGO:", "",
              f"Que formulo **{title}** contra {opposing}, con CIF "
              f"{PEND.format('CIF')} y domicilio en "
              f"{PEND.format('domicilio de la empresa')}, en base a los "
              "siguientes:", "", "## HECHOS", ""]
    start = facts.get("start_date") or PEND.format("fecha de inicio")
    event = facts.get("event_date") or PEND.format("fecha del hecho/despido")
    salary = facts.get("monthly_salary_proposed")
    lines.append(f"1. Relación laboral: inicio {start} "
                 f"({PEND.format('confirmar antigüedad')}), categoría "
                 f"{PEND.format('categoría profesional')}, salario "
                 + (f"propuesto {_eur(salary)}/mes "
                    f"({PEND.format('confirmar salario regulador')})."
                    if salary else PEND.format("salario regulador") + "."))
    lines.append(f"2. Hecho impugnado: fecha propuesta {event} "
                 f"({PEND.format('confirmar fecha de efectos y recepción')}). "
                 f"Relato del cliente sin confirmar: "
                 f"{PEND.format('resumen de hechos a validar por el abogado')}.")
    if flags:
        lines.append("3. Circunstancias a valorar (banderas de triaje, sin "
                     "confirmar): " + "; ".join(f["label"] for f in flags)
                     + f". {PEND.format('acreditar documentalmente')}.")
    lines.append(f"{len(lines) and ''}Conciliación previa: "
                 f"{PEND.format('fecha y resultado del acto de conciliación')}.")
    lines += ["", "## CÁLCULO", ""]
    if calc:
        result, inputs = calc.get("result") or {}, calc.get("inputs") or {}
        lines.append(f"Cálculo confirmado en el expediente "
                     f"({inputs.get('start_date', '?')} → "
                     f"{inputs.get('end_date', '?')}, salario "
                     f"{_eur(inputs.get('monthly_salary', 0))}/mes):")
        for key, label in (("daily_salary", "Salario diario"),
                           ("unfair_dismissal", "Indemnización improcedente"),
                           ("objective_dismissal", "Indemnización objetivo")):
            if result.get(key) is not None:
                lines.append(f"- {label}: {_eur(result[key])}")
        lines.append(f"- Desglose completo: {PEND.format('revisar desglose y topes')}.")
    else:
        lines.append(PEND.format(
            "cálculo confirmado: sin datos confirmados no se cifra cantidad alguna"))
    lines += ["", "## FUNDAMENTOS DE DERECHO", ""]
    claims = ((analysis or {}).get("legal") or {}).get("claims") or citations or []
    if claims:
        for i, claim in enumerate(claims[:8], 1):
            lines.append(f"{i}. {claim.get('text', '')} "
                         f"[{claim.get('citation', 'sin cita')}]")
    else:
        lines.append(PEND.format(
            "fundamentos citados: sin fuente suficiente recuperada"))
    lines.append(f"{PEND.format('competencia, legitimación y procedimiento LRJS a validar')}.")
    lines += ["", "## PRUEBA QUE SE ACOMPAÑA", ""]
    if documents:
        for i, doc in enumerate(documents, 1):
            lines.append(f"{i}. {doc.get('title') or doc.get('filename') or 'Documento'}")
    else:
        lines.append(f"1. {PEND.format('documentación probatoria')}")
    for doc in missing:
        lines.append(f"- {PEND.format('conseguir: ' + doc)}")
    lines += ["", "## SUPLICO", ""]
    if kind == "demanda_despido":
        amount = (calc or {}).get("result", {}).get("unfair_dismissal")
        lines.append("SUPLICO AL JUZGADO: admita esta demanda y dicte "
                     "sentencia declarando la improcedencia o, en su caso, "
                     "nulidad del despido, condenando a la demandada a "
                     "readmitir o a indemnizar "
                     + (f"con {_eur(amount)}" if amount is not None else
                        PEND.format("importe según cálculo confirmado"))
                     + ", más salarios de tramitación si proceden.")
    elif kind == "reclamacion_cantidad":
        lines.append("SUPLICO AL JUZGADO: condene a la demandada al abono de "
                     + PEND.format("cantidad reclamada desglosada por conceptos")
                     + ", más interés por mora si procede.")
    elif kind == "papeleta_conciliacion":
        lines.append("SOLICITO: se cite a las partes a acto de conciliación "
                     "y se consiga avenimiento sobre lo reclamado: "
                     + PEND.format("pretensión concreta a conciliar") + ".")
    else:
        lines.append("SUPLICO: se estime la pretensión "
                     + PEND.format("pretensión concreta") + ".")
    lines += ["", f"En {PEND.format('ciudad')}, a {date.today().isoformat()}.",
              "", f"Firma: {PEND.format('abogado colegiado')}"]
    return "\n".join(lines)


def _draft_dict(conn, row):
    row = dict(row)
    versions = store._rows(conn.execute(
        "SELECT version, body, note, created_by, created_at FROM "
        "draft_versions WHERE draft_id=? ORDER BY version DESC", (row["id"],)))
    row["versions"] = versions
    row["body"] = versions[0]["body"] if versions else ""
    row["kind_label"] = KINDS.get(row["kind"], row["kind"])
    return row


def generate_for_matter(conn, user, matter_id, citations=None):
    ensure_tables(conn)
    matter = store.get_matter(conn, user["firm_id"], matter_id)
    if not matter:
        return None
    triages = [t for t in store.list_triages(conn, user["firm_id"])
               if t.get("matter_id") == matter_id]
    analysis = triages[0]["analysis"] if triages else None
    if citations and analysis is not None:
        analysis = dict(analysis)
        analysis["legal"] = {"claims": citations}
    calcs = store.list_calculations(conn, matter_id)
    calc = calcs[0] if calcs else None
    documents = store.list_documents(conn, matter_id)
    existing = {r["kind"] for r in store._rows(conn.execute(
        "SELECT kind FROM drafts WHERE firm_id=? AND matter_id=? "
        "AND status='para_ok'", (user["firm_id"], matter_id)))}
    created = []
    for kind in _kinds_for(matter, analysis):
        if kind in existing:
            continue
        body = _render(kind, matter, analysis, calc, documents, citations)
        draft_id, now = store._id(), store._now()
        conn.execute(
            "INSERT INTO drafts (id, firm_id, matter_id, kind, title, status, "
            "current_version, created_by, created_at, updated_at) "
            "VALUES (?,?,?,?,?,'para_ok',1,?,?,?)",
            (draft_id, user["firm_id"], matter_id, kind, KINDS[kind],
             user["id"], now, now))
        conn.execute(
            "INSERT INTO draft_versions (id, draft_id, version, body, note, "
            "created_by, created_at) VALUES (?,?,1,?,?,?,?)",
            (store._id(), draft_id, body, "Generado por el asistente",
             user["id"], now))
        store.audit(conn, user["firm_id"], user["id"], "draft_generate",
                    "draft", draft_id, kind)
        created.append(get_draft(conn, user["firm_id"], draft_id))
    if created:
        store.add_activity(conn, user["firm_id"], matter_id, user["id"],
                           "redaccion",
                           f"{len(created)} escrito(s) de primera instancia "
                           "para leer y dar OK",
                           ", ".join(d["kind_label"] for d in created))
        store.create_task(conn, user["firm_id"], matter_id, user["id"],
                          "Leer y dar OK a los escritos generados",
                          "Aprobar/editar/rechazar; nada se presenta solo.",
                          assignee_role="abogado", source="redaccion")
    return created


def list_drafts(conn, firm_id, matter_id=None, status=None):
    ensure_tables(conn)
    sql, args = "SELECT * FROM drafts WHERE firm_id=?", [firm_id]
    if matter_id:
        sql += " AND matter_id=?"; args.append(matter_id)
    if status:
        sql += " AND status=?"; args.append(status)
    rows = store._rows(conn.execute(
        sql + " ORDER BY CASE status WHEN 'para_ok' THEN 0 ELSE 1 END, "
              "created_at DESC", args))
    return [_draft_dict(conn, r) for r in rows]


def get_draft(conn, firm_id, draft_id):
    ensure_tables(conn)
    row = store._one(conn.execute(
        "SELECT * FROM drafts WHERE firm_id=? AND id=?", (firm_id, draft_id)))
    return _draft_dict(conn, row) if row else None


def decide(conn, user, draft_id, decision, edited_body=""):
    draft = get_draft(conn, user["firm_id"], draft_id)
    if not draft:
        return None
    if draft["status"] != "para_ok":
        raise ValueError("Ese escrito ya está decidido.")
    now = store._now()
    if decision == "editar":
        if not edited_body.strip():
            raise ValueError("Edición vacía.")
        version = draft["current_version"] + 1
        conn.execute(
            "INSERT INTO draft_versions (id, draft_id, version, body, note, "
            "created_by, created_at) VALUES (?,?,?,?,?,?,?)",
            (store._id(), draft_id, version, edited_body.strip(),
             "Editado en revisión", user["id"], now))
        conn.execute("UPDATE drafts SET current_version=?, updated_at=? "
                     "WHERE id=?", (version, now, draft_id))
    else:
        if edited_body.strip() and edited_body.strip() != draft["body"]:
            version = draft["current_version"] + 1
            conn.execute(
                "INSERT INTO draft_versions (id, draft_id, version, body, "
                "note, created_by, created_at) VALUES (?,?,?,?,?,?,?)",
                (store._id(), draft_id, version, edited_body.strip(),
                 "Editado al decidir", user["id"], now))
            conn.execute("UPDATE drafts SET current_version=? WHERE id=?",
                         (version, draft_id))
        status = "aprobado" if decision == "aprobar" else "rechazado"
        conn.execute("UPDATE drafts SET status=?, decided_by=?, "
                     "decided_at=?, updated_at=? WHERE id=?",
                     (status, user["id"], now, now, draft_id))
        if decision == "aprobar":
            store.add_activity(conn, user["firm_id"], draft["matter_id"],
                               user["id"], "redaccion",
                               f"Escrito aprobado: {draft['kind_label']}",
                               "OK del abogado; presentación externa "
                               "pendiente, nada enviado solo.")
    store.audit(conn, user["firm_id"], user["id"], "draft_decision",
                "draft", draft_id, decision)
    return get_draft(conn, user["firm_id"], draft_id)


def export_docx(body):
    paragraphs = "".join(
        f"<w:p><w:r><w:t xml:space=\"preserve\">{escape(line)}</w:t></w:r></w:p>"
        for line in body.splitlines())
    document = ('<?xml version="1.0" encoding="UTF-8"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/'
                f'wordprocessingml/2006/main"><w:body>{paragraphs}</w:body>'
                '</w:document>')
    types = ('<?xml version="1.0" encoding="UTF-8"?>'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
             'content-types"><Default Extension="rels" ContentType='
             '"application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/word/document.xml" ContentType='
             '"application/vnd.openxmlformats-officedocument.wordprocessingml'
             '.document.main+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships"><Relationship Id="rId1" Type='
            '"http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", document)
    return buf.getvalue()


def export_pdf(body):
    lines = []
    for raw in body.splitlines():
        text = raw.replace("#", "").replace("*", "")
        while len(text) > 95:
            lines.append(text[:95]); text = text[95:]
        lines.append(text)
    pages = [lines[i:i + 48] for i in range(0, max(len(lines), 1), 48)]
    objects, offsets = [], []

    def add(content):
        objects.append(content if isinstance(content, bytes)
                       else content.encode("latin-1", "replace"))
        return len(objects)

    font_id = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids = []
    for page in pages:
        stream = ["BT /F1 10 Tf 50 800 Td 14 TL"]
        for line in page:
            safe = line.replace("\\", "\\\\").replace("(", "\\(") \
                       .replace(")", "\\)")
            stream.append(f"({safe}) Tj T*")
        stream.append("ET")
        data = "\n".join(stream).encode("latin-1", "replace")
        content_id = add(b"<< /Length " + str(len(data)).encode() +
                         b" >>\nstream\n" + data + b"\nendstream")
        page_ids.append((content_id, None))
    pages_placeholder = len(objects) + len(page_ids) + 1
    real_page_ids = []
    for content_id, _ in page_ids:
        real_page_ids.append(add(
            f"<< /Type /Page /Parent {pages_placeholder} 0 R "
            f"/MediaBox [0 0 595 842] /Contents {content_id} 0 R "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>"))
    pages_id = add(f"<< /Type /Pages /Kids "
                   f"[{' '.join(f'{i} 0 R' for i in real_page_ids)}] "
                   f"/Count {len(real_page_ids)} >>")
    catalog_id = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>")
    out = bytearray(b"%PDF-1.4\n")
    for i, content in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + content + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>"
            f"\nstartxref\n{xref}\n%%EOF").encode()
    return bytes(out)
