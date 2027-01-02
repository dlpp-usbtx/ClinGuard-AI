"""Tests for template-driven extraction (mock extractor + local LLM path)."""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from clinguard.extraction import extractor
from conftest import make_allergy, make_current_med, make_order, make_request
from clinguard.extraction.extractor import (
    ExtractorError,
    build_system_prompt,
    build_user_prompt,
    call_local_llm,
    extract_medical_record,
    normalize_extracted_record,
)
from clinguard.clinical.safety_engine import check_prescription
from clinguard.core.schemas import ExtractRequest, Utterance
from clinguard.extraction.template_engine import get_seed_template

ROOT = Path(__file__).resolve().parents[1]
DIALOGUE_DIR = ROOT / "tests" / "fixtures" / "dialogues"


def load_dialogue(filename: str):
    data = json.loads((DIALOGUE_DIR / filename).read_text(encoding="utf-8"))
    template = get_seed_template(data["suggested_template_id"])
    request = ExtractRequest(
        template_id=data["suggested_template_id"],
        utterances=[Utterance(**u) for u in data["utterances"]],
    )
    return data, template, request


def test_official_record_accepts_only_cited_allowed_fields():
    template = get_seed_template("TT32_2023_01_BV1_V1")
    lines = [
        "Tôi ho hai ngày nay.",
        "Bệnh nhân 65 tuổi, cân nặng 63,5 kg.",
        "Chị có bị dị ứng penicillin không?",
        "Dạ em chưa từng dị ứng thuốc gì.",
    ]
    request = ExtractRequest(template_id=template.template_id, utterances=[
        Utterance(utterance_id=f"utt_{i}", start_time=i, end_time=i + 1, text=line)
        for i, line in enumerate(lines)
    ])
    fields = {
        "chief_complaint": {"quote": lines[0], "utterance_id": "utt_0", "value": "Viêm phổi"},
        "weight_kg": {"quote": "cân nặng 63,5 kg", "utterance_id": "utt_1", "value": "75"},
        "pulse": {"quote": "mạch 70", "utterance_id": "utt_1"},
        "treatment_plan": {"quote": lines[0], "utterance_id": "wrong"},
        "allergies": [{"quote": "dị ứng penicillin", "utterance_id": "utt_2"}],
        "allergy_denial": {"quote": lines[3], "utterance_id": "utt_3"},
        "full_name": {"quote": "Tôi", "utterance_id": "utt_0"},
        "hospital_director": {"quote": lines[0], "utterance_id": "utt_0"},
        "extra_key": {"quote": lines[0], "utterance_id": "utt_0"},
    }

    result = extract_medical_record(request, template, llm_callable=lambda *_: json.dumps({"fields": fields}))

    assert {key: entity.value for key, entity in result.fields.items()} == {
        "chief_complaint": lines[0],
        "weight_kg": "63.5",
        "allergy_denial": lines[3],
    }
    assert all(entity.verified for entity in result.fields.values())
    assert '"fields"' in build_system_prompt(template)
    assert "hospital_director" not in build_system_prompt(template)


@pytest.mark.parametrize("keyed_fields", [True, False])
def test_official_local_llm_requires_field_keys(monkeypatch, keyed_fields):
    template = get_seed_template("TT32_2023_01_BV1_V1")
    quote = "Tôi ho hai ngày nay."
    citation = {"utterance_id": "utt_01", "quote": quote}
    request = ExtractRequest(template_id=template.template_id, utterances=[
        Utterance(utterance_id="utt_01", start_time=0, end_time=3, text=quote),
    ])

    def local_llm(system_prompt, user_prompt, *, response_schema):
        fields = response_schema["properties"]["fields"]
        assert fields["type"] == "array"
        assert fields["items"]["required"] == ["field", "utterance_id", "quote"]
        choices = fields["items"]["properties"]
        assert {"chief_complaint", "allergies"} <= set(choices["field"]["enum"])
        assert "hospital_director" not in choices["field"]["enum"]
        assert choices["utterance_id"]["enum"] == ["utt_01"]
        output = [{"field": "chief_complaint", **citation}] if keyed_fields else [citation]
        return json.dumps({"fields": output})

    monkeypatch.setattr(extractor, "call_local_llm", local_llm)
    if keyed_fields:
        result = extract_medical_record(request, template, mode="local")
        assert result.fields["chief_complaint"].verified is True
    else:
        with pytest.raises(ExtractorError, match="sai cấu trúc"):
            extract_medical_record(request, template, mode="local")


