"""Vías de entrada: pegado/reenvío, correo (.eml) y WhatsApp oficial.

Sin credenciales reales: el correo conectado (IMAP/Gmail) y el número
WhatsApp Business se configuran por variables de entorno en el despacho;
aquí solo vive el adaptador y el webhook verificable. Nada se envía solo.
"""
import email
import hashlib
import hmac
import os
import re
from email import policy
from email.utils import parseaddr

from . import inbox as _inbox

NOISE_SENDERS = ("no-reply", "noreply", "newsletter", "boletin", "marketing",
                 "notificaciones@", "mailer-daemon", "postmaster")
NOISE_WORDS = ("unsubscribe", "darse de baja", "oferta", "descuento",
               "factura de tu suscripcion", "factura de tu suscripción",
               "tu pedido", "envio confirmado", "envío confirmado",
               "codigo de verificacion", "código de verificación",
               "restablecer tu contrasena", "restablecer tu contraseña",
               "alerta de seguridad", "nuevo inicio de sesion")
ADMIN_WORDS = ("factura", "recibo", "presupuesto de la gestoria",
               "renovacion del dominio", "renovación del dominio",
               "copia de seguridad", "actualizacion del sistema")
LEGAL_WORDS = ("despido", "despedido", "nomina", "nómina", "salario",
               "contrato", "baja", "empresa", "convenio", "indemnizacion",
               "indemnización", "acoso", "impago", "finiquito", "juicio",
               "conciliacion", "conciliación", "abogado", "consulta")


def _norm(text):
    return _inbox._norm(text)


def classify_email(sender_email, subject, body):
    """Devuelve (es_consulta, motivos). Solo consultas pasan a triaje."""
    sender = _norm(sender_email)
    text = _norm(f"{subject} {body}")
    reasons = []
    if any(w in sender for w in NOISE_SENDERS):
        reasons.append("remitente automático/no-reply")
    hits = [w for w in NOISE_WORDS if _norm(w) in text]
    if hits:
        reasons.append(f"señales de ruido: {', '.join(hits[:3])}")
    if reasons:
        return False, reasons
    legal = [w for w in LEGAL_WORDS if _norm(w) in text]
    if legal:
        return True, [f"consulta laboral: {', '.join(legal[:3])}"]
    admin = [w for w in ADMIN_WORDS if _norm(w) in text]
    if admin:
        return False, [f"administrativo: {', '.join(admin[:3])}"]
    if len(body.strip()) >= 120 and "?" in body:
        return True, ["pregunta larga sin clasificar: a revisión humana"]
    return False, ["sin señales de consulta de cliente"]


def parse_paste(text, channel="whatsapp", sender_name=""):
    """Pega de WhatsApp/correo/texto -> payload de bandeja.

    Reconoce cabeceras típicas: «[11/12/26, 10:32] Nombre: mensaje»,
    «De:», «Asunto:» y líneas «Nombre: mensaje».
    """
    raw = (text or "").strip()
    sender, subject, received = sender_name.strip(), "", None
    lines = raw.splitlines()
    body_lines = []
    for line in lines:
        m = re.match(r"^\[?(\d{1,2}/\d{1,2}/\d{2,4})[,\s]+"
                     r"(\d{1,2}:\d{2})(?::\d{2})?\]?\s*[-–]?\s*"
                     r"([^:]{2,60}):\s*(.*)$", line)
        if m and not body_lines:
            sender = sender or m.group(3).strip()
            body_lines.append(m.group(4))
            continue
        low = _norm(line)
        if low.startswith(("de:", "from:")) and not body_lines:
            name, addr = parseaddr(line.split(":", 1)[1].strip())
            sender = sender or name or addr
            continue
        if low.startswith(("asunto:", "subject:")) and not body_lines:
            subject = line.split(":", 1)[1].strip()
            continue
        body_lines.append(line)
    body = "\n".join(body_lines).strip() or raw
    return {"channel": channel if channel in
            ("whatsapp", "email", "portal", "import") else "import",
            "sender_name": sender, "subject": subject, "body": body,
            "received_at": received}


