# Estado del proyecto — LawLab

Actualizado: 11 dic 2026. Registro detallado en `SESIONES.md`;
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
- Verificación: 72 tests en verde (RGPD + billing Bizum simulado), build web
  correcto, web por Tailscale 200. Demo para Rafael preparada
  (`docs/DEMO-RAFAEL.md`), nada enviado.
- Refactorización 11 dic 2026: eliminada la alfa v1 completa (API `/api/v1`
  sin autenticación que el frontend no usaba, RAG ChromaDB, case_store,
  ingest/sync_legislation, docs/ALFA.md y sus 7 tests; 25 archivos,
  ~2.193 líneas). API única `/api/v2`. Conservados calculadora,
  confirmación, plantillas y extracción PDF. `scripts/alfa.sh` →
  `scripts/arrancar.sh`. Sin commit ni push.
- Stack: FastAPI + SQLite + Ollama local; frontend React+TS+Vite (PWA).
  Frontend Swift eliminado el 11 dic 2026.

## Git
- `main` al día con origin antes de la capa RGPD; RGPD + billing listos para commit/push con OK de Gabriel.

## Bloqueos / pendientes de terceros
- Validación de Rafael antes de datos reales: plazos (fecha de efectos,
  festivos de sede, supuestos especiales), vigencia del manual, documentos
  y preguntas de triaje, estados del flujo.
- Billing real pendiente de cuenta/precios/factura validados por Bores.
