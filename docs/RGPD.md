# RGPD / LOPDGDD en LawLab — capa verificable (demo)

Estado: implementado y probado con datos ficticios (`firm/privacy.py`,
tests `tests/test_privacy.py`, UI «Privacidad»). **No es asesoría jurídica
definitiva**: antes de datos reales, el abogado responsable de Bores y Cía
(y su DPD/asesor de privacidad si lo hay) debe validar bases, plazos,
textos y encargados. Responsable del tratamiento: el despacho; LawLab es
la herramienta (encargado si lo opera un tercero: contrato art. 28 RGPD).

## Registro de tratamientos (sembrado por despacho, editable)

| Finalidad | Base jurídica orientativa | Retención orientativa |
|---|---|---|
| Triaje de consulta y acuse | 6.1.b precontractual; 6.1.f interés legítimo | 180 días si no convierte |
| Expediente y defensa | 6.1.b encargo; 6.1.c obligación legal; 6.1.f reclamaciones; datos de salud 9.2.f | 5 años tras cierre (validar prescripción) |
| Comunicaciones WhatsApp/correo/portal | 6.1.a consentimiento opt-in por canal; esenciales 6.1.b | Con el expediente; baja inmediata |
| Documentos y escritos | 6.1.b; 6.1.f | Con el expediente |
| IA local / jurisprudencia | 6.1.f con minimización; fuera solo texto seudonimizado | Logs 90 días |

El registro vivo está en la tabla `privacy_treatments` (finalidad, base,
categorías, retención, destinatarios) y se edita desde la UI/API solo con
rol abogado/administración, con auditoría.

## Consentimiento y baja

- Opt-in separado por canal (WhatsApp, correo, portal) con texto versionado
  (`2026-12-11.v1`), snapshot del texto, fecha y canal de prueba
  (`privacy_consents`, historial completo, no se sobrescribe).
- Sin opt-in vigente **no sale nada** por ese canal: recordatorios y
  respuestas WhatsApp, mensajes de portal del despacho. La baja (portal,
  «BAJA» en WhatsApp u oposición) bloquea de inmediato y se sincroniza
  entre WhatsApp y la capa de privacidad.
- El cliente puede autorizar/darse de baja y pedir derechos desde su
  portal; el despacho puede registrar opt-in/baja con su prueba.

## Información al cliente (primera respuesta)

El acuse de triaje, el primer acuse WhatsApp y la plantilla de acuse del
portal incluyen el aviso versionado: responsable/finalidad, no cesión
salvo obligación o encargados necesarios, derechos (acceso, rectificación,
supresión, oposición, limitación, portabilidad), retirada del
consentimiento, plazo de respuesta de un mes y reclamación ante la AEPD.
Texto íntegro en `privacy.NOTICE_TEXT`; cambiarlo exige nueva versión.

Textos modelo de consentimiento (versionados en código):
- WhatsApp: «Acepto que el despacho me escriba por WhatsApp sobre mi
  consulta/expediente y me pida documentación por este canal. Puedo darme
  de baja respondiendo BAJA.»
- Correo/portal: equivalentes por canal, baja en cualquier momento.

## Derechos operativos (plazo: 1 mes, con vencimiento visible)

- Solicitudes `privacy_requests`: acceso, rectificación, supresión,
  oposición; estados pendiente/en curso/completada/rechazada, `due_at` a
  un mes natural, marca de vencida. La oposición retira todos los
  consentimientos al instante.
- Exportación JSON de cliente o expediente (party, expedientes,
  actuaciones, documentos con texto y hashes, mensajes, cálculos,
  honorarios, consentimientos, solicitudes, bandeja/WhatsApp si existen):
  solo abogado/administración, auditada (`privacy_export`).
- Rectificación de datos de la parte (nombre/correo/teléfono/notas):
  abogado/administración o el propio cliente; auditada por campos, sin
  guardar valores antiguos en la auditoría.
- Supresión/anonimización con confirmación `SUPRIMIR`: anonimiza party,
  títulos/resúmenes, actuaciones, mensajes, documentos, triajes, bandeja,
  WhatsApp y borradores; desactiva el usuario cliente y retira
  consentimientos. **Excepción de conservación legal** (expediente cerrado
  o hold marcado por abogado/administración con motivo): se anonimizan
  identificadores y se conservan metadatos mínimos (referencia, estado,
  fechas, hashes); sin excepción se vacía también el texto de mensajes y
  documentos. Todo auditado (`privacy_erase`, con nº de filas).

