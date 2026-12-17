# LawLab — sesiones

## 11 dic 2026 — Retomada en modo orquestador (Goku)

- Gabriel dio el OK a descargar LawLab de Drive y auditarlo, avisando de que
  estaba en fase embrionaria y el planteamiento podía estar mal. Visión: asistente
  para pequeños abogados laboralistas, triaje de clientes y de equipo, resolución
  y redacción de demandas, primera instancia tediosa con revisión humana.
- Descarga recursiva de la carpeta LawLab de Drive a una zona de inspección:
  120 carpetas, 180 archivos, 802.959 bytes, sin errores de descarga y sin tocar
  nada en Drive. Manifiesto con MD5 por archivo en la zona de inspección.
- Integridad: 176 archivos con MD5 idéntico al de Drive. Cuatro JSON bajaron a
  0 bytes (`.vscode/settings.json` y tres `Contents.json` de Assets) y quedan
  por re-descargar. Nombres con caracteres de control en el frontend;
  `LawLab__.xcodeproj.pkgf` es un tar, no una carpeta de proyecto Xcode.
- Auditoría de solo lectura de backend, frontend, scripts, tests y dependencias,
  y extracción de la lógica de negocio real: ver `docs/LOGICA-DE-NEGOCIO.md`.
  Hallazgo principal: tres copias de la calculadora de indemnizaciones que no
  coinciden, tests que copian el código en vez de importarlo, evidencia global
  sin expedientes por caso y plazos procesales inexistentes como lógica.
- Replanteamiento propuesto en el mismo documento: mesa de triaje local para
  pequeños despachos, con expediente persistente, plazos y cálculos
  deterministas, RAG citado y fechado, y borradores con revisión obligatoria.

- Decisión de Gabriel (11 dic 2026, por voz): eliminar todo el frontend Swift,
  porque ya no programa en Swift, y rehacer LawLab como app web. Recomendación
  registrada en `docs/LOGICA-DE-NEGOCIO.md`: backend Python/FastAPI que se queda,
  frontend React + TypeScript + Vite como app web local (PWA), SQLite para
  expedientes. Del Swift solo se rescatan ideas de UX, no código. La eliminación
  física de `LawLab-macOS/` se hará al copiar el proyecto al m4, en rama y sin
  commit ni push sin confirmación.

- Cliente objetivo (Gabriel, 11 dic 2026): LawLab se enfoca directamente al
  despacho Bores y Cía de Sevilla, donde trabaja su amigo Rafael Gutiérrez
  Romero, abogado laboralista allí. Gabriel tiene almacenados algunos casos
  suyos que se pueden localizar para ajustar el producto a casos reales.
  Pendiente confirmar si Rafael validará el producto como experto de dominio.

### Bloqueos

- El contenido descargado no superó una comprobación automática de riesgo de
  ejecución. Hasta que Gabriel dé su OK expreso conociendo ese aviso, no se
  copia al m4 (`~/projects/AI/LawLab`), no se ejecuta código ni tests, no se
  corre git sobre el `.git` descargado y no se desempaqueta el `.xcodeproj.pkgf`.
  Por eso estos documentos viven de momento en la zona de inspección y no en
  `docs/` del proyecto en el m4.
- Xcode no está instalado en el m4: el frontend Swift no compila hasta decidir
  si reinstalarlo. La vía inmediata es el backend Python.

### Pendiente de OK de Gabriel

1. Copiar LawLab al m4 y ejecutar la verificación completa (git, tests, arranque).
2. Hito 1 «Expediente de despido fiable» con Gemini auditor en Antigravity y
   Claude ejecutor, en rama, sin commit ni push sin confirmación.

- Llamada con Gabriel: decisión de eliminar todo el frontend Swift y rehacerlo
  como app web React + TypeScript + Vite; cliente objetivo Bores y Cía (Sevilla),
  Rafael Gutiérrez Romero, laboralista, con casos suyos almacenados por Gabriel.
