# LawLab — asistente local para despachos laboralistas

LawLab ayuda a pequeños despachos de derecho laboral español con la primera
instancia tediosa: triaje de cliente nuevo, expedientes, plazos, cálculo
verificable y borradores con revisión humana. Todo en local, sin enviar
datos de clientes fuera del equipo. No sustituye al abogado: una persona
confirma datos, plazos, estrategia y firma.

Cliente objetivo: Bores y Cía (Sevilla), Rafael Gutiérrez Romero.

## Estado: fases 1-5 + triaje (11 dic 2026)

Despacho con tenant, usuarios y roles, kanban, cronología, documentos
versionados, motor de plazos, asistente citado (BOE + manual interno +
jurisprudencia verificada), portal cliente, informes y triaje de entrada.
Todo con datos ficticios de demostración. Estado vivo en
`docs/PROJECT_STATE.md`; arquitectura en `docs/ARQUITECTURA-V2.md`.
Entrada demo: `abogado@demo.lawlab` / `demo1234` (también equipo@,
admin@ y cliente@demo.lawlab).

```bash
./run_lawlab.sh        # backend 127.0.0.1:8000 + web 127.0.0.1:5173
```

## Piezas

- `backend-api/` — FastAPI + SQLite. API única `/api/v2` con autenticación
  (`firm/`); calculadora única en `services/calculator.py` con puerta de
  confirmación (`services/confirmation.py`: extraer no calcula, confirmar
  calcula); plantillas y extracción PDF conservadas para borradores.
  La API v1 de la alfa (sin autenticación, RAG ChromaDB) se eliminó el
  11 dic 2026: el frontend no la usaba.
- `frontend-web/` — React + TypeScript + Vite (PWA local).
- `docs/` — bus del proyecto (PROJECT_STATE/ORDENES/SESIONES/DECISIONES),
  lógica de negocio y guion de demo.
- `scripts/arrancar.sh` — arranque en un comando; `scripts/backup_lawlab.py`
  y `scripts/ingest_manual.py` para copias e ingesta del manual.

## Tests

```bash
cd backend-api && .venv/bin/pytest -q
cd frontend-web && npm run build
```

## Límites actuales

Solo local/Tailscale, datos ficticios. Sin datos reales de clientes hasta
la validación de Rafael (plazos, manual, triaje). Producción multi-despacho
(Postgres, objetos, cola, TLS) pendiente documentado en el bus.
