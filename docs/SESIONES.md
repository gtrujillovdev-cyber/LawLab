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