def test_official_mock_ignores_spoken_question_transcribed_with_period():
    template = get_seed_template("TT32_2023_01_BV1_V1")
    request = ExtractRequest(template_id=template.template_id, utterances=[
        Utterance(utterance_id="u1", start_time=0, end_time=2,
                  text="Đau âm ỉ liên tục hay đau thành từng cơn, cơn đau xuất hiện vào lúc nào."),
        Utterance(utterance_id="u2", start_time=2, end_time=4,
                  text="Dạ thường là đau âm ỉ, nhưng mấy hôm nay đau tăng dần."),
    ])

    record = extract_medical_record(request, template, mode="mock")

    assert record.fields["history_of_present_illness"].utterance_id == "u2"


@pytest.mark.parametrize(("number", "field_key", "quote"), [
    (2, "vaccination_history", "Bé đã tiêm mũi sởi."),
    (11, "burn_mechanism", "Tôi bị bỏng nước nóng sáng nay."),
    (18, "tongue_coating", "Rêu lưỡi trắng mỏng."),
    (28, "functional_limitations", "Bé cần người hỗ trợ khi đi lại."),
])
def test_official_specialty_citation_is_checked_against_selected_form(number, field_key, quote):
    template_id = f"TT32_2023_{number:02d}_BV1_V1"
    template = get_seed_template(template_id)
    request = ExtractRequest(template_id=template_id, utterances=[
        Utterance(utterance_id="utt_01", start_time=0, end_time=3, text=quote),
    ])
    output = {"fields": [
        {"field": field_key, "utterance_id": "utt_01", "quote": quote},
        {"field": "treatment_days", "utterance_id": "utt_01", "quote": quote},
        {"field": "unrelated_field", "utterance_id": "utt_01", "quote": quote},
    ]}

    extracted = extract_medical_record(request, template, llm_callable=lambda *_: json.dumps(output))

    assert set(extracted.fields) == {field_key}
    assert extracted.fields[field_key].verified is True
    assert extracted.fields[field_key].quote == quote


def all_entities(record):
    entities = []
    for field in ("chief_complaint", "history_of_present_illness"):
        value = getattr(record, field)
        if value is not None:
            entities.append(value)
    for field in ("past_medical_history", "allergies", "current_meds", "clinical_examination"):
        entities.extend(getattr(record, field))
    entities.extend(v for v in record.specialty_fields.values() if v is not None)
    return entities


