# LawLab — reglas para agentes (bus común)

Asistente local para pequeños despachos de derecho laboral español: triaje
de cliente nuevo, expedientes, plazos, cálculo verificable y borradores con
revisión humana. Cliente objetivo: Bores y Cía (Sevilla), Rafael Gutiérrez
Romero. Detalle en `README.md`; estado vivo en `docs/PROJECT_STATE.md`.

## Cómo se trabaja (engranaje, regla de Gabriel 11 dic 2026)
- Muse orquesta. Claude Code y Gemini/Antigravity NO tienen proyecto fijo
  ni se usan de forma alternativa excluyente: se alternan en todos los
  proyectos en diseño, ejecución y revisión cruzada. El que no ejecutó, revisa.
- Un agente = una tarea/rama. Nada de dos agentes editando lo mismo a la vez.
- Todo hito, orden y decisión se registra en el bus: `docs/PROJECT_STATE.md`,
  `docs/ORDENES.md`, `docs/SESIONES.md`, `docs/DECISIONES.md`. Quien retome
  lee el bus antes de tocar nada y lo deja actualizado al terminar.

## Reglas comunes
- Responder y documentar en español.
- Raíz limpia: docs en `docs/`, scripts en `scripts/`, tests en su sitio.
  Nada de archivos sueltos `test_*`, `scratch_*`, `tmp_*`, `debug_*`.
- Limpieza pulcra y absoluta: al terminar, fuera intermedios, versiones
  superadas, descargas y duplicados. Solo entregables y fuentes para regenerar.
- Tokens mínimos: al grano, sin repetir lo ya registrado en el bus.
- Nunca secretos en archivos ni en Git.
- Sin commit ni push sin OK explícito de Gabriel.

## Reglas del proyecto
- Sin datos reales de clientes en repo ni docs: solo datos ficticios. Los
  casos reales se analizan anonimizados y las copias temporales se borran.
- Legislación y jurisprudencia siempre citadas y verificadas en fuente
  oficial (BOE, CENDOJ): sin fuente, «sin fuente suficiente». Nunca citar
  jurisprudencia no verificada ni afirmar firmeza sin acreditarla.
- Consultas externas anonimizadas: sin nombres, DNI, contactos ni importes.
- La IA no sustituye al abogado: una persona confirma datos, plazos,
  estrategia y firma. Extraer no calcula; confirmar calcula.
- Tests: `cd backend-api && .venv/bin/pytest -q` y
  `cd frontend-web && npm run build` (72 tests en verde con RGPD y billing, 11 dic 2026).

## Control de versiones (regla de Gabriel, 13 dic 2026)
- Nunca push directo a la rama por defecto. Trabajo en rama, pull request, revisión cruzada cuando aplique, tests/CI en verde y merge. Excepción solo con OK expreso de Gabriel para ese caso.
