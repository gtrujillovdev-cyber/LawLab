# Billing Bizum simulado

Regla de Gabriel (11 dic 2026): la primera consulta y el triaje son
gratuitos. El cobro nace solo cuando el cliente toma contacto real con el
abogado, en persona, por teléfono o por WhatsApp. Al confirmarse el Bizum
se desbloquea la consulta completa y el expediente pasa a estudio.

## Flujo
1. Triaje gratuito: LawLab clasifica, pide documentos y deja la ficha.
2. Contacto con abogado: equipo/abogado/administración crea la solicitud
   Bizum con importe y canal de contacto. Sin contacto, no hay cobro.
3. Estados: `pendiente` → `enviado` → `recibido`, o `expirado`.
   Marcar enviado solo propone el mensaje; nada sale fuera (`sent_external:
   false`). Recordatorios propuestos, máximo 3, nunca enviados solos.
4. Confirmación manual solo equipo/abogado: genera justificante
   `REC-AAAA-NNNN`, desbloquea la consulta y mueve intake → estudio.
5. Datos de factura (nombre, NIF, dirección, email) editables por el
   despacho; incluidos en la exportación RGPD del cliente/expediente.

## Límites honestos
- Simulación: sin pagos reales, sin número Bizum real, sin pasarela y sin
  verificación bancaria automática. La recepción la confirma una persona.
- Antes de cobrar de verdad: número/cuenta del despacho, política de
  precios y reembolsos, factura legal, conservación fiscal y RGPD validados
  por Bores. Auditoría y aislamiento por despacho ya operativos.
