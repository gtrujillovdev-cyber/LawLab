# LawLab — Estructura de casos reales (análisis anonimizado)

Fecha: 11 dic 2026. Alcance: análisis de **solo estructura y patrones** de los
3 casos de la carpeta de casos de Drive (9 archivos: PDF, DOCX, PAGES y TEX)
más la skill interna de redacción de demandas de despido. Sin nombres de
personas ni empresas, sin DNI, direcciones, fechas exactas ni importes
exactos: los casos se citan como **Caso A, B y C**, con antigüedades y
cantidades en bandas. Las copias temporales de trabajo se borraron tras el
análisis. Sirve para diseñar modelo de datos, triaje, checklist y fase 2
(plazos/tareas) sobre `docs/ARQUITECTURA-V2.md`; no es consejo jurídico y
toda regla de plazo/cálculo debe validarla el abogado antes de codificarla.

## 1. Qué hay en cada caso (inventario por tipo, no por contenido)

| Caso | Documentos presentes | Fase procesal que refleja |
|---|---|---|
| A | Demanda de despido + reclamación de cantidad (PDF, ~6 págs.); decreto judicial que admite la demanda y señala conciliación y juicio (PDF, ~3 págs.) | Demanda presentada y admitida; vista señalada |
| B | Solo la carta de despido de la empresa (PDF escaneado, ~4 págs.) | Intake: aún no hay escrito del despacho |
| C | Demanda de despido nulo/subsidiariamente improcedente + cantidad (DOCX extenso); ampliación de demanda por hecho nuevo (DOCX y su duplicado en PAGES); informe jurídico-laboral interno (PDF y su fuente TEX, ~19 págs.); resolución/informe de la Inspección de Trabajo (PDF escaneado, 11 págs., sin capa de texto) | Caso maduro: demanda + prueba oficial sobrevenida + ampliación |

Patrones de inventario que el modelo debe asumir:

- **El expediente real es heterogéneo y parcial**: un caso puede ser solo una
  carta (B) y otro acumular demanda, ampliación, informe interno y resolución
  oficial (C). Nada de «expediente completo» como requisito de alta.
- **Duplicados por formato y versión**: el mismo escrito existe en DOCX y
  PAGES; el informe en TEX (fuente) y PDF (salida). Documento = entidad con
  versiones y formatos, no un archivo suelto (coherente con ARQUITECTURA-V2).
- **Escaneados sin OCR**: la resolución de Inspección es imagen pura; la carta
  del Caso B también viene de escaneo. Sin OCR en la ingesta, la extracción
  automática devuelve vacío en documentos decisivos.
- **Documentos de tres orígenes**: empresa (carta de despido), despacho
  (demanda, ampliación, informe), órganos oficiales (decreto judicial,
  Inspección). El campo `origen` es imprescindible para cronología y prueba.
- **La prueba documental se numera y se cita en el texto** («como documento
  n.º X»): en el Caso C la demanda cita más de una docena de documentos y la
  ampliación continúa la numeración con el informe oficial nuevo. LawLab
  necesita numeración documental estable por expediente y referencias
  cruzadas hecho ↔ documento.

## 2. Flujo procesal que se repite (orden de los hechos, no de los archivos)

1. **Relación laboral**: inicio, tipo de contrato, categoría/grupo, convenio,
   jornada, salario. En el Caso A hay un tramo previo vía ETT antes de la
   integración en la empresa: la antigüedad no es una sola fecha, puede ser
   una cadena de contratos/empleadores.
2. **Hechos previos relevantes**: en A y C aparecen situaciones de baja
   médica/enfermedad y, en C, un accidente de trabajo y condición de
   representante de los trabajadores. Son «banderas de nulidad» que el triaje
   debe preguntar siempre, no descubrir al redactar.
3. **Carta de despido** (disciplinario en los tres casos): imputa hechos,
   invoca causa del art. 54 ET y el convenio, fija fecha de efectos. En C
   hubo incluso una primera carta, alegaciones del trabajador y una segunda
   carta: la carta es un **evento versionable**, no un dato único.
4. **Requisitos formales discutidos**: audiencia previa, expediente
   contradictorio si hay representación, prescripción de las faltas
   imputadas, concreción de hechos en la carta. Cada uno es un campo
   sí/no/no consta con su documento de respaldo.
