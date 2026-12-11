"""WhatsApp oficial (Meta Cloud API): conversación y autocompletado.

Simulación completa sin número ni credenciales: el webhook entrante y el
simulador local crean conversación por cliente/expediente, triaje citado
(vía inbox), checklist documental por materia y respuestas en borrador
para la cola «para firmar». El adaptador de envío está desactivado sin
configuración y, aun configurado, nunca envía sin OK humano registrado.

Automatización permitida (con reglas y límites): acuse de recibo, estado
del expediente y petición/recordatorio de documentos. Nunca consejo
jurídico, escritos ni plazos confirmados sin aprobación del abogado.
"""
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone

from . import inbox as _inbox
from . import privacy as _privacy
from . import welcome as _welcome
from . import store, triage as _triage

STATES = ("nuevo", "triaje", "esperando_documentos", "en_revision_abogado",
          "respuesta_aprobada", "cerrado")
STATE_LABELS = {
    "nuevo": "Nuevo", "triaje": "Triaje",
    "esperando_documentos": "Esperando documentos",
    "en_revision_abogado": "En revisión del abogado",
    "respuesta_aprobada": "Respuesta aprobada", "cerrado": "Cerrado",
}
# Plantillas fuera de la ventana de 24 h: catálogo de diseño, sin enviar.
# En producción se dan de alta y aprueba Meta antes de poder usarlas.
TEMPLATES = [
    {"key": "acuse_consulta", "category": "utility",
     "body": "Hola {{1}}, gracias por escribir a {{2}}. Hemos recibido su "
             "consulta y la revisamos. Si le llega algún documento con "
             "fecha, reenvíenoslo por aquí el mismo día."},
    {"key": "peticion_documento", "category": "utility",
     "body": "Hola {{1}}, para seguir con su caso necesitamos: {{2}}. "
             "Puede adjuntarlo por este chat. Gracias."},
    {"key": "recordatorio_documento", "category": "utility",
     "body": "Hola {{1}}, seguimos pendientes de: {{2}}. Si tiene alguna "
             "duda para conseguirlo, díganoslo por aquí."},
    {"key": "estado_expediente", "category": "utility",
     "body": "Hola {{1}}, su expediente está en estado: {{2}}. En cuanto "
             "haya novedad le escribimos."},
    {"key": "cita_confirmada", "category": "utility",
     "body": "Hola {{1}}, le confirmamos cita el {{2}} en {{3}}."},
]
AUTOMATABLE = ("acuse", "estado", "documentos", "recordatorio")
OPT_OUT_WORDS = ("baja", "stop", "no quiero mensajes", "dejad de escribir",
                 "borrad mi numero")


def _is_opt_out(body):
    norm = _inbox._norm(body).strip(" .!¡")
    return norm in ("baja", "stop") or any(
        w in norm for w in OPT_OUT_WORDS[2:])
OPT_IN_TEXT = ("Acepto que el despacho me escriba por WhatsApp sobre mi "
               "consulta y me pida documentación por este canal.")


