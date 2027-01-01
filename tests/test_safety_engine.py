"""Unit tests for the deterministic 3-tier safety guardrail.

Covers the three mandated scenarios (Nhi, Suy thận, Dị ứng Penicillin) plus
each individual rule, boundaries and the combined "red alert" flow.
"""
from __future__ import annotations

import pytest
from conftest import make_allergy, make_current_med, make_order, make_patient, make_request

from clinguard.knowledge.knowledge import KnowledgeBase
from clinguard.clinical.safety_engine import (
    check_prescription,
    check_weight_dose,
    resolve_order,
)
from clinguard.core.schemas import PatientDemographics


def by_rule(response, rule_type):
    return [a for a in response.alerts if a.rule_type == rule_type]


# ---------------------------------------------------------------------------
# Seed knowledge sanity
# ---------------------------------------------------------------------------
class TestKnowledgeBase:
    def test_seed_counts(self, kb):
        assert len(kb.drugs) == 10
        assert len(kb.interactions) >= 10
        assert len(kb.cross_allergies) >= 10

    def test_brand_resolution_and_aliases(self, kb):
        assert kb.resolve_order("Augmentin 625mg", "Amoxicillin") == "Amoxicillin/Clavulanic acid"
        assert kb.resolve_order("augmentin 625 mg", "") == "Amoxicillin/Clavulanic acid"
        assert kb.resolve_order("Paracetamol 500mg", "Paracetamol") == "Paracetamol"
        assert kb.resolve_order("Glucophage 500mg", "Metformin") == "Metformin"
        assert kb.resolve_order("Thuốc lạ 123", "Không rõ") is None
        # brand unknown -> falls back to generic
        assert kb.resolve_order("Brand X 500", "amoxicillin") == "Amoxicillin"

    def test_primary_ingredient_groups_amoxicillin_with_augmentin(self, kb):
        assert kb.primary_key("Amoxicillin") == kb.primary_key("Amoxicillin/Clavulanic acid") == "amoxicillin"

    def test_find_generic_in_free_text(self, kb):
        assert kb.find_generic_in_text("Aspirin 81mg") == "Aspirin"
        assert kb.find_generic_in_text("Warfarin 5mg mỗi tối") == "Warfarin"
        assert kb.find_generic_in_text("Amlodipine 5mg") is None
        # longest alias wins
        assert kb.find_generic_in_text("Augmentin 625mg") == "Amoxicillin/Clavulanic acid"

    def test_cross_allergy_matching(self, kb):
        assert kb.matching_cross_allergies("Penicillin", "penicillin") == ["penicillin"]
        assert "amoxicillin" in kb.matching_cross_allergies("dị ứng amoxicillin", "penicillin")
        assert kb.matching_cross_allergies("dị ứng penicillin", "cephalosporin") == []
        assert "beta-lactam" in kb.matching_cross_allergies("dị ứng beta-lactam", "cephalosporin")


