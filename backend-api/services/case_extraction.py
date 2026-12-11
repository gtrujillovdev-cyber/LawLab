"""Extracción heurística de parámetros del caso desde texto de evidencia.

Solo propone valores: fechas e importes detectados por regex deben ser
confirmados por un humano antes de cualquier cálculo.
"""
import re
from datetime import date


def extract_case_parameters(text: str) -> dict:
    """
    Analiza el texto de las evidencias del caso para extraer de forma heurística
    la antigüedad del trabajador, fecha de despido y salario mensual.
    """
    text_lower = text.lower()
    months_es = {
        "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
        "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12
    }
    
    dates_found = []
    
    slash_pattern = re.compile(r'\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b')
    for m in slash_pattern.finditer(text):
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            dates_found.append(date(year, month, day))
        except ValueError:
            pass
            
    text_pattern = re.compile(
        r'\b(\d{1,2})\s+de\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\s+de\s+(\d{4})\b',
        re.IGNORECASE
    )
    for m in text_pattern.finditer(text):
        day = int(m.group(1))
        month_str = m.group(2).lower()
        month = months_es[month_str]
        year = int(m.group(3))
        try:
            dates_found.append(date(year, month, day))
        except ValueError:
            pass
            
    dates_found = sorted(list(set(dates_found)))
    
    start_date = None
    end_date = None
    ambiguous = False
    
    if len(dates_found) >= 2:
        start_date = dates_found[0]
        end_date = dates_found[-1]
    elif len(dates_found) == 1:
        today = date.today()
        if (today - dates_found[0]).days > 365:
            start_date = dates_found[0]
        else:
            end_date = dates_found[0]
        ambiguous = True  # Only 1 date found — assignment is heuristic
            
    salary = None
    salary_patterns = [
        r'\b(\d+(?:\.\d{3})*(?:,\d{2})?)\s*(?:€|euros)(?!\w)',
        r'\bsalario\s+(?:mensual\s+)?(?:de\s+)?(\d+(?:\.\d{3})*(?:,\d{2})?)\s*(?:€|euros)?\b',
        r'\bnómina\s+(?:mensual\s+)?(?:de\s+)?(\d+(?:\.\d{3})*(?:,\d{2})?)\s*(?:€|euros)?\b',
        r'\bsalario\s+(?:bruto\s+)?(?:mensual\s+)?(?:de\s+)?(\d+(?:\.\d{3})*(?:,\d{2})?)\b',
        r'\bretribución\s+(?:mensual\s+)?(?:de\s+)?(\d+(?:\.\d{3})*(?:,\d{2})?)\b'
    ]
    
    for pat in salary_patterns:
        match = re.search(pat, text_lower)
        if match:
            val_str = match.group(1).replace(".", "")
            val_str = val_str.replace(",", ".")
            try:
                salary = float(val_str)
                break
            except ValueError:
                pass
                
    return {
        "start_date": start_date,
        "end_date": end_date,
        "salary": salary,
        "ambiguous": ambiguous
    }
