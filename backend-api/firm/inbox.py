"""Bandeja asistente: ingesta -> filtro -> propuesta -> firma humana.

Entran mensajes de clientes (email/portal/webhook/import); el asistente
deduplica, vincula a cliente/expediente o crea triaje citado, clasifica
la intención, resume en 3 líneas y propone respuesta + siguiente paso
del procedimiento estándar. Nada se envía solo: la cola «para firmar»
la decide el abogado (firmar/editar/rechazar).
"""
import hashlib
import json
import re
import unicodedata
from datetime import datetime

from . import store, triage as _triage

INTENTS = {
    "consulta_nueva": "Consulta nueva",
    "aporta_documento": "Aporta documento",
    "pregunta_estado": "Pregunta por el estado",
    "urgencia_plazo": "Urgencia / plazo",
    "otro": "Otro",
}
_URGENCY_RANK = {"critica": 0, "alta": 1, "media": 2, "baja": 3}
_NEXT_STEP = {
    "consulta_nueva": "Firmar acuse + petición de documentos; convertir "
                      "triaje en expediente asignado y preparar papeleta "
                      "si procede.",
    "aporta_documento": "Firmar acuse de recepción; equipo revisa el "
                        "documento y actualiza la checklist del expediente.",
    "pregunta_estado": "Firmar respuesta de estado; sin criterio jurídico "
                       "nuevo hasta revisión del expediente.",
    "urgencia_plazo": "Revisión inmediata del abogado: confirmar fecha, "
                      "plazo y actuación (papeleta/demanda) hoy.",
    "otro": "Clasificar a mano y asignar responsable.",
}