# ---------------------------------------------------------------------------
# Rule 1: CROSS_ALLERGY — Kịch bản "Dị ứng Penicillin"
# ---------------------------------------------------------------------------
class TestCrossAllergy:
    def test_penicillin_allergy_blocks_amoxicillin_critical(self, kb):
        request = make_request(
            allergies=[make_allergy("Penicillin", "Tôi bị dị ứng penicillin, trước đây uống amoxicillin bị nổi mề đay.")],
            orders=[make_order("Amoxicillin 500mg", "Amoxicillin", 1500)],
        )
        response = check_prescription(request, kb)
        alerts = by_rule(response, "CROSS_ALLERGY")
        assert len(alerts) == 1
        alert = alerts[0]
        assert alert.severity == "CRITICAL"
        assert alert.drug_involved == ["Amoxicillin 500mg"]
        assert alert.evidence_quote == "Tôi bị dị ứng penicillin, trước đây uống amoxicillin bị nổi mề đay."
        assert "penicillin" in alert.message.lower()
        assert alert.recommendation
        assert alert.alert_id.startswith("ALR-")
        assert response.can_print_directly is False

    def test_penicillin_allergy_blocks_augmentin_with_evidence(self, kb):
        quote = "Tôi bị dị ứng penicillin."
        request = make_request(
            allergies=[make_allergy("penicillin", quote)],
            orders=[make_order("Augmentin 625mg", "Amoxicillin/Clavulanic acid", 1875)],
        )
        response = check_prescription(request, kb)
        alerts = by_rule(response, "CROSS_ALLERGY")
        assert len(alerts) == 1
        assert alerts[0].severity == "CRITICAL"
        assert alerts[0].evidence_quote == quote

    def test_allergy_value_only_without_quote_still_matches(self, kb):
        allergy = make_allergy("dị ứng PENICILLIN", "bệnh nhân dị ứng thuốc")
        request = make_request(
            allergies=[allergy],
            orders=[make_order("Amoxicillin 500mg", "Amoxicillin", 1500)],
        )
        response = check_prescription(request, kb)
        assert len(by_rule(response, "CROSS_ALLERGY")) == 1

    def test_beta_lactam_allergy_blocks_cephalosporin(self, kb):
        request = make_request(
            allergies=[make_allergy("beta-lactam")],
            orders=[make_order("Ceftriaxone 1g", "Ceftriaxone", 1000)],
        )
        response = check_prescription(request, kb)
        assert len(by_rule(response, "CROSS_ALLERGY")) == 1

    def test_penicillin_allergy_does_not_block_cephalosporin(self, kb):
        # Only a documented beta-lactam/cephalosporin allergy blocks cephalosporins.
        request = make_request(
            allergies=[make_allergy("penicillin")],
            orders=[make_order("Ceftriaxone 1g", "Ceftriaxone", 1000)],
        )
        response = check_prescription(request, kb)
        assert by_rule(response, "CROSS_ALLERGY") == []

    def test_no_allergy_no_cross_alert(self, kb):
        request = make_request(
            allergies=[],
            orders=[make_order("Amoxicillin 500mg", "Amoxicillin", 1500)],
        )
        response = check_prescription(request, kb)
        assert by_rule(response, "CROSS_ALLERGY") == []
        assert response.can_print_directly is True

    def test_nsaid_cross_allergy_with_aspirin_and_ibuprofen(self, kb):
        request = make_request(
            allergies=[make_allergy("Aspirin")],
            orders=[
                make_order("Ibuprofen 400mg", "Ibuprofen", 1200),
                make_order("Aspirin 81mg", "Aspirin", 81),
            ],
        )
        response = check_prescription(request, kb)
        alerts = by_rule(response, "CROSS_ALLERGY")
        assert {tuple(a.drug_involved) for a in alerts} == {("Ibuprofen 400mg",), ("Aspirin 81mg",)}


# ---------------------------------------------------------------------------
# Rule 2: DUPLICATE_INGREDIENT
# ---------------------------------------------------------------------------
class TestDuplicateIngredient:
    def test_amoxicillin_plus_augmentin_is_duplicate(self, kb):
        request = make_request(
            orders=[
                make_order("Amoxicillin 500mg", "Amoxicillin", 1500),
                make_order("Augmentin 625mg", "Amoxicillin/Clavulanic acid", 1875),
            ]
        )
        response = check_prescription(request, kb)
        alerts = by_rule(response, "DUPLICATE_INGREDIENT")
        assert len(alerts) == 1
        assert alerts[0].severity == "CRITICAL"
        assert alerts[0].drug_involved == ["Amoxicillin 500mg", "Augmentin 625mg"]
        assert "Amoxicillin" in alerts[0].message
        assert response.can_print_directly is False

    def test_same_brand_twice_is_duplicate(self, kb):
        request = make_request(
            orders=[
                make_order("Paracetamol 500mg", "Paracetamol", 1000),
                make_order("Paracetamol 500mg", "Paracetamol", 1000),
            ]
        )
        alerts = by_rule(check_prescription(request, kb), "DUPLICATE_INGREDIENT")
        assert len(alerts) == 1
        assert alerts[0].severity == "CRITICAL"

    def test_brand_only_orders_resolved_via_drug_brands(self, kb):
        # generic_name left blank on purpose: resolution must use knowledge.drug_brands
        request = make_request(
            orders=[
                make_order("Augmentin 1g", "", 3000),
                make_order("Amoxicillin 500mg", "", 1500),
            ]
        )
        alerts = by_rule(check_prescription(request, kb), "DUPLICATE_INGREDIENT")
        assert len(alerts) == 1

    def test_different_ingredients_no_duplicate(self, kb):
        request = make_request(
            orders=[
                make_order("Paracetamol 500mg", "Paracetamol", 1000),
                make_order("Ibuprofen 400mg", "Ibuprofen", 1200),
            ]
        )
        assert by_rule(check_prescription(request, kb), "DUPLICATE_INGREDIENT") == []


