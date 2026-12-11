"""Tests de antigüedad importando el código real (services/calculator.py)."""
from datetime import date

from services.calculator import calculate_seniority_months

CASES = [
    (date(2015, 5, 15), date(2016, 5, 14), 12, "Exactamente 1 año"),
    (date(2015, 5, 15), date(2016, 5, 15), 13, "1 año y 1 día redondea a 13 meses"),
    (date(2015, 5, 15), date(2026, 5, 20), 133, "11 años y 5 días"),
    (date(2020, 8, 31), date(2020, 9, 30), 1, "31 ago a 30 sep: 1 mes"),
    (date(2020, 8, 31), date(2020, 9, 29), 1, "Fracción de mes computa como mes"),
    (date(2020, 1, 31), date(2020, 2, 28), 1, "Fracción de febrero"),
    (date(2020, 1, 31), date(2020, 2, 29), 1, "1 mes exacto en año bisiesto"),
    (date(2020, 1, 31), date(2020, 3, 1), 2, "1 mes y 1 día en año bisiesto"),
]


def test_seniority_months():
    for start, end, expected, desc in CASES:
        actual = calculate_seniority_months(start, end)
        assert actual == expected, f"{desc}: esperado {expected}, obtenido {actual}"


def test_seniority_inverted_dates():
    assert calculate_seniority_months(date(2026, 1, 1), date(2025, 1, 1)) == 0
