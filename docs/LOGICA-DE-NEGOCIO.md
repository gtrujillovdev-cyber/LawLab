# LawLab — lógica de negocio real y replanteamiento

Fecha: 11 dic 2026. Estado: hito 1 en curso tras el OK expreso de Gabriel.
Sin commit ni push sin su confirmación.

## 1. Qué bajó de Drive

- 120 carpetas y 180 archivos, 802.959 bytes descargados; sin errores de descarga.
- 176 archivos con MD5 idéntico al de Drive. Cuatro JSON bajaron a 0 bytes y no
  verifican: `.vscode/settings.json` y tres `Contents.json` de `Assets.xcassets`.
  Hay que re-descargarlos por otra vía antes de dar la copia por íntegra.
- Nombres con caracteres de control (`\x13\x01`) en el frontend: las carpetas
  `LawLab__`, `LawLab__Tests`, `LawLab__UITests` y `LawLab__.xcodeproj.pkgf`.
  Este último no es una carpeta `.xcodeproj`: es un archivo tar de 79.360 bytes.
  Sin desempaquetarlo no se puede afirmar que el proyecto Xcode sea recuperable tal cual.
- `.git` presente: rama `main`, remoto `github.com/gtrujillovdev-cyber/LawLab.git`,
  86 objetos. No se ha ejecutado git sobre él (ver bloqueos), así que el estado del
  working tree y del historial está sin verificar.
- Basura de runtime dentro del repo: `__pycache__` (17 `.pyc`), `.pytest_cache`,
  `backend-api/logs/fastapi.log` (223.736 bytes) y `backend-api/dummy.pdf`.

## 2. Qué es de verdad el embrión (código, no README)

Backend FastAPI (`backend-api/`, 20 archivos Python) + app macOS SwiftUI
(`LawLab-macOS/`, 13 archivos Swift). Ollama local (`qwen2.5:7b-instruct` por defecto),
ChromaDB en Docker (puerto 8001), embeddings `all-MiniLM-L6-v2`.

Endpoints reales:

- `POST /api/v1/pipeline/despido`: PDF → extracción JSON con Ollama → RAG → cálculo → borrador.
- `POST /api/v1/chat`: chat con RAG doble (evidencia + ley), streaming SSE y modo
  multi-agente opcional (procesal + jurisprudencia en paralelo, estrategia sintetiza).
- `POST /api/v1/generate`, `/autonomous-draft`, `/drafting/draft`: tres vías distintas
  de redactar escritos que se solapan.
- `POST /api/v1/evidence/pdf|vision|audio`, `/evidence/clear`: ingesta multimodal
  (PyPDF, visión Ollama, Whisper base) a una única colección `case_evidence`.
- `POST /api/v1/analysis/timeline`: cronología extraída por el LLM desde la evidencia.
- `GET /api/v1/status`, `POST /api/v1/ingest`.

Frontend Swift: chat con carpeta de caso (escaneo recursivo, OCR, subida de evidencia),
vista de pipeline, exportación a PDF, ajustes y lanzador de servicios. Los tests Swift
son la plantilla vacía de Xcode.

## 3. Lógica de negocio extraída del código

### Entidades (lo que el código conoce)

- Caso de despido: `start_date`, `end_date`, `salary` (bruto mensual),
  `dismissal_reason`, `is_disciplinary`. Nada más: no hay cliente, empresa,
  categoría, convenio, tipo de contrato ni expediente persistente.
- Evidencia: fragmentos de texto con `source`, `evidence_type` y `timestamp`,
  en una colección global única. No hay separación por caso ni por cliente:
  un caso nuevo exige borrar la evidencia anterior (`/evidence/clear`).
- Ley: fragmentos del Estatuto de los Trabajadores y de la LRJS descargados del BOE
  en XML (`sync_legislation.py`, IDs BOE-A-2015-11430 y BOE-A-2011-15936),
  troceados a 1.000 caracteres con solape de 200, con metadatos de artículo que
  luego se pierden: la recuperación solo devuelve el nombre de la fuente.

### Flujos

1. Pipeline de despido en 4 fases (ingesta PDF, extracción JSON forzada a temperatura 0
   sobre los primeros 4.000 caracteres, RAG sustantivo+procesal, cálculo y redacción).
2. Borrador autónomo: lee toda la evidencia, extrae fechas/salario por heurística
   regex (fecha menor = inicio, mayor = despido, primer importe en euros = salario),
   calcula y pide al LLM análisis de viabilidad + escrito en una sola respuesta.
3. Chat fundamentado: exige citar `[doc:FUENTE]` por afirmación y marca las citas
   como válidas/inválidas según existan en los fragmentos recuperados. Es la mejor
   idea de control de alucinaciones del embrión y hay que conservarla y endurecerla.
4. Cronología del caso y análisis multi-agente por roles (procesal, jurisprudencia,
   estrategia) con prompts que se prohíben invadir el terreno del otro.

### Cálculos (la parte determinista, y su problema)

Hay **tres copias** de la calculadora y no coinciden:

