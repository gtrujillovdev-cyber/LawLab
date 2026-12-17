"""Triaje de entrada: primera instancia antes del abogado.

Operativa: entra un cliente nuevo con una pregunta/relato; el sistema
clasifica la materia, detecta urgencia y banderas de riesgo/nulidad,
propone hechos y cronología, calcula un plazo potencial determinista
(si hay fecha de despido/hecho) y prepara la ficha para la cola de
revisión del abogado/equipo con legislación citada.

Límites duros:
- Al cliente nunca se le da consejo jurídico definitivo: solo acuse,
  documentos pedidos y próximos pasos. El análisis es interno.
- La clasificación y las banderas son propuestas por reglas (no LLM):
  las confirma un humano. El plazo potencial no sustituye al plazo
  confirmado del expediente ni a la validación del abogado.
- Cada afirmación jurídica lleva cita recuperada (BOE/manual) o se
  marca «sin fuente suficiente». Aquí solo se preparan las consultas;
  la recuperación citada vive en firm.knowledge / firm.assistant.
"""
import re
import unicodedata
from datetime import date, datetime

from . import deadlines as _deadlines

RULE_VERSION = "triaje-1.0"

CATEGORIES = {
    "despido": "Despido / extinción",
    "cantidad": "Cantidad / salarios impagados",
    "incapacidad": "Incapacidad / baja IT",
    "modificacion": "Modificación de condiciones",
    "acoso_igualdad": "Acoso / igualdad / discriminación",
    "convenio_contrato": "Convenio / contrato",
    "otro": "Otro / por clasificar",
}
# Materia del expediente (store.MATTER_TYPES) más cercana por categoría.
MATTER_TYPE = {
    "despido": "despido", "cantidad": "cantidad", "incapacidad": "incapacidad",
    "modificacion": "otro", "acoso_igualdad": "otro",
    "convenio_contrato": "convenio", "otro": "otro",
}

_KEYWORDS = {
    "despido": ["despido", "despedido", "despedida", "me han echado",
                "carta de despido", "extincion", "finiquito", "readmision",
                "indemnizacion por despido", "disciplinario", "ere"],
    "cantidad": ["salarios impagados", "no me pagan", "nomina", "nominas",
                 "deben", "impago", "cantidad", "horas extra", "dietas",
                 "vacaciones no disfrutadas", "atrasos", "fogasa"],
    "incapacidad": ["incapacidad", "baja medica", "baja it", "de baja",
                    "accidente de trabajo", "accidente laboral", "mutua",
                    "invalidez", "alta medica", "recargo de prestaciones"],
    "modificacion": ["modificacion", "me cambian", "cambio de horario",
                     "traslado", "movilidad", "reduccion de jornada",
                     "teletrabajo", "turnos", "funciones"],
    "acoso_igualdad": ["acoso", "discriminacion", "igualdad", "embarazo",
                       "maternidad", "paternidad", "brecha salarial",
                       "represalia", "denuncie", "inspeccion de trabajo"],
    "convenio_contrato": ["convenio", "contrato temporal", "contrato",
                          "categoria profesional", "grupo profesional",
                          "periodo de prueba", "clausula", "antiguedad"],
}

FLAGS = [
    ("embarazo_maternidad", "Embarazo / maternidad / paternidad",
     ["embarazada", "embarazo", "maternidad", "paternidad", "lactancia",
      "reduccion de jornada por cuidado", "guarda legal"]),
    ("baja_it", "Baja médica / IT en curso o reciente",
     ["de baja", "baja medica", "baja it", "incapacidad temporal",
      "parte de baja", "accidente de trabajo", "accidente laboral"]),
    ("representacion", "Representación de los trabajadores",
     ["delegado", "delegada", "comite de empresa", "representante",
      "sindicato", "seccion sindical"]),
    ("discriminacion", "Posible discriminación / derechos fundamentales",
     ["discriminacion", "acoso", "por ser mujer", "por mi edad",
      "discapacidad", "orientacion", "religion"]),
    ("garantia_indemnidad", "Garantía de indemnidad (represalia)",
     ["denuncie", "denuncia a inspeccion", "inspeccion de trabajo",
      "reclame", "demande", "burofax", "represalia", "huelga"]),
    ("cesion_ilegal", "Posible cesión ilegal / contratas / ETT",
     ["ett", "contrata", "subcontrata", "cesion", "trabajo para otra",
      "empresa cliente", "sucesion de empresa", "cambio de contrata"]),
    ("salarios_impagados", "Salarios/cantidades impagadas",
     ["no me pagan", "salarios impagados", "impago", "deben",
      "meses sin cobrar", "sin cobrar"]),
    ("discapacidad", "Discapacidad reconocida",
     ["discapacidad", "minusvalia", "grado de discapacidad"]),
]

