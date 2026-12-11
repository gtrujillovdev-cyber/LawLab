# LawLab — Vías de entrada de mensajes de clientes

Estudio y estado a 11 dic 2026. Regla común: entra el mensaje, LawLab
ingiere → deduplica por hash → clasifica → tria con legislación citada →
cola «para firmar» con respuesta y escritos propuestos. **Nada se envía
solo**: el abogado firma, edita o rechaza.

## Comparativa

| Vía | Permisos | Coste orientativo | Automatización | Riesgo principal |
|---|---|---|---|---|
| Pegado/reenvío | Ninguno nuevo | 0 | Manual (segundos) | Error humano al pegar; datos en el portapapeles |
| Correo importado (.eml/texto) | Ninguno nuevo | 0 | Manual | Adjuntos no procesados aún |
| Correo conectado (IMAP/Gmail) | Acceso de lectura al buzón del despacho (OAuth o clave de aplicación) | 0 en licencias; tiempo de alta | Automática | Alcance excesivo si se da acceso a todo el buzón |
| WhatsApp oficial (Meta Cloud API) | Número Business del despacho + app de Meta verificada | Por conversación según tarifas de Meta (sin cifra cerrada: depende de país/categoría) | Automática | Alta y verificación de empresa; ventana de 24 h para responder libre |

Descartada: lectura no oficial de WhatsApp (riesgo de baneo del número y
de seguridad; no es vendible a un despacho).

## Qué está construido (demo ficticia, sin credenciales reales)

1. **Pegado/reenvío** — `POST /api/v2/inbox/paste` + formulario móvil en
   Bandeja asistente. Reconoce cabeceras de WhatsApp («[fecha, hora]
   Nombre: …») y de correo («De:», «Asunto:»). Deduplicación por hash.
2. **Correo** — `POST /api/v2/inbox/email/import` importa `.eml` o texto,
   clasifica consulta de cliente vs ruido/administrativo con motivos;
   solo las consultas pasan a triaje y el resto queda en bandeja
   **descartable revisable** (recuperable a mano). Diseño conectado:
   variables `LAWLAB_IMAP_*` o `LAWLAB_GMAIL_*` (estado en
   `GET /api/v2/inbox/email/config`, sin valores); sin conectar cuentas
   reales en demo.
3. **WhatsApp oficial** — webhook `GET/POST /api/v2/webhooks/whatsapp`:
   verificación `hub.challenge` con `LAWLAB_WHATSAPP_VERIFY_TOKEN`,
   firma `X-Hub-Signature-256` con `LAWLAB_WHATSAPP_APP_SECRET` si está
   configurado, parseo de mensajes de texto → ingesta/triaje en el
   despacho de `LAWLAB_WHATSAPP_FIRM_SLUG`. Sin número ni claves reales;
   la respuesta nunca es automática sin OK del abogado.

## Pasos de alta para Bores (cuando Rafael dé el OK)

1. **Ya**: usar pegado/reenvío e importación de correo en el piloto.
2. **Correo conectado**: buzón dedicado de consultas (no el personal),
   OAuth con alcance mínimo de lectura, etiqueta/carpeta «consultas»,
   retención y borrado acordados por escrito.
3. **WhatsApp oficial**: número Business dedicado, verificación de la
   empresa en Meta, app con webhook HTTPS público (TLS) apuntando a
   LawLab, plantillas aprobadas para fuera de la ventana de 24 h y
   aviso de privacidad a clientes.

## RGPD y seguridad

- Minimización: solo entra lo que el cliente manda al despacho; consultas
  externas anonimizadas; conocimiento interno aislado por despacho.
- Secretos solo por variables de entorno del servidor, nunca en repo.
- Firma de webhook y token de verificación obligatorios en producción;
  en demo sin secreto no se finge verificación.
- Auditoría de ingesta/decisión; datos reales solo tras validación de
  Rafael y acuerdo de encargo de tratamiento con el despacho.

## Recomendación por fases

Fase A (piloto): pegado + .eml. Fase B: correo conectado a buzón
dedicado. Fase C: WhatsApp oficial con número del despacho. Cada fase
solo si la anterior ahorra tiempo medible a Rafael.
