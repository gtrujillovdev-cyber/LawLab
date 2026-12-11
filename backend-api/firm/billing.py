"""Billing simulado: primera consulta/triaje gratuita; Bizum al contacto real.

Sin pagos reales, sin números reales y sin envíos: el equipo registra la
solicitud cuando el cliente toma contacto con el abogado (persona, teléfono
o WhatsApp) y confirma manualmente la recepción. Al confirmar se genera
justificante y se desbloquea la consulta completa/expediente.
"""
import uuid
from datetime import datetime, timedelta, timezone

CONTACT_CHANNELS = ("persona", "telefono", "whatsapp")
STATUSES = ("pendiente", "enviado", "recibido", "expirado")

SCHEMA = """
CREATE TABLE IF NOT EXISTS billing_payments (
    id TEXT PRIMARY KEY, firm_id TEXT NOT NULL REFERENCES firms(id),
    matter_id TEXT NOT NULL REFERENCES matters(id),
    client_party_id TEXT REFERENCES parties(id),
    concept TEXT NOT NULL DEFAULT 'Consulta con abogado',
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    currency TEXT NOT NULL DEFAULT 'EUR',
    method TEXT NOT NULL DEFAULT 'bizum' CHECK (method = 'bizum'),
    contact_channel TEXT NOT NULL
        CHECK (contact_channel IN ('persona','telefono','whatsapp')),
    status TEXT NOT NULL DEFAULT 'pendiente'
        CHECK (status IN ('pendiente','enviado','recibido','expirado')),
    reference TEXT NOT NULL,
    requested_by TEXT, requested_at TEXT NOT NULL,
    sent_at TEXT, expires_at TEXT NOT NULL,
    received_at TEXT, confirmed_by TEXT,
    receipt_number TEXT DEFAULT '',
    invoice_name TEXT DEFAULT '', invoice_tax_id TEXT DEFAULT '',
    invoice_address TEXT DEFAULT '', invoice_email TEXT DEFAULT '',
    reminder_text TEXT DEFAULT '', reminder_proposed_at TEXT,
    reminder_count INTEGER NOT NULL DEFAULT 0,
    unlocked_at TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    UNIQUE (firm_id, reference)
);
CREATE INDEX IF NOT EXISTS idx_billing_firm
    ON billing_payments(firm_id, matter_id, status);
CREATE UNIQUE INDEX IF NOT EXISTS idx_billing_receipt
    ON billing_payments(firm_id, receipt_number) WHERE receipt_number <> '';
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def ensure_schema(conn) -> None:
    conn.executescript(SCHEMA)


def _row(conn, firm_id, payment_id):
    ensure_schema(conn)
    row = conn.execute(
        "SELECT * FROM billing_payments WHERE firm_id=? AND id=?",
        (firm_id, payment_id)).fetchone()
    return dict(row) if row else None


def _refresh_expiry(conn, payment):
    if payment and payment["status"] in ("pendiente", "enviado") \
            and payment["expires_at"] < _iso(_now()):
        conn.execute(
            "UPDATE billing_payments SET status='expirado', updated_at=? WHERE id=?",
            (_iso(_now()), payment["id"]))
        payment = _row(conn, payment["firm_id"], payment["id"])
    return payment


def list_payments(conn, firm_id, matter_id):
    ensure_schema(conn)
    rows = conn.execute(
        "SELECT * FROM billing_payments WHERE firm_id=? AND matter_id=? "
        "ORDER BY created_at DESC", (firm_id, matter_id)).fetchall()
    return [_refresh_expiry(conn, dict(r)) for r in rows]


def summary(conn, firm_id, matter_id):
    payments = list_payments(conn, firm_id, matter_id)
    received = next((p for p in payments if p["status"] == "recibido"), None)
    active = next((p for p in payments
                   if p["status"] in ("pendiente", "enviado")), None)
    return {
        "first_consultation_free": True,
        "triage_free": True,
        "unlocked": received is not None,
        "unlocked_at": received["unlocked_at"] if received else None,
        "active_payment": active,
        "latest_payment": payments[0] if payments else None,
        "payments": payments,
        "next_step": (
            "Consulta completa desbloqueada." if received else
            "Esperando confirmación manual del Bizum." if active else
            "Triaje gratuito hecho; el cobro nace al tomar contacto "
            "con el abogado."),
    }


def create_request(conn, user, matter, amount_cents, contact_channel,
                   concept="Consulta con abogado", expiry_days=7):
    ensure_schema(conn)
    if contact_channel not in CONTACT_CHANNELS:
        raise ValueError("El cobro solo nace al contacto persona/teléfono/WhatsApp.")
    if amount_cents <= 0:
        raise ValueError("Importe no válido.")
    active = summary(conn, user["firm_id"], matter["id"])["active_payment"]
    if active:
        raise ValueError("Ya hay una solicitud de pago activa para este expediente.")
    now = _now()
    payment_id = uuid.uuid4().hex[:16]
    reference = f"BIZUM-{matter['reference']}-{payment_id[:6].upper()}"
    conn.execute(
        "INSERT INTO billing_payments (id,firm_id,matter_id,client_party_id,"
        "concept,amount_cents,contact_channel,status,reference,requested_by,"
        "requested_at,expires_at,created_at,updated_at) "
        "VALUES (?,?,?,?,?,?,?,'pendiente',?,?,?,?,?,?)",
        (payment_id, user["firm_id"], matter["id"], matter.get("client_party_id"),
         concept.strip() or "Consulta con abogado", amount_cents, contact_channel,
         reference, user["id"], _iso(now),
         _iso(now + timedelta(days=max(1, min(expiry_days, 30)))),
         _iso(now), _iso(now)))
    return _row(conn, user["firm_id"], payment_id)


def _message(payment):
    eur = payment["amount_cents"] / 100
    return (f"Para continuar con la consulta con el abogado, puede abonar "
            f"{eur:.2f} € por Bizum indicando la referencia "
            f"{payment['reference']}. La primera consulta y el triaje "
            f"han sido gratuitos. (Simulación: no se envía ningún mensaje.)")


def mark_sent(conn, user, payment_id):
    payment = _refresh_expiry(conn, _row(conn, user["firm_id"], payment_id))
    if not payment:
        return None
    if payment["status"] != "pendiente":
        raise ValueError("Solo una solicitud pendiente puede marcarse enviada.")
    now = _iso(_now())
    conn.execute(
        "UPDATE billing_payments SET status='enviado', sent_at=?, updated_at=? "
        "WHERE id=?", (now, now, payment_id))
    payment = _row(conn, user["firm_id"], payment_id)
    return {**payment, "proposed_message": _message(payment),
            "sent_external": False}


def confirm_received(conn, user, payment_id):
    payment = _refresh_expiry(conn, _row(conn, user["firm_id"], payment_id))
    if not payment:
        return None
    if payment["status"] == "recibido":
        return payment
    if payment["status"] not in ("pendiente", "enviado"):
        raise ValueError("Una solicitud expirada no puede confirmarse; cree otra.")
    now_dt = _now()
    count = conn.execute(
        "SELECT COUNT(*) FROM billing_payments WHERE firm_id=? "
        "AND receipt_number<>''", (user["firm_id"],)).fetchone()[0]
    receipt = f"REC-{now_dt.year}-{count + 1:04d}"
    now = _iso(now_dt)
    conn.execute(
        "UPDATE billing_payments SET status='recibido', received_at=?, "
        "confirmed_by=?, receipt_number=?, unlocked_at=?, updated_at=? WHERE id=?",
        (now, user["id"], receipt, now, now, payment_id))
    # Desbloqueo: el expediente sale de intake a estudio si seguía ahí.
    conn.execute(
        "UPDATE matters SET status='estudio', updated_at=? "
        "WHERE id=? AND firm_id=? AND status='intake'",
        (now, payment["matter_id"], user["firm_id"]))
    return _row(conn, user["firm_id"], payment_id)


def expire(conn, user, payment_id):
    payment = _row(conn, user["firm_id"], payment_id)
    if not payment:
        return None
    if payment["status"] in ("pendiente", "enviado"):
        now = _iso(_now())
        conn.execute(
            "UPDATE billing_payments SET status='expirado', updated_at=? WHERE id=?",
            (now, payment_id))
        payment = _row(conn, user["firm_id"], payment_id)
    return payment


def propose_reminder(conn, user, payment_id):
    payment = _refresh_expiry(conn, _row(conn, user["firm_id"], payment_id))
    if not payment:
        return None
    if payment["status"] not in ("pendiente", "enviado"):
        raise ValueError("Solo se recuerda una solicitud pendiente o enviada.")
    if payment["reminder_count"] >= 3:
        raise ValueError("Límite de recordatorios propuesto alcanzado.")
    text = ("Recordatorio amable: sigue pendiente el Bizum de la consulta "
            f"con referencia {payment['reference']}. Si ya lo ha realizado, "
            "ignore este mensaje. (Propuesto, no enviado.)")
    now = _iso(_now())
    conn.execute(
        "UPDATE billing_payments SET reminder_text=?, reminder_proposed_at=?, "
        "reminder_count=reminder_count+1, updated_at=? WHERE id=?",
        (text, now, now, payment_id))
    payment = _row(conn, user["firm_id"], payment_id)
    return {**payment, "sent_external": False}


def update_invoice_data(conn, user, payment_id, data):
    payment = _row(conn, user["firm_id"], payment_id)
    if not payment:
        return None
    fields = {k: (v or "").strip() for k, v in data.items()
              if k in ("invoice_name", "invoice_tax_id",
                       "invoice_address", "invoice_email")}
    if fields:
        sets = ", ".join(f"{k}=?" for k in fields)
        conn.execute(
            f"UPDATE billing_payments SET {sets}, updated_at=? WHERE id=?",
            (*fields.values(), _iso(_now()), payment_id))
    return _row(conn, user["firm_id"], payment_id)