DOCUMENTS = {
    "despido": ["Carta de despido y justificante de recepción",
                "Contrato(s) de trabajo y vida laboral",
                "Últimas 3 nóminas y convenio aplicable",
                "Finiquito/liquidación si lo hay",
                "Partes de baja/alta si estaba de baja",
                "Papeleta de conciliación si ya se presentó"],
    "cantidad": ["Contrato y convenio aplicable",
                 "Nóminas del periodo reclamado",
                 "Justificantes de pago / extractos",
                 "Registro de jornada u horas extra si aplica"],
    "incapacidad": ["Partes de baja/alta y resoluciones INSS/mutua",
                    "Informes médicos relevantes",
                    "Contrato y nóminas recientes",
                    "Informe de accidente si fue laboral"],
    "modificacion": ["Comunicación escrita del cambio",
                     "Contrato y convenio aplicable",
                     "Nóminas antes/después del cambio"],
    "acoso_igualdad": ["Relato fechado de los hechos",
                       "Comunicaciones/mensajes que lo acrediten",
                       "Denuncia interna o a Inspección si la hay",
                       "Contrato y nóminas"],
    "convenio_contrato": ["Contrato de trabajo completo",
                          "Convenio colectivo aplicable",
                          "Nóminas recientes y vida laboral"],
    "otro": ["Contrato de trabajo", "Nóminas recientes",
             "Cualquier comunicación escrita de la empresa"],
}

QUESTIONS = {
    "despido": ["¿Hay carta de despido? ¿Fecha de efectos y de recepción?",
                "¿Tipo de despido y causa que invoca la empresa?",
                "¿Hubo audiencia previa o expediente disciplinario?",
                "¿Fecha de inicio, categoría, convenio y salario mensual?",
                "¿Ya se presentó papeleta de conciliación? ¿Cuándo?"],
    "cantidad": ["¿Qué conceptos y meses se deben exactamente?",
                 "¿Salario pactado y convenio aplicable?",
                 "¿La empresa sigue activa y pagando a otros?"],
    "incapacidad": ["¿Fecha de baja, contingencia y estado actual?",
                    "¿Hay resolución de INSS/mutua o alta impugnada?",
                    "¿El origen es accidente de trabajo o enfermedad común?"],
    "modificacion": ["¿Fecha de efectos del cambio y comunicación escrita?",
                     "¿Qué condición cambia y cuánto le afecta en salario/horario?"],
    "acoso_igualdad": ["¿Hechos fechados y testigos?",
                       "¿Denuncia interna o a Inspección? ¿Respuesta de la empresa?"],
    "convenio_contrato": ["¿Convenio y categoría que figuran en contrato/nómina?",
                          "¿Cadena de contratos y antigüedad reconocida?"],
    "otro": ["¿Qué ha pasado, cuándo y qué quiere conseguir?",
             "¿Hay alguna fecha límite o comunicación escrita de la empresa?"],
}

FLAG_QUESTIONS = {
    "embarazo_maternidad": "¿La empresa conocía el embarazo/situación familiar al despedir o cambiar condiciones?",
    "baja_it": "¿Estaba de baja en la fecha de efectos? ¿Fechas de baja/alta y contingencia?",
    "representacion": "¿Cargo de representación, fechas de mandato y expediente contradictorio?",
    "discriminacion": "¿Qué indicios y comparadores acreditan el trato discriminatorio?",
    "garantia_indemnidad": "¿Qué reclamación/denuncia previa hubo y en qué fecha, respecto al despido?",
    "cesion_ilegal": "¿Quién da las órdenes, pone los medios y paga: su empresa o la cliente/contrata?",
    "salarios_impagados": "¿Importe total adeudado y desde qué mes?",
    "discapacidad": "¿Grado de discapacidad reconocido y conocimiento por la empresa?",
}

# Consultas a la legislación citada por categoría (BOE ET/LRJS + manual).
LEGAL_QUERIES = {
    "despido": ["despido disciplinario causas artículo 54",
                "caducidad acción despido veinte días artículo 59",
                "conciliación previa suspensión plazo artículo 65",
                "despido nulo improcedente indemnización artículo 56"],
    "cantidad": ["salario pago puntual artículo 29",
                 "prescripción reclamación cantidad artículo 59",
                 "fondo garantía salarial artículo 33"],
    "incapacidad": ["suspensión contrato incapacidad temporal artículo 45",
                    "extinción incapacidad permanente artículo 49"],
    "modificacion": ["modificación sustancial condiciones trabajo artículo 41",
                     "movilidad geográfica artículo 40"],
    "acoso_igualdad": ["igualdad trato no discriminación artículo 17",
                       "nulidad despido embarazo artículo 55",
                       "garantía indemnidad derechos fundamentales"],
    "convenio_contrato": ["convenio colectivo eficacia artículo 82",
                          "contrato duración determinada artículo 15"],
    "otro": ["derechos trabajadores artículo 4"],
}