- Gabriel dio su OK expreso conociendo el aviso de riesgo: «Sí, continúa con
  LawLab». Se procede con el hito 1: copia al m4 sin Swift, calculadora única,
  tests reales y confirmación de datos antes de calcular. Sin commit ni push.
- Hito 1 ejecutado: LawLab copiado al m4 en `~/projects/AI/LawLab` sin frontend
  Swift (0 archivos .swift; git muestra las bajas sin commitear), calculadora
  única, extracción y confirmación separadas, pipeline en dos pasos y tests
  reales: 7 tests de cálculo/confirmación en verde en el m4. El test del
  pipeline necesita FastAPI/pytest, aún no instalados en el m4. Historial git
  verificado: 3 commits en main. Sin commit ni push.
- Casos de Rafael/Bores: no localizados por nombre en Drive ni en
  ~/projects/~/Documents del m4 (profundidad 4). Pendiente que Gabriel diga
  dónde están almacenados o con qué nombre.

- Hito 2 ejecutado el 11 dic tras el «procede» de Gabriel: entorno backend en
  el m4 (venv Python 3.14, FastAPI + pytest, dependencias núcleo ligeras y RAG
  opcional en requirements-rag.txt; cliente Ollama HTTP propio sin LangChain),
  12 tests en verde incluido el pipeline en dos pasos. Expedientes por caso en
  SQLite (`services/case_store.py`, API `/api/v1/cases`) sustituyendo la
  evidencia global en chat, cronología, borradores y evidencia multimodal.
  Esqueleto web React + TypeScript + Vite (PWA) en `frontend-web/` con pantalla
  de expediente de despido (subir, revisar, confirmar, cálculo y borrador);
  build de producción correcto en el m4. Smoke test del backend en el m4:
  estado OK, Ollama en línea, ChromaDB apagado, crear/listar expedientes OK.
  Sin commit ni push. Casos de Rafael sin buscar ni abrir.

- Alfa v0.1 web ejecutada el 11 dic 2026 tras el «continúa con la web» de
  Gabriel (commit previo ec48430, sin push): dashboard de expedientes con
  búsqueda, filtro por estado y contadores; semáforo de salud
  backend/Ollama/Chroma; detalle con documentos, borrado de documento suelto
  y de expediente con confirmación; entrada manual de datos sin PDF;
  cálculo desglosado (meses pre/post reforma 2012 y topes) servido por la
  API; borrador con copiar/descargar; migración SQLite aditiva para bases
  antiguas; arranque en un comando `./run_lawlab.sh` (scripts/alfa.sh,
  backend 127.0.0.1:8000 + web 127.0.0.1:5173, sin Docker) y guía en
  docs/ALFA.md. Solo local, sin autenticación, datos ficticios; casos de
  Rafael sin buscar ni abrir. Sin commit ni push de este hito.

- Fase 1 arquitectura v2 (núcleo del despacho) ejecutada el 11 dic 2026 tras
  aprobación de Gabriel y OK expreso pese al aviso de riesgo: módulo backend
  `backend-api/firm/` (store/security/seed/router, API `/api/v2`) con despacho
  tenant, roles abogado/equipo/administracion/cliente, auth PBKDF2 y sesiones
  con token hasheado, clientes y contrarias, expedientes con estado procesal
  (intake/estudio/revision/conciliacion/demanda/cerrado), actuaciones,
  documentos versionados con sha256, cálculo de despido con confirmación
  guardado en el expediente y auditoría. Aislamiento entre despachos y
  permisos por rol con tests. Frontend por componentes (Login, Dashboard,
  Board kanban, MatterDetail en pestañas, Clients) sustituyendo el monolito;
  responsive móvil. Seed demo ficticio idempotente (`python -m firm.seed`,
  también al arrancar con ./run_lawlab.sh): abogado@/equipo@/admin@/cliente@
  demo.lawlab, contraseña demo1234 solo local, 6 expedientes ficticios.
  Persistencia: SQLite `backend-api/data/firm.sqlite3` con esquema portable;
  PostgreSQL y almacenamiento de objetos pendientes (documentado en
  ARQUITECTURA-V2.md). Verificación: 20 tests en verde (14 previos + 6 fase 1),
  build web correcto, smoke HTTP real (login, dashboard, crear expediente,
  actuación, documento v1/v2, cálculo 27.055,48 €) con limpieza del smoke;
  backend reiniciado y web servida por Tailscale verificada 200. Sin commit
  ni push. Casos de Rafael sin abrir. Siguiente: fase 2 plazos y tareas.