# ---------------------------------------------------------------------------
# Rule 3: DDI
# ---------------------------------------------------------------------------
class TestDDI:
    def test_warfarin_plus_aspirin_is_critical(self, kb):
        request = make_request(
            current_meds=[make_current_med("Warfarin 5mg")],
            orders=[make_order("Aspirin 81mg", "Aspirin", 81, frequency_per_day=1)],
        )
        response = check_prescription(request, kb)
        alerts = by_rule(response, "DDI")
        assert len(alerts) == 1
        assert alerts[0].severity == "CRITICAL"
        assert alerts[0].drug_involved == ["Aspirin 81mg", "Warfarin 5mg"]
        assert "Warfarin" in alerts[0].message and "Aspirin" in alerts[0].message
        assert alerts[0].recommendation
        assert response.can_print_directly is False

    def test_order_order_pair_detected(self, kb):
        request = make_request(
            orders=[
                make_order("Warfarin 5mg", "Warfarin", 5, frequency_per_day=1),
                make_order("Ibuprofen 400mg", "Ibuprofen", 1200),
            ]
        )
        alerts = by_rule(check_prescription(request, kb), "DDI")
        assert len(alerts) == 1
        assert alerts[0].severity == "CRITICAL"

    def test_warfarin_levofloxacin_is_warning(self, kb):
        request = make_request(
            current_meds=[make_current_med("Warfarin 5mg")],
            orders=[make_order("Levofloxacin 500mg", "Levofloxacin", 500, frequency_per_day=1)],
        )
        response = check_prescription(request, kb)
        alerts = by_rule(response, "DDI")
        assert len(alerts) == 1
        assert alerts[0].severity == "WARNING"
        assert response.can_print_directly is True

    def test_info_interaction_does_not_block_printing(self, kb):
        request = make_request(
            orders=[
                make_order("Paracetamol 500mg", "Paracetamol", 1000),
                make_order("Ibuprofen 400mg", "Ibuprofen", 600),
            ]
        )
        response = check_prescription(request, kb)
        alerts = by_rule(response, "DDI")
        assert len(alerts) == 1
        assert alerts[0].severity == "INFO"
        assert response.can_print_directly is True

    def test_unknown_current_med_ignored(self, kb):
        request = make_request(
            current_meds=[make_current_med("Amlodipine 5mg")],
            orders=[make_order("Paracetamol 500mg", "Paracetamol", 1000)],
        )
        assert by_rule(check_prescription(request, kb), "DDI") == []

    def test_two_current_meds_without_new_order_do_not_alert(self, kb):
        # Warfarin + Aspirin interact with each other, but neither interacts with
        # the newly prescribed Metformin: only pairs involving an order are checked.
        request = make_request(
            current_meds=[make_current_med("Warfarin 5mg"), make_current_med("Aspirin 81mg")],
            orders=[make_order("Metformin 500mg", "Metformin", 1000)],
        )
        response = check_prescription(request, kb)
        assert by_rule(response, "DDI") == []
        assert response.can_print_directly is True

    def test_same_pair_is_reported_once(self, kb):
        request = make_request(
            current_meds=[make_current_med("Warfarin 5mg")],
            orders=[
                make_order("Aspirin 81mg", "Aspirin", 81),
                make_order("Aspirin 325mg", "Aspirin", 325),
            ],
        )
        response = check_prescription(request, kb)
        assert len(by_rule(response, "DDI")) == 1
        # duplicate ingredient rule handles the two aspirin orders
        assert len(by_rule(response, "DUPLICATE_INGREDIENT")) == 1