- `services/calculator.py` (la que usa el pipeline): meses = `ceil(días/30,4167)`.
- `services/rag_service.py` (la que usa el borrador autónomo): antigüedad «de fecha
  a fecha» con fracción de mes como mes completo. Es la más correcta de las dos.
- `tests/test_calc.py` y `tests/test_seniority.py`: copias pegadas dentro de los
  tests, que no importan el código real. Son scripts con `print`, no tests pytest.
  El único test real es `test_pipeline.py`, con mocks de PDF y Ollama.

Reglas que sí están codificadas: salario diario = mensual × 12 / 365; improcedente
45 días/año antes del 12/02/2012 y 33 después, con topes de 720/1.260 días;
objetivo 20 días/año con tope de 360 días. Lo que falta: salario anual real con
pagas y variables, antigüedad con contratos sucesivos, nulidad, salarios de
tramitación, finiquito, y cualquier cálculo de plazos procesales (caducidad,
suspensión por conciliación): los plazos solo existen como texto en los prompts.

### Plantillas y fuentes jurídicas

Tres plantillas con huecos (`templates.py`): demanda por despido improcedente,
papeleta de conciliación y reclamación de cantidad (con interés de mora del 10 %
del art. 29.3 ET). En el pipeline se le pasan al LLM como guía sin rellenar;
en `/generate` se rellenan con `format_map` y el LLM «pule» el resultado, con el
riesgo de que altere datos. Fuentes: solo ET y LRJS del BOE. Sin convenios,
sin jurisprudencia, sin fecha de versión consolidada, y re-sincronizar duplica
fragmentos porque nunca se limpia la colección antes de indexar.

### Humo y riesgos del embrión

- «100 % local/off-grid»: cierto para Ollama/Chroma, pero el backend escucha en
  `0.0.0.0`, CORS abierto a `*` y sin autenticación. En una LAN eso expone la
  evidencia de los casos a cualquiera que alcance el puerto 8000.
- Embeddings `all-MiniLM-L6-v2` son flojos en español jurídico; el umbral de
  distancia 1.2 es arbitrario y no está medido.
- Dependencias sin fijar (`>=`), LangChain community (deprecado), Whisper y
  sentence-transformers pesados en la misma imagen; `run_lawlab.sh` lleva la ruta
  absoluta antigua del Mac y nombres con caracteres de control.
- Extracción frágil: truncar a 4.000 caracteres, heurísticas de fechas/importes
  sin confirmación humana y borrador generado aunque falten datos clave.

## 4. Replanteamiento: asistente de primera instancia para pequeños despachos

Cliente objetivo concreto (Gabriel, 11 dic 2026): el despacho Bores y Cía de
Sevilla, donde trabaja su amigo Rafael Gutiérrez Romero, abogado allí. LawLab
se diseña pensando en ese despacho como primer usuario real, no como producto
genérico abstracto; Rafael es el candidato natural a experto de dominio que
valide flujos, plazos, cálculos y plantillas antes de fiarse de ellos.

Visión de Gabriel: asistente con la documentación y la legislación de los
trabajadores para ayudar a pequeños abogados laboralistas en el día a día —
triaje de clientes y de subordinados/equipo, resolución y redacción de demandas—
cubriendo la primera instancia tediosa. No sustituye al abogado: prepara, ordena
y propone; el humano confirma datos, estrategia y firma.

### Producto en una frase

Una mesa de triaje local y privada: entra un caso desordenado (cliente, documentos,
notas de voz) y sale un expediente ordenado con hechos, cronología, plazos,
cálculos verificables, documentos que faltan y borradores listos para revisar.

### Roles

- **Abogado**: decide viabilidad y estrategia, aprueba borradores, firma.
- **Equipo/subordinados**: suben documentos, completan checklists, preparan borradores.
- **Cliente** (intake guiado): cuenta su caso y aporta documentos; el sistema le
  pide solo lo que falta, en lenguaje claro, sin darle consejo jurídico directo.

### Flujo objetivo

1. **Triaje**: clasificar el asunto (despido, cantidad/salarios, sanción,
   modificación sustancial, jornada/vacaciones, finiquito, otros), urgencia por
   plazo y documentación mínima por tipo de asunto.
2. **Intake documental**: PDF, foto, audio y notas; extracción de campos con
   procedencia (documento y página) y confianza; ningún dato entra al cálculo
   sin confirmación humana en una pantalla de revisión.
3. **Expediente**: cliente, empresa, relación laboral, hechos y cronología como
   entidades persistentes por caso (SQLite local), no una colección global.
4. **Plazos deterministas**: motor de plazos con calendario de días hábiles y
   reglas versionadas (caducidad del despido, suspensión por conciliación,
   prescripción de cantidad), validadas por el abogado antes de fiarse de ellas.
   Alertas, nunca solo texto generado por el LLM.
5. **Cálculos deterministas**: una sola calculadora, con tests que importan el
   código real y casos contrastados; salario anual desglosado, no «mensual × 12»
   a ciegas. Cada cifra del borrador enlaza con su cálculo.