def parse_eml(raw):
    """ .eml o texto pegado de correo -> payload + clasificación."""
    msg = email.message_from_string(raw or "", policy=policy.default)
    if msg.get("From") or msg.get("Subject"):
        name, addr = parseaddr(str(msg.get("From", "")))
        body = ""
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain":
                    body = part.get_payload(decode=True).decode(
                        part.get_content_charset() or "utf-8", "replace")
                    break
        else:
            payload = msg.get_payload(decode=True)
            body = (payload.decode(msg.get_content_charset() or "utf-8",
                                   "replace") if payload
                    else str(msg.get_payload()))
        return {"channel": "email", "sender_name": name,
                "sender_email": addr,
                "subject": str(msg.get("Subject", "")),
                "body": body.strip(),
                "external_id": str(msg.get("Message-ID", "")).strip("<> "),
                "received_at": str(msg.get("Date", "")) or None}
    parsed = parse_paste(raw, channel="email")
    parsed["sender_email"] = ""
    parsed["external_id"] = ""
    return parsed


def email_config_status():
    """Diseño correo conectado: solo presencia de variables, sin valores."""
    keys = {"imap_host": "LAWLAB_IMAP_HOST", "imap_user": "LAWLAB_IMAP_USER",
            "imap_password": "LAWLAB_IMAP_PASSWORD",
            "gmail_client": "LAWLAB_GMAIL_CLIENT_ID",
            "gmail_refresh": "LAWLAB_GMAIL_REFRESH_TOKEN"}
    return {"configured": {k: bool(os.getenv(v)) for k, v in keys.items()},
            "mode": "imap" if os.getenv(keys["imap_host"]) else
                    "gmail" if os.getenv(keys["gmail_client"]) else
                    "sin_conectar",
            "notice": "Sin conexión real en demo. Al conectar el buzón del "
                      "despacho, cada correo se clasifica: solo consultas "
                      "de cliente pasan a triaje; el resto queda en "
                      "bandeja descartable revisable."}


def whatsapp_verify(mode, token, challenge):
    expected = os.getenv("LAWLAB_WHATSAPP_VERIFY_TOKEN", "")
    if mode == "subscribe" and expected and hmac.compare_digest(
            token or "", expected):
        return challenge
    return None


def whatsapp_signature_ok(raw_body: bytes, header: str):
    secret = os.getenv("LAWLAB_WHATSAPP_APP_SECRET", "")
    if not secret:
        return True  # demo sin secreto: se documenta, no se finge firma
    if not header or not header.startswith("sha256="):
        return False
    digest = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header[7:], digest)


def parse_whatsapp_payload(payload):
    """Meta Cloud API -> payloads de bandeja (solo texto entrante)."""
    out = []
    for entry in (payload or {}).get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            contacts = {c.get("wa_id"): (c.get("profile") or {}).get("name", "")
                        for c in value.get("contacts", [])}
            for msg in value.get("messages", []):
                sender = msg.get("from", "")
                kind = msg.get("type", "text")
                media = {}
                body = ""
                if kind == "text":
                    body = (msg.get("text") or {}).get("body", "").strip()
                elif kind in ("document", "image", "audio", "video"):
                    obj = msg.get(kind) or {}
                    media = {"media_id": obj.get("id", ""),
                             "filename": obj.get("filename", ""),
                             "content_type": obj.get("mime_type", ""),
                             "sha256": obj.get("sha256", ""),
                             "caption": obj.get("caption", "")}
                    body = media["caption"] or f"Adjunto {kind} por WhatsApp"
                else:
                    continue
                out.append({
                    "channel": "whatsapp",
                    "external_id": msg.get("id", ""),
                    "wa_id": sender,
                    "sender_name": contacts.get(sender, ""),
                    "sender_email": "",
                    "subject": "WhatsApp entrante",
                    "body": body,
                    "kind": kind,
                    "media": media,
                    "received_at": msg.get("timestamp"),
                })
    return [p for p in out if p["body"]]
