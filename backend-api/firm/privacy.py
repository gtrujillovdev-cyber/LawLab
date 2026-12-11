"""Capa RGPD/LGPD verificable de LawLab (demo, sin datos reales).

Registro de tratamientos por despacho, consentimientos opt-in con prueba,
solicitudes de derechos con plazo de un mes, retención con ejecución manual,
exportación/rectificación/supresión-anonimización, incidentes de seguridad y
seudonimización previa a consultas externas. Todo filtrado por firm_id y
auditado en audit_log. Diseño y límites en docs/RGPD.md: esto no sustituye
la validación del abogado/DPD del despacho antes de datos reales.
"""
import calendar
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

from . import store

PRIVACY_ROLES = ("abogado", "administracion")  # «admin» = administracion
CHANNELS = ("whatsapp", "email", "portal")
REQUEST_KINDS = ("acceso", "rectificacion", "supresion", "oposicion")
REQUEST_STATUSES = ("pendiente", "en_curso", "completada", "rechazada")

NOTICE_VERSION = "2026-12-11.v1"
NOTICE_TEXT = (
    "Información básica de protección de datos (versión " + NOTICE_VERSION + "): "
    "el despacho trata los datos que nos facilita para estudiar su consulta, "
    "gestionar su expediente y comunicarse con usted. No los cedemos a "
    "terceros salvo obligación legal o encargados necesarios (p. ej. el "
    "canal de mensajería que usted elija). Puede ejercer acceso, "
    "rectificación, supresión, oposición, limitación y portabilidad, y "
    "retirar su consentimiento en cualquier momento, escribiendo al "
    "despacho o desde su portal; responderemos en el plazo de un mes. "
    "También puede reclamar ante la Agencia Española de Protección de Datos."
)
CONSENT_TEXTS = {
    "whatsapp": ("Acepto que el despacho me escriba por WhatsApp sobre mi "
                 "consulta/expediente y me pida documentación por este canal. "
                 "Puedo darme de baja respondiendo BAJA."),
    "email": ("Acepto que el despacho me escriba por correo electrónico sobre "
              "mi consulta/expediente. Puedo darme de baja en cualquier momento."),
    "portal": ("Acepto recibir avisos y mensajes del despacho en mi portal "
               "de cliente. Puedo darme de baja en cualquier momento."),
}
# (code, finalidad, base jurídica, categorías, retención días, nota, destinatarios)
TREATMENTS = [
    ("triaje", "Triaje de consulta nueva y acuse",
     "RGPD 6.1.b medidas precontractuales a petición del interesado; 6.1.f interés legítimo en filtrar consultas",
     "Identificativos, contacto, relato de hechos laborales",
     180, "Consultas no convertidas: candidato a supresión a los 6 meses",
     "Sin cesiones; encargados del canal de entrada si aplica"),
    ("expediente", "Gestión del expediente y defensa jurídica",
     "RGPD 6.1.b ejecución del encargo; 6.1.c obligaciones legales; 6.1.f formulación/defensa de reclamaciones; LOPDGDD art. 24 (ficheros de abogados)",
     "Identificativos, laborales, económicos, salud si consta en documentos (categoría especial 9.2.f reclamaciones)",
     1825, "Orientativo: 5 años tras cierre; validar prescripción/responsabilidad antes de borrar",
     "Juzgados, SMAC, parte contraria y peritos cuando proceda"),
    ("comunicaciones", "Comunicaciones y recordatorios (WhatsApp/correo/portal)",
     "RGPD 6.1.a consentimiento opt-in por canal; comunicaciones esenciales del encargo 6.1.b",
     "Contacto, contenido de mensajes, metadatos de canal",
     1825, "Con el expediente; la baja bloquea salientes de inmediato",
     "Meta (WhatsApp), proveedor de correo/hosting según DPA"),
    ("documentos", "Documentación aportada y escritos",
     "RGPD 6.1.b encargo; 6.1.f defensa de reclamaciones",
     "Documentos laborales, nóminas, cartas, resoluciones",
     1825, "Con el expediente; versiones con hash para integridad",
     "Sin cesiones salvo presentación oficial acordada"),
    ("ia_jurisprudencia", "IA local y consultas de jurisprudencia/legislación",
     "RGPD 6.1.f interés legítimo con minimización; a fuentes externas solo texto seudonimizado, sin identificadores",
     "Consultas jurídicas seudonimizadas; hechos confirmados mínimos",
     90, "Logs de consulta externa: 90 días orientativos",
     "CENDOJ/BOE (consulta pública seudonimizada); IA local sin salida de datos"),
]
PROCESSORS = [
    {"name": "Meta Platforms (WhatsApp Cloud API)", "purpose": "Mensajería con clientes",
     "dpa": "Pendiente: aceptar términos de encargado de Meta y registrar transferencia/ubicación antes de activar"},
    {"name": "Proveedor de correo", "purpose": "Buzón dedicado de entrada",
     "dpa": "Pendiente: DPA art. 28, ubicación UE, retención y borrado"},
    {"name": "Hosting/servidor del despacho", "purpose": "Alojamiento LawLab y copias",
     "dpa": "Pendiente: DPA, cifrado en reposo, copias cifradas, acceso y subencargados"},
    {"name": "IA externa (si algún día se usa)", "purpose": "Apoyo a borradores",
     "dpa": "No usar con datos identificables; DPA, no-entrenamiento, retención cero y seudonimización previa"},
]
SECURITY_CHECKS = [
    {"check": "Roles mínimos", "status": "Privacidad/exportación/supresión/incidentes solo abogado/administracion; cliente solo lo suyo"},
    {"check": "Aislamiento por despacho", "status": "Toda consulta filtra firm_id; otro tenant recibe 404"},
    {"check": "Auditoría", "status": "Accesos de exportación, consentimientos, derechos, borrados e incidentes en audit_log sin contenido sensible"},
    {"check": "Cifrado en tránsito", "status": "TLS obligatorio en producción (pendiente de despliegue; demo local/Tailscale)"},
    {"check": "Cifrado en reposo", "status": "Diseño: volumen cifrado (FileVault/LUKS) o SQLCipher/Postgres con disco cifrado y clave fuera del repo; demo SQLite local sin cifrar, solo datos ficticios"},
    {"check": "Copias de seguridad", "status": "Diseño: backup cifrado (age/restic) fuera del servidor, clave separada, restauración probada; script actual genera zip sin cifrar: no usar con datos reales"},
    {"check": "Sesiones/contraseñas", "status": "PBKDF2 y tokens con hash; rotación y MFA pendientes antes de producción"},
]