def _norm(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", (text or "").lower())
                   if unicodedata.category(c) != "Mn")


def _contains_term(haystack: str, term: str) -> bool:
    """Busca un término normalizado respetando límites de palabra.

    Evita falsos positivos por subcadenas (p. ej. «ere» dentro de «derecho»
    o «quiere», o «ett» en medio de otra palabra), permitiendo plurales en
    términos largos de una sola palabra.
    """
    needle = _norm(term)
    if not needle:
        return False
    if " " in needle or len(needle) <= 4:
        return bool(re.search(rf"\b{re.escape(needle)}\b", haystack))
    return bool(re.search(rf"\b{re.escape(needle)}", haystack))


def classify(text: str, declared: str = "") -> dict:
    """Clasificación por reglas con puntuación auditable."""
    if declared in CATEGORIES and declared != "otro":
        return {"category": declared, "label": CATEGORIES[declared],
                "confidence": "declarada", "scores": {}}
    haystack = _norm(text)
    scores = {}
    for category, words in _KEYWORDS.items():
        score = sum(3 if " " in w else 2 for w in words
                    if _contains_term(haystack, w))
        if score:
            scores[category] = score
    if not scores:
        return {"category": "otro", "label": CATEGORIES["otro"],
                "confidence": "baja", "scores": {}}
    best = max(scores, key=lambda c: scores[c])
    ordered = sorted(scores.values(), reverse=True)
    confidence = "alta" if ordered[0] >= 6 and (len(ordered) == 1 or ordered[0] > ordered[1]) else "media"
    return {"category": best, "label": CATEGORIES[best],
            "confidence": confidence, "scores": scores}


def detect_flags(text: str) -> list:
    haystack = _norm(text)
    return [{"key": key, "label": label,
             "evidence": [w for w in words if _contains_term(haystack, w)]}
            for key, label, words in FLAGS
            if any(_contains_term(haystack, w) for w in words)]


_DATE_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\b")
_SALARY_RE = re.compile(
    r"\b(\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?|\d{3,6}(?:,\d{1,2})?)\s*(?:€|euros?\b)",
    re.I)


def extract_facts(text: str, data: dict) -> dict:
    """Hechos propuestos (nunca confirmados): fechas, salario, empresa."""
    dates = []
    for d, m, y in _DATE_RE.findall(text or ""):
        year = int(y) + 2000 if len(y) == 2 else int(y)
        try:
            dates.append(date(year, int(m), int(d)).isoformat())
        except ValueError:
            continue
    salary = None
    match = _SALARY_RE.search(text or "")
    if match:
        salary = float(match.group(1).replace(".", "").replace(",", "."))
    facts = {
        "company": (data.get("company") or "").strip() or None,
        "event_date": data.get("event_date") or (dates[0] if dates else None),
        "start_date": data.get("start_date") or None,
        "monthly_salary_proposed": data.get("monthly_salary") or salary,
        "dates_mentioned": sorted(set(dates)),
        "available_documents": data.get("available_documents") or [],
        "status": "propuesto_sin_confirmar",
    }
    chronology = []
    seen_dates = set()
    if facts["event_date"]:
        chronology.append({"date": facts["event_date"],
                           "event": "Fecha del hecho/despido declarada (propuesta)",
                           "status": "propuesto"})
        seen_dates.add(facts["event_date"])
    for d in facts["dates_mentioned"]:
        if d not in seen_dates:
            chronology.append({"date": d,
                               "event": "Fecha mencionada en el relato (propuesta)",
                               "status": "propuesto"})
            seen_dates.add(d)
    facts["chronology_proposed"] = chronology
    return facts


_DOC_STOPWORDS = {
    "ultimas", "ultimo", "ultima", "estaba", "donde", "sobre", "desde",
    "antes", "despues", "cualquier", "periodo", "aplicable", "recientes",
    "completo", "hechos", "escrito", "escrita", "empresa", "interno",
    "interna", "partes", "parte", "relevantes", "cambio", "acreditado",
    "acrediten", "reclamado", "laboral",
}