# ---------------------------------------------------------------------------
# Rule 4: RENAL_DOSE — Kịch bản "Suy thận"
# ---------------------------------------------------------------------------
class TestRenalDose:
    def test_renal_impairment_levofloxacin_critical(self, kb):
        # 78y, 60kg, M, SCr 2.5 -> CrCl = 20.67 ml/min (< 50*0.5 = 25) => CRITICAL
        request = make_request(
            demographics=make_patient(age=78, sex="M", weight_kg=60, scr=2.5),
            orders=[make_order("Levofloxacin 750mg", "Levofloxacin", 750, frequency_per_day=1)],
        )
        response = check_prescription(request, kb)
        assert response.crcl_ml_min == pytest.approx(20.67)
        alerts = by_rule(response, "RENAL_DOSE")
        assert len(alerts) == 1
        assert alerts[0].severity == "CRITICAL"
        assert alerts[0].rule_type == "RENAL_DOSE"
        assert "20.67" in alerts[0].message
        assert "giảm liều" in alerts[0].recommendation.lower()
        assert response.can_print_directly is False

    def test_renal_impairment_moderate_is_warning(self, kb):
        # 78y, 60kg, M, SCr 1.2 -> CrCl = 43.06 (25 <= CrCl < 50) => WARNING
        request = make_request(
            demographics=make_patient(age=78, sex="M", weight_kg=60, scr=1.2),
            orders=[make_order("Levofloxacin 500mg", "Levofloxacin", 500, frequency_per_day=1)],
        )
        response = check_prescription(request, kb)
        assert response.crcl_ml_min == pytest.approx(43.06)
        alerts = by_rule(response, "RENAL_DOSE")
        assert len(alerts) == 1
        assert alerts[0].severity == "WARNING"
        assert response.can_print_directly is True

    def test_metformin_threshold_45(self, kb):
        # CrCl 43.06 < 45 but >= 22.5 -> WARNING
        request = make_request(
            demographics=make_patient(age=78, sex="M", weight_kg=60, scr=1.2),
            orders=[make_order("Metformin 500mg", "Metformin", 1000)],
        )
        alerts = by_rule(check_prescription(request, kb), "RENAL_DOSE")
        assert len(alerts) == 1
        assert alerts[0].severity == "WARNING"
        assert alerts[0].drug_involved == ["Metformin 500mg"]
        assert "CrCl < 45" in alerts[0].recommendation

    def test_crcl_equal_to_threshold_does_not_alert(self, kb):
        # 70y, 72kg, M, SCr 1.4 -> CrCl = 50.0 exactly, not "< 50"
        request = make_request(
            demographics=make_patient(age=70, sex="M", weight_kg=72, scr=1.4),
            orders=[make_order("Levofloxacin 750mg", "Levofloxacin", 750, frequency_per_day=1)],
        )
        response = check_prescription(request, kb)
        assert response.crcl_ml_min == pytest.approx(50.0)
        assert by_rule(response, "RENAL_DOSE") == []

    def test_female_factor_can_push_into_alert(self, kb):
        # 70y, 72kg, F, SCr 1.4 -> CrCl = 42.5 (< 50, >= 25) => WARNING
        request = make_request(
            demographics=make_patient(age=70, sex="F", weight_kg=72, scr=1.4),
            orders=[make_order("Levofloxacin 750mg", "Levofloxacin", 750, frequency_per_day=1)],
        )
        response = check_prescription(request, kb)
        assert response.crcl_ml_min == pytest.approx(42.5)
        assert [a.severity for a in by_rule(response, "RENAL_DOSE")] == ["WARNING"]

    def test_missing_demographics_never_guesses(self, kb):
        request = make_request(
            demographics=make_patient(age=78, weight_kg=60, sex="M", scr=None),
            orders=[make_order("Levofloxacin 750mg", "Levofloxacin", 750)],
        )
        response = check_prescription(request, kb)
        assert response.crcl_ml_min is None
        assert by_rule(response, "RENAL_DOSE") == []

    def test_drug_without_renal_threshold_never_alerts(self, kb):
        request = make_request(
            demographics=make_patient(age=85, sex="M", weight_kg=50, scr=3.0),
            orders=[make_order("Ceftriaxone 1g", "Ceftriaxone", 1000)],
        )
        response = check_prescription(request, kb)
        assert response.crcl_ml_min is not None
        assert by_rule(response, "RENAL_DOSE") == []


