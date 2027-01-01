import json

from clinguard.extraction.extractor import extract_medical_record
from clinguard.core.schemas import ExtractRequest, Utterance
from clinguard.extraction.template_engine import get_seed_template


def request_for(lines):
    return ExtractRequest(template_id="BA_01_NOI_KHOA", utterances=[
        Utterance(utterance_id=f"u{i}", speaker=speaker, text=text, start_time=i, end_time=i + 1)
        for i, (speaker, text) in enumerate(lines)
    ])


def test_local_model_recovers_verbatim_strings():
    request = request_for([("BN", "Tôi có tiền sử tăng huyết áp. Tôi đang uống Amlodipine 5mg mỗi sáng.")])
    template = get_seed_template(request.template_id)
    result = extract_medical_record(request, template, llm_callable=lambda *_: json.dumps({
        "past_medical_history": ["tăng huyết áp"], "current_meds": "Amlodipine 5mg",
    }))
    assert result.past_medical_history[0].value == "tăng huyết áp"
    assert result.current_meds[0].value == "Amlodipine 5mg"
    assert result.past_medical_history[0].verified
    assert result.current_meds[0].verified


def test_missing_lists_recover_explicit_answers():
    request = request_for([
        ("BS", "Bác có bệnh nền gì không?"), ("BN", "Tăng huyết áp 5 năm."),
        ("BS", "Bác đang dùng thuốc gì?"), ("BN", "Tôi uống Amlodipine 5mg và Losartan 50mg mỗi ngày."),
    ])
    result = extract_medical_record(request, get_seed_template(request.template_id), llm_callable=lambda *_: "{}")
    assert [e.value for e in result.past_medical_history] == ["Tăng huyết áp 5 năm"]
    assert [e.value for e in result.current_meds] == ["Amlodipine 5mg", "Losartan 50mg"]
    assert all(e.verified for e in result.past_medical_history + result.current_meds)


def test_negation_and_historical_medication_are_not_current():
    request = request_for([
        ("BN", "Tôi không có bệnh nền."), ("BN", "Tôi đã ngừng dùng Warfarin."),
        ("BS", "Bác đang uống thuốc gì không?"),
    ])
    result = extract_medical_record(request, get_seed_template(request.template_id), llm_callable=lambda *_: "{}")
    assert result.past_medical_history == []
    assert result.current_meds == []


def test_asr_question_without_question_mark_is_not_a_current_medication():
    request = request_for([
        ("BS", "cô đang uống những thuốc gì mỗi ngày."),
        ("BN", "tôi đang uống Warfarin 5mg mỗi ngày."),
    ])
    result = extract_medical_record(request, get_seed_template(request.template_id), llm_callable=lambda *_: "{}")
    assert [e.value for e in result.current_meds] == ["Warfarin 5mg"]
    assert result.current_meds[0].verified


def test_model_cannot_ground_current_medication_in_doctor_question():
    request = request_for([
        ("BS", "cô đang uống những túc gì mỗi ngày."),
        ("BN", "tôi đang uống Warfarin 5mg mỗi ngày."),
    ])
    payload = {"current_meds": [{"value": "những thuốc gì", "quote": request.utterances[0].text,
                                 "utterance_id": "u0", "verified": True}]}
    result = extract_medical_record(request, get_seed_template(request.template_id),
                                   llm_callable=lambda *_: json.dumps(payload))
    assert [e.value for e in result.current_meds] == ["Warfarin 5mg"]


def test_allergy_quote_recovery_uses_exact_source_not_fuzzy_verification():
    source = "Tôi bị dị ứng Penicillin trước đây uống vào bị khó thờ."
    request = request_for([("BN", source)])
    payload = {"allergies": [{"value": "Penicillin", "quote": source.replace("thờ", "thở"),
                              "utterance_id": "u0", "verified": True},
                             {"value": "Sulfonamide", "quote": "Tôi bị dị ứng Sulfonamide",
                              "utterance_id": "u0", "verified": True}]}
    result = extract_medical_record(request, get_seed_template(request.template_id),
                                   llm_callable=lambda *_: json.dumps(payload))
    penicillin = next(e for e in result.allergies if e.value == "Penicillin")
    assert penicillin.quote == source and penicillin.verified
    assert not next(e for e in result.allergies if e.value == "Sulfonamide").verified
