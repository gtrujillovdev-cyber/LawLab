# LawLab — Arquitectura v2 para un despacho real

Fecha: 11 dic 2026. Estado: aprobada por Gabriel el 11 dic 2026; **fases 1
(núcleo del despacho), 2 (plazos, tareas y cola de revisión) y 3 (IA citada:
asistente extractivo citado BOE + jurisprudencia CENDOJ verificada)
implementadas** ese día (fases 1-2 commiteadas en 92617c9 sin push; fase 3
sin commit). Fase 2: motor de plazos
determinista de caducidad de despido (ET 59.3, LRJS 103.1 y 65.1, festivos
Sevilla editables, semáforo; pendiente de validación por Rafael),
checklists/tareas asignables, cola de revisión del abogado, calendario de
plazos e inicio «hoy» con vencimientos, y esqueleto de conocimiento BOE
(ET+LRJS ingeridos por artículos, búsqueda citada básica). Fase 1: despacho/
tenant, usuarios y roles con auth PBKDF2 + sesiones hasheadas, clientes y
contrarias, expedientes con estado procesal, actuaciones/cronología,
documentos versionados, cálculos auditables, auditoría, tablero kanban e
inicio «hoy en el despacho», seed demo ficticio. Persistencia fase 1:
SQLite local con esquema portable; **PostgreSQL queda pendiente** (no se
montó Docker/Postgres para no cargar el m4) junto con almacenamiento de
objetos para archivos (hoy texto en BD demo) y subida binaria de archivos.
Fase 3: asistente citado extractivo determinista (sin LLM en la respuesta)
sobre BOE ET+LRJS y CENDOJ real anonimizado; manual interno de Rafa aún sin
ingerir (adaptador por tenant listo), resto de normas, embeddings, intake
guiado y borradores desde plantillas pendientes (ver CONOCIMIENTO-JURIDICO.md
y SESIONES.md).
Cliente de referencia: Bores y Cía (Sevilla), Rafael Gutiérrez Romero como primer usuario.

## Diagnóstico de la alfa v0.1 (por qué no escala)

La alfa demuestra el flujo de despido, pero está construida alrededor de una
calculadora, no alrededor de un despacho:

- Una sola pantalla monolítica (`App.tsx`) con todo mezclado: lista, detalle,
  cálculo y borrador. Enrevesada y poco gráfica.
- SQLite de un solo usuario, sin autenticación, sin roles, sin despacho.
- El expediente es una fila con campos de despido, no un caso jurídico con
  partes, actuaciones, plazos, tareas, documentos versionados y comunicaciones.
- Sin motor de plazos, sin calendario, sin asignaciones al equipo, sin
  auditoría de quién hizo qué, sin registro de actividad.
- La IA (Ollama/RAG) está acoplada a endpoints sueltos, sin cola de trabajos,
  sin trazabilidad de fuentes por afirmación y sin legislación versionada.
- Sin separación entre datos del despacho, conocimiento jurídico (legislación)
  y conocimiento interno (casos previos, plantillas del despacho).

Conclusión: la alfa sirve como prueba del cálculo y de la confirmación
humana. La v2 se diseña desde el trabajo diario del despacho.

## Principio rector

LawLab es el **sistema operativo del despacho laboralista**: entra trabajo
desordenado (cliente, documentos, plazos) y sale trabajo ordenado y revisable
(expediente, cronología, plazos controlados, cálculos verificables, borradores).
La IA prepara; el abogado decide y firma. Nada se envía ni se presenta solo.

## Modelo de dominio

- **Despacho** (tenant): un despacho, sus usuarios, su configuración, sus
  plantillas y su conocimiento interno. Todo dato cuelga de un despacho.
- **Usuario y rol**: socio/abogado (decide, firma), equipo/subordinado
  (prepara, completa checklists), administración, cliente (portal limitado:
  aporta documentos y ve estado, sin consejo jurídico directo).
- **Cliente** y **parte contraria**: personas/empresas reutilizables entre casos.
- **Expediente (caso)**: materia (despido, cantidad, incapacidad, convenio…),
  estado procesal, abogado responsable, equipo asignado, fechas clave.
- **Actuación**: cada paso del caso (intake, conciliación, demanda, juicio…)
  con responsable, fecha y resultado. La cronología sale de aquí.
- **Plazo**: fecha límite calculada por reglas deterministas (caducidad,
  suspensión por conciliación, festivos del partido judicial), con avisos
  escalonados y confirmación humana. Nunca lo calcula la IA.
- **Documento**: archivo con tipo, origen, versión, texto extraído, datos
  propuestos por IA y estado de confirmación. Nada se sobrescribe: se versiona.
- **Tarea**: trabajo asignable con checklist (p. ej. «pedir nóminas», «revisar
  borrador»), visible en el tablero del equipo.
- **Comunicación**: correos y mensajes vinculados al expediente, no sueltos.
- **Cálculo**: resultado determinista con desglose, entradas confirmadas,
  versión de la regla aplicada y quién lo confirmó. Auditable y reproducible.