# ---------------------------------------------------------------------------
# Rule 5: WEIGHT_DOSE — Kịch bản "Nhi"
# ---------------------------------------------------------------------------
class TestWeightDose:
    def test_pediatric_overdose_warning(self, kb):
        # 6y, 20kg: Amoxicillin 50 mg/kg/day * 20 kg = 1000 mg/day (range 850-1150)
        request = make_request(
            demographics=make_patient(age=6, weight_kg=20),
            orders=[make_order("Amoxicillin 500mg", "Amoxicillin", 1500)],
        )
        response = check_prescription(request, kb)
        alerts = by_rule(response, "WEIGHT_DOSE")
        assert len(alerts) == 1
        alert = alerts[0]
        assert alert.severity == "WARNING"
        assert alert.drug_involved == ["Amoxicillin 500mg"]
        assert "1000" in alert.message
        assert "850.0–1150.0" in alert.message
        assert "vượt quá" in alert.message
        assert response.can_print_directly is True  # WARNING does not block printing

    def test_pediatric_underdose_warning(self, kb):
        request = make_request(
            demographics=make_patient(age=6, weight_kg=20),
            orders=[make_order("Amoxicillin 500mg", "Amoxicillin", 600)],
        )
        alerts = by_rule(check_prescription(request, kb), "WEIGHT_DOSE")
        assert len(alerts) == 1
        assert "thấp hơn" in alerts[0].message

    @pytest.mark.parametrize("dose", [850.0, 1000.0, 1150.0, 1100.0])
    def test_within_15_percent_tolerance_no_alert(self, kb, dose):
        request = make_request(
            demographics=make_patient(age=6, weight_kg=20),
            orders=[make_order("Amoxicillin 500mg", "Amoxicillin", dose)],
        )
        assert by_rule(check_prescription(request, kb), "WEIGHT_DOSE") == []

    @pytest.mark.parametrize("dose", [849.0, 1151.0])
    def test_outside_15_percent_tolerance_alerts(self, kb, dose):
        request = make_request(
            demographics=make_patient(age=6, weight_kg=20),
            orders=[make_order("Amoxicillin 500mg", "Amoxicillin", dose)],
        )
        assert len(by_rule(check_prescription(request, kb), "WEIGHT_DOSE")) == 1

    def test_pediatric_without_weight_is_skipped_no_default_weight(self, kb):
        request = make_request(
            demographics=make_patient(age=6, weight_kg=None),
            orders=[make_order("Amoxicillin 500mg", "Amoxicillin", 1500)],
        )
        assert by_rule(check_prescription(request, kb), "WEIGHT_DOSE") == []

    def test_pediatric_rule_uses_kg_dose_per_day_for_augmentin(self, kb):
        # Co-amoxiclav: 45 mg/kg/day * 20 kg = 900 (range 765-1035); 1875 mg/day is overdose
        request = make_request(
            demographics=make_patient(age=6, weight_kg=20),
            orders=[make_order("Augmentin 625mg", "Amoxicillin/Clavulanic acid", 1875)],
        )
        alerts = by_rule(check_prescription(request, kb), "WEIGHT_DOSE")
        assert len(alerts) == 1
        assert "900" in alerts[0].message

    def test_adult_is_not_checked_against_pediatric_dose(self, kb):
        # 30y, 60kg: 1500 mg/day Amoxicillin is below 50 mg/kg/day * 60 = 3000, but
        # the pediatric rule must not apply to adults and 1500 <= 3000 max adult.
        request = make_request(
            demographics=make_patient(age=30, weight_kg=60),
            orders=[make_order("Amoxicillin 500mg", "Amoxicillin", 1500)],
        )
        assert by_rule(check_prescription(request, kb), "WEIGHT_DOSE") == []

    def test_drug_without_pediatric_dose_not_flagged_in_children(self, kb):
        request = make_request(
            demographics=make_patient(age=10, weight_kg=30),
            orders=[make_order("Levofloxacin 500mg", "Levofloxacin", 500)],
        )
        assert by_rule(check_prescription(request, kb), "WEIGHT_DOSE") == []

    def test_adult_overdose_above_max_daily_dose(self, kb):
        request = make_request(
            demographics=make_patient(age=45, sex="M", weight_kg=70),
            orders=[make_order("Paracetamol 500mg", "Paracetamol", 6000)],
        )
        alerts = by_rule(check_prescription(request, kb), "WEIGHT_DOSE")
        assert len(alerts) == 1
        assert alerts[0].severity == "WARNING"
        assert "4000" in alerts[0].message
        assert "vượt quá" in alerts[0].message

    def test_adult_at_max_dose_is_ok(self, kb):
        request = make_request(
            demographics=make_patient(age=45, sex="M", weight_kg=70),
            orders=[make_order("Paracetamol 500mg", "Paracetamol", 4000)],
        )
        assert by_rule(check_prescription(request, kb), "WEIGHT_DOSE") == []

    def test_unknown_age_skips_weight_dose_rule(self, kb):
        request = make_request(
            demographics=PatientDemographics(weight_kg=20),
            orders=[make_order("Paracetamol 500mg", "Paracetamol", 6000)],
        )
        assert by_rule(check_prescription(request, kb), "WEIGHT_DOSE") == []