def ensure_tables(conn):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS privacy_treatments (
        id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, code TEXT NOT NULL,
        purpose TEXT NOT NULL, legal_basis TEXT NOT NULL,
        data_categories TEXT DEFAULT '', retention_days INTEGER NOT NULL,
        retention_note TEXT DEFAULT '', recipients TEXT DEFAULT '',
        active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        UNIQUE(firm_id, code));
    CREATE TABLE IF NOT EXISTS privacy_consents (
        id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, party_id TEXT NOT NULL,
        channel TEXT NOT NULL CHECK (channel IN ('whatsapp','email','portal')),
        status TEXT NOT NULL CHECK (status IN ('granted','withdrawn')),
        text_version TEXT NOT NULL, text_snapshot TEXT NOT NULL,
        proof_channel TEXT NOT NULL, recorded_by TEXT,
        created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_priv_consent
        ON privacy_consents(firm_id, party_id, channel, created_at);
    CREATE TABLE IF NOT EXISTS privacy_requests (
        id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, party_id TEXT NOT NULL,
        matter_id TEXT, kind TEXT NOT NULL
            CHECK (kind IN ('acceso','rectificacion','supresion','oposicion')),
        status TEXT NOT NULL DEFAULT 'pendiente'
            CHECK (status IN ('pendiente','en_curso','completada','rechazada')),
        detail TEXT DEFAULT '', due_at TEXT NOT NULL,
        created_by TEXT, decided_by TEXT, decision_note TEXT DEFAULT '',
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL, completed_at TEXT);
    CREATE INDEX IF NOT EXISTS idx_priv_req ON privacy_requests(firm_id, status, due_at);
    CREATE TABLE IF NOT EXISTS privacy_incidents (
        id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, title TEXT NOT NULL,
        description TEXT DEFAULT '',
        severity TEXT NOT NULL DEFAULT 'media'
            CHECK (severity IN ('baja','media','alta','critica')),
        status TEXT NOT NULL DEFAULT 'abierto'
            CHECK (status IN ('abierto','en_investigacion','notificado','cerrado')),
        detected_at TEXT NOT NULL, authority_notified_at TEXT,
        subjects_notified_at TEXT, created_by TEXT,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS privacy_party_state (
        party_id TEXT PRIMARY KEY, firm_id TEXT NOT NULL,
        anonymized_at TEXT, legal_hold INTEGER NOT NULL DEFAULT 0,
        reason TEXT DEFAULT '', updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS privacy_matter_holds (
        matter_id TEXT PRIMARY KEY, firm_id TEXT NOT NULL,
        legal_hold INTEGER NOT NULL DEFAULT 0, reason TEXT DEFAULT '',
        updated_by TEXT, updated_at TEXT NOT NULL);
    """)


def seed_treatments(conn, firm_id):
    ensure_tables(conn)
    now = store._now()
    for code, purpose, basis, cats, days, note, recip in TREATMENTS:
        conn.execute(
            "INSERT OR IGNORE INTO privacy_treatments VALUES (?,?,?,?,?,?,?,?,?,1,?,?)",
            (store._id(), firm_id, code, purpose, basis, cats, days, note,
             recip, now, now))
    return list_treatments(conn, firm_id)


def list_treatments(conn, firm_id):
    ensure_tables(conn)
    rows = store._rows(conn.execute(
        "SELECT * FROM privacy_treatments WHERE firm_id=? ORDER BY code",
        (firm_id,)))
    return rows if rows else seed_treatments(conn, firm_id)


def update_treatment(conn, user, code, fields):
    list_treatments(conn, user["firm_id"])
    allowed = {k: v for k, v in fields.items()
               if k in ("legal_basis", "retention_days", "retention_note",
                        "recipients", "data_categories", "purpose")
               and v is not None}
    if not allowed:
        raise ValueError("Sin cambios válidos.")
    if "retention_days" in allowed and int(allowed["retention_days"]) < 0:
        raise ValueError("Retención no válida.")
    sets = ", ".join(f"{k}=?" for k in allowed)
    cur = conn.execute(
        f"UPDATE privacy_treatments SET {sets}, updated_at=? "
        "WHERE firm_id=? AND code=?",
        (*allowed.values(), store._now(), user["firm_id"], code))
    if not cur.rowcount:
        return None
    store.audit(conn, user["firm_id"], user["id"], "privacy_treatment_update",
                "privacy_treatment", code, ",".join(sorted(allowed)))
    return store._one(conn.execute(
        "SELECT * FROM privacy_treatments WHERE firm_id=? AND code=?",
        (user["firm_id"], code)))


# --- Seudonimización previa a consultas externas ---------------------------

_PATTERNS = [
    (r"\bES\d{2}(?:[ ]?\d{4}){5}\b", "[IBAN]"),
    (r"\b[\w.+-]+@[\w-]+\.[\w.]+\b", "[EMAIL]"),
    (r"\b[XYZxyz]\d{7}[A-Za-z]\b|\b\d{8}[A-Za-z]\b", "[DNI]"),
    (r"(?:(?:\+34|0034)[ ]?)?[6789]\d{2}[ ]?\d{3}[ ]?\d{3}\b", "[TELEFONO]"),
]


def pseudonymize(text, known=()):
    """Sustituye identificadores por marcadores antes de salir a CENDOJ/IA.

    known: nombre/email/teléfono/DNI conocidos del expediente. También
    detecta por patrón email, teléfono ES, DNI/NIE e IBAN. No es anonimización
    irreversible del relato: revisión humana sigue siendo obligatoria.
    """
    out = text or ""
    replaced = []
    terms = sorted({str(t).strip() for t in known if t and len(str(t).strip()) > 2},
                   key=len, reverse=True)
    for term in terms:
        label = ("[EMAIL]" if "@" in term else
                 "[TELEFONO]" if re.fullmatch(r"[+\d][\d ]{7,}", term) else "[NOMBRE]")
        out, n = re.subn(re.escape(term), label, out, flags=re.I)
        if n:
            replaced.append(label)
        if label == "[NOMBRE]":  # apellidos sueltos del nombre compuesto
            for word in term.split():
                if len(word) > 3 and word.lower() not in ("ficticia", "ficticio", "demo"):
                    out, n = re.subn(r"\b" + re.escape(word) + r"\b",
                                     "[NOMBRE]", out, flags=re.I)
                    if n:
                        replaced.append(label)
    for pattern, label in _PATTERNS:
        out, n = re.subn(pattern, label, out, flags=re.I)
        if n:
            replaced.append(label)
    return {"text": out, "replaced": sorted(set(replaced)),
            "notice": "Seudonimizado por patrones y datos conocidos; revisar antes de enviar fuera."}


def known_identifiers(conn, firm_id, matter_id=None, party_id=None):
    known = []
    party_ids = {party_id} if party_id else set()
    if matter_id:
        matter = store.get_matter(conn, firm_id, matter_id)
        if matter:
            party_ids |= {matter.get("client_party_id"),
                          matter.get("opposing_party_id")}
            known += [matter.get("client_name"), matter.get("opposing_name")]
    for pid in party_ids:
        if pid:
            party = store.get_party(conn, firm_id, pid)
            if party:
                known += [party["name"], party.get("email"), party.get("phone")]
    return [k for k in known if k]


# --- Consentimientos --------------------------------------------------------

def _party_or_raise(conn, firm_id, party_id):
    party = store.get_party(conn, firm_id, party_id)
    if not party:
        raise LookupError("Cliente no encontrado en tu despacho.")
    return party


def latest_consent(conn, firm_id, party_id, channel):
    ensure_tables(conn)
    return store._one(conn.execute(
        "SELECT * FROM privacy_consents WHERE firm_id=? AND party_id=? "
        "AND channel=? ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (firm_id, party_id, channel)))


def can_send(conn, firm_id, party_id, channel):
    """Opt-in vigente o nada: sin registro, no se envía por ese canal."""
    if not party_id or channel not in CHANNELS:
        return False
    latest = latest_consent(conn, firm_id, party_id, channel)
    return bool(latest and latest["status"] == "granted")


def list_consents(conn, firm_id, party_id=None):
    ensure_tables(conn)
    sql = ("SELECT c.*, p.name AS party_name FROM privacy_consents c "
           "LEFT JOIN parties p ON p.id=c.party_id WHERE c.firm_id=?")
    args = [firm_id]
    if party_id:
        sql += " AND c.party_id=?"; args.append(party_id)
    history = store._rows(conn.execute(
        sql + " ORDER BY c.created_at DESC, c.rowid DESC LIMIT 500", args))
    current = {}
    for row in history:
        current.setdefault((row["party_id"], row["channel"]), row)
    return {"current": sorted(current.values(),
                               key=lambda r: (r["party_name"] or "", r["channel"])),
            "history": history}


def record_consent(conn, user, party_id, channel, action, proof_channel="portal",
                   sync_whatsapp=True):
    ensure_tables(conn)
    if channel not in CHANNELS or action not in ("granted", "withdrawn"):
        raise ValueError("Canal o acción no válida.")
    _party_or_raise(conn, user["firm_id"], party_id)
    row = {"id": store._id(), "firm_id": user["firm_id"], "party_id": party_id,
           "channel": channel, "status": action,
           "text_version": NOTICE_VERSION, "text_snapshot": CONSENT_TEXTS[channel],
           "proof_channel": (proof_channel or channel)[:60],
           "recorded_by": user["id"], "created_at": store._now()}
    conn.execute(
        "INSERT INTO privacy_consents VALUES (:id,:firm_id,:party_id,:channel,"
        ":status,:text_version,:text_snapshot,:proof_channel,:recorded_by,"
        ":created_at)", row)
    if channel == "whatsapp" and sync_whatsapp and _table(conn, "wa_conversations"):
        if action == "withdrawn":
            conn.execute(
                "UPDATE wa_conversations SET opted_out=1, opt_in=0, "
                "opted_out_at=? WHERE firm_id=? AND client_party_id=?",
                (row["created_at"], user["firm_id"], party_id))
        else:
            conn.execute(
                "UPDATE wa_conversations SET opted_out=0, opt_in=1, "
                "opt_in_at=? WHERE firm_id=? AND client_party_id=?",
                (row["created_at"], user["firm_id"], party_id))
    store.audit(conn, user["firm_id"], user["id"],
                "privacy_consent_" + action, "party", party_id,
                f"{channel} via {row['proof_channel']} texto {NOTICE_VERSION}")
    return row


def withdraw_all(conn, user, party_id, proof_channel="oposicion"):
    return [record_consent(conn, user, party_id, ch, "withdrawn", proof_channel)
            for ch in CHANNELS]


# --- Solicitudes de derechos -------------------------------------------------

def _due_one_month(start=None):
    start = start or datetime.now(timezone.utc)
    year, month = start.year + (start.month == 12), start.month % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return start.replace(year=year, month=month, day=day).isoformat(timespec="seconds")


def create_request(conn, user, party_id, kind, detail="", matter_id=None):
    ensure_tables(conn)
    if kind not in REQUEST_KINDS:
        raise ValueError("Derecho no válido.")
    _party_or_raise(conn, user["firm_id"], party_id)
    if matter_id and not store.get_matter(conn, user["firm_id"], matter_id):
        raise LookupError("Expediente no encontrado.")
    now = store._now()
    row = {"id": store._id(), "firm_id": user["firm_id"], "party_id": party_id,
           "matter_id": matter_id, "kind": kind, "status": "pendiente",
           "detail": (detail or "")[:2000], "due_at": _due_one_month(),
           "created_by": user["id"], "created_at": now, "updated_at": now}
    conn.execute(
        "INSERT INTO privacy_requests (id,firm_id,party_id,matter_id,kind,"
        "status,detail,due_at,created_by,created_at,updated_at) "
        "VALUES (:id,:firm_id,:party_id,:matter_id,:kind,:status,:detail,"
        ":due_at,:created_by,:created_at,:updated_at)", row)
    if kind == "oposicion":  # efecto inmediato sobre comunicaciones
        withdraw_all(conn, user, party_id, "solicitud_oposicion")
    store.audit(conn, user["firm_id"], user["id"], "privacy_request_create",
                "privacy_request", row["id"], f"{kind} vence {row['due_at'][:10]}")
    return row


def list_requests(conn, firm_id, party_id=None):
    ensure_tables(conn)
    sql = ("SELECT r.*, p.name AS party_name FROM privacy_requests r "
           "LEFT JOIN parties p ON p.id=r.party_id WHERE r.firm_id=?")
    args = [firm_id]
    if party_id:
        sql += " AND r.party_id=?"; args.append(party_id)
    rows = store._rows(conn.execute(sql + " ORDER BY r.due_at", args))
    now = store._now()
    for r in rows:
        r["overdue"] = r["status"] in ("pendiente", "en_curso") and r["due_at"] < now
    return rows


def update_request(conn, user, request_id, status, note=""):
    ensure_tables(conn)
    if status not in REQUEST_STATUSES:
        raise ValueError("Estado no válido.")
    now = store._now()
    cur = conn.execute(
        "UPDATE privacy_requests SET status=?, decided_by=?, decision_note=?, "
        "updated_at=?, completed_at=? WHERE firm_id=? AND id=?",
        (status, user["id"], (note or "")[:1000], now,
         now if status in ("completada", "rechazada") else None,
         user["firm_id"], request_id))
    if not cur.rowcount:
        return None
    store.audit(conn, user["firm_id"], user["id"], "privacy_request_update",
                "privacy_request", request_id, status)
    return store._one(conn.execute(
        "SELECT * FROM privacy_requests WHERE firm_id=? AND id=?",
        (user["firm_id"], request_id)))


# --- Exportación / rectificación / supresión --------------------------------

def _table(conn, name):
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (name,)).fetchone())


def export_party(conn, user, party_id, matter_id=None):
    ensure_tables(conn)
    party = _party_or_raise(conn, user["firm_id"], party_id)
    matters = store._rows(conn.execute(
        "SELECT * FROM matters WHERE firm_id=? AND (client_party_id=? OR "
        "opposing_party_id=?) ORDER BY created_at",
        (user["firm_id"], party_id, party_id)))
    if matter_id:
        matters = [m for m in matters if m["id"] == matter_id]
        if not matters:
            raise LookupError("Expediente no encontrado para este cliente.")
    exported = []
    for m in matters:
        docs = []
        for d in store.list_documents(conn, m["id"]):
            versions = store._rows(conn.execute(
                "SELECT version,filename,content_text,sha256,size_bytes,"
                "created_at FROM document_versions WHERE document_id=? "
                "ORDER BY version", (d["id"],)))
            docs.append({**{k: d.get(k) for k in
                            ("id", "title", "kind", "visibility", "created_at")},
                         "versions": versions})
        exported.append({
            **m,
            "activities": store.list_activities(conn, m["id"]),
            "documents": docs,
            "messages": store._rows(conn.execute(
                "SELECT id,sender_role,body,template_key,created_at FROM "
                "messages WHERE firm_id=? AND matter_id=? ORDER BY created_at",
                (user["firm_id"], m["id"]))),
            "calculations": store.list_calculations(conn, m["id"]),
            "fees": store.list_fee_entries(conn, user["firm_id"], m["id"]),
            "billing": (store._rows(conn.execute(
                "SELECT concept,amount_cents,currency,method,contact_channel,"
                "status,reference,requested_at,received_at,receipt_number,"
                "invoice_name,invoice_tax_id,invoice_address,invoice_email "
                "FROM billing_payments WHERE firm_id=? AND matter_id=? "
                "ORDER BY created_at", (user["firm_id"], m["id"])))
                if _table(conn, "billing_payments") else []),
            "legal_hold": matter_hold(conn, user["firm_id"], m["id"]),
        })
    extra = {}
    if _table(conn, "inbox_items"):
        extra["inbox"] = store._rows(conn.execute(
            "SELECT channel,sender_name,sender_email,subject,body,received_at,"
            "status,created_at FROM inbox_items WHERE firm_id=? AND "
            "client_party_id=?", (user["firm_id"], party_id)))
    if _table(conn, "wa_conversations"):
        extra["whatsapp"] = store._rows(conn.execute(
            "SELECT c.state,c.opt_in,c.opted_out,c.created_at,m.direction,"
            "m.body,m.status,m.created_at AS message_at FROM wa_conversations c "
            "LEFT JOIN wa_messages m ON m.conversation_id=c.id "
            "WHERE c.firm_id=? AND c.client_party_id=? ORDER BY m.created_at",
            (user["firm_id"], party_id)))
    result = {"generated_at": store._now(), "notice_version": NOTICE_VERSION,
              "party": party, "matters": exported,
              "consents": list_consents(conn, user["firm_id"], party_id),
              "requests": list_requests(conn, user["firm_id"], party_id),
              **extra}
    store.audit(conn, user["firm_id"], user["id"], "privacy_export",
                "party", party_id,
                f"expedientes={len(exported)}" + (f" matter={matter_id}" if matter_id else ""))
    return result


def rectify_party(conn, user, party_id, fields):
    _party_or_raise(conn, user["firm_id"], party_id)
    allowed = {k: str(v).strip() for k, v in fields.items()
               if k in ("name", "email", "phone", "notes") and v is not None}
    if not allowed or ("name" in allowed and not allowed["name"]):
        raise ValueError("Sin datos válidos para rectificar.")
    sets = ", ".join(f"{k}=?" for k in allowed)
    conn.execute(f"UPDATE parties SET {sets}, updated_at=? WHERE firm_id=? AND id=?",
                 (*allowed.values(), store._now(), user["firm_id"], party_id))
    store.audit(conn, user["firm_id"], user["id"], "privacy_rectify", "party",
                party_id, "campos: " + ",".join(sorted(allowed)))
    return store.get_party(conn, user["firm_id"], party_id)


def matter_hold(conn, firm_id, matter_id):
    ensure_tables(conn)
    row = store._one(conn.execute(
        "SELECT * FROM privacy_matter_holds WHERE firm_id=? AND matter_id=?",
        (firm_id, matter_id)))
    matter = store.get_matter(conn, firm_id, matter_id)
    return {"legal_hold": bool(row and row["legal_hold"]),
            "closed": bool(matter and matter["status"] == "cerrado"),
            "reason": (row or {}).get("reason", "")}


def set_matter_hold(conn, user, matter_id, hold, reason=""):
    ensure_tables(conn)
    if not store.get_matter(conn, user["firm_id"], matter_id):
        raise LookupError("Expediente no encontrado.")
    conn.execute(
        "INSERT INTO privacy_matter_holds VALUES (?,?,?,?,?,?) "
        "ON CONFLICT(matter_id) DO UPDATE SET legal_hold=excluded.legal_hold,"
        "reason=excluded.reason,updated_by=excluded.updated_by,"
        "updated_at=excluded.updated_at",
        (matter_id, user["firm_id"], int(bool(hold)), (reason or "")[:500],
         user["id"], store._now()))
    store.audit(conn, user["firm_id"], user["id"], "privacy_legal_hold",
                "matter", matter_id, "on" if hold else "off")
    return matter_hold(conn, user["firm_id"], matter_id)


def _scrub(conn, sql, args, known, clear=None):
    """Seudonimiza columnas de texto de las filas que devuelve sql (id,...)."""
    rows = store._rows(conn.execute(sql, args))
    count = 0
    for row in rows:
        updates = {}
        for col, value in row.items():
            if col == "id" or not isinstance(value, str) or not value:
                continue
            new = "" if col in (clear or ()) else pseudonymize(value, known)["text"]
            if new != value:
                updates[col] = new
        if updates:
            table = sql.split(" FROM ")[1].split()[0]
            sets = ", ".join(f"{c}=?" for c in updates)
            conn.execute(f"UPDATE {table} SET {sets} WHERE id=?",
                         (*updates.values(), row["id"]))
            count += 1
    return count


def erase_party(conn, user, party_id, legal_hold=False, reason=""):
    """Supresión/anonimización. Con conservación legal (expediente cerrado o
    hold marcado) se anonimizan identificadores y se conservan metadatos
    mínimos (referencia, estado, fechas, hashes); sin ella se vacía también
    el texto de mensajes y documentos."""
    ensure_tables(conn)
    party = _party_or_raise(conn, user["firm_id"], party_id)
    known = [party["name"], party.get("email"), party.get("phone")]
    matters = store._rows(conn.execute(
        "SELECT id,status FROM matters WHERE firm_id=? AND "
        "(client_party_id=? OR opposing_party_id=?)",
        (user["firm_id"], party_id, party_id)))
    hold = bool(legal_hold) or any(
        m["status"] == "cerrado" or
        matter_hold(conn, user["firm_id"], m["id"])["legal_hold"]
        for m in matters)
    mids = [m["id"] for m in matters]
    counts = {}
    if mids:
        marks = ",".join("?" * len(mids))
        counts["matters"] = _scrub(
            conn, f"SELECT id,title,summary FROM matters WHERE id IN ({marks})",
            mids, known)
        counts["activities"] = _scrub(
            conn, f"SELECT id,title,detail FROM activities WHERE matter_id IN ({marks})",
            mids, known)
        counts["messages"] = _scrub(
            conn, f"SELECT id,body FROM messages WHERE matter_id IN ({marks})",
            mids, known, clear=() if hold else ("body",))
        counts["documents"] = _scrub(
            conn, f"SELECT id,title FROM matter_documents WHERE matter_id IN ({marks})",
            mids, known)
        counts["document_text"] = _scrub(
            conn, "SELECT v.id,v.filename,v.content_text FROM document_versions v "
                  "JOIN matter_documents d ON d.id=v.document_id "
                  f"WHERE d.matter_id IN ({marks})",
            mids, known, clear=() if hold else ("content_text", "filename"))
        counts["triages"] = _scrub(
            conn, f"SELECT id,input_json,analysis_json FROM triages WHERE matter_id IN ({marks})",
            mids, known)
        if _table(conn, "inbox_items"):
            counts["inbox"] = _scrub(
                conn, "SELECT id,sender_name,sender_email,subject,body,"
                      "summary,proposal_json FROM inbox_items "
                      "WHERE firm_id=? AND client_party_id=?",
                (user["firm_id"], party_id), known)
        if _table(conn, "wa_conversations"):
            counts["whatsapp"] = _scrub(
                conn, "SELECT id,display_name FROM wa_conversations "
                      "WHERE firm_id=? AND client_party_id=?",
                (user["firm_id"], party_id), known)
            counts["whatsapp_messages"] = _scrub(
                conn, "SELECT m.id,m.body FROM wa_messages m JOIN "
                      "wa_conversations c ON c.id=m.conversation_id "
                      "WHERE c.firm_id=? AND c.client_party_id=?",
                (user["firm_id"], party_id), known,
                clear=() if hold else ("body",))
        if _table(conn, "drafts"):
            counts["drafts"] = _scrub(
                conn, f"SELECT id,title FROM drafts WHERE matter_id IN ({marks})",
                mids, known)
            counts["draft_text"] = _scrub(
                conn, "SELECT v.id,v.body FROM draft_versions v JOIN drafts d "
                      f"ON d.id=v.draft_id WHERE d.matter_id IN ({marks})",
                mids, known, clear=() if hold else ("body",))
    anon_label = "Persona anonimizada " + hashlib.sha256(
        party_id.encode()).hexdigest()[:6]
    conn.execute(
        "UPDATE parties SET name=?, email='', phone='', notes='', updated_at=? "
        "WHERE firm_id=? AND id=?",
        (anon_label, store._now(), user["firm_id"], party_id))
    conn.execute(
        "UPDATE users SET active=0, name=?, email=? WHERE firm_id=? AND party_id=?",
        (anon_label, f"anon-{party_id[:8]}@invalid", user["firm_id"], party_id))
    conn.execute(
        "INSERT INTO privacy_party_state VALUES (?,?,?,?,?,?) "
        "ON CONFLICT(party_id) DO UPDATE SET anonymized_at=excluded.anonymized_at,"
        "legal_hold=excluded.legal_hold,reason=excluded.reason,"
        "updated_at=excluded.updated_at",
        (party_id, user["firm_id"], store._now(), int(hold),
         (reason or "")[:500], store._now()))
    withdraw_all(conn, user, party_id, "supresion")
    store.audit(conn, user["firm_id"], user["id"], "privacy_erase", "party",
                party_id, f"legal_hold={int(hold)} filas={sum(counts.values())}")
    return {"party_id": party_id, "anonymized": True, "legal_hold": hold,
            "retained": ("metadatos mínimos: referencia, estado, fechas, hashes"
                         if hold else "solo registro de auditoría y estado anonimizado"),
            "scrubbed_rows": counts}


# --- Retención ---------------------------------------------------------------

def _older_than(iso, days):
    try:
        when = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return False
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when < datetime.now(timezone.utc) - timedelta(days=days)


def retention_candidates(conn, firm_id):
    treatments = {t["code"]: t for t in list_treatments(conn, firm_id)}
    anonymized = {r["party_id"] for r in store._rows(conn.execute(
        "SELECT party_id FROM privacy_party_state WHERE firm_id=? AND "
        "anonymized_at IS NOT NULL", (firm_id,)))}
    candidates = []
    for m in store._rows(conn.execute(
            "SELECT * FROM matters WHERE firm_id=? AND status='cerrado'",
            (firm_id,))):
        pid = m.get("client_party_id")
        if pid and pid not in anonymized and _older_than(
                m["updated_at"], treatments["expediente"]["retention_days"]):
            candidates.append({
                "type": "expediente_cerrado", "party_id": pid,
                "matter_id": m["id"], "reference": m["reference"],
                "reason": "Cerrado hace más de la retención del expediente",
                "legal_hold": matter_hold(conn, firm_id, m["id"])["legal_hold"]})
    for t in store._rows(conn.execute(
            "SELECT * FROM triages WHERE firm_id=? AND status='rechazado'",
            (firm_id,))):
        pid = t.get("client_party_id")
        if pid and pid not in anonymized and _older_than(
                t["created_at"], treatments["triaje"]["retention_days"]):
            candidates.append({
                "type": "triaje_rechazado", "party_id": pid,
                "matter_id": t.get("matter_id"), "reference": "",
                "reason": "Triaje rechazado fuera de retención", "legal_hold": False})
    for p in store._rows(conn.execute(
            "SELECT p.* FROM parties p WHERE p.firm_id=? AND NOT EXISTS "
            "(SELECT 1 FROM matters m WHERE m.client_party_id=p.id OR "
            "m.opposing_party_id=p.id)", (firm_id,))):
        if p["id"] not in anonymized and _older_than(
                p["created_at"], treatments["triaje"]["retention_days"]):
            candidates.append({
                "type": "party_sin_expediente", "party_id": p["id"],
                "matter_id": None, "reference": "",
                "reason": "Parte sin expediente fuera de retención",
                "legal_hold": False})
    seen, unique = set(), []
    for c in candidates:
        if c["party_id"] not in seen:
            seen.add(c["party_id"]); unique.append(c)
    return unique


def execute_retention(conn, user, dry_run=True):
    """Nunca automático: lo lanza abogado/admin; en demo, dry_run por defecto."""
    candidates = retention_candidates(conn, user["firm_id"])
    done = []
    if not dry_run:
        for c in candidates:
            if c["legal_hold"]:
                continue  # conservación legal: no se ejecuta, queda marcado
            done.append(erase_party(conn, user, c["party_id"],
                                    reason="retención " + c["type"]))
    store.audit(conn, user["firm_id"], user["id"], "privacy_retention_execute",
                "firm", user["firm_id"],
                f"dry_run={int(dry_run)} candidatos={len(candidates)} ejecutados={len(done)}")
    return {"dry_run": dry_run, "candidates": candidates, "executed": done,
            "notice": ("Simulación: no se ha borrado nada." if dry_run else
                       "Ejecutado manualmente por rol autorizado.")}


# --- Incidentes / brechas ----------------------------------------------------

def list_incidents(conn, firm_id):
    ensure_tables(conn)
    return store._rows(conn.execute(
        "SELECT * FROM privacy_incidents WHERE firm_id=? ORDER BY detected_at DESC",
        (firm_id,)))


def create_incident(conn, user, title, description="", severity="media",
                    detected_at=None):
    ensure_tables(conn)
    if severity not in ("baja", "media", "alta", "critica") or not title.strip():
        raise ValueError("Incidente no válido.")
    now = store._now()
    row = {"id": store._id(), "firm_id": user["firm_id"], "title": title.strip()[:200],
           "description": (description or "")[:2000], "severity": severity,
           "status": "abierto", "detected_at": detected_at or now,
           "created_by": user["id"], "created_at": now, "updated_at": now}
    conn.execute(
        "INSERT INTO privacy_incidents (id,firm_id,title,description,severity,"
        "status,detected_at,created_by,created_at,updated_at) VALUES "
        "(:id,:firm_id,:title,:description,:severity,:status,:detected_at,"
        ":created_by,:created_at,:updated_at)", row)
    store.audit(conn, user["firm_id"], user["id"], "privacy_incident_create",
                "privacy_incident", row["id"], severity)
    return row


def update_incident(conn, user, incident_id, fields):
    ensure_tables(conn)
    allowed = {k: v for k, v in fields.items() if k in (
        "status", "severity", "description", "authority_notified_at",
        "subjects_notified_at") and v is not None}
    if not allowed:
        raise ValueError("Sin cambios válidos.")
    sets = ", ".join(f"{k}=?" for k in allowed)
    cur = conn.execute(
        f"UPDATE privacy_incidents SET {sets}, updated_at=? WHERE firm_id=? AND id=?",
        (*allowed.values(), store._now(), user["firm_id"], incident_id))
    if not cur.rowcount:
        return None
    store.audit(conn, user["firm_id"], user["id"], "privacy_incident_update",
                "privacy_incident", incident_id, ",".join(sorted(allowed)))
    return store._one(conn.execute(
        "SELECT * FROM privacy_incidents WHERE firm_id=? AND id=?",
        (user["firm_id"], incident_id)))


def overview(conn, user):
    firm_id = user["firm_id"]
    return {"notice_version": NOTICE_VERSION, "notice": NOTICE_TEXT,
            "consent_texts": CONSENT_TEXTS,
            "treatments": list_treatments(conn, firm_id),
            "consents": list_consents(conn, firm_id),
            "requests": list_requests(conn, firm_id),
            "retention_candidates": retention_candidates(conn, firm_id),
            "incidents": list_incidents(conn, firm_id),
            "processors": PROCESSORS, "security_checks": SECURITY_CHECKS,
            "parties": store.list_parties(conn, firm_id)}


def seed_demo_privacy(conn, firm, users, client_party):
    """Tratamientos del despacho demo + opt-in ficticio de la clienta demo."""
    seed_treatments(conn, firm["id"])
    if client_party and not list_consents(conn, firm["id"],
                                          client_party["id"])["history"]:
        actor = dict(users.get("abogado") or next(iter(users.values())))
        actor.setdefault("firm_id", firm["id"])
        for channel in CHANNELS:
            record_consent(conn, actor, client_party["id"], channel,
                           "granted", "seed_demo_ficticio")
    conn.commit()