5. **Conciliación previa**: papeleta ante el órgano de conciliación (CMAC) e
   intento previo como requisito; en A consta interpuesta y pendiente de
   resultado al demandar; en C consta intentada con resultado. Estado y
   fechas de la conciliación afectan a la caducidad: son datos de plazo,
   no texto libre.
6. **Demanda**: despido con pretensión principal (nulidad en C; improcedencia
   o nulidad en A) y subsidiaria, **acumulada con reclamación de cantidad**
   en A y C. La acumulación es lo normal, no la excepción.
7. **Decreto de admisión y señalamiento** (A): admite, señala conciliación y
   juicio en el mismo acto, requiere acreditar representación en plazo
   (diez días en el decreto analizado), ordena citaciones y requerimientos
   documentales a la demandada, y advierte del recurso contra el decreto sin
   efectos suspensivos.
8. **Hecho nuevo y ampliación** (C): una actuación de la Inspección posterior
   a la demanda genera ampliación (art. 85.1 LRJS) que incorpora hechos,
   aporta el informe oficial como documento numerado y mantiene las
   pretensiones. El expediente debe soportar «evento sobrevenido → escrito
   de ampliación» sin rehacer el caso.
9. **Informe interno previo/paralelo** (C): análisis largo que ordena hechos,
   causas, incumplimientos, estrategia (nulidad principal, improcedencia
   subsidiaria) y reclamaciones económicas con cuadro-resumen. Es la pieza
   de «preparación» que LawLab debería generar como borrador revisable, no
   como escrito procesal.

## 3. Anatomía de los escritos que salen

Demanda y ampliación comparten esqueleto (confirmado por la skill interna):

1. Encabezado al Juzgado de lo Social; identificación de letrado y poderdante.
2. Objeto del escrito (formular demanda / ampliación).
3. **HECHOS** numerados en ordinales. Orden típico: condiciones laborales →
   carta y motivos imputados → refutación y contexto (baja, accidente,
   representación, huelga u otros derechos) → defectos formales →
   calificación pretendida → conciliación previa. En A los hechos agrupan
   subapartados (improcedencia / nulidad / indemnización adicional por
   vulneración de derechos); en C son más numerosos y cronológicos.
4. **FUNDAMENTOS DE DERECHO** en romanos, con bloque fijo inicial:
   I. Legitimación, II. Jurisdicción, III. Competencia, IV. Procedimiento,
   V. Acumulación de acciones, VI. Asunto de fondo. El fondo cita ET
   (arts. 54, 55, 56, 60), LRJS (arts. 21.2, 63, 85, 90), CE y, según el
   caso, LGSS (recargo de prestaciones, art. 164), LPRL y LISOS.
5. **SUPLICO**: pretensión principal y subsidiaria, readmisión o
   indemnización a elección según art. 56 ET, cantidad acumulada con
   intereses de demora (art. 29 ET), costas. Cantidades en letra y cifra.
6. **Otrosíes**: primero, defensa letrada (art. 21.2 LRJS); segundo,
   proposición de prueba con subsección PRUEBAS (interrogatorio, documental
   numerada, testifical); tercero si aplica, aportación de documentos nuevos.

Informe interno (C), estructura distinta y reutilizable como plantilla de
análisis: datos identificativos del caso → descripción y cronología del
hecho central → causas constatadas por la Inspección → incumplimientos
normativos → despido: nulidad y/o improcedencia → reclamaciones económicas
(indemnización, recargo de prestaciones, daños y perjuicios) con
cuadro-resumen → actuaciones oficiales → conclusiones y petición formal.

Formato del despacho (skill): DOCX con estilos propios heredados de una
demanda modelo, Times New Roman 12 pt (títulos 14), interlineado 1,5,
negritas sistemáticas (partes, ordinales, conceptos clave, cantidades,
punteros documentales) y cursiva solo para transcribir documentos ajenos.
**Riesgo detectado**: partir del DOCX de un caso real como plantilla arrastra
datos del caso anterior (metadatos, restos de texto, bookmarks). LawLab debe
usar una plantilla limpia del despacho, nunca un escrito de otro cliente.

