# Demo LawLab para Rafael (Bores y Cía)

Objetivo: que Rafael vea en 10 minutos si LawLab le quita trabajo tedioso sin
quitarle el control, y que valide plazos, estados e intake con su criterio.

Acceso (solo demo, datos ficticios): https://mac-air-m4.tailb2834f.ts.net/
Usuarios: `abogado@demo.lawlab`, `equipo@demo.lawlab`, `cliente@demo.lawlab`
(contraseña `demo1234`). Entrar como abogado; cliente solo para el portal.

## Guion de 10 minutos

1. **Triaje de entrada (2 min).** Cliente nuevo con una pregunta: entra el
   relato (portal o equipo) y LawLab clasifica la materia, detecta banderas
   de nulidad (baja, embarazo, representación…), calcula el plazo potencial
   de caducidad, pide los documentos que faltan y deja la ficha citada
   (BOE + manual) en tu cola de revisión. Al cliente solo acuse y documentos
   pedidos, sin valoración jurídica. Decir: «La primera instancia tediosa
   la hace LawLab; tú revisas la ficha y decides». Convertir en expediente
   asignado genera las tareas.
2. **Hoy en el despacho (1 min).** Semáforos por estado, cola de revisión,
   plazos y mensajes sin leer. Decir: «Esto es lo primero que verías cada
   mañana: qué vence, qué espera tu revisión y qué te ha mandado el cliente».
3. **Tablero kanban (1 min).** 6 expedientes ficticios en intake → estudio →
   revisión → conciliación → demanda → cerrado. Preguntar si esos estados
   son los suyos o sobra/falta alguno.
4. **Expediente y cronología (2 min).** Abrir el de revisión: resumen,
   actuaciones en orden, documentos versionados. Decir: «Nada se sobrescribe;
   cada versión y cada cambio queda auditado con quién lo hizo».
5. **Plazos, tareas y revisión (2 min).** Plazo de caducidad calculado por
   reglas (no por IA), calendario, tareas con checklist de triaje y cola
   equipo → abogado. Decir: «El equipo prepara; tú apruebas. Los plazos los
   calcula código con tests, pero las reglas las tienes que validar tú».
6. **Cálculo confirmado (1 min).** Indemnización desglosada solo tras
   confirmar fecha de inicio, despido y salario. Decir: «Sin tu confirmación
   no hay cifras; la IA propone datos, tú los validas».
7. **Asistente citado (2 min).** Pregunta de despido: responde citando
   artículo del BOE, página del manual del despacho y jurisprudencia del
   CENDOJ verificada (órgano, fecha, ROJ/ECLI, enlace). Decir: «Si no hay
   fuente, lo dice. No cita sentencias de memoria y la firmeza solo se
   afirma si la ficha la acredita».
8. **Portal cliente y mensajes (1 min).** Entrar como cliente: ve solo su
   caso, documentos que faltan, sube el documento pedido y escribe al
   despacho. Sin notas internas ni cálculos.
9. **Informes (30 s).** Carga por estado/responsable, plazos próximos,
   tiempos del caso y exportación. Cerrar: «¿Qué te sobra, qué te falta y
   qué necesitarías para probarlo con un caso real tuyo?».

## Qué NO prometer

- Nada de datos reales todavía: demo con datos ficticios, sin PostgreSQL ni
  copias externas; antes de casos reales toca endurecer y validar.
- Los plazos no están validados por un laboralista: son reglas codificadas
  pendientes de su revisión (festivos de Sevilla incluidos).
- La IA no sustituye al abogado: prepara, ordena y propone; él decide y firma.
- Sin avisos externos (email/WhatsApp) aún (subida y descarga segura de documentos ya operativas en local).

## Preguntas de validación para Rafael

1. Plazos: ¿caducidad, suspensión por conciliación y festivos están bien
   planteados? ¿Qué plazos te quitan el sueño y deben avisar antes?
2. Intake: ¿qué documentos pides siempre al cliente en un despido? ¿Qué
   preguntas de triaje no pueden faltar (nulidad, garantía de indemnidad…)?
3. Estados: ¿intake/estudio/revisión/conciliación/demanda/cerrado refleja tu
   flujo o lo partimos distinto?
4. Manual: ¿sigue vigente frente a las últimas reformas? ¿Qué apartados
   actualizarías y qué conocimiento interno más meterías?
5. Equipo: ¿quién prepararía qué? ¿La cola de revisión encaja con tu equipo?
6. ¿Qué te sobra, qué te falta y qué tendría que hacer para que lo probaras
   con un caso real?

## Checklist de Gabriel

- Antes: abrir la URL y entrar como abogado y cliente; comprobar semáforos,
  kanban con 6 expedientes y un plazo visible; tener el guion a mano.
- Durante: no vender, preguntar; anotar cada «esto no es así» de Rafael tal
  cual; si algo falla, pasar al plan B sin disculparse de más.
- Después: pasar las notas a `docs/SESIONES.md`, priorizar con Rafael y no
  meter datos reales hasta cerrar validación y endurecimiento.

## Plan B

- Sin red/Tailscale: enseñar en local en el m4 (`./run_lawlab.sh`) o
  reprogramar; no improvisar con datos reales.
- Ollama caído: el cálculo, plazos, tablero y portal funcionan sin IA;
  saltar el paso 6 y explicarlo.
- CENDOJ caído o lento: mostrar solo citas BOE + manual y decir que la
  jurisprudencia se verifica en fuente oficial o no se cita.

## Mensaje de invitación (copiar, no enviado)

Rafa, te he montado una primera versión de LawLab pensada para tu día a día
en el despacho: expedientes ordenados, plazos controlados, cálculo de
despido confirmado por ti y un asistente que responde citando la ley, tu
manual y jurisprudencia verificada. Todo con datos ficticios, sin tocar casos
reales. ¿Te enseño la demo en 10 minutos el [día] a las [hora]? Me interesa
sobre todo que me digas qué plazos, estados y documentos ajustarías tú.

## Paso extra: escritos para dar OK

Tras simular el mensaje de despido en la bandeja, abrir «✍️ Escritos»: papeleta, demanda y reclamación redactadas con [PENDIENTE], citas y prueba numerada. Editar una línea, dar OK y exportar PDF/DOCX. Nada se presenta solo.
