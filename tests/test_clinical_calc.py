"""Unit tests for deterministic clinical calculations (pure Python)."""
from __future__ import annotations

import pytest

from clinguard.clinical.clinical_calc import calculate_crcl, calculate_weight_dose


class TestCockcroftGault:
    def test_male_formula(self):
        # (140 - 60) * 70 / (72 * 1.0) = 77.777... -> 77.78
        assert calculate_crcl(60, 70, "M", 1.0) == pytest.approx(77.78)

    def test_female_factor_085(self):
        # 77.777... * 0.85 = 66.111... -> 66.11
        assert calculate_crcl(60, 70, "F", 1.0) == pytest.approx(66.11)

    def test_elderly_small_renal_impairment(self):
        # (140 - 80) * 50 / (72 * 2.0) = 20.833... -> 20.83
        assert calculate_crcl(80, 50, "M", 2.0) == pytest.approx(20.83)

    def test_age_zero_is_valid(self):
        # (140 - 0) * 10 / (72 * 0.5) = 38.888... -> 38.89
        assert calculate_crcl(0, 10, "M", 0.5) == pytest.approx(38.89)

    def test_two_decimal_rounding(self):
        value = calculate_crcl(78, 60, "M", 2.5)
        assert value == 20.67  # 62*60/(72*2.5) = 20.666...

    @pytest.mark.parametrize(
        "age,weight,sex,scr",
        [
            (None, 70, "M", 1.0),
            (60, None, "M", 1.0),
            (60, 70, None, 1.0),
            (60, 70, "M", None),
            (None, None, None, None),
        ],
    )
    def test_missing_parameter_returns_none_no_defaults(self, age, weight, sex, scr):
        assert calculate_crcl(age, weight, sex, scr) is None

    @pytest.mark.parametrize(
        "age,weight,sex,scr",
        [
            (60, 70, "X", 1.0),   # invalid sex
            (60, 70, "m", 1.0),   # must be exact "M" / "F"
            (60, 0, "M", 1.0),    # zero weight
            (60, -70, "M", 1.0),  # negative weight
            (60, 70, "M", 0),     # zero creatinine
            (60, 70, "M", -1.2),  # negative creatinine
            (140, 70, "M", 1.0),  # (140 - age) <= 0 -> non-physiological
            (150, 70, "M", 1.0),
            (-5, 70, "M", 1.0),
            (True, 70, "M", 1.0),  # bool must not be treated as a number
        ],
    )
    def test_invalid_inputs_return_none(self, age, weight, sex, scr):
        assert calculate_crcl(age, weight, sex, scr) is None


class TestWeightDose:
    def test_simple_product(self):
        assert calculate_weight_dose(20, 50) == 1000.0

    def test_rounds_to_one_decimal(self):
        assert calculate_weight_dose(12.5, 15) == 187.5
        assert calculate_weight_dose(3.33, 10) == 33.3  # 33.3 exactly
        assert calculate_weight_dose(11.1, 7.77) == 86.2  # 86.247 -> 86.2

    @pytest.mark.parametrize(
        "weight,mg_per_kg",
        [
            (None, 50),
            (20, None),
            (None, None),
            (0, 50),
            (20, 0),
            (-5, 50),
            (20, -10),
        ],
    )
    def test_missing_or_invalid_returns_none(self, weight, mg_per_kg):
        assert calculate_weight_dose(weight, mg_per_kg) is None
