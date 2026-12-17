# Estado del proyecto — LawLab

Actualizado: 17 dic 2026. Registro detallado en `SESIONES.md`;
arquitectura en `ARQUITECTURA-V2.md`; lógica en `LOGICA-DE-NEGOCIO.md`.

## Qué hay construido y verificado (todo con datos ficticios)
- Fase 1 v2, núcleo del despacho: tenant, roles/auth, clientes/contrarias,
  expedientes por estado procesal, kanban, cronología, documentos
  versionados (sha256), auditoría, aislamiento entre despachos.
- Fase 2, plazos/tareas/revisión: motor determinista de caducidad del
  despido (20 días hábiles, ET 59.3 / LRJS 103.1, suspensión por papeleta
  LRJS 65), semáforo, festivos Sevilla/Andalucía/nacionales editables,
  checklists de triaje, cola de revisión abogado, calendario.
- Fase 3, IA citada: asistente extractivo que responde solo desde fuentes
  (BOE ET 129 + LRJS 321 artículos, manual interno de Rafa 23 págs./39
  fragmentos fuera del repo, jurisprudencia CENDOJ verificada con
  ROJ/ECLI y firmeza no acreditada si la ficha no la acredita).
- Fase 4, portal cliente: solo sus expedientes, subida binaria versionada,
  solicitudes de documentos, comunicaciones cliente↔despacho auditadas.
- Fase 5, escala/informes: segundo despacho demo con aislamiento probado,
  alta de despachos, informes con export CSV/JSON, honorarios/tiempo,
  backup/restore probado. Postgres/objetos/cola/TLS pendientes documentados.
- Triaje de entrada: relato libre → clasificación por materia/urgencia,
  banderas de nulidad, documentos que faltan, preguntas siguientes, plazo
  potencial y legislación citada; al cliente solo acuse y próximos pasos;
  el abogado aprueba/edita/rechaza y convierte en expediente.
- Capa RGPD (11 dic 2026): registro de tratamientos, opt-in/baja por canal
  que bloquea salientes, derechos con plazo 1 mes, export/rectificación/
  supresión con conservación legal, retención manual, incidentes,
  seudonimización previa a CENDOJ/IA y UI Privacidad. Detalle y checklist
  Bores en `docs/RGPD.md`; validación abogado/DPD pendiente.
- Verificación: 80 tests en verde (incluye revisión cruzada de triaje,
  cálculo confirmado en escritos y descarga segura de documentos), build web
  correcto. Demo para Rafael preparada (`docs/DEMO-RAFAEL.md`), nada enviado.
- Avance pre-demo (17 dic 2026, rama `feat/pre-demo-rafael`):
  - Revisión cruzada de `firm/triage.py`: límites de palabra para evitar falsos
    positivos por subcadena (`ere` en «derecho»/«quiere»), detección exacta de
    documentos entregados (`parte de baja` sin falso match por «estaba»),
    extracción de salario con `€` al final de frase y cronología sin fechas
    duplicadas.
  - Redacción de escritos (`firm/drafting.py`): lectura real de los importes
    confirmados de `services/calculator.py` (`improcedente.final`,
    `objetivo.final`, tramos pre/post 2012 y topes) en `CÁLCULO` y `SUPLICO`,
    y numeración correcta de hechos.
  - Documentos (`store.py`, `router.py`, frontend): descarga segura auditada
    por versión (`GET /api/v2/documents/{id}/versions/{v}/download`) con
    aislamiento por despacho, visibilidad cliente/interno, `nosniff` y
    protección contra path traversal; subida binaria y de versiones desde la
    pestaña Documentos del expediente y descarga desde el portal cliente.
  - UI «Para firmar» y navegación: aprobar triaje conserva la respuesta
    editada, exportación PDF/DOCX/MD directa desde «Para firmar», simulador
    WhatsApp fuera del detalle anidado y accesos a «Escritos» y «Triaje de
    entrada» en el menú «Más».
- Refactorización 11 dic 2026: eliminada la alfa v1 completa (API `/api/v1`
  sin autenticación que el frontend no usaba, RAG ChromaDB, case_store,
  ingest/sync_legislation, docs/ALFA.md y sus 7 tests; 25 archivos,
  ~2.193 líneas). API única `/api/v2`. Conservados calculadora,
  confirmación, plantillas y extracción PDF. `scripts/alfa.sh` →
  `scripts/arrancar.sh`. Sin commit ni push.
- Stack: FastAPI + SQLite + Ollama local; frontend React+TS+Vite (PWA).
  Frontend Swift eliminado el 11 dic 2026.

## Git
- `main` sincronizada con `origin/main` en `e2986d1`.
- Trabajo de avance pre-demo en rama `feat/pre-demo-rafael` (commit local, sin
  push ni merge a `main` hasta OK de Gabriel).

## Bloqueos / pendientes de terceros
- Validación de Rafael antes de datos reales: plazos (fecha de efectos,
  festivos de sede, supuestos especiales), vigencia del manual, documentos
  y preguntas de triaje, estados del flujo.
- Billing real pendiente de cuenta/precios/factura validados por Bores.