## 4. Datos que se repiten y campos que necesita el modelo

Frente al embrión actual (inicio, fin, salario mensual, motivo, disciplinario),
los casos reales exigen como mínimo:

**Trabajador/cliente**: identidad y contacto; categoría/grupo profesional;
convenio aplicable; tipo de contrato y cadena de contratos (incl. ETT y
sucesiones); fecha de inicio y antigüedad reconocida; jornada; salario
desglosado (base, complementos, pagas, variables/dietas) y salario diario
regulador; banderas: representación sindical/legal, baja médica/IT,
accidente de trabajo, discapacidad, embarazo/maternidad, huelga u otro
derecho ejercido, sanciones previas.

**Empresa/contraria**: identidad, centro de trabajo, convenio, tamaño
(relevante p. ej. para umbrales de despido colectivo, discutidos en A),
representación procesal.

**Despido (evento, versionable)**: tipo (disciplinario en los 3; prever
objetivo/colectivo), fecha de la carta, fecha de efectos, fecha de
notificación/recepción, causa invocada (art. 54.2 ET y precepto del
convenio), hechos imputados con sus fechas (para prescripción, art. 60 ET),
audiencia previa sí/no, expediente contradictorio sí/no, finiquito y
liquidación, preaviso.

**Pretensiones y cálculo**: calificación pedida principal/subsidiaria
(nulo/improcedente), opción readmisión-indemnización y quién la ejerce,
salarios de tramitación, indemnización en banda según antigüedad (corta en
A, larga —más de una década— en C, con indemnización en decenas de miles de
euros y cantidad acumulada en miles), reclamación de cantidad por conceptos
(dietas, diferencias salariales, vacaciones) con intereses art. 29 ET,
indemnización adicional por vulneración de derechos fundamentales, recargo
de prestaciones y daños cuando hay accidente. Cada importe: concepto,
periodo, origen documental y estado de confirmación humana.

**Procedimiento**: órgano de conciliación, fecha de papeleta, fecha y
resultado del acto; juzgado y nº de procedimiento; fecha de demanda, decreto
de admisión, señalamiento de conciliación y juicio; requerimientos y sus
plazos; ampliaciones y hechos nuevos; sentencia y recurso en su caso.

**Documento**: tipo (carta, nómina, contrato, vida laboral, parte de baja,
informe Inspección, decreto, demanda…), origen, fecha del documento, fecha
de recepción, nº de orden en la prueba documental, versión/formato, OCR y
texto extraído, datos propuestos y confirmación.

**Hecho**: descripción, fecha o rango, documentos que lo respaldan, escrito
en el que se alega (demanda/ampliación) y ordinal. La cronología sale de
hechos fechados, no de un resumen libre del LLM.

## 5. Checklist documental implícita (lo que los escritos dan por necesario)

- Carta(s) de despido y justificante de recepción; alegaciones previas si las hubo.
- Contrato(s), incluida etapa ETT/sucesión; vida laboral; nóminas recientes
  y del periodo reclamado; convenio colectivo aplicable.
- Finiquito/liquidación y justificantes de pago; dietas y variables.
- Partes de baja/alta médica y de accidente; informes de mutua/servicio de prevención.
- Acreditación de representación de los trabajadores, si aplica.
- Papeleta de conciliación y acta/resultado.
- Expediente disciplinario/audiencia previa, si la empresa lo tramitó.
- Denuncia e informe/resolución de la Inspección de Trabajo, si existe.
- Decreto de admisión y señalamiento; requerimientos judiciales.
- Testigos: identidad y qué hecho acredita cada uno (la testifical se propone
  con nombres y rol, no genérica).

## 6. Plazos que aparecen y qué debe hacer la fase 2

- **Caducidad de la acción de despido** y su suspensión por la conciliación
  previa: el par fecha de efectos ↔ papeleta ↔ demanda es el cálculo
  crítico; hoy no está en el código. Motor determinista con días hábiles y
  festivos del partido judicial, nunca el LLM.
- **Prescripción de faltas** imputadas en la carta (art. 60 ET): exige fecha
  de cada hecho imputado y de conocimiento empresarial.