# ---------------------------------------------------------------------------
# Mock extractor on the three bundled sample dialogues
# ---------------------------------------------------------------------------
class TestMockExtractor:
    def test_noi_khoa_dau_da_day(self):
        _, template, request = load_dialogue("noi_khoa_dau_da_day.json")
        record = extract_medical_record(request, template, mode="mock")

        assert record.template_id == "BA_01_NOI_KHOA"
        assert record.template_name == "Bệnh án Nội khoa"
        assert record.demographics.age == 52
        assert record.demographics.sex == "M"
        assert record.demographics.weight_kg == 68.0
        assert record.demographics.serum_creatinine_mg_dl is None

        assert record.chief_complaint.utterance_id == "utt_02"
        assert "đau đầu" in record.chief_complaint.value.lower()
        assert record.history_of_present_illness.utterance_id == "utt_12"
        assert len(record.past_medical_history) == 1
        assert "tăng huyết áp" in record.past_medical_history[0].value.lower()
        assert record.allergies == []  # "không dị ứng thuốc gì" is not an allergy
        assert [m.value for m in record.current_meds] == ["Amlodipine 5mg"]
        exam_ids = [e.utterance_id for e in record.clinical_examination]
        assert "utt_13" in exam_ids and "utt_15" in exam_ids
        assert set(record.suggested_icd10) == {"I10", "R51"}

        # specialty_fields has exactly the template add-on keys
        assert list(record.specialty_fields.keys()) == ["diet_sleep", "chronic_disease_management"]
        assert record.specialty_fields["diet_sleep"].utterance_id == "utt_16"
        assert record.specialty_fields["chronic_disease_management"] is None  # absent -> null

        # every mock quote is verbatim => verified
        assert all(e.verified for e in all_entities(record))

    def test_nhi_khoa_sot_ho(self):
        _, template, request = load_dialogue("nhi_khoa_sot_ho.json")
        record = extract_medical_record(request, template, mode="mock")

        assert record.template_id == "BA_02_NHI_KHOA"
        assert record.demographics.age == 6
        assert record.demographics.weight_kg == 20.0
        assert record.demographics.sex is None
        # "cân nặng lúc sinh 3,2 kg" must not overwrite the current weight
        assert record.demographics.weight_kg != 3.2

        assert record.chief_complaint.utterance_id == "utt_04"
        assert record.history_of_present_illness.utterance_id == "utt_04"
        assert record.allergies == []
        assert record.current_meds == []
        assert [e.utterance_id for e in record.clinical_examination] == ["utt_11"]
        assert "J18.9" in record.suggested_icd10

        assert list(record.specialty_fields.keys()) == [
            "birth_history",
            "feeding_history",
            "vaccination_history",
            "development_history",
        ]
        assert record.specialty_fields["vaccination_history"].utterance_id == "utt_06"
        assert record.specialty_fields["birth_history"].utterance_id == "utt_13"
        assert record.specialty_fields["feeding_history"] is None
        assert record.specialty_fields["development_history"] is None
        assert all(e.verified for e in all_entities(record))

    def test_noi_khoa_di_ung_penicillin(self):
        _, template, request = load_dialogue("noi_khoa_di_ung_penicillin.json")
        record = extract_medical_record(request, template, mode="mock")

        assert record.demographics.age == 60
        assert record.demographics.sex == "M"
        assert record.demographics.weight_kg == 60.0
        assert record.demographics.serum_creatinine_mg_dl == 2.5

        assert len(record.allergies) == 1
        allergy = record.allergies[0]
        assert allergy.value.lower() == "penicillin"
        assert allergy.verified is True
        assert allergy.utterance_id == "utt_04"
        assert "dị ứng penicillin" in allergy.quote

        assert [m.value for m in record.current_meds] == ["Warfarin 5mg"]
        assert [e.utterance_id for e in record.clinical_examination] == ["utt_08"]
        assert "J18.9" in record.suggested_icd10
        assert record.specialty_fields["diet_sleep"].utterance_id == "utt_11"
        assert record.specialty_fields["chronic_disease_management"] is None
        assert all(e.verified for e in all_entities(record))

    def test_end_to_end_extraction_feeds_safety_engine(self, kb):
        """Sample dialogue 3 -> extracted record -> Augmentin order -> red alerts."""
        _, template, request = load_dialogue("noi_khoa_di_ung_penicillin.json")
        record = extract_medical_record(request, template, mode="mock")

        check_request = make_request(
            demographics=record.demographics,
            allergies=record.allergies,
            current_meds=record.current_meds,
            orders=[
                make_order("Augmentin 625mg", "Amoxicillin/Clavulanic acid", 1875),
                make_order("Levofloxacin 750mg", "Levofloxacin", 750, frequency_per_day=1),
            ],
        )
        response = check_prescription(check_request, kb)
        assert response.crcl_ml_min == pytest.approx(26.67)
        rules = {a.rule_type for a in response.alerts}
        assert "CROSS_ALLERGY" in rules
        assert "RENAL_DOSE" in rules
        assert "DDI" in rules
        assert response.can_print_directly is False
        cross = [a for a in response.alerts if a.rule_type == "CROSS_ALLERGY"][0]
        assert cross.evidence_quote == record.allergies[0].quote


