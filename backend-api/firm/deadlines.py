"""Motor de plazos determinista (fase 2). La IA nunca calcula plazos.

Regla codificada — caducidad de la acción de despido:
- 20 días hábiles siguientes a la fecha de efectos del despido; no cuentan
  sábados, domingos ni festivos en la sede del órgano jurisdiccional.
  Fuente: ET art. 59.3 y LRJS art. 103.1 (verificados en el texto
  consolidado del BOE ingerido el 11 dic 2026, firm/knowledge.py).
- La presentación de la papeleta de conciliación suspende la caducidad desde
  la fecha de presentación (ese día no consume plazo); el cómputo se reanuda
  al día siguiente de intentada la conciliación o transcurridos 15 días
  hábiles desde la presentación sin que se haya celebrado, lo que ocurra
  antes. No reinicia: quedan los días no consumidos. Fuente: LRJS art. 65.1
  (texto BOE verificado). La papeleta debe presentarse dentro de los 20 días.
  Ojo: a los 30 días sin acto el trámite se tiene por cumplido (65.2), pero
  la caducidad ya se reanudó a los 15 hábiles.
- Agosto y 24 dic–6 ene SÍ son hábiles para esta acción (excepción del
  art. 43.4 LRJS); aquí no se excluyen, solo sábados/domingos/festivos.

PENDIENTE DE VALIDACIÓN POR RAFAEL (abogado) antes de uso con casos reales:
fecha de efectos vs. notificación, festivos de la sede concreta, supuestos
especiales (Administración pública art. 69 LRJS, abogado de oficio, juzgado
incompetente, empleador erróneo art. 103.2) y umbrales del semáforo.
Todo es configurable en DeadlineConfig y en la tabla de festivos por despacho.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Iterable, Optional

RULE_VERSION = "caducidad-despido-v1-2026-12-11"
CITATIONS = [
    "ET art. 59.3: caducidad a los 20 días hábiles",
    "LRJS art. 103.1: 20 días hábiles, sin sábados/domingos/festivos de la sede",
    "LRJS art. 65.1: la papeleta suspende; reanudación al día siguiente del "
    "acto o tras 15 días hábiles sin celebración",
]
PENDING_VALIDATION = (
    "Pendiente de validación por Rafael: fecha de efectos/notificación, "
    "festivos de la sede del juzgado, supuestos especiales y semáforo. "
    "Confirmar festivos cada año."
)

# Semilla Sevilla (capital) / Andalucía / nacionales. EDITABLE por despacho
# (tabla holidays). Confirmar cada año contra BOJA/BOE: 2026 Decreto 101/2025
# + locales Sevilla 22 abr/4 jun; 2027 Decreto 84/2026 + locales 14 abr/27 may.
_SEED_2026 = [
    ("2026-01-01", "Año Nuevo", "nacional"), ("2026-01-06", "Epifanía del Señor", "nacional"),
    ("2026-02-28", "Día de Andalucía", "andalucia"), ("2026-04-02", "Jueves Santo", "andalucia"),
    ("2026-04-03", "Viernes Santo", "nacional"), ("2026-04-22", "Miércoles de Feria (Sevilla)", "sevilla"),
    ("2026-05-01", "Fiesta del Trabajo", "nacional"), ("2026-06-04", "Corpus Christi (Sevilla)", "sevilla"),
    ("2026-08-15", "Asunción de la Virgen", "nacional"), ("2026-10-12", "Fiesta Nacional de España", "nacional"),
    ("2026-11-02", "Todos los Santos (trasladado)", "nacional"),
    ("2026-12-07", "Día de la Constitución (trasladado)", "nacional"),
    ("2026-12-08", "Inmaculada Concepción", "nacional"), ("2026-12-25", "Navidad", "nacional"),
]
_SEED_2027 = [
    ("2027-01-01", "Año Nuevo", "nacional"), ("2027-01-06", "Epifanía del Señor", "nacional"),
    ("2027-03-01", "Día de Andalucía (trasladado)", "andalucia"),
    ("2027-03-25", "Jueves Santo", "andalucia"), ("2027-03-26", "Viernes Santo", "nacional"),
    ("2027-04-14", "Miércoles de Feria (Sevilla)", "sevilla"),
    ("2027-05-01", "Fiesta del Trabajo", "nacional"), ("2027-05-27", "Corpus Christi (Sevilla)", "sevilla"),
    ("2027-08-16", "Asunción de la Virgen (trasladado)", "nacional"),
    ("2027-10-12", "Fiesta Nacional de España", "nacional"),
    ("2027-11-01", "Todos los Santos", "nacional"), ("2027-12-06", "Día de la Constitución", "nacional"),
    ("2027-12-08", "Inmaculada Concepción", "nacional"), ("2027-12-25", "Navidad", "nacional"),
]
SEED_HOLIDAYS = [
    {"date": d, "name": n, "scope": s,
     "source": "Semilla Sevilla/Andalucía — confirmar cada año (BOJA/BOE)"}
    for d, n, s in _SEED_2026 + _SEED_2027
]


@dataclass(frozen=True)
class DeadlineConfig:
    total_business_days: int = 20        # ET 59.3 / LRJS 103.1
    suspension_cap_business_days: int = 15  # LRJS 65.1
    critical_business_days: int = 2      # semáforo: <=2 hábiles restantes
    soon_business_days: int = 5          # semáforo: <=5 hábiles restantes


DEFAULT_CONFIG = DeadlineConfig()


def _holiday_set(holidays: Optional[Iterable]) -> set:
    if holidays is None:
        return {date.fromisoformat(h["date"]) for h in SEED_HOLIDAYS}
    out = set()
    for h in holidays:
        out.add(date.fromisoformat(h["date"]) if isinstance(h, dict) else h)
    return out


def is_business_day(day: date, holidays: Optional[Iterable] = None) -> bool:
    return day.weekday() < 5 and day not in _holiday_set(holidays)


def add_business_days(start_exclusive: date, n: int,
                      holidays: Optional[Iterable] = None) -> date:
    """Fecha del n-ésimo día hábil posterior a start_exclusive (n>=1)."""
    if n <= 0:
        return start_exclusive
    hol = _holiday_set(holidays)
    day, counted = start_exclusive, 0
    while counted < n:
        day += timedelta(days=1)
        if day.weekday() < 5 and day not in hol:
            counted += 1
    return day


def business_days_in(start_exclusive: date, end_inclusive: date,
                     holidays: Optional[Iterable] = None) -> int:
    """Días hábiles en (start, end]. 0 si end <= start."""
    if end_inclusive <= start_exclusive:
        return 0
    hol = _holiday_set(holidays)
    day, counted = start_exclusive, 0
    while day < end_inclusive:
        day += timedelta(days=1)
        if day.weekday() < 5 and day not in hol:
            counted += 1
    return counted


def semaphore(deadline: date, today: date, holidays: Optional[Iterable] = None,
              config: DeadlineConfig = DEFAULT_CONFIG,
              remaining_override: Optional[int] = None) -> dict:
    """vencido / critico / proximo / ok según días hábiles procesales que
    quedan (incluido hoy si el plazo corre). Durante la suspensión se pasa
    remaining_override: mandan los días que quedaban, no la distancia al
    vencimiento proyectado."""
    if today > deadline:
        level = "vencido"
        remaining = -business_days_in(deadline, today, holidays)
    else:
        remaining = (remaining_override if remaining_override is not None
                     else business_days_in(today - timedelta(days=1), deadline, holidays))
        if remaining <= config.critical_business_days:
            level = "critico"
        elif remaining <= config.soon_business_days:
            level = "proximo"
        else:
            level = "ok"
    return {"level": level, "business_days_remaining": remaining,
            "calendar_days_remaining": (deadline - today).days}


def compute_dismissal_deadline(effects_date: date,
                               papeleta_date: Optional[date] = None,
                               conciliation_date: Optional[date] = None,
                               holidays: Optional[Iterable] = None,
                               today: Optional[date] = None,
                               config: DeadlineConfig = DEFAULT_CONFIG) -> dict:
    """Caducidad de despido con suspensión por conciliación. Determinista.

    Fechas de partida: solo las confirma un humano (la API exige confirmed).
    """
    today = today or date.today()
    hol = _holiday_set(holidays)
    warnings = [PENDING_VALIDATION]
    papeleta_deadline = add_business_days(effects_date, config.total_business_days, hol)
    result = {
        "rule_version": RULE_VERSION, "citations": CITATIONS,
        "effects_date": effects_date.isoformat(),
        "papeleta_date": papeleta_date.isoformat() if papeleta_date else None,
        "conciliation_date": conciliation_date.isoformat() if conciliation_date else None,
        "papeleta_deadline": papeleta_deadline.isoformat(),
        "demanda_deadline": papeleta_deadline.isoformat(),
        "suspension_cap_date": None, "resume_date": None,
        "business_days_consumed": None, "business_days_remaining_at_suspension": None,
        "state": "sin_papeleta", "warnings": warnings,
    }
    if conciliation_date and not papeleta_date:
        raise ValueError("Hay fecha de conciliación sin fecha de papeleta.")
    if papeleta_date:
        if conciliation_date and conciliation_date < papeleta_date:
            raise ValueError("La conciliación no puede ser anterior a la papeleta.")
        if papeleta_date <= effects_date:
            warnings.append("Papeleta anterior o igual a la fecha de efectos: "
                            "revisar (¿carta con efectos futuros?).")
        # El día de presentación no consume: consumidos = hábiles en
        # (efectos, papeleta) excluyendo el día de la papeleta.
        consumed = business_days_in(effects_date, papeleta_date - timedelta(days=1), hol)
        remaining = config.total_business_days - consumed
        cap = add_business_days(papeleta_date, config.suspension_cap_business_days, hol)
        resume_by_cap = cap + timedelta(days=1)
        resume = resume_by_cap
        if conciliation_date:
            resume = min(conciliation_date + timedelta(days=1), resume_by_cap)
        result.update({
            "business_days_consumed": consumed,
            "business_days_remaining_at_suspension": remaining,
            "suspension_cap_date": cap.isoformat(),
            "resume_date": resume.isoformat(),
        })
        if papeleta_date > papeleta_deadline or remaining <= 0:
            result["state"] = "papeleta_fuera_de_plazo"
            warnings.append("La papeleta se presentó tras el día 20 hábil: "
                            "la acción puede estar caducada. Revisión urgente del abogado.")
            # demanda_deadline queda en el vencimiento original (ya pasado).
        else:
            # Reanudación: el primer día hábil desde resume cuenta como 1.
            result["demanda_deadline"] = add_business_days(
                resume - timedelta(days=1), remaining, hol).isoformat()
            if conciliation_date and conciliation_date <= cap:
                result["state"] = "reanudado_tras_acto"
            elif today < resume:
                result["state"] = "suspendido"
            else:
                result["state"] = "reanudado_sin_acto"
                warnings.append("Plazo reanudado por transcurso de 15 días hábiles "
                                "sin acto (LRJS 65.1): demandar aunque falte el acta.")
    demanda = date.fromisoformat(result["demanda_deadline"])
    # Días procesales que quedan de verdad (no distancia en calendario).
    if result["state"] == "suspendido":
        effective = result["business_days_remaining_at_suspension"]
    elif result["state"] in ("reanudado_tras_acto", "reanudado_sin_acto"):
        start = max(today, date.fromisoformat(result["resume_date"]))
        effective = business_days_in(start - timedelta(days=1), demanda, hol)
    elif today <= effects_date:
        effective = config.total_business_days
    else:
        effective = None
    result["semaphore"] = semaphore(demanda, today, hol, config,
                                    remaining_override=effective)
    result["today"] = today.isoformat()
    return result