- **Plazo del decreto** para acreditar representación (diez días en A) y
  requerimientos documentales a la contraria con antelación a la vista.
- **Señalamiento** de conciliación y juicio: hito con preparación previa
  (prueba, testigos, documental numerada cerrada).
- **Hecho nuevo** (informe oficial posterior): ventana para ampliar demanda
  antes de la vista (art. 85.1 LRJS); tarea automática al registrar un
  documento oficial nuevo en un caso ya demandado.
- **Recurso contra el decreto** sin efectos suspensivos: plazo corto a
  controlar aunque no paralice el señalamiento.
- Avisos escalonados y confirmación humana de cada fecha origen; toda fecha
  extraída por IA nace «propuesta» y no alimenta plazos hasta confirmarse.

## 7. Triaje guiado que se deduce (preguntas en orden)

1. ¿Hay carta de despido? Fecha de efectos y de recepción → arranca caducidad.
2. ¿Tipo de despido y causa invocada? ¿Hechos imputados con fechas?
3. ¿Audiencia previa / expediente contradictorio? ¿Representación del trabajador?
4. Banderas de nulidad: baja/IT, accidente, embarazo, discapacidad, huelga,
   garantía de indemnidad, derechos fundamentales.
5. Condiciones: inicio y cadena de contratos (ETT), categoría, convenio,
   jornada, salario desglosado y nóminas disponibles.
6. ¿Conciliación presentada/celebrada? Fechas y resultado.
7. Cantidades pendientes (dietas, diferencias, vacaciones) para acumular.
8. Documentos que faltan según checklist §5 → tareas asignables al equipo.
9. Pretensión principal/subsidiaria y estimación en bandas para revisión
   del abogado antes de redactar.

## 8. Conclusiones accionables

1. Modelar **despido como evento versionable** y **antigüedad como cadena de
   contratos**; una fecha de inicio y un salario mensual no bastan.
2. **Acumulación despido + cantidad** como flujo por defecto, con conceptos
   económicos itemizados y origen documental por importe.
3. **Banderas de nulidad** como campos estructurados del triaje (baja,
   accidente, representación, huelga…), porque deciden la pretensión principal.
4. **OCR obligatorio** en ingesta (escaneados oficiales y cartas) y
   numeración documental estable con referencias hecho ↔ documento.
5. **Plantilla limpia del despacho** para DOCX; prohibido heredar el escrito
   de otro caso como base.
6. Fase 2: motor de plazos sobre fechas confirmadas (caducidad/suspensión,
   prescripción de faltas, plazos de decreto, señalamiento, ventana de
   ampliación) con tareas derivadas de la checklist.
7. El informe interno del Caso C es el modelo de «análisis previo» a generar
   como borrador revisable: cronología, causas, incumplimientos, estrategia
   principal/subsidiaria y cuadro económico en bandas hasta confirmar datos.

## 9. Manual laboral básico y corpus legislativo (añadido 11 dic 2026)

El manual que el despacho pasó como formación básica (PDF de 23 páginas,
unas 5.900 palabras, duplicado en la raíz de la carpeta y en su subcarpeta de
manuales con idéntico tamaño) se analizó solo por su índice y estructura, sin
copiar su texto al repo. Es material interno de formación, no una fuente
jurídica citable.

### 9.1 Qué cubre (índice resumido)

1. **Presentación y metodología** de aprendizaje y una «pirámide» de fuentes:
   Derecho UE/Constitución, Estatuto de los Trabajadores, convenio colectivo,
   contrato.
2. **Temario teórico en 6 módulos**: jerarquía normativa y convenio/REGCON;
   relación laboral, modalidades contractuales, periodo de prueba, jornada y
   registro; movilidad funcional y modificación sustancial; incapacidad
   temporal y accidente de trabajo; despido disciplinario, objetivo y
   calificaciones; caducidad, conciliación previa (SMAC/CMAC) e inversión de
   la carga de la prueba. Cada epígrafe se ancla a artículos del ET, la LGSS
   o la LRJS.
