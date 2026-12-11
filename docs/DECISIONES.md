# Decisiones — LawLab

- **Primera instancia tediosa con revisión humana:** LawLab recibe al cliente,
  hace el triaje y deja el trabajo mascado; el abogado confirma y firma.
  Extraer no calcula; confirmar calcula. La IA no calcula plazos.
- **100 % local y sin datos reales en el repo:** Ollama local, SQLite,
  conocimiento jurídico fuera del repo; casos reales solo anonimizados.
- **Citar o callar:** legislación BOE por artículo y jurisprudencia CENDOJ
  verificada con enlace; sin fuente suficiente se dice, no se inventa.
  Firmeza solo si la fuente la acredita. Consultas externas anonimizadas.
- **Manual de Rafa como conocimiento interno:** orienta y se cita por
  página; si discrepa con la norma, manda la norma. Texto fuera del repo.
- **Arquitectura v2 aprobada por Gabriel (11 dic):** despacho como tenant,
  roles, expedientes con actuaciones/plazos/tareas/documentos versionados/
  auditoría, kanban y cronología; monolito modular FastAPI, SQLite portable
  ahora y ruta documentada a Postgres/objetos/cola/TLS.
- **Frontend web, nada de Swift:** React+TypeScript+Vite (PWA local);
  frontend Swift eliminado el 11 dic 2026.
- **Engranaje de agentes** (Gabriel, 11 dic 2026): Muse orquesta; Claude y
  Gemini se alternan en diseño/ejecución/revisión cruzada en todos los
  proyectos, con el bus de markdown al día. Sin proyecto fijo por agente.
- **API única v2 (11 dic 2026):** la alfa v1 sin autenticación se elimina,
  no se mantiene «por si acaso»; git guarda el historial. Lo dudoso se
  lista en ORDENES, no se borra.
- **Vías de entrada (11 dic 2026):** piloto con pegado/.eml; correo
  conectado a buzón dedicado después; WhatsApp solo oficial (Meta Cloud
  API). Lectura no oficial descartada por riesgo de baneo/seguridad.

- UI LawLab (11 dic 2026): una decisión por pantalla; «Para firmar» es la entrada del abogado. Nada de dashboard de botones ni iconografía de juguete en un despacho como Bores y Cía.
- **WhatsApp vida completa (11 dic 2026):** asistido por defecto;
  automatizable solo acuse/estado/documentos/recordatorios con opt-in y
  límites. Consejo jurídico y escritos nunca sin OK del abogado. Fuera de
  ventana 24 h, solo plantillas Meta aprobadas.

- **RGPD verificable, no papel (11 dic 2026):** consentimiento opt-in por
  canal con prueba y baja que bloquea salientes en código; derechos
  operativos con plazo de 1 mes; supresión con excepción de conservación
  legal (metadatos mínimos); seudonimización obligatoria antes de salir a
  CENDOJ/IA. Bases/retenciones orientativas hasta validación abogado/DPD
  de Bores; cifrado en reposo y backups cifrados son requisito previo a
  datos reales, no se fingen en la demo.
- **Billing (11 dic 2026):** primera consulta y triaje gratuitos; Bizum solo
  al tomar contacto con el abogado y confirmación manual antes de
  desbloquear. Nada se cobra ni se envía automáticamente.
- **Consentimiento previo (11 dic 2026):** bienvenida e información antes
  de relato/documentos; sin aceptación registrada no hay triaje completo.
  Escritos con formato de juzgado y revisión visual; firma del abogado.