6. **RAG citado y fechado**: ET, LRJS y demás normas del BOE con versión
   consolidada y fecha; citas a artículo concreto verificables contra el fragmento
   recuperado (endurecer el `[doc:]` actual); convenios y jurisprudencia, después.
7. **Borradores con revisión obligatoria**: plantilla rellenada de forma
   determinista con los datos confirmados; el LLM solo propone redacción de
   hechos/fundamentos marcados como propuesta. Nada se presenta ni se envía solo.
8. **Privacidad local**: todo en el despacho, cifrado en reposo, autenticación,
   red cerrada por defecto y registro de quién hizo qué en cada expediente.

### Qué se aprovecha, qué se tira, qué falta

- **Se aprovecha**: la idea del pipeline en fases, el cálculo con reforma de 2012
  y topes (versión «de fecha a fecha»), la sincronización BOE por artículos,
  las tres plantillas, el control de citas y la ingesta multimodal.
- **Se tira**: todo el frontend Swift (`LawLab-macOS/`, decisión de Gabriel el
  11 dic 2026: ya no programa en Swift), las copias duplicadas de la calculadora
  y de los tests, la colección global de evidencia, las tres vías de redacción
  solapadas, CORS abierto, `run_lawlab.sh` con rutas fijas y la basura de
  runtime del repo. Del Swift solo se rescatan las ideas de UX (carpeta de caso,
  vista de pipeline, exportación a PDF), no el código.
- **Falta**: modelo de expediente y persistencia, triaje e intake, motor de plazos,
  confirmación humana de datos, autenticación y roles, tests reales, evaluación
  del RAG en español y una segunda materia además de despido (cantidad es la
  candidata natural: ya tiene plantilla).

### Tecnología recomendada (decisión de Gabriel: fuera Swift, app web)

- **Backend: se queda Python + FastAPI.** Ya existe, la lógica jurídica y de IA
  vive ahí (Ollama, RAG, Whisper) y es el stack fuerte de Gabriel. Cambiarlo
  sería rehacer lo único que funciona.
- **Frontend: React + TypeScript + Vite, como app web local (PWA).** LawLab es
  una aplicación de trabajo —tablas de expedientes, formularios de triaje,
  revisión de datos extraídos, editor de borradores, cronologías—, no una web
  de contenido. React es el ecosistema con más componentes y el que mejor
  manejan los agentes; TypeScript da tipos como en Java y evita errores tontos
  con los datos del expediente. Al ser web, funciona en el Mac del despacho,
  en el equipo de los subordinados y en el móvil del cliente para el intake,
  sin Xcode ni App Store. Servida en la red local o por Tailscale, los datos
  no salen del despacho.
- **Alternativas descartadas**: Astro (pensado para contenido, flojo en estado
  de aplicación), Next.js (duplicaría el backend que ya tenemos en FastAPI y
  añade complejidad de servidor), HTMX + plantillas (simple, pero la revisión
  documental y el editor se quedan cortos) y Electron/Tauri (innecesarios si
  la web local cubre el caso; Tauri queda como envoltorio futuro si un despacho
  pide «app instalada»).
- **Datos**: SQLite local con WAL para expedientes (un despacho pequeño no
  necesita servidor de base de datos), archivos del caso en carpeta cifrada y
  ChromaDB solo como índice vectorial reconstruible, nunca como fuente de verdad.

### Siguiente hito propuesto (para OK de Gabriel)

Hito 1 — «Expediente de despido fiable»: copiar el proyecto al m4, recuperar los
4 JSON y el `.xcodeproj`, una sola calculadora con tests reales importando el
código, y pantalla/flujo de confirmación de datos extraídos antes de calcular.
Agentes: Gemini en Antigravity audita este documento contra el código y el
replanteamiento; Claude ejecuta el refactor en rama; Goku orquesta, revisa diffs
y controla versiones. Sin commit ni push sin confirmación de Gabriel.


## 5. Decisiones del 11 dic 2026 (llamada con Gabriel)

- **Fuera Swift**: se elimina todo el frontend macOS Swift; Gabriel ya no programa
  en Swift. El frontend se rehace como app web: React + TypeScript + Vite (PWA
  local), servida en el despacho y usable desde cualquier ordenador, sin App Store.
  El backend Python/FastAPI se queda, con SQLite para expedientes.
- **Cliente objetivo**: el despacho Bores y Cía de Sevilla, donde trabaja Rafael
  Gutiérrez Romero, abogado laboralista y amigo de Gabriel, como primer usuario
  real. Gabriel tiene almacenados algunos casos suyos para ajustar el producto.
- **Hito 1 ejecutado en código**: calculadora única en `services/calculator.py`
  (antigüedad «de fecha a fecha»), extracción heurística en
  `services/case_extraction.py`, puerta de confirmación humana en
  `services/confirmation.py`, pipeline en dos pasos (`/despido` extrae sin
  calcular; `/despido/confirm` calcula y redacta con datos confirmados),
  borrador autónomo bloqueado sin datos confirmados y tests que importan el
  código real. El JSON de `.vscode` se recuperó exacto (MD5 verificado); los
  tres JSON de assets pertenecían al frontend Swift eliminado.