3. **Filosofía y reglas prácticas del despacho**: cómo se trabaja un caso,
   tipos de despido explicados en lenguaje llano y criterios operativos
   (revisar fecha y firma de cada papel que trae el cliente, trabajar siempre
   con el convenio vigente en la mano, instruir al trabajador a firmar «no
   conforme» con fecha, preferencia del despacho sobre dónde cerrar
   acuerdos).
4. **Guía visual de consulta rápida** («semáforo») de conceptos y plazos.
5. **Glosario de 55 conceptos** de la A a la Z (convenio, condición más
   beneficiosa, falso autónomo, salario y complementos, jornada, despidos,
   finiquito, IT, recargo de prestaciones, caducidad, prescripción, papeleta).
6. **Anexo de 50 preguntas y respuestas para clientes** en lenguaje sencillo.
7. **Aplicación supletoria**: papel del Código Civil y la LEC cuando la norma
   laboral no regula algo, y epílogo de trato al cliente.

Utilidad directa para LawLab: el temario da el mapa de materias del triaje,
el glosario da el vocabulario controlado para clasificar casos y explicar al
cliente, las preguntas frecuentes dan la base del portal/FAQ de cliente, y
las reglas prácticas del despacho se convierten en checklist y tareas
(§5 y §7). La guía de plazos es el germen, en papel, del motor de fase 2.

### 9.2 Huecos frente a la legislación vigente

El manual es básico y de formación; no puede ser la base normativa del
sistema. No consta en él, o solo se menciona de pasada:

- Igualdad y no discriminación (planes de igualdad, registro salarial y
  auditoría retributiva, protocolos de acoso, Ley integral de igualdad de
  trato), conciliación y permisos familiares recientes, trabajo a distancia
  y desconexión digital, protección de datos y derechos digitales.
- Prevención de riesgos desarrollada (solo mención), pese a que el Caso C
  gira sobre accidente, Inspección, recargo de prestaciones y LPRL/LISOS.
- Contratas y subcontratas, cesión ilegal, ETT y sucesión de empresa
  (relevantes: el Caso A tiene tramo vía ETT), despido colectivo y ERTE en
  detalle, representación colectiva, libertad sindical y huelga.
- Procedimiento completo LRJS: requisitos de la demanda, prueba, sentencia,
  recursos (suplicación), ejecución, FOGASA en detalle e intereses.
- Seguridad Social más allá de IT/accidente: desempleo, incapacidad
  permanente en detalle, jubilación, cotización.
- Jurisprudencia, doctrina del Tribunal Supremo/Constitucional y criterios
  recientes (p. ej. audiencia previa en el despido disciplinario), que en
  los casos reales sí aparecen como argumentos.
- Sin fecha de vigencia normativa ni referencias BOE: cifras como el SMI o
  plazos simplificados quedan obsoletos en silencio. Toda regla extraída del
  manual debe verificarse contra la norma vigente antes de codificarla.

### 9.3 Cómo encaja: tres capas de conocimiento separadas

1. **Conocimiento público y citable (BOE)**: «toda la legislación española de
   derecho laboral» como corpus versionado por norma, artículo y fecha de
   vigencia — CE, ET, LRJS, LGSS, LPRL, LISOS, libertad sindical, igualdad y
   no discriminación, trabajo a distancia, ETT, empleo, normas de FOGASA y
   de despido colectivo, entre otras — más convenios colectivos localizados
   vía REGCON por caso. Es la única capa que puede citarse en un escrito, y
   siempre con artículo y versión.
2. **Conocimiento interno del despacho**: el manual básico, la skill de
   redacción de demandas, plantillas limpias, filosofía y reglas prácticas.
   Orienta triaje, tono, checklist y formación del equipo; nunca se cita
   como autoridad en una demanda y sus criterios se marcan como «criterio
   del despacho», no como norma (p. ej. dónde cerrar acuerdos). Acceso por
   rol y sin salir del despacho; el texto del manual no se copia al repo,
   se indexa en el almacén privado del despacho con su procedencia.
3. **Conocimiento del caso**: documentos y hechos confirmados del
   expediente (§4), aislado por cliente y con auditoría.

Regla de oro derivada: si el manual y el BOE discrepan, manda el BOE vigente
y se anota la discrepancia para actualizar el manual; si la IA afirma algo
jurídico, cita la capa 1 o lo marca como no verificado.
