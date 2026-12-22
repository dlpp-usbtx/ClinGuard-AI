"""Deterministic clinical calculations (pure Python, no LLM).

Every formula here is covered by unit tests in ``tests/test_clinical_calc.py``.
The functions never invent default values: if a required parameter is missing
or invalid the result is ``None``.
"""
from __future__ import annotations

from typing import Optional


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def calculate_crcl(
    age: Optional[float],
    weight_kg: Optional[float],
    sex: Optional[str],
    scr_mg_dl: Optional[float],
) -> Optional[float]:
    """Cockcroft-Gault creatinine clearance (ml/min).

    CrCl = (140 - age) * weight_kg / (72 * SCr)  [* 0.85 if sex == 'F']

    Returns ``None`` when any required parameter is missing or out of range.
    The result is rounded to 2 decimal places.
    """
    if age is None or weight_kg is None or sex is None or scr_mg_dl is None:
        return None
    if not (_is_number(age) and _is_number(weight_kg) and _is_number(scr_mg_dl)):
        return None
    if sex not in ("M", "F"):
        return None
    if age < 0 or age >= 140:
        return None
    if weight_kg <= 0 or scr_mg_dl <= 0:
        return None

    crcl = ((140.0 - float(age)) * float(weight_kg)) / (72.0 * float(scr_mg_dl))
    if sex == "F":
        crcl *= 0.85
    return round(crcl, 2)


def calculate_weight_dose(
    weight_kg: Optional[float],
    mg_per_kg_day: Optional[float],
) -> Optional[float]:
    """Total recommended daily dose (mg/day) = weight_kg * mg_per_kg_day.

    Rounded to 1 decimal place. Returns ``None`` if an input is missing or not
    a positive number.
    """
    if weight_kg is None or mg_per_kg_day is None:
        return None
    if not (_is_number(weight_kg) and _is_number(mg_per_kg_day)):
        return None
    if weight_kg <= 0 or mg_per_kg_day <= 0:
        return None
    return round(float(weight_kg) * float(mg_per_kg_day), 1)
