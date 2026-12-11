# LawLab — Base de conocimiento jurídico

Fecha: 11 dic 2026. Encargo de Gabriel: el agente debe incorporar toda la
legislación española de derecho laboral y el manual básico que le pasó Rafa.
Este documento define cómo, sin copiar texto protegido al repositorio.

## Dos capas separadas, nunca mezcladas

1. **Conocimiento público (legislación)**: normas del BOE, versionadas por
   artículo y fecha de vigencia. Es la única fuente que puede fundamentar una
   afirmación jurídica del agente, siempre citada (norma, artículo, versión).
2. **Conocimiento interno del despacho**: el manual básico de Rafa, plantillas,
   criterios y casos previos anonimizados. Orienta el triaje y la redacción,
   pero nunca sustituye a la norma: si manual y BOE discrepan, manda el BOE
   y se marca la discrepancia para revisión del abogado.

Regla dura: **sin fuente citada, no verificado**. Toda respuesta, borrador o
checklist generado muestra sus fuentes; lo que no tenga fuente se etiqueta
como pendiente de verificar y no se presenta como derecho vigente.

## Inventario de normas a ingerir (BOE)

Prioridad 1 (núcleo laboral y procesal):
- Estatuto de los Trabajadores (ET), RD Legislativo 2/2015 — BOE-A-2015-11430.
- Ley Reguladora de la Jurisdicción Social (LRJS/LJS), Ley 36/2011 — BOE-A-2011-15936.
- Ley General de la Seguridad Social (LGSS), RD Legislativo 8/2015.
- Ley de Infracciones y Sanciones en el Orden Social (LISOS), RD Legislativo 5/2000.
- Ley de Prevención de Riesgos Laborales (LPRL), Ley 31/1995.
- Ley de igualdad efectiva de mujeres y hombres, LO 3/2007, y normativa de
  planes de igualdad y registro retributivo.
- Ley de trabajo a distancia, Ley 10/2021.
- Ley de empleo, Ley 3/2023, y normativa de contratación (RD-ley 32/2021).
- Salario mínimo interprofesional y normas anuales de cotización (actualización anual).

Prioridad 2:
- Ley de libertad sindical, LO 11/1985; Estatuto del Trabajo Autónomo, Ley 20/2007.
- Ley de empresas de trabajo temporal, Ley 14/1994.
- Normativa de incapacidad temporal/permanente, desempleo y jubilación (LGSS y desarrollo).
- Procedimiento administrativo común, Ley 39/2015, para actuaciones ante Inspección y SEPE.
- Reglamento de los Servicios de Prevención, RD 39/1997.
- Normativa de registro de jornada, desconexión digital y protección de datos en el trabajo (LOPDGDD).

Capa por caso:
- **Convenio colectivo aplicable** (sectorial/territorial/empresa): se adjunta
  al expediente, no a la base general, porque cambia por cliente y por año.

## Jurisprudencia con búsqueda en internet verificada

Encargo de Gabriel (11 dic 2026): los modelos deben poder consultar internet
para buscar sentencias firmes como apoyo a la hipótesis y estrategia del caso.

Fuentes oficiales/públicas, en este orden:
- CENDOJ / Poder Judicial (buscador de jurisprudencia oficial).
- BOE (normativa y sentencias del Tribunal Constitucional publicadas).
- Tribunal Constitucional y TJUE (CURIA) cuando aplique cuestión de
  constitucionalidad o derecho de la UE.
- Bases comerciales solo si el despacho ya tiene suscripción; nunca scraping
  agresivo ni saltar bloqueos de acceso.

Flujo de verificación, obligatorio antes de incorporar nada al expediente:
1. El abogado aprueba qué se busca: la consulta sale **anonimizada**, con
   términos jurídicos genéricos, sin nombres, empresa ni datos del cliente.
2. Cada sentencia candidata se verifica en la fuente oficial: órgano, fecha,
   número de recurso, ECLI/ROJ si consta y enlace directo a la resolución.
3. Se clasifica su firmeza: **firme**, **no firme** o **doctrina** (p. ej.
   doctrina unificada del TS). Lo no firme se etiqueta como tal y nunca se
   presenta como criterio consolidado.
4. Solo entra al expediente lo que el abogado aprueba, con su cita verificable
   y enlace; queda registrado quién lo incorporó y cuándo (auditoría).