- Fase 2 (plazos, tareas y cola de revisión) ejecutada el 11 dic 2026 tras
  autorización de Gabriel («hacerlo todo», OK expreso pese al aviso de
  riesgo): motor determinista `backend-api/firm/deadlines.py` para la
  caducidad del despido — 20 días hábiles desde la fecha de efectos
  (ET art. 59.3, LRJS art. 103.1; sin sábados/domingos/festivos de la sede,
  agosto y Navidad cuentan), suspensión por papeleta con reanudación al día
  siguiente del acto o tras 15 días hábiles sin celebración (LRJS art. 65.1;
  a los 30 días el trámite se tiene por cumplido, 65.2), semáforo
  vencido/crítico/próximo/ok por días procesales restantes. Reglas
  verificadas contra el texto consolidado del BOE ingerido; festivos semilla
  Sevilla/Andalucía/nacionales 2026-2027 editables por despacho («confirmar
  cada año»). Fechas de partida solo confirmadas por humano (API exige
  `confirmed`); la IA no calcula plazos. **Pendiente de validación por
  Rafael**: fecha de efectos vs. notificación, festivos de la sede concreta,
  supuestos especiales (Administración art. 69 LRJS, abogado de oficio,
  juzgado incompetente, empleador erróneo 103.2), umbrales del semáforo.
  Tareas/checklists asignables por expediente y rol (plantilla documental de
  triaje de despido, CASOS-REALES §5, 12 ítems, sin duplicar), cola de
  revisión (equipo marca listo → expediente a revisión; abogado aprueba o
  devuelve con nota → vuelve a estudio), permisos y aislamiento por despacho
  en todo lo nuevo, seed demo ficticio con fechas relativas a hoy (3 plazos
  en crítico/próximo/suspendido, checklist a medias, 1 revisión pendiente).
  Frontend: inicio «hoy» con vencimientos, cola y mis tareas; vista
  Calendario de plazos por meses con semáforo; pestaña «Plazos y tareas» en
  el expediente; responsive móvil. Conocimiento jurídico (esqueleto):
  `firm/knowledge.py` ingiere ET (129 artículos) y LRJS (321) desde el XML
  consolidado del BOE a SQLite local separada (texto fuera del repo),
  idempotente verificado (re-sync: 0 insertados/450 sin cambio) y búsqueda
  citada básica por términos con tests sobre fixture local; sin embeddings
  ni IA todavía. Verificación: pytest completo en verde, build web correcto,
  smoke HTTP real (login, dashboard con 3 plazos, plazo 2027-01-13,
  checklist 12, tarea hecha, revisión aprobada) con limpieza del smoke;
  backend reiniciado, web por Tailscale 200. Sin commit ni push.

