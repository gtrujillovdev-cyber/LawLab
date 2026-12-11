import { useEffect, useState } from 'react';
import { api, CaseFile, ExtractedData } from './api';

const euros = (n: number) =>
  n.toLocaleString('es-ES', { style: 'currency', currency: 'EUR' });

export default function App() {
  const [cases, setCases] = useState<CaseFile[]>([]);
  const [selected, setSelected] = useState<CaseFile | null>(null);
  const [client, setClient] = useState('');
  const [company, setCompany] = useState('');
  const [extracted, setExtracted] = useState<ExtractedData | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [result, setResult] = useState<{ calculations: NonNullable<CaseFile['calculations']>; draft: string } | null>(null);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');

  const refresh = async () => setCases(await api.listCases());
  useEffect(() => {
    refresh().catch((e) => setError(`Backend no disponible: ${e.message}`));
  }, []);

  const run = async (label: string, fn: () => Promise<void>) => {
    setBusy(label);
    setError('');
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy('');
    }
  };

  const create = () =>
    run('Creando expediente…', async () => {
      const created = await api.createCase(client, company);
      setClient('');
      setCompany('');
      await refresh();
      setSelected(created);
      setExtracted(null);
      setResult(null);
    });

  const open = (id: string) =>
    run('Abriendo expediente…', async () => {
      const found = await api.getCase(id);
      setSelected(found);
      setExtracted(
        found.start_date
          ? {
              start_date: found.start_date,
              end_date: found.end_date,
              salary: found.salary,
              dismissal_reason: found.dismissal_reason,
              is_disciplinary: found.is_disciplinary,
            }
          : null,
      );
      setResult(
        found.calculations
          ? { calculations: found.calculations, draft: found.draft ?? '' }
          : null,
      );
    });

  const upload = (file: File) => {
    if (!selected) return;
    run('Extrayendo datos del documento…', async () => {
      const res = await api.extract(selected.id, file);
      setExtracted(res.extracted_data);
      setWarnings([...res.errors, ...res.warnings]);
      setResult(null);
    });
  };

  const confirm = () => {
    if (!selected || !extracted) return;
    run('Calculando y redactando borrador…', async () => {
      setResult(await api.confirm(selected.id, extracted));
      await refresh();
    });
  };

  const field = (label: string, key: keyof ExtractedData, type = 'text') => (
    <label>
      {label}
      <input
        type={type}
        value={extracted?.[key] == null ? '' : String(extracted[key])}
        onChange={(e) =>
          setExtracted((prev) =>
            prev
              ? {
                  ...prev,
                  [key]:
                    type === 'number'
                      ? e.target.value === ''
                        ? null
                        : Number(e.target.value)
                      : e.target.value || null,
                }
              : prev,
          )
        }
      />
    </label>
  );

  return (
    <main>
      <header>
        <h1>LawLab</h1>
        <p>Triaje laboral · Bores y Cía · Sevilla</p>
      </header>

      {error && <div className="error">{error}</div>}
      {busy && <div className="busy">{busy}</div>}

      <section className="grid">
        <div className="card">
          <h2>Expedientes</h2>
          <div className="row">
            <input placeholder="Cliente" value={client} onChange={(e) => setClient(e.target.value)} />
            <input placeholder="Empresa" value={company} onChange={(e) => setCompany(e.target.value)} />
            <button onClick={create} disabled={!client || !!busy}>Nuevo</button>
          </div>
          <ul className="cases">
            {cases.map((c) => (
              <li key={c.id}>
                <button className="link" onClick={() => open(c.id)}>
                  {c.client_name || 'Sin cliente'} · {c.company_name || 'Sin empresa'}
                </button>
                <span className="badge">{c.status}</span>
              </li>
            ))}
            {cases.length === 0 && <li>Sin expedientes todavía.</li>}
          </ul>
        </div>

        <div className="card">
          <h2>{selected ? `Expediente: ${selected.client_name}` : 'Selecciona un expediente'}</h2>
          {selected && (
            <>
              <p className="hint">
                1. Sube la carta de despido o la nómina. 2. Revisa los datos extraídos.
                3. Confirma: solo entonces se calcula.
              </p>
              <input
                type="file"
                accept="application/pdf"
                onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
              />
              {selected.documents && selected.documents.length > 0 && (
                <ul>
                  {selected.documents.map((d) => (
                    <li key={d.id}>{d.filename} ({d.chars} caracteres)</li>
                  ))}
                </ul>
              )}
              {extracted && (
                <>
                  {warnings.map((w) => (
                    <div className="warning" key={w}>{w}</div>
                  ))}
                  <div className="form">
                    {field('Fecha de inicio', 'start_date', 'date')}
                    {field('Fecha de despido', 'end_date', 'date')}
                    {field('Salario bruto mensual (€)', 'salary', 'number')}
                    {field('Motivo alegado por la empresa', 'dismissal_reason')}
                    <label>
                      ¿Despido disciplinario?
                      <select
                        value={extracted.is_disciplinary == null ? '' : String(extracted.is_disciplinary)}
                        onChange={(e) =>
                          setExtracted({
                            ...extracted,
                            is_disciplinary: e.target.value === '' ? null : e.target.value === 'true',
                          })
                        }
                      >
                        <option value="">Sin determinar</option>
                        <option value="true">Sí</option>
                        <option value="false">No</option>
                      </select>
                    </label>
                  </div>
                  <button onClick={confirm} disabled={!!busy}>
                    Confirmar datos, calcular y redactar
                  </button>
                </>
              )}
              {result && (
                <div className="result">
                  <h3>Cálculo con datos confirmados</h3>
                  <p>Salario diario: {euros(result.calculations.daily_salary)}</p>
                  <p>Antigüedad: {result.calculations.total_days_worked} días</p>
                  <p>Improcedente: <strong>{euros(result.calculations.improcedente_final)}</strong></p>
                  <p>Objetivo: <strong>{euros(result.calculations.objetivo_final)}</strong></p>
                  <h3>Borrador (revisión obligatoria)</h3>
                  <pre>{result.draft || 'Sin borrador.'}</pre>
                </div>
              )}
            </>
          )}
        </div>
      </section>
    </main>
  );
}