# ---------------------------------------------------------------------------
# Template injection into prompts
# ---------------------------------------------------------------------------
class TestPrompts:
    def test_system_prompt_contains_template_fields_and_rules(self):
        template = get_seed_template("BA_02_NHI_KHOA")
        prompt = build_system_prompt(template)
        assert "BA_02_NHI_KHOA" in prompt
        assert "Bệnh án Nhi khoa" in prompt
        for field in template.add_on_fields:
            assert f'"{field.key}"' in prompt
            assert field.label in prompt
        assert "null" in prompt
        assert "ICD-10" in prompt
        assert "utterance_id" in prompt

    def test_user_prompt_lists_transcript_with_ids(self):
        _, template, request = load_dialogue("nhi_khoa_sot_ho.json")
        prompt = build_user_prompt(template, request.utterances)
        assert "[utt_01] BS" in prompt
        assert "[utt_02] BN" in prompt
        for u in request.utterances:
            assert u.text in prompt

    def test_all_templates_available_in_seed(self):
        from clinguard.extraction.template_engine import list_seed_templates

        templates = list_seed_templates()
        assert len(templates) == 87
        ids = {t.template_id for t in templates}
        assert {"BA_01_NOI_KHOA", "BA_02_NHI_KHOA", "BA_29_CHAN_THUONG_CHINH_HINH"} <= ids
        assert all(t.form_sections or (t.sections and t.add_on_fields) for t in templates)