- Fase 3 (IA citada) ejecutada el 11 dic 2026 tras autorización de Gabriel
  (commit de fase 2 hecho: 92617c9; fase 3 sin commit ni push): asistente
  jurídico extractivo determinista `backend-api/firm/assistant.py` que
  responde SOLO desde fuentes recuperadas — legislación BOE por artículo
  (ET 129 + LRJS 321 verificados en `data/knowledge.sqlite3`, fuera del
  repo), conocimiento interno del despacho y jurisprudencia verificada —,
  cada afirmación con cita `[fuente:artículo]`/`[sentencia:ROJ/ECLI]`
  enlazada, rechazo honesto sin fuente suficiente (no responde de memoria),
  hechos confirmados del expediente separados de la interpretación y
  revisión humana obligatoria visible. Sin Ollama en la respuesta (extractos
  literales citados, más seguro); `validate_citations()` deja lista la
  validación de citas para un LLM futuro. **Manual de Rafa NO ingerido**
  (solo se analizó su estructura; vive en Drive): adaptador de conocimiento
  interno por despacho listo (`POST /api/v2/knowledge/internal`, solo
  abogado, texto fuera del repo, aislamiento por tenant con tests) y
  pendiente honesto de aportar el texto y que Rafael confirme vigencia.
  **Jurisprudencia real CENDOJ**: búsqueda oficial en Poder Judicial desde
  el m4 con consulta anonimizada genérica (sin nombres de partes, DNI,
  correos, teléfonos ni importes; jurisdicción social), verificada en smoke
  el 11 dic 2026 («despido improcedente indemnización»: 5 resultados con
  órgano, fecha, ROJ, ECLI, nº de recurso y enlace oficial openDocument;
  p. ej. STSJ PV 4022/2026, ECLI:ES:TSJPV:2026:4022). La ficha CENDOJ no
  acredita firmeza: se marca «firmeza no acreditada en la ficha oficial» y
  nunca se afirma firme/doctrina sin fuente. Sentencia no verificada en
  fuente oficial = NO VERIFICADA y no citable (tests). Si CENDOJ no responde
  (403 sin sesión de navegador; con cookies+referer funciona), estado honesto
  «fuente oficial no disponible», sin inventar. API: `POST /api/v2/assistant/ask`
  (abogado/equipo; cliente y administración fuera), `GET /api/v2/knowledge/search`
  y `/status`, `POST /api/v2/jurisprudence/search`; auditoría sin guardar la
  pregunta. UI: pestaña «Asistente» en el expediente y vista «Legislación»
  (buscador BOE citado + asistente), responsive móvil. Verificación:
  pytest completo 45 en verde (11 nuevos fase 3), build web correcto, smoke
  HTTP real (login demo equipo, pregunta ficticia citada a LRJS art. 110 y
  ET art. 56, rechazo sin fuente, CENDOJ real 5 sentencias verificadas,
  web 5173 200); backend reiniciado con código fase 3. Sin commit ni push.
  Pendientes: ingerir manual de Rafa, resto de normas BOE del inventario,
  embeddings/búsqueda semántica, intake guiado y borradores desde plantillas
  (resto de la fase 3 original), validación por Rafael.

## 11 dic 2026 — Fase 3 commiteada y manual de Rafa ingerido
- Commit local fase 3 (IA citada + jurisprudencia CENDOJ verificada), sin push; 45 tests antes del commit.
- Manual laboral básico de Rafa ingerido como conocimiento interno: 23 páginas, 39 fragmentos citados por página en data/knowledge.sqlite3 (fuera del repo, ignorada por git), aislado por despacho y diferenciado de BOE/jurisprudencia («orienta; si discrepa, manda la norma»). PDF temporal borrado tras indexar; texto del manual no copiado al repo ni a docs. Re-ingesta: scripts/ingest_manual.py. 46 tests en verde. Web Tailscale verificada 200 con backend reiniciado.

## 11 dic 2026 — Fase 4: portal cliente y comunicaciones
- Portal cliente seguro: solo sus expedientes, estado, próximos pasos, plazos seguros, documentos que faltan y documentos visibles/subidos; sin resumen interno, actuaciones, cálculos, borradores, tareas, revisión ni auditoría. Corregida fuga previa del detalle/dashboard de cliente.
- Subida binaria real (máx. 15 MB) a `backend-api/data/uploads/` (ignorado por git) con metadatos, sha256, content-type y versionado; solicitudes de documentos pendientes/recibidas que la subida puede cumplir.
- Comunicaciones por expediente cliente↔despacho, leído/no leído por usuario, bandeja e indicadores en dashboard/nav, plantillas de petición de documentos y acuse, notificaciones solo internas (sin email/WhatsApp), todo auditado y aislado por tenant/rol con tests negativos (otro cliente y otro despacho: 404).
- Frontend: «Mi portal» móvil para cliente, vista Mensajes, pestaña Comunicaciones en expediente y contador de no leídos. Seed demo ficticio con petición de nóminas.
- Verificación: 48 tests en verde (2 nuevos), build correcto, smoke HTTP real en BD temporal (cliente sube PDF, cumple solicitud, mensaje, equipo lo lee y responde con acuse) con limpieza; backend reiniciado y web Tailscale 200. Pendientes: Postgres/almacenamiento de objetos, descarga de archivos, avisos externos y validación de Rafael.

