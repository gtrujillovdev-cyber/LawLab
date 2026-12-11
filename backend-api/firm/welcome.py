"""Bienvenida y consentimiento previo + checklist de cumplimiento.

Antes de recoger relato o documentos: identidad del despacho, finalidad,
responsable, base jurídica, datos que se pedirán, derechos, conservación
y aceptación expresa registrada con versión y prueba. Sin consentimiento
no hay triaje completo. Textos modelo: validar por abogado/DPD; esto no
afirma cumplimiento absoluto sin validación externa.
"""
import hashlib

from . import privacy as _privacy
from . import store

VERSION = "2026-12-11.bienvenida.v1"
CHANNELS = ("whatsapp", "email", "portal")


def welcome_text(firm_name, channel="portal", privacy_url="[PENDIENTE: URL aviso de privacidad]"):
    canal = {"whatsapp": "WhatsApp", "email": "correo electrónico",
             "portal": "este portal"}.get(channel, channel)
    return (
        f"Hola, le atiende {firm_name}. Gracias por contactar con el despacho.\n\n"
        "Antes de que nos cuente su caso o nos envíe documentos, necesitamos "
        "su autorización expresa.\n\n"
        f"Responsable: {firm_name}. Finalidad: estudiar su consulta, hacer "
        "un primer triaje, pedirle solo la documentación necesaria y, si "
        "procede, gestionar su expediente y comunicarnos con usted por "
        f"{canal}. Base jurídica: medidas precontractuales a su petición y "
        "su consentimiento para este canal (RGPD art. 6.1.a y 6.1.b).\n\n"
        "Datos que le pediremos: nombre y contacto, empresa, fechas y "
        "salario aproximados, relato de los hechos y documentos laborales "
        "(carta, nóminas, contrato, partes). No envíe todavía documentos "
        "con datos de salud ni de terceros salvo que se los pidamos.\n\n"
        "Conservación: consulta no convertida, orientativo 6 meses; "
        "expediente, orientativo 5 años tras el cierre, según obligaciones "
        "legales. No cedemos sus datos salvo obligación legal o encargados "
        "necesarios del canal que elija.\n\n"
        "Derechos: acceso, rectificación, supresión, oposición, limitación "
        "y portabilidad, y retirar el consentimiento en cualquier momento "
        "(en WhatsApp, respondiendo BAJA), sin que ello afecte a lo ya "
        "tratado. Puede reclamar ante la AEPD.\n\n"
        f"Aviso completo de privacidad: {privacy_url}\n\n"
        "Un asistente automático ordena su consulta y prepara borradores; "
        "ninguna valoración ni escrito vale sin revisión y firma del "
        "abogado. La primera consulta/triaje es gratuita.\n\n"
        "Si está de acuerdo, pulse «Acepto» o responda ACEPTO. Si no, no "
        "seguiremos recogiendo información por este canal."
    )


def payload(firm_name, channel="portal"):
    return {"version": VERSION, "channel": channel,
            "welcome": welcome_text(firm_name, channel),
            "accept_label": "Acepto",
            "accept_keywords": ["ACEPTO", "Acepto"],
            "decline_label": "No acepto",
            "notice_version": _privacy.NOTICE_VERSION,
            "requires_consent_before": ["relato", "documentos", "triaje"],
            "validation": "Texto modelo pendiente de validación por abogado/DPD."}