# ---------------------------------------------------------------------------
# Local LLM path (simulated via llm_callable — no network)
# ---------------------------------------------------------------------------
class TestLlmPath:
    def test_local_llm_output_is_sanitized_and_quote_verified(self):
        _, template, request = load_dialogue("noi_khoa_di_ung_penicillin.json")
        captured = {}

        llm_payload = {
            "template_id": "HACKED_TEMPLATE",
            "template_name": "Tên giả",
            "demographics": {
                "age": 999,           # invalid -> dropped
                "sex": "X",           # invalid -> dropped
                "weight_kg": 60,
                "serum_creatinine_mg_dl": "cao",  # invalid -> dropped
            },
            "chief_complaint": {
                "value": "Ho đờm xanh",
                "quote": "Tôi bị ho đờm xanh ba ngày nay",
                "utterance_id": "utt_02",
                "verified": True,
            },
            "history_of_present_illness": None,
            "allergies": [
                {
                    "value": "Penicillin",
                    "quote": "Tôi bị dị ứng penicillin",
                    "utterance_id": "utt_04",
                    "verified": True,
                },
                {
                    # Fabricated quote: must be flagged verified=False
                    "value": "Sulfonamide",
                    "quote": "Tôi bị dị ứng sulfonamide nặng",
                    "utterance_id": "utt_04",
                    "verified": True,
                },
            ],
            "current_meds": [
                {
                    "value": "Warfarin",
                    "quote": "Tôi đang uống Warfarin 5mg",
                    "utterance_id": "utt_07",
                    "verified": False,
                }
            ],
            "past_medical_history": [],
            "clinical_examination": [],
            "suggested_icd10": ["j18.9", "R05", "khong phai ma", "R51"],
            "specialty_fields": {
                "diet_sleep": {
                    "value": "Ăn ngủ bình thường",
                    "quote": "Tôi vẫn ăn ngủ bình thường",
                    "utterance_id": "utt_11",
                    "verified": False,
                },
                "chronic_disease_management": None,
                "injected_unknown_field": {
                    "value": "Bịa",
                    "quote": "Tôi vẫn ăn ngủ bình thường",
                    "utterance_id": "utt_11",
                },
            },
        }

        def fake_llm(system_prompt: str, user_prompt: str) -> str:
            captured["system"] = system_prompt
            captured["user"] = user_prompt
            return "```json\n" + json.dumps(llm_payload, ensure_ascii=False) + "\n```"

        record = extract_medical_record(request, template, llm_callable=fake_llm)

        # Template identity is forced from the DB template, not from the LLM
        assert record.template_id == "BA_01_NOI_KHOA"
        assert record.template_name == "Bệnh án Nội khoa"
        # Prompts contain the template definition and the transcript
        assert "BA_01_NOI_KHOA" in captured["system"]
        assert '"diet_sleep"' in captured["system"]
        assert "[utt_04] BN" in captured["user"]

        # Sanitized demographics
        assert record.demographics.age is None
        assert record.demographics.sex is None
        assert record.demographics.weight_kg == 60.0
        assert record.demographics.serum_creatinine_mg_dl is None

        # Verified / flagged entities
        assert record.chief_complaint.verified is True
        assert [a.verified for a in record.allergies] == [True, False]
        assert record.allergies[1].quote == "Tôi bị dị ứng sulfonamide nặng"
        assert record.current_meds[0].verified is True  # LLM said False, but text matches
        assert record.specialty_fields["diet_sleep"].verified is True  # LLM said False, text matches

        # Unknown specialty keys are dropped; valid ICD codes kept/uppercased
        assert list(record.specialty_fields.keys()) == ["diet_sleep", "chronic_disease_management"]
        assert record.suggested_icd10 == ["J18.9", "R05", "R51"]

    def test_garbage_llm_output_raises_extractor_error(self):
        _, template, request = load_dialogue("nhi_khoa_sot_ho.json")
        with pytest.raises(ExtractorError):
            extract_medical_record(request, template, llm_callable=lambda s, u: "Xin lỗi, tôi không chắc.")

    def test_unknown_mode_raises(self):
        _, template, request = load_dialogue("nhi_khoa_sot_ho.json")
        with pytest.raises(ExtractorError):
            extract_medical_record(request, template, mode="cloud-openai")

    def test_normalize_extracted_record_handles_empty_dict(self):
        template = get_seed_template("BA_01_NOI_KHOA")
        record = normalize_extracted_record({}, template)
        assert record.template_id == "BA_01_NOI_KHOA"
        assert record.demographics.age is None
        assert record.chief_complaint is None
        assert record.allergies == []
        assert record.specialty_fields == {"diet_sleep": None, "chronic_disease_management": None}
        # no entity survived, so nothing was verified
        assert all(not e.verified for e in all_entities(record))


# ---------------------------------------------------------------------------
# Local LLM HTTP client (fake httpx transport, zero network)
# ---------------------------------------------------------------------------
class TestLocalLlmClient:
    def test_call_local_llm_uses_configured_local_endpoint(self, monkeypatch):
        captured = {}

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {"choices": [{"message": {"content": '{"ok": true}'}}]}

        class FakeClient:
            def __init__(self, timeout=None):
                captured["timeout"] = timeout

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def post(self, url, json=None, headers=None):
                captured["url"] = url
                captured["json"] = json
                captured["headers"] = headers
                return FakeResponse()

        monkeypatch.setattr(extractor.httpx, "Client", FakeClient)
        content = call_local_llm("system", "user", base_url="http://localhost:8080/v1")
        assert content == '{"ok": true}'
        assert captured["url"] == "http://localhost:8080/v1/chat/completions"
        assert captured["json"]["messages"][0]["content"] == "system"
        assert captured["json"]["messages"][1]["content"] == "user"
        assert captured["json"]["response_format"] == {"type": "json_object"}

    def test_call_local_llm_refuses_public_cloud_endpoint(self, monkeypatch):
        monkeypatch.setattr(
            extractor,
            "settings",
            dataclasses.replace(extractor.settings, llm_base_url="https://api.openai.com/v1"),
        )
        with pytest.raises(ExtractorError) as exc_info:
            call_local_llm("system", "user")
        assert "Zero-Data-Egress" in str(exc_info.value)
        assert "api.openai.com" not in str(exc_info.value)