# ---------------------------------------------------------------------------
# Orchestration, ordering, determinism
# ---------------------------------------------------------------------------
class TestOrchestration:
    def test_empty_orders_no_alerts(self, kb):
        response = check_prescription(make_request(), kb)
        assert response.alerts == []
        assert response.can_print_directly is True
        assert response.crcl_ml_min is None

    def test_combined_case_rule_order_and_print_flag(self, kb):
        """60y M 60kg SCr 2.5 -> CrCl 26.67; allergy penicillin; on warfarin."""
        request = make_request(
            demographics=make_patient(age=60, sex="M", weight_kg=60, scr=2.5),
            allergies=[make_allergy("penicillin", "Tôi bị dị ứng penicillin.")],
            current_meds=[make_current_med("Warfarin 5mg")],
            orders=[
                make_order("Augmentin 625mg", "Amoxicillin/Clavulanic acid", 1875),
                make_order("Levofloxacin 750mg", "Levofloxacin", 750, frequency_per_day=1),
            ],
        )
        response = check_prescription(request, kb)
        # (140 - 60) * 60 / (72 * 2.5) = 26.666... -> 26.67
        assert response.crcl_ml_min == pytest.approx(26.67)
        rules = [a.rule_type for a in response.alerts]
        # deterministic rule order: CROSS_ALLERGY -> DUPLICATE -> DDI -> RENAL -> WEIGHT
        assert rules == sorted(
            rules,
            key=lambda r: ["CROSS_ALLERGY", "DUPLICATE_INGREDIENT", "DDI", "RENAL_DOSE", "WEIGHT_DOSE"].index(r),
        )
        assert rules.count("CROSS_ALLERGY") == 1
        # Warfarin + Augmentin and Warfarin + Levofloxacin are both in the DDI table
        ddi = by_rule(response, "DDI")
        assert len(ddi) == 2
        assert all(a.severity == "WARNING" for a in ddi)
        renal = by_rule(response, "RENAL_DOSE")
        # CrCl 26.67: Augmentin threshold 30 => WARNING; Levofloxacin threshold 50 => WARNING
        assert {tuple(a.drug_involved) for a in renal} == {("Augmentin 625mg",), ("Levofloxacin 750mg",)}
        assert all(a.severity == "WARNING" for a in renal)
        assert response.can_print_directly is False

    def test_alert_ids_are_unique_and_deterministic(self, kb):
        request = make_request(
            demographics=make_patient(age=60, sex="M", weight_kg=60, scr=2.5),
            allergies=[make_allergy("penicillin")],
            current_meds=[make_current_med("Warfarin 5mg")],
            orders=[
                make_order("Augmentin 625mg", "Amoxicillin/Clavulanic acid", 1875),
                make_order("Levofloxacin 750mg", "Levofloxacin", 750),
                make_order("Paracetamol 500mg", "Paracetamol", 1000),
            ],
        )
        first = check_prescription(request, kb)
        second = check_prescription(request, kb)
        ids = [a.alert_id for a in first.alerts]
        assert len(ids) == len(set(ids))
        assert ids == [a.alert_id for a in second.alerts]
        assert first.model_dump() == second.model_dump()

    def test_resolve_order_unknown_drug_still_duplicate_checked(self, kb):
        order = make_order("Mystery 100mg", "Mysterymab", 100)
        resolved = resolve_order(0, order, kb)
        assert resolved.generic is None
        assert resolved.primary_key == "mysterymab"
        request = make_request(orders=[order, make_order("Mystery 200mg", "Mysterymab", 200)])
        response = check_prescription(request, kb)
        assert len(by_rule(response, "DUPLICATE_INGREDIENT")) == 1
        assert by_rule(response, "RENAL_DOSE") == []
        assert by_rule(response, "WEIGHT_DOSE") == []

    def test_check_weight_dose_directly(self, kb):
        request = make_request(
            demographics=make_patient(age=6, weight_kg=20),
            orders=[make_order("Amoxicillin 500mg", "Amoxicillin", 1500)],
        )
        resolved = [resolve_order(0, request.orders[0], kb)]
        alerts = check_weight_dose(request, kb, resolved)
        assert len(alerts) == 1