_DOC_HINTS = {
    "Carta de despido y justificante de recepción": ("carta", "justificante"),
    "Contrato(s) de trabajo y vida laboral": ("contrato", "vida laboral"),
    "Últimas 3 nóminas y convenio aplicable": ("nomina", "convenio"),
    "Finiquito/liquidación si lo hay": ("finiquito", "liquidacion"),
    "Partes de baja/alta si estaba de baja": ("baja", "parte de alta", "incapacidad"),
    "Papeleta de conciliación si ya se presentó": ("papeleta", "conciliacion"),
}


def missing_documents(category: str, available) -> list:
    available_norm = _norm(" ".join(available or []))
    missing = []
    for doc in DOCUMENTS[category]:
        hints = _DOC_HINTS.get(doc)
        if hints is None:
            hints = tuple(
                t for t in re.split(r"\W+", _norm(doc))
                if len(t) >= 4 and t not in _DOC_STOPWORDS
            )
        if not available_norm or not any(_contains_term(available_norm, h) for h in hints):
            missing.append(doc)
    return missing


def analyze(text: str, data: dict = None, holidays=None,
            today: date = None) -> dict:
    """Ficha de triaje interna completa (sin citas: las añade el router)."""
    data = data or {}
    today = today or date.today()
    classification = classify(text, data.get("category") or "")
    category = classification["category"]
    flags = detect_flags(text)
    facts = extract_facts(text, data)
    missing = missing_documents(category, facts["available_documents"])
    questions = list(QUESTIONS[category])
    for flag in flags:
        question = FLAG_QUESTIONS.get(flag["key"])
        if question and question not in questions:
            questions.append(question)
    if not facts["event_date"]:
        questions.append("¿Fecha exacta del hecho (despido/cambio/impago)? "
                         "Sin fecha no se puede controlar el plazo.")
    if not facts["company"]:
        questions.append("¿Empresa exacta (razón social) y centro de trabajo?")

    deadline = None
    if category == "despido" and facts["event_date"]:
        try:
            effects = date.fromisoformat(str(facts["event_date"])[:10])
            result = _deadlines.compute_dismissal_deadline(
                effects, holidays=holidays, today=today)
            deadline = {
                "kind": "caducidad_despido_potencial",
                "effects_date_proposed": effects.isoformat(),
                "papeleta_deadline": result["papeleta_deadline"],
                "demanda_deadline": result["demanda_deadline"],
                "semaphore": result["semaphore"],
                "citations": result["citations"],
                "warnings": result["warnings"] + [
                    "Plazo POTENCIAL de triaje sobre fecha propuesta sin "
                    "confirmar: validar fecha de efectos, festivos y "
                    "conciliación antes de actuar."],
                "confirmed": False,
            }
        except (ValueError, TypeError):
            deadline = None

    level = (deadline or {}).get("semaphore", {}).get("level")
    if level in ("vencido", "critico") or "urgente" in _norm(text):
        urgency = "critica"
    elif level == "proximo" or flags:
        urgency = "alta"
    elif category in ("despido", "cantidad"):
        urgency = "media"
    else:
        urgency = "baja"

    summary = (f"Consulta de {CATEGORIES[category].lower()} "
               f"(confianza {classification['confidence']}), urgencia {urgency}. "
               + (f"Banderas: {', '.join(f['label'] for f in flags)}. " if flags
                  else "Sin banderas detectadas en el relato. ")
               + (f"Plazo potencial: papeleta/demanda hasta "
                  f"{deadline['demanda_deadline']} (sin confirmar). "
                  if deadline else "Sin plazo calculable todavía. ")
               + f"Faltan {len(missing)} documentos de la checklist.")
    draft = ("Hola, gracias por contarnos su caso. Para que el abogado lo "
             "estudie necesitamos que nos responda a estas preguntas y suba "
             "la documentación que le pedimos en su portal:\n"
             + "\n".join(f"- {q}" for q in questions[:6]))
    return {
        "rule_version": RULE_VERSION,
        "classification": classification, "category": category,
        "category_label": CATEGORIES[category],
        "matter_type": MATTER_TYPE[category],
        "urgency": urgency, "flags": flags, "facts": facts,
        "deadline_potential": deadline,
        "missing_documents": missing, "next_questions": questions,
        "legal_queries": LEGAL_QUERIES[category],
        "summary": summary, "draft_reply": draft,
        "client_ack": ("Hemos recibido su consulta y queda registrada. "
                       "El despacho la revisará y le pedirá la documentación "
                       "necesaria por este canal. Esto no es todavía una "
                       "valoración jurídica de su caso."),
        "review_notice": ("Triaje automático por reglas + legislación citada: "
                          "propone, no decide. Revisión del abogado obligatoria "
                          "antes de responder con criterio o actuar."),
        "analyzed_at": datetime.now().isoformat(timespec="seconds"),
    }