def _norm(text):
    text = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def ensure_table(conn):
    conn.execute(
        """CREATE TABLE IF NOT EXISTS inbox_items (
        id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, channel TEXT NOT NULL,
        external_id TEXT DEFAULT '', dedupe_hash TEXT NOT NULL,
        sender_name TEXT DEFAULT '', sender_email TEXT DEFAULT '',
        subject TEXT DEFAULT '', body TEXT NOT NULL, received_at TEXT,
        intent TEXT NOT NULL, urgency TEXT NOT NULL, summary TEXT DEFAULT '',
        proposal_json TEXT DEFAULT '{}', status TEXT DEFAULT 'para_firmar',
        matter_id TEXT, client_party_id TEXT, triage_id TEXT,
        decided_by TEXT, decided_at TEXT, created_at TEXT NOT NULL,
        UNIQUE(firm_id, dedupe_hash))""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_inbox_firm_status "
                 "ON inbox_items(firm_id, status, urgency)")


def classify_intent(subject, body):
    text = _norm(f"{subject} {body}")
    if any(w in text for w in ("urgente", "plazo", "juicio manana",
                                "juicio mañana", "vence", "caducidad",
                                "me han citado")):
        return "urgencia_plazo"
    if any(w in text for w in ("adjunto", "os envio", "te envio", "subo",
                                "aqui tienes", "aquí tienes", "documentacion",
                                "documentación", "nomina adjunta")):
        return "aporta_documento"
    if any(w in text for w in ("como va", "cómo va", "estado de mi",
                                "alguna novedad", "se sabe algo",
                                "cuando es el juicio", "cuándo es el juicio")):
        return "pregunta_estado"
    legal = ("despido", "despedido", "nomina", "salario", "contrato",
             "baja", "empresa", "convenio", "indemnizacion", "acoso",
             "impago", "finiquito")
    if any(w in text for w in legal) or len(body.strip()) >= 80:
        return "consulta_nueva"
    return "otro"


def _row(row):
    if not row:
        return None
    row = dict(row)
    row["proposal"] = json.loads(row.pop("proposal_json") or "{}")
    row["intent_label"] = INTENTS.get(row["intent"], row["intent"])
    return row


def get_item(conn, firm_id, item_id):
    ensure_table(conn)
    return _row(store._one(conn.execute(
        "SELECT * FROM inbox_items WHERE firm_id=? AND id=?",
        (firm_id, item_id))))


def list_items(conn, firm_id, status=None):
    ensure_table(conn)
    rows = store._rows(conn.execute(
        "SELECT * FROM inbox_items WHERE firm_id=?", (firm_id,)))
    items = [_row(r) for r in rows]
    if status:
        items = [i for i in items if i["status"] == status]
    return sorted(items, key=lambda i: (
        0 if i["status"] == "para_firmar" else 1,
        _URGENCY_RANK.get(i["urgency"], 9),
        i.get("received_at") or i["created_at"]))


def digest(conn, firm_id):
    items = list_items(conn, firm_id)
    pending = [i for i in items if i["status"] == "para_firmar"]
    by_intent, by_urgency = {}, {}
    for i in pending:
        by_intent[i["intent"]] = by_intent.get(i["intent"], 0) + 1
        by_urgency[i["urgency"]] = by_urgency.get(i["urgency"], 0) + 1
    return {"date": datetime.now().date().isoformat(),
            "para_firmar": len(pending), "total": len(items),
            "by_intent": by_intent, "by_urgency": by_urgency,
            "top": pending[:10]}


def _find_client(conn, firm_id, email, name):
    parties = store.list_parties(conn, firm_id, "cliente")
    if email:
        for p in parties:
            if (p.get("email") or "").lower() == email.lower():
                return p
    if name:
        for p in parties:
            if _norm(p["name"]) == _norm(name):
                return p
    return None


def _open_matter(conn, firm_id, client_party_id):
    if not client_party_id:
        return None
    for m in store.list_matters(conn, firm_id, client_party_id):
        if m["status"] != "cerrado":
            return m
    return None


def ingest(conn, user, payload, citations_fn=None):
    """Procesa un mensaje entrante. Devuelve (item, duplicado)."""
    ensure_table(conn)
    firm_id = user["firm_id"]
    channel = (payload.get("channel") or "email").strip() or "email"
    body = (payload.get("body") or "").strip()
    subject = (payload.get("subject") or "").strip()
    sender_email = (payload.get("sender_email") or "").strip()
    sender_name = (payload.get("sender_name") or "").strip()
    external_id = (payload.get("external_id") or "").strip()
    dedupe = hashlib.sha256(
        f"{channel}|{external_id or sender_email}|{subject}|{body}"
        .encode()).hexdigest()
    existing = _row(store._one(conn.execute(
        "SELECT * FROM inbox_items WHERE firm_id=? AND dedupe_hash=?",
        (firm_id, dedupe))))
    if existing:
        return existing, True

    intent = classify_intent(subject, body)
    client = _find_client(conn, firm_id, sender_email, sender_name)
    if not client and sender_name:
        client = store.create_party(conn, firm_id, "cliente", sender_name,
                                    email=sender_email)
    client_id = client["id"] if client else None
    matter = None
    if payload.get("matter_id"):
        matter = store.get_matter(conn, firm_id, payload["matter_id"])
    if not matter and intent != "consulta_nueva":
        matter = _open_matter(conn, firm_id, client_id)

    analysis, triage_id = None, None
    if intent in ("consulta_nueva", "urgencia_plazo") and not matter:
        store.ensure_seed_holidays(conn, firm_id)
        data = {"company": payload.get("company") or "",
                "event_date": payload.get("event_date"),
                "available_documents": payload.get("available_documents") or []}
        analysis = _triage.analyze(body, data,
                                   holidays=store.list_holidays(conn, firm_id))
        if citations_fn:
            analysis["legal"] = citations_fn(firm_id, analysis)
        opposing_id = None
        if data["company"].strip():
            opposing_id = store.create_party(
                conn, firm_id, "contraria", data["company"].strip())["id"]
        matter = store.create_matter(
            conn, firm_id, f"Triaje: {analysis['category_label']}",
            analysis["matter_type"], "intake", client_id, opposing_id, None,
            "Mensaje entrante triado por el asistente; pendiente de firma.")
        row = store.create_triage(conn, firm_id, matter["id"], client_id,
                                  user["id"], f"bandeja_{channel}", data,
                                  analysis)
        triage_id = row["id"]
        for doc in analysis["missing_documents"]:
            store.create_document_request(conn, firm_id, matter["id"],
                                          user["id"], doc,
                                          "Pedida en el triaje de entrada")
        from . import drafting as _drafting
        _drafting.generate_for_matter(conn, user, matter["id"])
    elif matter:
        store.add_activity(conn, firm_id, matter["id"], user["id"], "mensaje",
                           f"Mensaje entrante ({INTENTS[intent]})",
                           subject or body[:160])

    urgency = (analysis or {}).get("urgency") or (
        "critica" if intent == "urgencia_plazo" else
        "media" if intent == "consulta_nueva" else "baja")
    first = re.split(r"(?<=[.!?])\s+", body.replace("\n", " "))[0][:180]
    lines = [f"{INTENTS[intent]} de {sender_name or sender_email or 'cliente'}"
             f"{': ' + subject if subject else ''}.",
             first,
             (analysis or {}).get("summary") or
             (f"Vinculado a {matter['reference']} ({matter['status']})."
              if matter else "Sin expediente vinculado todavía.")]
    if analysis:
        reply = analysis["draft_reply"]
    elif intent == "aporta_documento":
        reply = ("Hola, gracias. Hemos recibido su documentación y queda "
                 "incorporada a su expediente. La revisamos y le escribimos "
                 "si falta algo más.")
    elif intent == "pregunta_estado":
        estado = matter["status"] if matter else "en revisión"
        reply = (f"Hola, su expediente está en estado «{estado}». En cuanto "
                 "haya novedad le escribimos por este canal. Si le llega "
                 "alguna comunicación de la empresa o del juzgado, "
                 "reenvíenosla el mismo día.")
    elif intent == "urgencia_plazo":
        reply = ("Hola, lo hemos marcado como urgente y el abogado lo revisa "
                 "hoy. Mientras, no firme nada y reenvíenos cualquier "
                 "documento con fecha que haya recibido.")
    else:
        reply = ("Hola, gracias por su mensaje. Lo revisamos y le "
                 "respondemos por este canal.")
    proposal = {
        "summary_lines": lines, "reply_draft": reply,
        "next_step": _NEXT_STEP[intent], "intent": intent,
        "analysis": analysis, "sent_external": False,
        "notice": "Propuesta del asistente: nada se envía hasta que el "
                  "abogado firme.",
    }
    item_id = store._id()
    now = store._now()
    conn.execute(
        "INSERT INTO inbox_items (id, firm_id, channel, external_id, "
        "dedupe_hash, sender_name, sender_email, subject, body, received_at, "
        "intent, urgency, summary, proposal_json, status, matter_id, "
        "client_party_id, triage_id, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (item_id, firm_id, channel, external_id, dedupe, sender_name,
         sender_email, subject, body, payload.get("received_at") or now,
         intent, urgency, " ".join(lines), json.dumps(proposal,
         ensure_ascii=False), "para_firmar",
         matter["id"] if matter else None, client_id, triage_id, now))
    if matter:
        store.create_task(conn, firm_id, matter["id"], user["id"],
                          f"Firmar propuesta del asistente: {INTENTS[intent]}",
                          lines[2], assignee_role="abogado", source="bandeja")
    store.audit(conn, firm_id, user["id"], "inbox_ingest", "inbox_item",
                item_id, f"{channel}/{intent}/{urgency}")
    return get_item(conn, firm_id, item_id), False


def decide(conn, user, item_id, decision, edited_reply=""):
    item = get_item(conn, user["firm_id"], item_id)
    if not item:
        return None
    if item["status"] != "para_firmar":
        raise ValueError("Ese mensaje ya está decidido.")
    proposal = dict(item["proposal"])
    if edited_reply.strip():
        proposal["reply_draft"] = edited_reply.strip()
        proposal["edited_by"] = user["id"]
    status = {"firmar": "firmado", "rechazar": "rechazado",
              "editar": "para_firmar"}[decision]
    if decision == "firmar":
        proposal["approved_reply"] = proposal["reply_draft"]
        proposal["sent_external"] = False
        if item.get("matter_id"):
            store.create_message(conn, user["firm_id"], item["matter_id"],
                                 user, proposal["approved_reply"],
                                 template_key="asistente_firmado")
            store.add_activity(conn, user["firm_id"], item["matter_id"],
                               user["id"], "asistente",
                               "Respuesta del asistente firmada por el abogado",
                               "Queda en el expediente; envío externo "
                               "pendiente del canal del despacho.")
    conn.execute(
        "UPDATE inbox_items SET status=?, proposal_json=?, decided_by=?, "
        "decided_at=? WHERE firm_id=? AND id=?",
        (status, json.dumps(proposal, ensure_ascii=False),
         user["id"] if decision != "editar" else item.get("decided_by"),
         store._now() if decision != "editar" else item.get("decided_at"),
         user["firm_id"], item_id))
    store.audit(conn, user["firm_id"], user["id"], "inbox_decision",
                "inbox_item", item_id, decision)
    return get_item(conn, user["firm_id"], item_id)


def ingest_noise(conn, user, payload, reasons):
    """Correo/ruido: queda descartable revisable, sin triaje ni expediente."""
    ensure_table(conn)
    firm_id = user["firm_id"]
    body = (payload.get("body") or "").strip()
    subject = (payload.get("subject") or "").strip()
    dedupe = hashlib.sha256(
        f"email|{payload.get('external_id') or payload.get('sender_email')}"
        f"|{subject}|{body}".encode()).hexdigest()
    existing = _row(store._one(conn.execute(
        "SELECT * FROM inbox_items WHERE firm_id=? AND dedupe_hash=?",
        (firm_id, dedupe))))
    if existing:
        return existing, True
    proposal = {"summary_lines": ["No parece consulta de cliente.",
                                  "; ".join(reasons),
                                  "Descartable revisable: no ha pasado "
                                  "a triaje."],
                "reply_draft": "", "next_step": "Revisar y descartar o "
                "recuperar si era una consulta.",
                "intent": "otro", "analysis": None, "sent_external": False,
                "classification": {"is_client_query": False,
                                   "reasons": reasons}}
    item_id, now = store._id(), store._now()
    conn.execute(
        "INSERT INTO inbox_items (id, firm_id, channel, external_id, "
        "dedupe_hash, sender_name, sender_email, subject, body, "
        "received_at, intent, urgency, summary, proposal_json, status, "
        "created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (item_id, firm_id, "email", payload.get("external_id") or "",
         dedupe, payload.get("sender_name") or "",
         payload.get("sender_email") or "", subject, body,
         payload.get("received_at") or now, "otro", "baja",
         " ".join(proposal["summary_lines"]),
         json.dumps(proposal, ensure_ascii=False), "descartable", now))
    store.audit(conn, firm_id, user["id"], "inbox_noise", "inbox_item",
                item_id, "; ".join(reasons)[:160])
    return get_item(conn, firm_id, item_id), False


def restore_noise(conn, user, item_id):
    item = get_item(conn, user["firm_id"], item_id)
    if not item:
        return None
    if item["status"] != "descartable":
        raise ValueError("Solo se recupera lo descartable.")
    proposal = dict(item["proposal"])
    proposal["reply_draft"] = ("Hola, gracias por su mensaje. Lo revisamos "
                               "y le respondemos por este canal.")
    proposal["next_step"] = "Recuperado a mano: clasificar y triar."
    conn.execute("UPDATE inbox_items SET status='para_firmar', "
                 "proposal_json=? WHERE firm_id=? AND id=?",
                 (json.dumps(proposal, ensure_ascii=False),
                  user["firm_id"], item_id))
    store.audit(conn, user["firm_id"], user["id"], "inbox_restore",
                "inbox_item", item_id, "")
    return get_item(conn, user["firm_id"], item_id)



SIMULATED = [
    {"channel": "email", "external_id": "sim-despido-1",
     "sender_name": "Lucía Ficticia", "sender_email": "lucia@ejemplo.invalid",
     "subject": "Me han despedido estando de baja",
     "body": "Hola, me han despedido estando de baja médica. Recibí la "
             "carta de despido disciplinario y además me deben dos meses "
             "de salarios impagados. Cobro 1.800 euros y tengo las nóminas. "
             "¿Qué puedo hacer?",
     "company": "Empresa Ficticia SL"},
    {"channel": "portal", "external_id": "sim-doc-1",
     "sender_name": "Cliente Demo", "sender_email": "cliente@demo.lawlab",
     "subject": "Documentación",
     "body": "Hola, adjunto la documentación que me pedisteis: nóminas y "
             "contrato. Decidme si falta algo más."},
    {"channel": "email", "external_id": "sim-estado-1",
     "sender_name": "Cliente Demo", "sender_email": "cliente@demo.lawlab",
     "subject": "¿Cómo va lo mío?",
     "body": "Hola, ¿cómo va mi caso? ¿Alguna novedad de la empresa?"},
]
