# LawLab alfa v0.1 (local)

Primera versión usable de principio a fin de la web de LawLab, pensada para
probarla con **datos ficticios** y enseñar el flujo. No sustituye al abogado:
prepara, ordena y propone; una persona confirma datos, estrategia y firma.

## Arrancar (un comando)

Desde la raíz del proyecto en el m4:

```bash
./run_lawlab.sh
```

- Web: <http://127.0.0.1:5173>
- Backend/API: <http://127.0.0.1:8000> (documentación en `/docs`)
- Ctrl+C apaga backend y web a la vez.

Requisitos ya presentes en el m4: venv del backend (`backend-api/.venv`),
`node_modules` de `frontend-web/` y Ollama en `127.0.0.1:11434` para la
extracción de datos y el borrador. Sin Ollama la web arranca igual y el
cálculo funciona introduciendo los datos a mano («Solo calcular»).

La primera vez en otra máquina:

```bash
cd backend-api && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cd ../frontend-web && npm install
```

## Flujo de prueba con datos ficticios

1. Crear un expediente: cliente «Ana Ejemplo», empresa «Empresa Ficticia S.L.»,
   materia «Despido».
2. Subir un PDF ficticio (carta de despido o nómina de ejemplo) o pulsar
   «Introducir datos a mano».
3. Revisar/editar fecha de inicio, fecha de despido, salario bruto mensual,
   motivo y si es disciplinario. La IA solo propone: nada se calcula hasta
   confirmar.
4. «Confirmar, calcular y redactar» (con Ollama) o «Solo calcular».
5. Ver el cálculo desglosado (salario diario, antigüedad, meses antes/después
   de la reforma de 2012, topes si aplican) y el borrador, con copiar o
   descargar en `.txt`.
6. Buscar/filtrar expedientes por texto y estado; cambiar el estado del
   expediente; borrar documentos sueltos o el expediente entero (con
   confirmación).

Ejemplo de cálculo para comprobar a mano: inicio 2015-05-15, despido
2026-05-20, salario 2.250 €/mes. La calculadora es la única del proyecto
(`backend-api/services/calculator.py`, antigüedad «de fecha a fecha») y tiene
tests en `backend-api/tests/`.

## Qué guarda y dónde

- Expedientes y documentos en SQLite local:
  `backend-api/data/lawlab.sqlite3` (fuera de Git). Se puede apuntar a otra
  base con `LAWLAB_DB_PATH`, que es lo que usan los tests y los smoke tests
  para no tocar datos de trabajo.
- Todo el procesamiento de IA es local con Ollama; ningún dato sale del Mac.

## Límites de la alfa (importante)

- **Solo local**: backend y web escuchan en `127.0.0.1`. No exponer a la red.
- **Sin autenticación ni roles** todavía: cualquiera con acceso al Mac entra.
  Por eso: **sin datos reales de clientes** hasta que haya autenticación.
- Una sola materia completa: despido. «Reclamación de cantidad» y «Otro»
  existen como etiqueta de expediente, sin flujo propio.
- Sin motor de plazos procesales (caducidad, conciliación): los plazos se
  siguen controlando a mano.
- El RAG de legislación (ChromaDB) es opcional y puede estar apagado; la web
  lo indica en el semáforo de salud. El borrador sin RAG no cita artículos
  recuperados: revisión obligatoria.
- Revisión humana obligatoria de datos extraídos, cálculo y borrador antes
  de cualquier uso real.

## Siguiente paso hacia una alfa con Rafael (Bores y Cía)

1. Autenticación y roles (abogado / equipo / cliente) antes de datos reales.
2. Motor de plazos determinista con calendario de días hábiles.
3. RAG de legislación citado a artículo concreto y fechado por versión del BOE.