def ensure_tables(conn):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS wa_conversations (
        id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, matter_id TEXT,
        client_party_id TEXT, wa_id_hash TEXT NOT NULL,
        wa_id_masked TEXT DEFAULT '', display_name TEXT DEFAULT '',
        state TEXT NOT NULL DEFAULT 'nuevo', category TEXT DEFAULT 'otro',
        opt_in INTEGER NOT NULL DEFAULT 0, opt_in_at TEXT,
        opted_out INTEGER NOT NULL DEFAULT 0, opted_out_at TEXT,
        automation TEXT NOT NULL DEFAULT 'asistido',
        last_inbound_at TEXT, window_expires_at TEXT,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        UNIQUE(firm_id, wa_id_hash));
    CREATE TABLE IF NOT EXISTS wa_messages (
        id TEXT PRIMARY KEY, firm_id TEXT NOT NULL,
        conversation_id TEXT NOT NULL, direction TEXT NOT NULL,
        kind TEXT NOT NULL DEFAULT 'text', body TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'recibido', template_key TEXT DEFAULT '',
        automation_kind TEXT DEFAULT '', external_id TEXT DEFAULT '',
        media_json TEXT DEFAULT '{}', decided_by TEXT, decided_at TEXT,
        created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS wa_checklist (
        id TEXT PRIMARY KEY, firm_id TEXT NOT NULL,
        conversation_id TEXT NOT NULL, matter_id TEXT,
        title TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pendiente',
        document_id TEXT, proposed_json TEXT DEFAULT '{}',
        confirmed_json TEXT DEFAULT '{}', reminder_count INTEGER DEFAULT 0,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_wa_conv_firm
        ON wa_conversations(firm_id, state);
    CREATE INDEX IF NOT EXISTS idx_wa_msg_conv
        ON wa_messages(conversation_id, created_at);
    CREATE INDEX IF NOT EXISTS idx_wa_check_conv
        ON wa_checklist(conversation_id, status);
    """)


def _now_dt():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse_dt(value):
    if not value:
        return None
    try:
        if str(value).isdigit():
            return datetime.fromtimestamp(int(value), timezone.utc)
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, OverflowError):
        return None


def mask_wa_id(wa_id):
    digits = re.sub(r"\D", "", wa_id or "")
    return f"+{digits[:2]} *** *** {digits[-2:]}" if len(digits) > 4 \
        else "***"


def window_status(conv, now=None):
    """Ventana de servicio 24 h desde el último mensaje del cliente."""
    now = now or _now_dt()
    expires = _parse_dt(conv.get("window_expires_at"))
    open_ = bool(expires and expires > now)
    return {"open": open_,
            "expires_at": conv.get("window_expires_at"),
            "requires_template": not open_,
            "notice": ("Dentro de la ventana de 24 h: se puede responder "
                       "con texto libre aprobado." if open_ else
                       "Fuera de la ventana de 24 h: solo plantilla "
                       "aprobada por Meta.")}


def _conv_row(conn, row, now=None):
    if not row:
        return None
    conv = dict(row)
    conv["opt_in"] = bool(conv["opt_in"]); conv["opted_out"] = bool(conv["opted_out"])
    conv["state_label"] = STATE_LABELS.get(conv["state"], conv["state"])
    conv["window"] = window_status(conv, now)
    conv["messages"] = []
    for m in store._rows(conn.execute(
            "SELECT * FROM wa_messages WHERE conversation_id=? "
            "ORDER BY created_at", (conv["id"],))):
        m["media"] = json.loads(m.pop("media_json") or "{}")
        m["sent_external"] = False
        conv["messages"].append(m)
    conv["checklist"] = []
    for c in store._rows(conn.execute(
            "SELECT * FROM wa_checklist WHERE conversation_id=? "
            "ORDER BY created_at", (conv["id"],))):
        c["proposed"] = json.loads(c.pop("proposed_json") or "{}")
        c["confirmed"] = json.loads(c.pop("confirmed_json") or "{}")
        conv["checklist"].append(c)
    done = sum(1 for c in conv["checklist"] if c["status"] == "recibido")
    conv["checklist_progress"] = {
        "received": done, "total": len(conv["checklist"]),
        "pending": [c["title"] for c in conv["checklist"]
                    if c["status"] == "pendiente"]}
    conv["templates"] = TEMPLATES
    return conv


def get_conversation(conn, firm_id, conv_id, now=None):
    ensure_tables(conn)
    return _conv_row(conn, store._one(conn.execute(
        "SELECT * FROM wa_conversations WHERE firm_id=? AND id=?",
        (firm_id, conv_id))), now)


def list_conversations(conn, firm_id, state=None, now=None):
    ensure_tables(conn)
    rows = store._rows(conn.execute(
        "SELECT * FROM wa_conversations WHERE firm_id=? "
        "ORDER BY updated_at DESC", (firm_id,)))
    convs = [_conv_row(conn, r, now) for r in rows]
    return [c for c in convs if not state or c["state"] == state]


def _set_state(conn, conv, state):
    conn.execute("UPDATE wa_conversations SET state=?, updated_at=? "
                 "WHERE id=?", (state, store._now(), conv["id"]))
    conv["state"] = state


def _add_message(conn, conv, direction, body, kind="text",
                 status="recibido", template_key="", automation_kind="",
                 external_id="", media=None):
    msg_id, now = store._id(), store._now()
    conn.execute(
        "INSERT INTO wa_messages (id,firm_id,conversation_id,direction,"
        "kind,body,status,template_key,automation_kind,external_id,"
        "media_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (msg_id, conv["firm_id"], conv["id"], direction, kind, body,
         status, template_key, automation_kind, external_id,
         json.dumps(media or {}, ensure_ascii=False), now))
    return msg_id


def _draft_reply(conn, conv, body, automation_kind="acuse",
                 template_key=""):
    """Respuesta en borrador: nunca se envía sin OK humano."""
    if automation_kind not in AUTOMATABLE:
        automation_kind = ""
    return _add_message(conn, conv, "out", body, status="borrador",
                        template_key=template_key,
                        automation_kind=automation_kind)


def _next_pending(conn, conv_id):
    return store._one(conn.execute(
        "SELECT * FROM wa_checklist WHERE conversation_id=? "
        "AND status='pendiente' ORDER BY created_at LIMIT 1", (conv_id,)))


def _request_next_document(conn, conv):
    nxt = _next_pending(conn, conv["id"])
    if not nxt:
        _set_state(conn, conv, "en_revision_abogado")
        _draft_reply(conn, conv,
                     "Gracias, ya tenemos la documentación inicial. El "
                     "abogado revisa su caso y le escribimos con los "
                     "siguientes pasos.", "estado", "estado_expediente")
        return None
    _set_state(conn, conv, "esperando_documentos")
    _draft_reply(conn, conv,
                 f"Para seguir necesitamos: {nxt['title']}. "
                 "Puede adjuntarlo por este chat, en foto o PDF.",
                 "documentos", "peticion_documento")
    return nxt


def _ensure_checklist(conn, conv, category, analysis=None):
    existing = store._one(conn.execute(
        "SELECT COUNT(*) AS n FROM wa_checklist WHERE conversation_id=?",
        (conv["id"],)))
    if existing and existing["n"]:
        return
    titles = (analysis or {}).get("missing_documents") or \
        _triage.DOCUMENTS.get(category, _triage.DOCUMENTS["otro"])
    now = store._now()
    for title in titles:
        conn.execute(
            "INSERT INTO wa_checklist (id,firm_id,conversation_id,"
            "matter_id,title,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
            (store._id(), conv["firm_id"], conv["id"], conv.get("matter_id"),
             title, now, now))


def start_or_update(conn, user, payload, citations_fn=None, now=None):
    """Mensaje entrante WhatsApp -> conversación + triaje + checklist.

    payload: wa_id, display_name, body, external_id, received_at,
    opt_in (bool), company/event_date opcionales.
    """
    ensure_tables(conn)
    firm_id = user["firm_id"]
    wa_id = re.sub(r"\D", "", str(payload.get("wa_id") or ""))
    body = (payload.get("body") or "").strip()
    if not wa_id or not body:
        raise ValueError("Faltan número WhatsApp o mensaje.")
    now = now or _parse_dt(payload.get("received_at")) or _now_dt()
    wa_hash = hashlib.sha256(f"{firm_id}|{wa_id}".encode()).hexdigest()
    conv = store._one(conn.execute(
        "SELECT * FROM wa_conversations WHERE firm_id=? AND wa_id_hash=?",
        (firm_id, wa_hash)))
    created = conv is None
    if created:
        conv = {"id": store._id(), "firm_id": firm_id, "matter_id": None,
                "client_party_id": None, "wa_id_hash": wa_hash,
                "wa_id_masked": mask_wa_id(wa_id),
                "display_name": payload.get("display_name") or "",
                "state": "nuevo", "category": "otro",
                "opt_in": 1 if payload.get("opt_in") else 0,
                "opted_out": 0, "automation": "asistido"}
        conn.execute(
            "INSERT INTO wa_conversations (id,firm_id,wa_id_hash,"
            "wa_id_masked,display_name,state,opt_in,opt_in_at,"
            "last_inbound_at,window_expires_at,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (conv["id"], firm_id, wa_hash, conv["wa_id_masked"],
             conv["display_name"], "nuevo", conv["opt_in"],
             _iso(now) if conv["opt_in"] else None, _iso(now),
             _iso(now + timedelta(hours=24)), store._now(), store._now()))
    else:
        conv = dict(conv)
        conn.execute(
            "UPDATE wa_conversations SET last_inbound_at=?, "
            "window_expires_at=?, display_name=?, updated_at=? WHERE id=?",
            (_iso(now), _iso(now + timedelta(hours=24)),
             payload.get("display_name") or conv["display_name"],
             store._now(), conv["id"]))
        if payload.get("opt_in") and not conv["opted_out"]:
            conn.execute("UPDATE wa_conversations SET opt_in=1, "
                         "opt_in_at=COALESCE(opt_in_at,?) WHERE id=?",
                         (_iso(now), conv["id"]))
            conv["opt_in"] = 1
    _add_message(conn, conv, "in", body,
                 external_id=payload.get("external_id") or "")

    norm = _inbox._norm(body)
    if _is_opt_out(body):
        conn.execute("UPDATE wa_conversations SET opted_out=1, "
                     "opted_out_at=?, opt_in=0 WHERE id=?",
                     (_iso(now), conv["id"]))
        _set_state(conn, conv, "cerrado")
        _draft_reply(conn, conv,
                     "Entendido, no le escribiremos más por WhatsApp. "
                     "Si necesita algo, puede llamarnos al despacho.",
                     "acuse")
        if conv.get("client_party_id"):
            _privacy.record_consent(conn, user, conv["client_party_id"],
                                    "whatsapp", "withdrawn", "whatsapp_baja",
                                    sync_whatsapp=False)
        store.audit(conn, firm_id, user["id"], "whatsapp_opt_out",
                    "wa_conversation", conv["id"], "")
        return get_conversation(conn, firm_id, conv["id"]), created
    if conv.get("opted_out"):
        store.audit(conn, firm_id, user["id"], "whatsapp_blocked_opt_out",
                    "wa_conversation", conv["id"], "")
        return get_conversation(conn, firm_id, conv["id"]), created

    accepted = norm.strip() in ("acepto", "aceptar", "si acepto", "sí acepto")
    if accepted and not conv.get("opted_out"):
        conn.execute("UPDATE wa_conversations SET opt_in=1, opt_in_at=? WHERE id=?",
                     (_iso(now), conv["id"])); conv["opt_in"] = 1
        _welcome.record(conn, user, "whatsapp", conv.get("client_party_id"),
                        contact=wa_id, proof="whatsapp_acepto",
                        firm_name=user.get("firm_name") or "el despacho")
        if conv.get("matter_id"):
            _draft_reply(conn, conv, "Gracias, autorización registrada. Seguimos con su consulta.", "acuse")
            return get_conversation(conn, firm_id, conv["id"]), created
        prev = store._rows(conn.execute(
            "SELECT body FROM wa_messages WHERE conversation_id=? AND direction='in' "
            "ORDER BY created_at DESC", (conv["id"],)))
        body = next((m["body"] for m in prev if _inbox._norm(m["body"]).strip()
                     not in ("acepto", "aceptar", "si acepto", "sí acepto")), body)
        if body.strip().lower() in ("acepto", "aceptar"):
            _draft_reply(conn, conv, "Gracias, autorización registrada. Ahora cuéntenos qué ha pasado.", "acuse")
            return get_conversation(conn, firm_id, conv["id"]), created
    if not conv.get("opt_in"):
        _set_state(conn, conv, "nuevo")
        _draft_reply(conn, conv, _welcome.welcome_text(
            user.get("firm_name") or "el despacho", "whatsapp"), "acuse", "bienvenida_consentimiento")
        store.audit(conn, firm_id, user["id"], "whatsapp_welcome_consent_pending",
                    "wa_conversation", conv["id"], _welcome.VERSION)
        return get_conversation(conn, firm_id, conv["id"]), created
    if created or not conv.get("matter_id"):
        _set_state(conn, conv, "triaje")
        item, _dup = _inbox.ingest(conn, user, {
            "channel": "whatsapp",
            "external_id": payload.get("external_id") or conv["id"],
            "sender_name": conv["display_name"], "subject": "WhatsApp",
            "body": body, "company": payload.get("company") or "",
            "event_date": payload.get("event_date"),
            "received_at": _iso(now)}, citations_fn=citations_fn)
        analysis = (item.get("proposal") or {}).get("analysis") or {}
        conv["matter_id"] = item.get("matter_id")
        conv["client_party_id"] = item.get("client_party_id")
        conv["category"] = analysis.get("category") or "otro"
        conn.execute(
            "UPDATE wa_conversations SET matter_id=?, client_party_id=?, "
            "category=? WHERE id=?",
            (conv["matter_id"], conv["client_party_id"], conv["category"],
             conv["id"]))
        if conv["client_party_id"] and payload.get("opt_in"):
            _privacy.record_consent(conn, user, conv["client_party_id"],
                                    "whatsapp", "granted", "whatsapp_opt_in",
                                    sync_whatsapp=False)
        if conv["client_party_id"]:
            store._one(conn.execute(
                "UPDATE parties SET phone=? WHERE firm_id=? AND id=? "
                "AND (phone='' OR phone IS NULL)",
                (conv["wa_id_masked"], firm_id, conv["client_party_id"])))
        _ensure_checklist(conn, conv, conv["category"], analysis)
        _draft_reply(conn, conv,
                     "Hola, gracias por escribirnos. Hemos recibido su "
                     "consulta y la estamos revisando. Para avanzar le "
                     "pediremos la documentación por este chat, paso a "
                     "paso. Si le llega algún documento con fecha, "
                     "reenvíenoslo el mismo día y no firme nada sin "
                     "consultarnos. " + _privacy.NOTICE_TEXT,
                     "acuse", "acuse_consulta")
        _request_next_document(conn, conv)
    else:
        _draft_reply(conn, conv,
                     "Gracias, lo añadimos a su expediente y lo revisamos. "
                     "Si es un documento, adjúntelo por este chat.",
                     "acuse", "acuse_consulta")
    store.audit(conn, firm_id, user["id"], "whatsapp_inbound",
                "wa_conversation", conv["id"], conv["state"])
    return get_conversation(conn, firm_id, conv["id"]), created


def extract_proposed(filename, text):
    """Datos propuestos desde adjunto/texto: nunca se confirman solos."""
    blob = f"{filename or ''} {text or ''}"
    proposed = {}
    m = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})", blob)
    if m:
        y = int(m.group(3)); y += 2000 if y < 100 else 0
        proposed["fecha_documento"] = f"{y:04d}-{int(m.group(2)):02d}-" \
                                      f"{int(m.group(1)):02d}"
    m = re.search(r"(\d{1,3}(?:\.\d{3})*(?:,\d{2})?)\s*(?:€|euros)",
                  blob, re.I)
    if m:
        proposed["importe_eur"] = m.group(1)
    m = re.search(r"empresa[:\s]+([A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑ .,&-]{2,60})", blob)
    if m:
        proposed["empresa"] = m.group(1).strip(" .")
    return proposed


def receive_attachment(conn, user, conv_id, payload, now=None):
    """Adjunto simulado/webhook: metadatos, hash, versión y checklist."""
    conv = get_conversation(conn, user["firm_id"], conv_id, now)
    if not conv:
        return None
    if conv["opted_out"]:
        raise ValueError("El cliente pidió la baja de WhatsApp.")
    filename = (payload.get("filename") or "adjunto.pdf").strip()
    content_type = payload.get("content_type") or "application/pdf"
    text = payload.get("text") or ""
    raw = payload.get("content_bytes")
    if raw is None:
        raw = f"SIMULADO:{filename}:{text}".encode()
    sha = hashlib.sha256(raw).hexdigest()
    title = payload.get("checklist_title") or ""
    item = None
    for c in conv["checklist"]:
        if c["status"] == "pendiente" and (
                not title or _inbox._norm(title) in _inbox._norm(c["title"])
                or _inbox._norm(c["title"]) in _inbox._norm(title)):
            item = c
            break
    doc = store.create_document(
        conn, user["firm_id"], conv["matter_id"], user["id"],
        item["title"] if item else filename, kind="whatsapp",
        filename=filename, content_text=text, visibility="cliente",
        content_bytes=raw, content_type=content_type)
    proposed = extract_proposed(filename, text)
    _add_message(conn, conv, "in", f"Adjunto: {filename}", kind="document",
                 external_id=payload.get("external_id") or "",
                 media={"filename": filename, "content_type": content_type,
                        "sha256": sha, "size_bytes": len(raw),
                        "document_id": doc["id"], "simulated": True})
    if item:
        conn.execute(
            "UPDATE wa_checklist SET status='recibido', document_id=?, "
            "proposed_json=?, updated_at=? WHERE id=?",
            (doc["id"], json.dumps(proposed, ensure_ascii=False),
             store._now(), item["id"]))
        for req in store.list_document_requests(
                conn, user["firm_id"], conv["matter_id"], only_pending=True):
            if _inbox._norm(req["title"]) == _inbox._norm(item["title"]):
                store.fulfill_document_request(
                    conn, user["firm_id"], conv["matter_id"], req["id"],
                    doc["id"])
    _draft_reply(conn, conv,
                 f"Recibido: {item['title'] if item else filename}. "
                 "Queda incorporado a su expediente.", "documentos")
    _request_next_document(conn, conv)
    store.audit(conn, user["firm_id"], user["id"], "whatsapp_attachment",
                "wa_conversation", conv_id, filename[:120])
    return get_conversation(conn, user["firm_id"], conv_id, now)


def confirm_checklist_data(conn, user, conv_id, checklist_id, fields):
    """Confirmación humana: solo entonces el dato entra en el expediente."""
    conv = get_conversation(conn, user["firm_id"], conv_id)
    if not conv:
        return None
    item = next((c for c in conv["checklist"] if c["id"] == checklist_id),
                None)
    if not item:
        raise ValueError("Documento de checklist no encontrado.")
    confirmed = {k: v for k, v in (fields or {}).items()
                 if str(v).strip()}
    if not confirmed:
        raise ValueError("Sin campos confirmados.")
    conn.execute(
        "UPDATE wa_checklist SET confirmed_json=?, updated_at=? WHERE id=?",
        (json.dumps(confirmed, ensure_ascii=False), store._now(),
         checklist_id))
    if conv.get("matter_id"):
        store.add_activity(
            conn, user["firm_id"], conv["matter_id"], user["id"],
            "whatsapp", f"Datos confirmados: {item['title']}",
            "; ".join(f"{k}: {v}" for k, v in confirmed.items()))
    store.audit(conn, user["firm_id"], user["id"],
                "whatsapp_confirm_data", "wa_checklist", checklist_id,
                ",".join(confirmed))
    return get_conversation(conn, user["firm_id"], conv_id)


def propose_reminder(conn, user, conv_id):
    conv = get_conversation(conn, user["firm_id"], conv_id)
    if not conv:
        return None
    if conv["opted_out"] or not conv["opt_in"] or (
            conv.get("client_party_id") and not _privacy.can_send(
                conn, user["firm_id"], conv["client_party_id"], "whatsapp")):
        raise ValueError("Sin opt-in vigente: no se propone recordatorio.")
    nxt = _next_pending(conn, conv_id)
    if not nxt:
        raise ValueError("Checklist completa: nada que recordar.")
    if nxt["reminder_count"] >= 3:
        raise ValueError("Límite de recordatorios alcanzado (3).")
    conn.execute("UPDATE wa_checklist SET reminder_count="
                 "reminder_count+1, updated_at=? WHERE id=?",
                 (store._now(), nxt["id"]))
    _draft_reply(conn, conv,
                 f"Seguimos pendientes de: {nxt['title']}. Puede "
                 "adjuntarlo por este chat cuando lo tenga.",
                 "recordatorio", "recordatorio_documento")
    store.audit(conn, user["firm_id"], user["id"], "whatsapp_reminder",
                "wa_conversation", conv_id, nxt["title"][:120])
    return get_conversation(conn, user["firm_id"], conv_id)


def decide_reply(conn, user, conv_id, message_id, decision,
                 edited_body=""):
    """Aprobar/editar/rechazar borrador. Aprobar NO envía: simula envío."""
    conv = get_conversation(conn, user["firm_id"], conv_id)
    if not conv:
        return None
    msg = next((m for m in conv["messages"] if m["id"] == message_id),
               None)
    if not msg or msg["direction"] != "out" or msg["status"] != "borrador":
        raise ValueError("Borrador no encontrado o ya decidido.")
    if decision == "editar":
        if not edited_body.strip():
            raise ValueError("Edición vacía.")
        conn.execute("UPDATE wa_messages SET body=? WHERE id=?",
                     (edited_body.strip(), message_id))
    elif decision in ("aprobar", "rechazar"):
        if decision == "aprobar" and (conv["opted_out"] or (
                conv.get("client_party_id") and not _privacy.can_send(
                    conn, user["firm_id"], conv["client_party_id"],
                    "whatsapp"))):
            raise ValueError("Cliente dado de baja: no se aprueba envío.")
        status = "aprobado_simulado" if decision == "aprobar" \
            else "rechazado"
        conn.execute(
            "UPDATE wa_messages SET status=?, body=?, decided_by=?, "
            "decided_at=? WHERE id=?",
            (status, edited_body.strip() or msg["body"], user["id"],
             store._now(), message_id))
        if decision == "aprobar" and conv["state"] == "triaje":
            _set_state(conn, conv, "esperando_documentos")
        if conv.get("matter_id"):
            store.create_message(
                conn, user["firm_id"], conv["matter_id"], user,
                edited_body.strip() or msg["body"],
                template_key=msg.get("template_key") or "whatsapp")
    else:
        raise ValueError("Decisión: aprobar, editar o rechazar.")
    store.audit(conn, user["firm_id"], user["id"], "whatsapp_reply",
                "wa_message", message_id, decision)
    return get_conversation(conn, user["firm_id"], conv_id)


# --- Adaptador de envío Meta Cloud API (desactivado sin configuración) ---

def sender_config():
    keys = {"phone_number_id": "LAWLAB_WHATSAPP_PHONE_NUMBER_ID",
            "access_token": "LAWLAB_WHATSAPP_ACCESS_TOKEN",
            "waba_id": "LAWLAB_WHATSAPP_WABA_ID"}
    configured = {k: bool(os.getenv(v)) for k, v in keys.items()}
    return {"configured": configured,
            "enabled": all(configured.values()),
            "mode": "meta_cloud_api" if all(configured.values())
                    else "simulacion",
            "notice": "Sin configuración no se envía nada. Con ella, el "
                      "envío exige borrador aprobado por humano y opt-in "
                      "vigente; fuera de 24 h, plantilla aprobada."}


def build_send_payload(wa_id, body=None, template_key=None, params=None):
    """Payload Cloud API exacto, testeable sin red ni credenciales."""
    to = re.sub(r"\D", "", wa_id or "")
    if template_key:
        return {"messaging_product": "whatsapp", "recipient_type": "individual",
                "to": to, "type": "template",
                "template": {"name": template_key,
                             "language": {"code": "es"},
                             "components": [{
                                 "type": "body",
                                 "parameters": [{"type": "text", "text": p}
                                                for p in (params or [])]}]}}
    return {"messaging_product": "whatsapp", "recipient_type": "individual",
            "to": to, "type": "text", "text": {"body": body or ""}}


def send_approved(conn, user, conv_id, message_id, wa_id=""):
    """Puerta de envío: hoy siempre simulado; nunca red en esta fase."""
    conv = get_conversation(conn, user["firm_id"], conv_id)
    if not conv:
        return None
    msg = next((m for m in conv["messages"] if m["id"] == message_id),
               None)
    if not msg or msg["status"] != "aprobado_simulado":
        raise ValueError("Solo se envía un borrador aprobado por humano.")
    if conv["opted_out"] or not conv["opt_in"] or (
            conv.get("client_party_id") and not _privacy.can_send(
                conn, user["firm_id"], conv["client_party_id"], "whatsapp")):
        raise ValueError("Sin opt-in vigente.")
    window = conv["window"]
    payload = build_send_payload(
        wa_id or "34600000000",
        body=msg["body"] if window["open"] else None,
        template_key=None if window["open"]
        else (msg.get("template_key") or "acuse_consulta"),
        params=[conv["display_name"] or "cliente", "Bores y Cía"])
    cfg = sender_config()
    return {"sent_external": False, "simulated": True,
            "would_send_via": cfg["mode"], "payload": payload,
            "notice": "Simulación: no ha salido ningún WhatsApp real."}
