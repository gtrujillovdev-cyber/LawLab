# WhatsApp oficial en LawLab — vida del canal y autocompletado

Estado 11 dic 2026: simulación completa verificable, sin número ni
credenciales reales y sin envíos. El webhook Meta existente ya crea
conversación, triaje y checklist; el adaptador de envío está desactivado
sin configuración.

## La vida de una conversación

1. **Nuevo**: entra el mensaje del cliente (webhook firmado o simulador).
   Se registra opt-in; sin consentimiento no hay salientes.
2. **Triaje**: LawLab clasifica materia, urgencia, plazo potencial y
   banderas con legislación citada. Al cliente solo acuse y próximos
   pasos, nunca consejo jurídico.
3. **Esperando documentos**: checklist por materia (despido, cantidad,
   incapacidad, modificación, acoso/igualdad, convenio, otro). Se pide
   documento a documento; cada adjunto se guarda con metadatos, hash y
   versión, cumple la solicitud y propone datos (fecha, importe, empresa)
   que un humano confirma antes de entrar en el expediente.
4. **En revisión del abogado**: checklist inicial completa o caso listo;
   la ficha entra en «Para firmar» con respuesta y escritos.
5. **Respuesta aprobada**: el abogado aprueba/edita/rechaza cada
   borrador. Aprobar en demo simula el envío; en producción envía por
   Cloud API solo con opt-in vigente.
6. **Cerrado**: fin del caso o baja del cliente («baja», «stop»): se
   bloquean salientes y recordatorios al instante.

## Ventana de 24 horas y plantillas

Meta permite texto libre solo en las 24 h siguientes al último mensaje
del cliente. Fuera de ventana, únicamente plantillas preaprobadas por
Meta (categoría utility): acuse de consulta, petición y recordatorio de
documento, estado del expediente y cita confirmada. El catálogo vive en
`firm/whatsapp.py` (`TEMPLATES`) y se da de alta en Meta Business antes
del piloto; ninguna plantilla lleva consejo jurídico.

## Automatización con límites

- **Asistido por defecto**: todo borrador lo aprueba abogado/equipo.
- **Automatizable con reglas**: acuse, estado, petición y recordatorio
  de documentos (máx. 3 recordatorios por documento, con opt-in).
- **Nunca automático**: consejo jurídico, escritos, plazos confirmados,
  importes o estrategia. Eso lo firma el abogado.

## Alta para Bores y Cía (piloto)

1. Número dedicado del despacho (no el personal de Rafa) y cuenta
   Meta Business verificada del despacho.
2. Alta en WhatsApp Business Platform (Cloud API), verificación del
   negocio y del número, nombre visible y perfil del despacho.
3. Webhook HTTPS público hacia LawLab con token de verificación y
   secreto de app (firma `X-Hub-Signature-256` ya verificada en código);
   variables `LAWLAB_WHATSAPP_*` fuera del repo.
4. Plantillas utility aprobadas por Meta y texto de opt-in en la
   primera respuesta y en la web del despacho.
5. Piloto con pocos clientes y revisión humana de todo; medir tiempo
   ahorrado, documentos completados y plazos detectados.

## Costes (orientativos, sin inventar)

Meta cobra por conversación/plantilla según país y categoría, con
ventanas de servicio iniciadas por el cliente normalmente más baratas;
hay que confirmar la tarifa vigente de España en Meta antes de
presupuestar. A eso se suma la cuota LawLab por despacho. El pegado/
reenvío actual cuesta cero y sirve para la demo.

## RGPD y seguridad

- Consentimiento registrado (opt-in con fecha) y baja inmediata.
- Número guardado enmascarado y con hash para deduplicar; adjuntos con
  hash, versionado y acceso por rol/despacho; auditoría de cada paso.
- Datos en el servidor del despacho/UE; consultas externas anonimizadas.
- Secreto de webhook y token de acceso fuera del repo, rotables.
- Minimización: solo se pide la documentación de la checklist de su
  materia; el cliente ve estado y documentos, no análisis interno.

## Pitch a Rafa

«Rafa, los mensajes de clientes dejan de ser una pila sin leer. LawLab
los recibe por el WhatsApp oficial del despacho, los ordena por urgencia
y plazo, pide la documentación paso a paso hasta completar el
expediente y te deja en "Para firmar" la respuesta y los escritos
redactados con la legislación citada. Tú lees, tocas lo que quieras y
das el OK. Sin leer tu WhatsApp personal, sin permisos raros y sin que
nada salga sin tu firma.»