- **Borrador**: escrito generado desde plantilla del despacho + datos
  confirmados + fuentes citadas, con historial de versiones y aprobación.
- **Auditoría**: registro inmutable de accesos y cambios (quién, qué, cuándo).
  Imprescindible con datos de clientes y RGPD.

## Experiencia gráfica (lo contrario a la alfa)

- **Inicio = hoy en el despacho**: plazos que vencen, tareas del equipo,
  casos que esperan revisión del abogado. Semáforos, no tablas.
- **Tablero de casos** tipo kanban por estado procesal, con tarjetas:
  cliente, materia, próximo plazo, responsable.
- **Expediente en pestañas**: Resumen (semáforo y próximos pasos), Cronología
  visual, Documentos, Plazos, Cálculos, Borradores, Comunicaciones.
- **Triaje guiado**: alta de caso en pasos cortos con checklist de documentos
  que faltan; el subordinado prepara y el abogado aprueba en una cola de revisión.
- **Calendario de plazos** compartido, con festivos y avisos.
- Diseño responsive real (móvil primero para consultar, escritorio para trabajar),
  componentes reutilizables y sistema de diseño propio, no CSS suelto.

## Arquitectura técnica

Monolito modular primero (escala a un despacho sin microservicios prematuros),
con módulos y fronteras claras para poder separar después:

- **Frontend**: React + TypeScript + Vite, rutas por pantalla, componentes por
  módulo, estado de servidor con caché. PWA.
- **Backend**: FastAPI por módulos de dominio (expedientes, plazos, documentos,
  cálculos, borradores, usuarios), no routers sueltos por endpoint histórico.
- **Base de datos**: PostgreSQL (multiusuario, roles, auditoría, concurrencia).
  SQLite queda solo para demo local. Migraciones versionadas.
- **Documentos**: almacenamiento de objetos (S3 compatible o disco del despacho)
  con metadatos en Postgres; nunca BLOBs mezclados con el caso.
- **Trabajos pesados** (OCR, extracción, embeddings, generación): cola de
  trabajos con reintentos y estado visible; la web nunca espera a la IA.
- **Conocimiento jurídico**: legislación BOE versionada por artículo y fecha de
  vigencia, jurisprudencia y convenios, en base vectorial (pgvector) separada
  por despacho para el conocimiento interno. Toda afirmación de la IA cita
  fuente y artículo; sin fuente, se marca como no verificado.
- **IA**: capa intercambiable (Ollama local por privacidad; modelo externo solo
  con consentimiento y sin datos identificables). La IA propone y redacta;
  los cálculos y plazos son código determinista con tests.
- **Seguridad**: autenticación con sesiones, roles y permisos por expediente,
  cifrado en tránsito y en reposo, copias de seguridad probadas, registro de
  auditoría, minimización RGPD y borrado/exportación por cliente.
- **Despliegue**: contenedores; primero servidor del despacho o VPS en la UE,
  acceso remoto por VPN/Tailscale. Nada de datos de clientes en el Mac personal.

## Qué se conserva y qué se tira

Se conserva: calculadora única con tests, puerta de confirmación humana,
plantillas base, extracción de PDF y el aprendizaje de la alfa.
Se tira: la pantalla monolítica, SQLite como base real, la evidencia global,
los endpoints históricos de chat/drafting sueltos y el RAG sin versionar.

## Fases

1. **Núcleo despacho**: usuarios/roles, clientes, expedientes, documentos
   versionados, tablero y cronología. Sin IA nueva.
2. **Plazos y tareas**: motor de plazos determinista, calendario, avisos,
   checklists y cola de revisión del abogado.
3. **IA útil y citada**: intake guiado, extracción con confirmación,
   legislación BOE versionada con citas, borradores desde plantillas.
4. **Portal cliente y comunicaciones** (hecha 11 dic 2026): portal seguro
   solo con expedientes propios, subida binaria guiada con solicitudes de
   documentos, mensajes por expediente con leído/no leído, bandeja,
   plantillas y notificaciones internas; sin email/WhatsApp externo.
5. **Escala** (hecha 11 dic 2026 en demo): segundo despacho completo con
   aislamiento probado, alta por administración de plataforma, informes
   con export CSV/JSON, honorarios/tiempo sin pagos, índices, paginación,
   health/ready y backup/restore local probado. Producción multi-despacho
   real pendiente: PostgreSQL, objetos S3, cola, TLS, copias cifradas
   externas e invitaciones verificadas.

Cada fase entra solo si la anterior la usa Rafael en casos reales.

- Fase 3: asistente citado (BOE + jurisprudencia CENDOJ verificada) commiteada en local; manual de Rafa ingerido como conocimiento interno citado por página fuera del repo (11 dic 2026).

- Triaje de entrada (11 dic 2026): primera instancia antes del abogado —
  relato del cliente nuevo, clasificación y banderas por reglas, plazo
  potencial determinista, legislación citada BOE+manual, ficha en cola de
  revisión y conversión a expediente con tareas. Al cliente, sin consejo
  jurídico: acuse, documentos y próximos pasos.
