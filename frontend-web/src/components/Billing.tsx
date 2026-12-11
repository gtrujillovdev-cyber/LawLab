import { useState } from 'react';
import { api } from '../api';
import { eur, type User } from '../types';

type Payment = {
  id: string; status: string; amount_cents: number; reference: string;
  contact_channel: string; receipt_number?: string; expires_at?: string;
  invoice_name?: string; invoice_tax_id?: string; invoice_email?: string;
  proposed_message?: string; reminder_text?: string;
};
type BillingSummary = {
  first_consultation_free: boolean; unlocked: boolean; next_step: string;
  active_payment?: Payment | null; latest_payment?: Payment | null;
};

const STATUS: Record<string, string> = {
  pendiente: 'Pendiente', enviado: 'Enviado', recibido: 'Recibido',
  expirado: 'Expirado',
};

export default function Billing({ matterId, user, billing, act }: {
  matterId: string; user: User; billing?: BillingSummary;
  act: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const [amount, setAmount] = useState('60');
  const [channel, setChannel] = useState('whatsapp');
  const [invoiceName, setInvoiceName] = useState('');
  const [invoiceTaxId, setInvoiceTaxId] = useState('');
  const [invoiceEmail, setInvoiceEmail] = useState('');
  const [note, setNote] = useState('');
  if (!billing) return null;
  const payment = billing.active_payment ?? billing.latest_payment;
  const staff = user.role !== 'cliente';
  const canConfirm = user.role === 'abogado' || user.role === 'equipo';

  return (
    <section className="panel stack" aria-label="Consulta y pago">
      <h3>Consulta y pago</h3>
      <p>Primera consulta y triaje: <strong>gratuitos</strong>. {billing.next_step}</p>
      {payment && (
        <div className="facts">
          <div><span>Estado Bizum</span><strong>{STATUS[payment.status] ?? payment.status}</strong></div>
          <div><span>Importe</span><strong>{eur(payment.amount_cents / 100)}</strong></div>
          <div><span>Referencia</span><strong>{payment.reference}</strong></div>
          <div><span>Contacto</span><strong>{payment.contact_channel}</strong></div>
          {payment.receipt_number && (
            <div><span>Justificante</span><strong>{payment.receipt_number}</strong></div>)}
        </div>
      )}
      {user.role === 'cliente' && payment && payment.status !== 'recibido' && (
        <p className="muted">Al tomar contacto con el abogado se le indicará el
          Bizum del despacho con esta referencia. Simulación: ningún pago real.</p>
      )}
      {note && <p className="muted">{note}</p>}
      {staff && !billing.unlocked && !billing.active_payment && (
        <form className="inline" onSubmit={(e) => {
          e.preventDefault();
          act(() => api.billingRequest(matterId, {
            amount_cents: Math.round(Number(amount) * 100),
            contact_channel: channel,
          }));
        }}>
          <label>Importe €
            <input inputMode="decimal" value={amount}
              onChange={(e) => setAmount(e.target.value)} required />
          </label>
          <label>Contacto con abogado
            <select value={channel} onChange={(e) => setChannel(e.target.value)}>
              <option value="whatsapp">WhatsApp</option>
              <option value="telefono">Teléfono</option>
              <option value="persona">En persona</option>
            </select>
          </label>
          <button type="submit">Crear solicitud Bizum</button>
        </form>
      )}
      {staff && billing.active_payment && (
        <div className="inline">
          {billing.active_payment.status === 'pendiente' && (
            <button onClick={() => act(async () => {
              const r = await api.billingSend(billing.active_payment!.id);
              setNote(r.proposed_message ?? 'Mensaje propuesto, no enviado.');
            })}>Marcar enviado</button>)}
          <button onClick={() => act(async () => {
            const r = await api.billingReminder(billing.active_payment!.id);
            setNote(r.reminder_text ?? 'Recordatorio propuesto, no enviado.');
          })}>Proponer recordatorio</button>
          {canConfirm && (
            <button onClick={() => act(() =>
              api.billingConfirm(billing.active_payment!.id))}>
              Confirmar Bizum recibido</button>)}
          <button className="ghost" onClick={() => act(() =>
            api.billingExpire(billing.active_payment!.id))}>Expirar</button>
        </div>
      )}
      {staff && payment && (
        <form className="inline" onSubmit={(e) => {
          e.preventDefault();
          act(() => api.billingInvoice(payment.id, {
            invoice_name: invoiceName, invoice_tax_id: invoiceTaxId,
            invoice_email: invoiceEmail,
          }));
        }}>
          <input placeholder="Nombre factura" value={invoiceName}
            onChange={(e) => setInvoiceName(e.target.value)} />
          <input placeholder="NIF factura" value={invoiceTaxId}
            onChange={(e) => setInvoiceTaxId(e.target.value)} />
          <input placeholder="Email factura" value={invoiceEmail}
            onChange={(e) => setInvoiceEmail(e.target.value)} />
          <button type="submit" className="ghost">Guardar datos factura</button>
        </form>
      )}
    </section>
  );
}