Prohibición expresa: **nunca citar jurisprudencia no verificada**. Es un riesgo
conocido que los modelos inventen sentencias plausibles inexistentes; en
LawLab una sentencia sin verificación en fuente oficial no existe, y el
sistema debe decir «sin jurisprudencia verificada» antes que inventar una.

Los identificadores BOE no listados arriba se verifican en la ingesta contra
la API del BOE; no se inventan.

## Manual básico de Rafa

- Vive en Drive (`DerechoLaboral/Manuales/`), duplicado en la raíz de esa carpeta.
- Se trata como conocimiento interno: se indexa su estructura y sus temas
  para triaje y formación del equipo, sin copiar su texto al repositorio.
- Su análisis de estructura e índice está en `docs/CASOS-REALES-ESTRUCTURA.md`.
- Antes de usarlo como guía operativa, Rafael debe confirmar que sigue
  vigente frente a las reformas posteriores a su edición.

## Ingesta y búsqueda (diseño)

- Ingesta BOE por artículos, idempotente: re-sincronizar actualiza la versión
  sin duplicar fragmentos; cada artículo guarda norma, número, vigencia y
  fecha de la versión consolidada.
- Búsqueda con citas: cada fragmento recuperado devuelve su referencia
  completa para que la interfaz la muestre junto a la afirmación.
- Separación física: índice público (legislación) e índice interno por
  despacho (manual, plantillas, casos anonimizados), con permisos por tenant.
- Actualización programada: revisión de cambios en el BOE y aviso cuando una
  norma usada en expedientes abiertos cambia de versión.

## Estado honesto

- Hecho el 11 dic 2026 (fase 2, esqueleto): `backend-api/firm/knowledge.py`
  (solo stdlib) ingiere por artículos el XML consolidado del BOE de ET
  (BOE-A-2015-11430, 129 artículos) y LRJS (BOE-A-2011-15936, 321 artículos)
  a SQLite local separada `backend-api/data/knowledge.sqlite3` (ignorada por
  git: el texto no va al repo). Idempotencia verificada: re-sync con
  0 insertados y 450 sin cambio; actualiza solo si cambia el hash del
  artículo. Búsqueda citada básica por términos (norma, artículo, id BOE y
  enlace en cada resultado), con tests sobre fixture local sin red.
  Uso: `python -m firm.knowledge sync|search <términos>|stats`.
  Las reglas del motor de plazos se verificaron contra este texto BOE
  (ET art. 59.3; LRJS arts. 65.1-65.2 y 103.1).
- Hecho el 11 dic 2026 (fase 3, IA citada, sin commit): asistente extractivo
  determinista `firm/assistant.py` expuesto en API/UI (pestaña Asistente en
  expediente + buscador de legislación) que responde solo desde fuentes
  recuperadas, cada afirmación con cita `[fuente:artículo]` o
  `[sentencia:ROJ/ECLI]` enlazada, rechazo sin fuente suficiente, hechos
  confirmados separados de la interpretación y revisión humana obligatoria.
  Jurisprudencia **real** CENDOJ/Poder Judicial desde el m4 (sesión con
  cookies+referer; sin ella 403), consulta siempre anonimizada, verificación
  de órgano/fecha/ROJ/ECLI/recurso/enlace oficial en la ficha; la firmeza no
  se afirma porque la ficha no la acredita («firmeza no acreditada en la
  ficha oficial»). No verificada = NO VERIFICADA y no citable. Smoke 11 dic
  2026: «despido improcedente indemnización» → 5 sentencias verificadas
  (p. ej. STSJ PV 4022/2026, ECLI:ES:TSJPV:2026:4022, recurso 2018/2026).
  Manual de Rafa: **no ingerido** (vive en Drive, solo estructura analizada);
  adaptador interno por despacho listo (ingesta de texto fuera del repo,
  aislamiento por tenant), pendiente aportar texto + confirmación de
  vigencia por Rafael. Si manual y BOE discrepan, manda el BOE.
- Pendiente: resto de normas del inventario (LGSS, LISOS, LPRL, igualdad,
  trabajo a distancia… verificando cada id BOE en la ingesta), versionado
  por fecha de vigencia con aviso de cambios, búsqueda semántica/embeddings
  locales, ingesta real del manual, intake guiado y borradores desde
  plantillas con citas.
