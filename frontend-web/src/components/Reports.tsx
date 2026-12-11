import { useEffect, useState } from 'react';
import { api } from '../api';
import type { FirmReport } from '../types';

const STATUS_LABEL: Record<string, string> = {
  intake: 'Entrada', estudio: 'Estudio', revision: 'Revisión',
  conciliacion: 'Conciliación', demanda: 'Demanda', cerrado: 'Cerrado',
};

function Bars({ data, labels }: { data: Record<string, number>; labels?: Record<string, string> }) {
  const max = Math.max(1, ...Object.values(data));
  return (
    <div className="stack">
      {Object.entries(data).map(([key, value]) => (
        <div key={key}>
          <div className="row-between"><span>{labels?.[key] ?? key}</span><strong>{value}</strong></div>
          <div className="bar-track"><div className="bar-fill" style={{ width: `${(value / max) * 100}%` }} /></div>
        </div>
      ))}
      {Object.keys(data).length === 0 && <p className="muted">Sin datos todavía.</p>}
    </div>
  );
}

export default function Reports() {
  const [report, setReport] = useState<FirmReport | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { api.reports().then(setReport).catch((e) => setError(String(e))); }, []);
  if (error) return <p className="error">{error}</p>;
  if (!report) return <p className="muted">Cargando informe…</p>;
  const euros = (cents: number) => `${(cents / 100).toLocaleString('es-ES')} €`;
  return (
    <div className="stack">
      <div className="semaphores">
        <div className="semaphore"><strong>{report.total_matters}</strong><span>Expedientes</span></div>
        <div className="semaphore"><strong>{report.deadlines_overdue.length}</strong><span>Plazos vencidos</span></div>
        <div className="semaphore"><strong>{report.deadlines_upcoming_14d.length}</strong><span>Plazos ≤14 días</span></div>
        <div className="semaphore"><strong>{report.tasks_pending}</strong><span>Tareas pendientes ({report.tasks_overdue} vencidas)</span></div>
        <div className="semaphore"><strong>{report.reviews_pending}</strong><span>Revisiones pendientes</span></div>
        <div className="semaphore"><strong>{report.document_requests_pending}</strong><span>Documentos pedidos</span></div>
      </div>
      <section className="panel"><h2>Carga por estado</h2>
        <Bars data={report.by_status} labels={STATUS_LABEL} /></section>
      <section className="panel"><h2>Carga por responsable</h2>
        <Bars data={report.by_responsible} /></section>
      <section className="panel"><h2>Tiempos y honorarios</h2>
        <p>Entrada → demanda: <strong>{report.cycle_days_avg.demanda ?? '—'} días</strong> ·
           Entrada → cierre: <strong>{report.cycle_days_avg.cerrado ?? '—'} días</strong></p>
        <p className="muted small">{report.cycle_note}</p>
        <p>Tiempo registrado: <strong>{report.fees.minutes_total} min</strong> ·
           Pendiente: <strong>{euros(report.fees.amount_cents_by_status.pendiente ?? 0)}</strong> ·
           Facturado: <strong>{euros(report.fees.amount_cents_by_status.facturado ?? 0)}</strong> ·
           Cobrado: <strong>{euros(report.fees.amount_cents_by_status.cobrado ?? 0)}</strong></p>
      </section>
      <section className="panel"><h2>Actividad (30 días)</h2>
        <Bars data={report.audit_last_30d} /></section>
      <div className="row">
        <button className="primary" onClick={() => api.exportReport('csv')}>⬇ Exportar CSV</button>
        <button onClick={() => api.exportReport('json')}>⬇ Exportar JSON</button>
      </div>
    </div>
  );
}