def ensure_tables(conn):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS intake_consents (
        id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, party_id TEXT,
        channel TEXT NOT NULL, contact_hash TEXT DEFAULT '',
        status TEXT NOT NULL CHECK (status IN ('granted','withdrawn')),
        text_version TEXT NOT NULL, text_snapshot TEXT NOT NULL,
        proof TEXT NOT NULL, recorded_by TEXT, created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_intake_consent
        ON intake_consents(firm_id, party_id, channel, created_at);
    """)


def _hash(contact):
    return hashlib.sha256((contact or "").strip().lower().encode()).hexdigest() \
        if (contact or "").strip() else ""


def record(conn, user, channel, party_id=None, contact="", proof="aceptacion_expresa",
           status="granted", firm_name="el despacho"):
    ensure_tables(conn)
    if channel not in CHANNELS:
        channel = "portal"
    row_id, now = store._id(), store._now()
    conn.execute(
        "INSERT INTO intake_consents VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (row_id, user["firm_id"], party_id, channel, _hash(contact), status,
         VERSION, welcome_text(firm_name, channel), proof, user["id"], now))
    if party_id and status == "granted":
        try:
            _privacy.record_consent(conn, user, party_id, channel, "granted",
                                    proof)
        except Exception:
            pass
    store.audit(conn, user["firm_id"], user["id"],
                "intake_consent_" + status, "party", party_id or "",
                f"{channel}/{VERSION}")
    return {"id": row_id, "channel": channel, "status": status,
            "version": VERSION, "created_at": now}


def has_consent(conn, firm_id, channel, party_id=None, contact=""):
    ensure_tables(conn)
    if channel not in CHANNELS:
        channel = "portal"
    rows = []
    if party_id:
        rows = store._rows(conn.execute(
            "SELECT status FROM intake_consents WHERE firm_id=? AND "
            "party_id=? AND channel=? ORDER BY created_at DESC LIMIT 1",
            (firm_id, party_id, channel)))
        if rows:
            return rows[0]["status"] == "granted"
    if contact:
        rows = store._rows(conn.execute(
            "SELECT status FROM intake_consents WHERE firm_id=? AND "
            "contact_hash=? AND channel=? ORDER BY created_at DESC LIMIT 1",
            (firm_id, _hash(contact), channel)))
        if rows:
            return rows[0]["status"] == "granted"
    return False


COMPLIANCE = [
    ("rgpd_registro", "RGPD: registro de tratamientos y bases jurídicas",
     "hecho_en_app", "Validar bases y retenciones con abogado/DPD", True),
    ("consentimiento_previo", "Bienvenida y consentimiento antes de relato/documentos",
     "hecho_en_app", "Bloquea triaje sin aceptación registrada", True),
    ("derechos", "Derechos ARCO+: acceso, rectificación, supresión, oposición",
     "hecho_en_app", "Plazo un mes; supresión con conservación legal marcada", False),
    ("dpa_encargados", "DPA art. 28: Meta/WhatsApp, correo, hosting, IA",
     "pendiente_bloqueante", "No activar canales reales sin DPA y ubicación/transferencias revisadas", True),
    ("lssi", "LSSI/comunicaciones electrónicas y opt-in por canal",
     "parcial", "Sin envíos comerciales; baja inmediata; validar plantillas Meta", True),
    ("secreto_profesional", "Secreto profesional y confidencialidad abogacía",
     "parcial", "Roles mínimos y auditoría; falta MFA/TLS/cifrado en producción", True),
    ("publicidad_abogacia", "Publicidad y captación conforme a normativa de abogacía",
     "pendiente_validacion", "Sin promesas de resultado; validar textos comerciales", False),
    ("ia_transparencia", "Transparencia IA: el cliente sabe que un asistente ordena",
     "hecho_en_app", "Nada jurídico sin revisión/firma del abogado", False),
    ("conservacion", "Conservación y borrado por tipo",
     "parcial", "Candidatos y ejecución manual; validar plazos", False),
    ("seguridad", "Seguridad: TLS, MFA, cifrado reposo, backups cifrados, brechas",
     "pendiente_bloqueante", "Demo local no apta para datos reales hasta cerrar", True),
    ("eipd", "EIPD si aplica (salud/categorías especiales, gran escala)",
     "pendiente_validacion", "Decidir con DPD antes de datos reales", True),
]


def compliance():
    items = [{"code": c, "title": t, "status": s, "note": n, "blocking": b}
             for c, t, s, n, b in COMPLIANCE]
    return {"items": items,
            "blocking_pending": [i["code"] for i in items
                                 if i["blocking"] and "pendiente" in i["status"]],
            "ready_for_real_data": False,
            "notice": "No se afirma cumplimiento absoluto: falta validación "
                      "externa abogado/DPD y cierre de bloqueantes."}
