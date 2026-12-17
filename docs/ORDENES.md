# Órdenes — LawLab

Órdenes de trabajo entre agentes. Muse orquesta; Claude y Gemini se
alternan ejecutando y revisando. Al cerrar una orden, marcarla aquí y
registrar el resultado en `SESIONES.md`.

## Vigentes / pendientes
- [ ] Demo a Rafael con `docs/DEMO-RAFAEL.md` (invitación lista, no enviada;
      enviar solo con OK de Gabriel) y recoger su validación de plazos,
      manual y triaje.
- [ ] Revisar y mergear rama `feat/pre-demo-rafael` mediante PR tras OK de Gabriel.
- [ ] Ruta producción multi-despacho: Postgres + objetos S3 + cola + TLS +
      copias cifradas externas, cuando Rafael valide y Gabriel lo apruebe.
- [ ] Resto de normas BOE del inventario y búsqueda semántica, si aporta.
- [ ] Dudosos de la refactorización (no borrados): `backend-api/Dockerfile`
      (python:3.10, escucha 0.0.0.0, `COPY . .` sin .dockerignore metería
      data/ y .venv; decidir al montar contenedores de producción);
      `templates.py`/`case_extraction.py`/`pdf_text.py` sin uso en v2
      (conservados para borradores fase 3; si no se usan, fuera);
      `docs/LOGICA-DE-NEGOCIO.md` describe la alfa histórica (marcar como
      histórico o resumir); exports muertos del frontend sin auditar.

## Cumplidas
- [x] Revisión cruzada del triaje de entrada + corrección de escritos con
      cálculo confirmado, descarga segura de documentos y pulido «Para firmar»
      (Gemini/Antigravity, 17 dic 2026, rama `feat/pre-demo-rafael`, 80 tests).
- [x] Auditoría y replanteamiento desde Drive; lógica de negocio extraída.
- [x] Fases 1-5 arquitectura v2 (núcleo, plazos, IA citada, portal, escala).
- [x] Manual de Rafa ingerido como conocimiento interno citado.
- [x] Triaje de entrada citado antes del abogado (54 tests).
- [x] Refactorización: alfa v1 eliminada, API única v2 (47 tests).
- [x] Demo para Rafael preparada y verificada, sin enviar.
- [x] Bus común AGENTS/CLAUDE/GEMINI + PROJECT_STATE/ORDENES/DECISIONES
      (11 dic 2026).
