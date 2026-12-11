"""Tests de la calculadora única y de la puerta de confirmación.

Importan el código real: si la calculadora cambia, estos tests lo notan.
"""
from datetime import date

from services.calculator import calculate_spanish_severance
from services.case_extraction import extract_case_parameters
from services.confirmation import validate_confirmed_case


def test_severance_post_reform_only():
    # 2015-05-15 → 2026-05-20, 2.250 €/mes: todo el tramo es posterior a 2012.
    calc = calculate_spanish_severance(date(2015, 5, 15), date(2026, 5, 20), 2250.0)
    assert calc["months_pre_reform"] == 0
    assert calc["months_post_reform"] == 133
    assert calc["improcedente"]["final"] > calc["objetivo"]["final"] > 0
    assert calc["improcedente"]["is_capped"] is False


def test_severance_caps():
    # Antigüedad muy larga: ambos topes deben aplicar.
    calc = calculate_spanish_severance(date(1990, 1, 1), date(2026, 1, 1), 3000.0)
    assert calc["objetivo"]["is_capped"] is True
    assert calc["improcedente"]["final"] <= calc["daily_salary"] * 1260 + 0.01


def test_extract_case_parameters_proposes_only():
    text = (
        "El trabajador fue contratado el 15/05/2015 con un salario mensual de 2.250 € bruto. "
        "La empresa le comunicó su despido el 20 de mayo de 2026 sin alegar causas válidas."
    )
    params = extract_case_parameters(text)
    assert params["start_date"] == date(2015, 5, 15)
    assert params["end_date"] == date(2026, 5, 20)
    assert params["salary"] == 2250.0


def test_confirmation_gate_blocks_missing_data():
    errors, _ = validate_confirmed_case(None, date(2026, 5, 20), 2250.0)
    assert errors
    errors, _ = validate_confirmed_case(date(2015, 5, 15), date(2026, 5, 20), None)
    assert errors
    errors, _ = validate_confirmed_case(date(2026, 5, 20), date(2015, 5, 15), 2250.0)
    assert errors
    errors, _ = validate_confirmed_case(date(2015, 5, 15), date(2026, 5, 20), 0)
    assert errors


def test_confirmation_gate_accepts_valid_case():
    errors, warnings = validate_confirmed_case(date(2015, 5, 15), date(2026, 5, 20), 2250.0)
    assert errors == []