## 11 dic 2026 — Fase 5: escala, informes y segundo despacho
- Segundo despacho demo completo (demo2: 4 roles, 2 expedientes, honorarios/
  tiempo, conocimiento interno ficticio aislado) y alta de despacho por
  administración de plataforma (`POST /api/v2/platform/firms`, flag
  `is_platform_admin`; demo `plataforma@demo.lawlab`). Aislamiento probado:
  expedientes, mensajes, informes y conocimiento de otro tenant no se ven.
- Informes del despacho (`GET /api/v2/reports` + export CSV/JSON auditado):
  carga por estado/responsable, plazos vencidos/próximos 14 días, tareas y
  revisión pendientes, documentos pedidos, tiempos entrada→demanda/cierre
  (aproximados, etiquetados), actividad 30 días y honorarios/tiempo.
  Vista gráfica «Informes» con barras y semáforos. Facturación mínima:
  registro honorarios/tiempo por expediente, sin pagos.
- Escala honesta: índices por tenant, paginación validada (limit≤200) en
  expedientes/partes/tareas/auditoría, límites en honorarios, `/health` y
  `/ready`. Backup/restore local probado (`scripts/backup_lawlab.py`:
  snapshot SQLite + uploads + knowledge en zip fuera del repo; restore a
  directorio nuevo con integrity_check, nunca sobrescribe en sitio).
- Ruta a producción multi-despacho real (pendiente): PostgreSQL con
  migraciones y RLS o filtrado tenant probado, almacenamiento de objetos
  S3-compatible, cola de trabajos, TLS/dominio, copias cifradas fuera del
  Mac con restore probado periódicamente, alta de despachos con invitación
  y verificación, límites de uso, observabilidad y validación de Rafael.
  No se montó Postgres para no cargar el m4.

## 11 dic 2026 — Triaje de entrada (primera instancia antes del abogado)
- Operativa cliente nuevo: relato libre + datos mínimos desde portal cliente
  o equipo (POST /api/v2/triage) crea expediente en intake y ficha interna
  en cola de revisión. Motor por reglas (firm/triage.py, sin LLM):
  clasifica materia (despido/cantidad/incapacidad/modificación/
  acoso-igualdad/convenio/otro), urgencia, banderas de nulidad (embarazo,
  baja IT, representación, discriminación, garantía de indemnidad, cesión
  ilegal, salarios impagados, discapacidad), hechos/cronología propuestos,
  documentos que faltan por materia y preguntas siguientes.
- Plazo potencial determinista de caducidad (20 días hábiles) sobre fecha
  propuesta sin confirmar, con aviso de validación; no sustituye al plazo
  confirmado del expediente.
- Legislación citada en la ficha: artículos BOE ET/LRJS + manual interno por
  página; sin fuente, «sin fuente suficiente». Al cliente solo acuse,
  documentos pedidos y próximos pasos (sin análisis interno ni consejo).
- Abogado/equipo: cola y ficha gráfica, aprobar/editar/rechazar y convertir
  en expediente asignado en estudio con tareas (documentos y preguntas).
  Aislamiento por tenant y permisos probados.
- Verificación: 54 tests en verde (2 nuevos), build correcto, smoke real
  ficticio despido en baja por Tailscale (cliente sin análisis; abogado con
  banderas baja_it+salarios_impagados, plazo potencial y citas ET 54/59,
  LRJS 65 y manual págs. 6/7/10/14). Guion demo con triaje como paso 1.

