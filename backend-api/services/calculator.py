"""Calculadora determinista de indemnizaciones por despido (España).

Única fuente de verdad del proyecto: pipeline, borrador autónomo y tests
importan de aquí. Antigüedad «de fecha a fecha» con fracción de mes como
mes completo; reforma del 12/02/2012 (45 → 33 días/año) y topes legales.
Los datos de entrada deben venir confirmados por un humano (ver
services/confirmation.py): esta función calcula, no valida el caso.
"""
import calendar
from datetime import date, timedelta


def calculate_seniority_months(start_date: date, end_date: date) -> int:
    """
    Calcula la antigüedad en meses aplicando la regla de la jurisprudencia española 'de fecha a fecha'.
    Cualquier fracción de mes se computa como un mes completo.
    """
    if start_date > end_date:
        return 0
        
    years = end_date.year - start_date.year
    months = end_date.month - start_date.month
    total_months = years * 12 + months
    
    def get_completion_date(start: date, m: int) -> date:
        """Calcula la fecha en la que se completan m meses desde start, según regla 'de fecha a fecha'."""
        if m == 0:
            return start - timedelta(days=1)
        month = start.month - 1 + m
        year = start.year + month // 12
        month = month % 12 + 1
        
        _, last_day = calendar.monthrange(year, month)
        
        if start.day == 1:
            # Si el contrato empieza el día 1, el mes m se cumple el último día del mes m-ésimo anterior.
            # Ej: inicio 01/01 → 1 mes se cumple el 31/01.
            prev_month = month - 1
            prev_year = year
            if prev_month == 0:
                prev_month = 12
                prev_year -= 1
            _, prev_last_day = calendar.monthrange(prev_year, prev_month)
            return date(prev_year, prev_month, prev_last_day)
        else:
            target_day = start.day - 1
            if target_day > last_day:
                target_day = last_day
            return date(year, month, target_day)
        
    comp_date = get_completion_date(start_date, total_months)
    
    if end_date == comp_date:
        final_months = total_months
    elif end_date > comp_date:
        final_months = total_months + 1
    else:
        final_months = total_months
        
    return max(1, final_months)

def calculate_spanish_severance(start_date: date, end_date: date, monthly_salary: float) -> dict:
    """
    Realiza el cómputo exacto de indemnizaciones por despido en España,
    aplicando de forma estricta las fórmulas de la reforma laboral del 12/02/2012,
    y calculando la antigüedad 'de fecha a fecha' según la doctrina del Tribunal Supremo.
    """
    daily_salary = (monthly_salary * 12.0) / 365.0
    reform_date = date(2012, 2, 12)
    
    days_p1 = 0
    days_p2 = 0
    if end_date < reform_date:
        days_p1 = (end_date - start_date).days + 1
    elif start_date >= reform_date:
        days_p2 = (end_date - start_date).days + 1
    else:
        days_p1 = (reform_date - start_date).days
        days_p2 = (end_date - reform_date).days + 1
        
    if end_date < reform_date:
        months_p1 = calculate_seniority_months(start_date, end_date)
        months_p2 = 0
    elif start_date >= reform_date:
        months_p1 = 0
        months_p2 = calculate_seniority_months(start_date, end_date)
    else:
        months_p1 = calculate_seniority_months(start_date, date(2012, 2, 11))
        months_p2 = calculate_seniority_months(date(2012, 2, 12), end_date)
        
    total_months = calculate_seniority_months(start_date, end_date)
    
    severance_p1 = (months_p1 * (45.0 / 12.0)) * daily_salary
    severance_p2 = (months_p2 * (33.0 / 12.0)) * daily_salary
    total_improcedente_uncapped = severance_p1 + severance_p2
    
    cap_720_days = daily_salary * 720.0
    cap_1260_days = daily_salary * 1260.0
    
    improcedente_cap = cap_720_days
    is_capped = False
    
    if start_date < reform_date:
        if severance_p1 >= cap_720_days:
            improcedente_cap = min(severance_p1, cap_1260_days)
        else:
            improcedente_cap = cap_720_days
            
    total_improcedente = total_improcedente_uncapped
    if total_improcedente > improcedente_cap:
        total_improcedente = improcedente_cap
        is_capped = True
        
    total_objetivo_uncapped = (total_months * (20.0 / 12.0)) * daily_salary
    cap_360_days = daily_salary * 360.0
    
    total_objetivo = total_objetivo_uncapped
    is_objetivo_capped = False
    if total_objetivo > cap_360_days:
        total_objetivo = cap_360_days
        is_objetivo_capped = True
        
    return {
        "daily_salary": daily_salary,
        "total_days_worked": (end_date - start_date).days + 1,
        "days_pre_reform": days_p1,
        "days_post_reform": days_p2,
        "months_pre_reform": months_p1,
        "months_post_reform": months_p2,
        "improcedente": {
            "uncapped": total_improcedente_uncapped,
            "final": total_improcedente,
            "cap_applied": improcedente_cap,
            "is_capped": is_capped
        },
        "objetivo": {
            "uncapped": total_objetivo_uncapped,
            "final": total_objetivo,
            "cap_applied": cap_360_days,
            "is_capped": is_objetivo_capped
        }
    }
