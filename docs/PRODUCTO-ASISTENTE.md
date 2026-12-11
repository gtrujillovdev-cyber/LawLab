# Producto asistente — lógica común Laserum + LawLab

## La idea en una frase

Quitarle al profesional el filtro previo: entra un mensaje, el asistente
lo ordena, lo entiende, propone la respuesta y el siguiente paso, y el
profesional solo firma o corrige.

## El patrón (mismo esqueleto, distinto vertical)

1. **Ingesta**: mensajes reales del canal del negocio (email, portal,
   WhatsApp, formulario). Sin pedirle al cliente que aprenda una app nueva.
2. **Filtro**: deduplicar, vincular a cliente/expediente/cita, clasificar
   intención, detectar urgencia y riesgos, resumir en 3 líneas.
3. **Propuesta**: respuesta inicial redactada + siguiente paso del
   procedimiento estándar, con las fuentes que la sostienen.
4. **Firma humana**: cola «para firmar». Nada se envía solo. El
   profesional aprueba, edita o rechaza en segundos.
5. **Digest**: cada mañana, qué entró, qué urge y qué espera firma,
   ordenado por urgencia, no por orden de llegada.

| | Laserum | LawLab |
|---|---|---|
| Profesional | Dependienta / centro | Abogado laboralista |
| Entrada | Citas y mensajes de clientas | Mensajes de clientes |
| Filtro | Recordatorio 24 h, huecos, idioma | Materia, plazo, banderas de nulidad |
| Propuesta | Mensaje con marca listo para enviar | Respuesta + triaje citado + procedimiento |
| Firma | «Já enviei → Próxima» | Firmar / editar / rechazar |
| Riesgo si falla | Una cita perdida | Un plazo caducado: por eso cita y firma |

## Diferenciación frente a asistentes genéricos

- **Vertical, no genérico**: LawLab conoce legislación laboral (ET/LRJS
  por artículo del BOE), el manual interno del despacho y jurisprudencia
  verificada en fuente oficial. Un asistente genérico responde de memoria;
  este cita o dice «sin fuente suficiente».
- **Permisos mínimos**: no pide acceso total al correo ni a la nube del
  despacho. Entra lo que el despacho reenvía o conecta por canal acotado;
  el análisis vive en su tenant, aislado de otros despachos.
- **Local / privacidad primero**: puede correr en el servidor del despacho
  o en la UE, con auditoría de quién firmó qué. Datos de clientes fuera
  del repo y de modelos externos sin consentimiento.
- **Determinista donde importa**: plazos e indemnizaciones son código con
  tests, no texto generado. La IA clasifica y redacta; no calcula plazos.
- **Firma humana como producto**: no vende autonomía, vende tiempo. El
  abogado sigue decidiendo; deja de hacer de secretaria.

## Cómo se explota

- **Piloto con un despacho** (Bores/Rafa): 2 semanas, primero datos
  ficticios y casos anonimizados, luego canal real acotado.
- **Métrica que vende**: minutos ahorrados por mensaje y plazos detectados
  antes de que duelan. Se mide en el digest, no se promete en un folleto.
- **Precio**: suscripción por despacho/usuario con implantación; importe
  a validar con el piloto (ver PITCH-RAFA.md), sin inventar mercado.
- **Réplica vertical**: mismo esqueleto para otros despachos laboralistas
  y, con otro conocimiento, para otros profesionales ahogados en mensajes
  (clínicas, gestorías, talleres). Laserum ya es la prueba en otro sector.
