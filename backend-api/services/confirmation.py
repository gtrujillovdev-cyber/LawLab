"""Puerta de confirmación humana antes de calcular.

La extracción (LLM o heurística) solo propone datos. Ningún cálculo de
indemnización ni borrador con cifras se genera hasta que una persona
confirma fecha de inicio, fecha de despido y salario. Este módulo es
Python puro para poder testearlo sin FastAPI ni Ollama.
"""
from datetime import date
from typing import List, Optional, Tuple


def validate_confirmed_case(
    start_date: Optional[date],
    end_date: Optional[date],
    salary: Optional[float],
) -> Tuple[List[str], List[str]]:
    """Devuelve (errores, avisos). Con errores no se calcula."""
    errors: List[str] = []
    warnings: List[str] = []
    if start_date is None:
        errors.append("Falta la fecha de inicio de la relación laboral.")
    if end_date is None:
        errors.append("Falta la fecha de despido.")
    if salary is None:
        errors.append("Falta el salario bruto mensual.")
    elif salary <= 0:
        errors.append("El salario bruto mensual debe ser mayor que cero.")
    if start_date is not None and end_date is not None:
        if end_date < start_date:
            errors.append("La fecha de despido es anterior a la de inicio.")
        elif (end_date - start_date).days < 30:
            warnings.append("Antigüedad inferior a un mes: verificar fechas.")
    if salary is not None and 0 < salary < 500:
        warnings.append("Salario mensual muy bajo: verificar si es parcial o neto.")
    return errors, warnings