## 11 dic 2026 — Refactorización: fuera la alfa v1
- Evidencia: frontend solo llama `/api/v2`; arquitectura v2 ya mandaba tirar
  chat/drafting sueltos y RAG sin versionar. La v1 seguía montada sin
  autenticación (riesgo si se exponía por Tailscale).
- Eliminado (25 archivos, ~2.193 líneas): `api/v1/routers/*` (7),
  `services/{agents_service,case_store,llm_service,ollama_client,rag_service}`,
  `models/*`, `core/config.py`, `ingest.py`, `sync_legislation.py`,
  `requirements-rag.txt`, `docker-compose.yml` (Chroma), `docs/ALFA.md`,
  tests alfa/cases/pipeline (7) y re-export de calculadora en rag_service.
  `main.py` sin v1 ni prewarm RAG; requirements sin requests/httpx (httpx
  sigue en requirements-dev); `.gitignore` sin bloques Chroma/Swift;
  `scripts/alfa.sh` renombrado a `scripts/arrancar.sh`; README al día.
- Conservado a propósito: `services/calculator.py` y `confirmation.py`
  (los usa firm/), `templates.py`, `case_extraction.py`, `pdf_text.py`
  (arquitectura: plantillas/extracción para borradores fase 3).
- Tests: 54 → 47 en verde (los 7 retirados probaban solo la alfa), build
  web correcto, smoke: /health 200, /api/v1/* 404, /api/v2 sin auth 401.
- Gemini CLI y Claude CLI en el m4 no respondieron (colgados >2 min, sin
  editar); análisis hecho por Muse con grep de referencias. Sin commit/push.

## 11 dic 2026 — Vías de entrada (pegado, correo, WhatsApp oficial)
- Pegado/reenvío con dedupe por hash y UI móvil; correo .eml clasificado
  consulta vs ruido con motivos (descartable revisable); webhook WhatsApp
  Meta con verificación y firma, sin credenciales reales. Nada se envía solo.
- Estudio y pasos de alta en docs/VIAS-ENTRADA.md. Sin push.

## 11 dic 2026 — Rediseño UI sobrio (rechazo de Gabriel)
- Entrada abogado = «Para firmar»: cola por urgencia/plazo, una tarjeta por caso, acción única.
- Ficha de una columna: qué pasó, propuesta, respuesta cliente, escritos, documentos que faltan, citas desplegables; Aprobar/Editar/Rechazar.
- Sistema visual tinta/marfil, serif titulares, sin emojis/gradientes/semáforos ruidosos; resto en navegación secundaria «Más». Portal cliente mínimo.
- Verificado: build OK, 55/55 tests, capturas móvil/escritorio sin scroll horizontal, Tailscale 200. Sin commit (árbol con refactorización pendiente mezclada) ni push.

## 11 dic 2026 — WhatsApp oficial: conversación y autocompletado
- Simulación completa sin número/credenciales ni envíos: estados, ventana
  24 h/plantillas, opt-in/baja, checklist por materia documento a
  documento, adjuntos con hash/versionado, datos propuestos con
  confirmación humana, recordatorios con límite y respuestas en borrador
  aprobables. Adaptador Meta desactivado sin configuración.
- Webhook crea conversación+triaje+checklist; simulador en «Para firmar».
  Alta Bores, costes, RGPD y pitch en docs/WHATSAPP-API.md. Sin push.

## 11 dic 2026 — Capa RGPD/LGPD verificable
- Nuevo `firm/privacy.py`: registro de tratamientos sembrado por despacho
  (triaje/expediente/comunicaciones/documentos/IA con base jurídica y
  retención), consentimientos opt-in WhatsApp/correo/portal con texto
  versionado 2026-12-11.v1 y prueba fecha/canal, baja inmediata que bloquea
  salientes (portal y WhatsApp sincronizados), solicitudes de derechos con
  plazo 1 mes (oposición retira consentimientos), retención con candidatos
  y ejecución manual abogado/admin (simulación por defecto), incidentes.
- Derechos operativos: export JSON cliente/expediente, rectificación y
  supresión/anonimización con confirmación; expediente cerrado o hold de
  conservación legal conserva metadatos mínimos. Solo abogado/administracion,
  aislamiento por tenant y auditoría de todo. Seudonimización (nombre,
  email, teléfono, DNI/NIE, IBAN) antes de CENDOJ/IA; aviso RGPD versionado
  en acuses de triaje/WhatsApp/portal.
- UI sobria «Privacidad» en Más (abogado/admin) y pestaña cliente (aviso,
  baja, pedir derechos). `docs/RGPD.md`: registro, bases, retención,
  derechos, seguridad, cifrado en reposo/backups cifrados como diseño
  pendiente, brechas 72 h, encargados DPA y checklist Bores.
- Verificación: 70 tests en verde (10 nuevos RGPD), build web OK, smoke con
  instancia temporal (seed + overview: 5 tratamientos, 3 opt-in demo) y web
  5173 200. La demo viva en :8000 sigue con código anterior hasta reiniciarla
  (`scripts/arrancar.sh`). Sin datos reales, sin envíos, sin push.

## 11 dic 2026 — Billing Bizum simulado
- Primera consulta/triaje gratuita; solicitud Bizum solo al contacto real
  con abogado (persona/teléfono/WhatsApp). Estados pendiente/enviado/
  recibido/expirado, confirmación manual equipo/abogado con justificante,
  desbloqueo consulta completa e intake→estudio, datos factura, recordatorio
  propuesto sin enviar. Sin pagos ni números reales. UI en resumen del
  expediente y portal. Detalle en docs/BILLING.md.

## 11 dic 2026 — Bienvenida, cumplimiento y escritos juzgado
- Bienvenida con consentimiento expreso previo en WhatsApp/correo/portal:
  sin ACEPTO no hay triaje ni petición de documentos; prueba versionada.
- Checklist legal operativa en Privacidad/`/compliance`, con bloqueantes
  honestos antes de datos reales. Sin afirmar cumplimiento absoluto.
- Escritos PDF/DOCX formato juzgado A4/Times/paginación, ampliación y
  otrosí. Detalle en docs/BIENVENIDA-CUMPLIMIENTO-ESCRITOS.md.

## 17 dic 2026 — Revisión cruzada de triaje, escritos con cálculo real y descarga segura (Gemini/Antigravity)
- Rama `feat/pre-demo-rafael` (sin tocar `main`, sin push ni envíos; solo datos ficticios).
- Revisión cruzada de `firm/triage.py`: corregidos falsos positivos por subcadena (`ere` en «derecho»/«quiere»), matching de documentos entregados (`parte de baja` y stop-words), regex de salario con símbolo `€` al final de frase y deduplicación de `chronology_proposed`.
- Redacción (`firm/drafting.py`): corregido el mapeo del cálculo confirmado (`improcedente.final`/`objetivo.final` de `calculator.py`, antes buscaba claves inexistentes y no volcaba importes ni en CÁLCULO ni en SUPLICO) y numeración consecutiva de hechos.
- Documentos (`store.py`, `router.py`, `MatterDetail.tsx`, `Communications.tsx`, `api.ts`): descarga segura auditada por versión (`GET /api/v2/documents/{id}/versions/{v}/download`) con aislamiento por tenant, visibilidad cliente/interno, `X-Content-Type-Options: nosniff` y defensa contra path traversal; subida binaria/versiones desde el expediente y descarga desde el portal cliente.
- Flujo «Para firmar» (`SignQueue.tsx`, `App.tsx`): conservar respuesta editada al aprobar triaje, export PDF/DOCX/MD desde «Para firmar», simulador WhatsApp movido fuera del detalle anidado y vistas «Escritos» y «Triaje de entrada» accesibles en el menú «Más».
- Verificación: 80 tests en verde (`pytest -q`, +3 nuevos tests de regresión/integración) y `npm run build` OK (`tsc -b && vite build`).