## Retención

Candidatos automáticos (nunca borrado automático): expediente cerrado
fuera de retención, triaje rechazado fuera de retención, parte sin
expediente fuera de retención. La ejecución es manual, solo
abogado/administración, con simulación (`dry_run`) por defecto en la UI y
confirmación `EJECUTAR` para ejecutar; los marcados con conservación
legal no se ejecutan. En demo se usa la simulación.

## Minimización y consultas externas

`privacy.pseudonymize()` sustituye nombre (y apellidos sueltos), correo,
teléfono, DNI/NIE e IBAN por marcadores antes de cualquier consulta a
CENDOJ o IA externa; el asistente y la búsqueda de jurisprudencia lo
aplican con los identificadores conocidos del expediente, y
`anonymize_query` actúa como segunda capa (también quita importes y
fechas). Endpoint `POST /privacy/pseudonymize` para preparar textos.
Seudonimizar no anonimiza el relato: revisión humana antes de enviar.

## Seguridad

- Roles mínimos: privacidad/exportación/supresión/retención/incidentes
  solo abogado/administración; equipo no accede; cliente solo lo suyo.
  Aislamiento por `firm_id` en todo (otro despacho: 404).
- Auditoría de accesos sensibles: exportación, rectificación, supresión,
  consentimientos, derechos, retención, incidentes, seudonimización
  (sin contenido sensible en el detalle).
- Contraseñas PBKDF2, sesiones con token hasheado. Pendiente producción:
  MFA, rotación, caducidad corta, bloqueo por intentos.
- Cifrado en tránsito: TLS obligatorio en producción (demo local/Tailscale
  no lo sustituye). Cifrado en reposo (diseño, no activo en demo SQLite):
  volumen cifrado (FileVault/LUKS) o SQLCipher/Postgres sobre disco
  cifrado, clave fuera del repo y rotación; uploads en el mismo volumen.
  No se activó SQLCipher en el m4 para no cargar la demo ni romper la
  portabilidad a Postgres; es requisito antes de datos reales.
- Copias (diseño): backup cifrado con age/restic fuera del servidor,
  clave separada, retención definida y restauración probada. El script
  actual (`scripts/backup_lawlab.py`) genera un zip **sin cifrar**: no
  usar con datos reales hasta cifrarlo.
- Brechas: registro de incidentes (`privacy_incidents`, UI/API admin) con
  gravedad, detección y notificaciones. Procedimiento: contener,
  registrar, valorar riesgo; si hay riesgo para los derechos, notificar a
  la AEPD en 72 h desde el conocimiento; si el riesgo es alto, también a
  los afectados sin dilación. Documentar aunque no se notifique.

## Encargados (checklist DPA antes de activar cada uno)

- Meta (WhatsApp Cloud API): términos de encargado, ubicación/
  transferencias, plantillas y retención; sin activar hasta firmarlo.
- Proveedor de correo: DPA art. 28, ubicación UE, retención y borrado.
- Hosting: DPA, cifrado en reposo, copias cifradas, accesos, subencargados.
- IA externa: no usar con datos identificables; si se usa, DPA,
  no-entrenamiento, retención cero y seudonimización previa obligatoria.
La lista viva con su estado está en la UI de Privacidad (`PROCESSORS`).

## Checklist Bores antes de datos reales

1. Validación abogado/DPD: bases, retenciones, textos y este documento.
2. Identidad del responsable y canal de derechos en el aviso; textos de
   consentimiento aprobados y versionados.
3. DPA firmados (Meta, correo, hosting; IA si aplica) y registro de
   encargados/subencargados.
4. TLS, cifrado en reposo, backups cifrados con restauración probada,
   MFA y política de contraseñas/sesiones.
5. Roles revisados (quién es abogado/administración), formación del equipo
   y procedimiento de brechas ensayado (72 h AEPD).
6. Evaluación de impacto (EIPD) valorada: datos laborales y posibles datos
   de salud en documentos; medidas de minimización documentadas.
7. Prueba de derechos de principio a fin con un caso ficticio y borrado
   seguro de la demo (seed y usuarios demo fuera).
