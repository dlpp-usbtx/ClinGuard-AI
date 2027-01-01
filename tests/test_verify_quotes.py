"""Tests proving the anti-hallucination guarantee (substring verification)."""
from __future__ import annotations

import unicodedata

import pytest

from clinguard.extraction.extractor import (
    ExtractorError,
    is_local_endpoint,
    normalize_quote_text,
    parse_llm_json,
    verify_grounded_entity,
    verify_quotes,
)
from clinguard.core.schemas import (
    ExtractedMedicalRecord,
    GroundedEntity,
    PatientDemographics,
    Utterance,
)

UTTERANCES = [
    Utterance(
        utterance_id="utt_01",
        speaker="BS",
        start_time=0.0,
        end_time=3.0,
        text="Chào bác, hôm nay bác đến khám vì lý do gì?",
    ),
    Utterance(
        utterance_id="utt_02",
        speaker="BN",
        start_time=3.5,
        end_time=8.0,
        text="Tôi bị đau đầu dữ dội ba ngày nay kèm chóng mặt.",
    ),
    Utterance(
        utterance_id="utt_03",
        speaker="BN",
        start_time=8.5,
        end_time=12.0,
        text="Tôi bị dị ứng penicillin,   trước đây uống amoxicillin bị nổi mề đay.",
    ),
    Utterance(
        utterance_id="utt_04",
        speaker="BS",
        start_time=12.5,
        end_time=16.0,
        text="Bác nặng 68 kg, huyết áp 150/90 mmHg.",
    ),
]


def entity(value="Đau đầu", quote="Tôi bị đau đầu dữ dội ba ngày nay", utterance_id="utt_02", verified=True):
    return GroundedEntity(value=value, quote=quote, utterance_id=utterance_id, verified=verified)


def base_record(**overrides) -> ExtractedMedicalRecord:
    data = dict(
        template_id="BA_01_NOI_KHOA",
        template_name="Bệnh án Nội khoa",
        demographics=PatientDemographics(age=52, sex="M", weight_kg=68.0),
    )
    data.update(overrides)
    return ExtractedMedicalRecord(**data)


# ---------------------------------------------------------------------------
# normalize_quote_text
# ---------------------------------------------------------------------------
class TestNormalize:
    def test_lowercase_and_collapse_whitespace(self):
        assert normalize_quote_text("  Tôi   BỊ\tĐau\nĐầu  ") == "tôi bị đau đầu"

    def test_nfc_normalization(self):
        decomposed = unicodedata.normalize("NFD", "đau đầu")
        composed = unicodedata.normalize("NFC", "đau đầu")
        assert normalize_quote_text(decomposed) == normalize_quote_text(composed)

    def test_none_becomes_empty(self):
        assert normalize_quote_text(None) == ""


# ---------------------------------------------------------------------------
# verify_grounded_entity / verify_quotes
# ---------------------------------------------------------------------------
class TestVerifyQuotes:
    def test_exact_quote_is_verified(self):
        record = base_record(chief_complaint=entity())
        result = verify_quotes(record, UTTERANCES)
        assert result.chief_complaint is not None
        assert result.chief_complaint.verified is True

    def test_fabricated_quote_is_flagged_false(self):
        fake = entity(value="Viêm phổi", quote="Bệnh nhân bị viêm phổi nặng", utterance_id="utt_02")
        result = verify_quotes(base_record(chief_complaint=fake), UTTERANCES)
        assert result.chief_complaint is not None
        assert result.chief_complaint.verified is False

    def test_llm_cannot_self_verify(self):
        """The LLM sends verified=True with a made-up quote -> must become False."""
        fake = entity(quote="Tôi bị nhồi máu cơ tim", utterance_id="utt_02", verified=True)
        assert fake.verified is True  # whatever the LLM claimed
        result = verify_quotes(base_record(history_of_present_illness=fake), UTTERANCES)
        assert result.history_of_present_illness is not None
        assert result.history_of_present_illness.verified is False

    def test_verified_true_with_wrong_utterance_id_is_rejected(self):
        # Quote exists in utt_02 but the LLM attributed it to utt_01.
        wrong_ref = entity(quote="Tôi bị đau đầu dữ dội ba ngày nay", utterance_id="utt_01")
        result = verify_quotes(base_record(chief_complaint=wrong_ref), UTTERANCES)
        assert result.chief_complaint is not None
        assert result.chief_complaint.verified is False

    def test_unknown_utterance_id_is_rejected(self):
        unknown_ref = entity(utterance_id="utt_99")
        result = verify_quotes(base_record(chief_complaint=unknown_ref), UTTERANCES)
        assert result.chief_complaint is not None
        assert result.chief_complaint.verified is False

    def test_empty_or_whitespace_quote_is_rejected(self):
        for quote in ("", "   ", "\n\t"):
            result = verify_quotes(base_record(chief_complaint=entity(quote=quote)), UTTERANCES)
            assert result.chief_complaint is not None
            assert result.chief_complaint.verified is False

    def test_case_insensitive_verification(self):
        upper = entity(quote="TÔI BỊ ĐAU ĐẦU DỮ DỘI BA NGÀY NAY")
        result = verify_quotes(base_record(chief_complaint=upper), UTTERANCES)
        assert result.chief_complaint is not None
        assert result.chief_complaint.verified is True

    def test_extra_whitespace_in_quote_is_tolerated(self):
        spaced = entity(quote="  tôi   bị đau đầu   dữ dội ba ngày nay  ")
        result = verify_quotes(base_record(chief_complaint=spaced), UTTERANCES)
        assert result.chief_complaint is not None
        assert result.chief_complaint.verified is True

    def test_extra_whitespace_in_utterance_is_tolerated(self):
        spaced = entity(
            value="Dị ứng penicillin",
            quote="Tôi bị dị ứng penicillin, trước đây uống amoxicillin bị nổi mề đay.",
            utterance_id="utt_03",
        )
        result = verify_quotes(base_record(allergies=[spaced]), UTTERANCES)
        assert result.allergies[0].verified is True

    def test_non_contiguous_words_are_not_verified(self):
        # Every word exists in utt_02, but not as a contiguous substring.
        stitched = entity(quote="đau đầu chóng mặt", utterance_id="utt_02")
        result = verify_quotes(base_record(chief_complaint=stitched), UTTERANCES)
        assert result.chief_complaint is not None
        assert result.chief_complaint.verified is False

    def test_missing_diacritics_are_not_verified(self):
        ascii_quote = entity(quote="toi bi dau dau du doi ba ngay nay", utterance_id="utt_02")
        result = verify_quotes(base_record(chief_complaint=ascii_quote), UTTERANCES)
        assert result.chief_complaint is not None
        assert result.chief_complaint.verified is False

    def test_nfd_quote_matches_nfc_utterance(self):
        decomposed_quote = unicodedata.normalize("NFD", "Tôi bị đau đầu dữ dội ba ngày nay")
        result = verify_quotes(base_record(chief_complaint=entity(quote=decomposed_quote)), UTTERANCES)
        assert result.chief_complaint is not None
        assert result.chief_complaint.verified is True

    def test_single_word_substring_is_verified(self):
        result = verify_quotes(base_record(chief_complaint=entity(value="Đau đầu", quote="đau đầu")), UTTERANCES)
        assert result.chief_complaint is not None
        assert result.chief_complaint.verified is True

    def test_verify_grounded_entity_none(self):
        assert verify_grounded_entity(None, {u.utterance_id: u for u in UTTERANCES}) is None


class TestAllFieldsCovered:
    def test_core_fields_and_specialty_fields_are_all_verified(self):
        record = base_record(
            chief_complaint=entity(quote="Tôi bị đau đầu dữ dội ba ngày nay", utterance_id="utt_02"),
            history_of_present_illness=entity(quote="kèm chóng mặt", utterance_id="utt_02"),
            past_medical_history=[
                entity(value="Tăng huyết áp", quote="huyết áp 150/90 mmHg", utterance_id="utt_04"),
                entity(value="Bịa đặt", quote="tiền sử đái tháo đường 10 năm", utterance_id="utt_04"),
            ],
            allergies=[
                entity(value="Penicillin", quote="Tôi bị dị ứng penicillin", utterance_id="utt_03"),
            ],
            current_meds=[
                entity(value="Warfarin", quote="Tôi đang uống warfarin", utterance_id="utt_01"),
            ],
            clinical_examination=[
                entity(value="HA 150/90", quote="huyết áp 150/90 mmHg", utterance_id="utt_04"),
            ],
            specialty_fields={
                "diet_sleep": entity(
                    value="Lý do khám",
                    quote="hôm nay bác đến khám vì lý do gì",
                    utterance_id="utt_01",
                ),
                "chronic_disease_management": entity(value="Bịa", quote="tái khám mỗi tháng", utterance_id="utt_04"),
                "optional_empty": None,
            },
        )
        result = verify_quotes(record, UTTERANCES)

        assert result.chief_complaint.verified is True
        assert result.history_of_present_illness.verified is True
        assert [e.verified for e in result.past_medical_history] == [True, False]
        assert [e.verified for e in result.allergies] == [True]
        assert [e.verified for e in result.current_meds] == [False]
        assert [e.verified for e in result.clinical_examination] == [True]
        assert result.specialty_fields["diet_sleep"].verified is True
        assert result.specialty_fields["chronic_disease_management"].verified is False
        assert result.specialty_fields["optional_empty"] is None

    def test_input_record_is_not_mutated(self):
        fake = entity(quote="hoàn toàn bịa đặt", utterance_id="utt_02", verified=True)
        record = base_record(chief_complaint=fake)
        result = verify_quotes(record, UTTERANCES)
        assert result.chief_complaint.verified is False
        assert record.chief_complaint.verified is True  # original untouched

    def test_list_fields_default_empty(self):
        result = verify_quotes(base_record(), UTTERANCES)
        assert result.past_medical_history == []
        assert result.allergies == []
        assert result.current_meds == []
        assert result.clinical_examination == []
        assert result.specialty_fields == {}


# ---------------------------------------------------------------------------
# LLM output parsing helpers
# ---------------------------------------------------------------------------
class TestLlmJsonParsing:
    def test_plain_json(self):
        assert parse_llm_json('{"a": 1}') == {"a": 1}

    def test_code_fence_json(self):
        assert parse_llm_json('```json\n{"a": 1, "b": "x"}\n```') == {"a": 1, "b": "x"}

    def test_json_wrapped_in_prose(self):
        assert parse_llm_json('Đây là kết quả: {"a": 2} hết.') == {"a": 2}

    def test_invalid_json_raises(self):
        with pytest.raises(ExtractorError):
            parse_llm_json("không có json ở đây")

    def test_malformed_json_raises(self):
        with pytest.raises(ExtractorError):
            parse_llm_json('{"a": 1,}')

    def test_non_object_json_raises(self):
        with pytest.raises(ExtractorError):
            parse_llm_json("[1, 2, 3]")


# ---------------------------------------------------------------------------
# Zero-Data-Egress endpoint guard
# ---------------------------------------------------------------------------
class TestLocalEndpointGuard:
    @pytest.mark.parametrize(
        "url",
        [
            "http://localhost:8080/v1/chat/completions",
            "http://127.0.0.1:8080/v1/chat/completions",
            "http://[::1]:8080/v1/chat/completions",
            "http://192.168.1.50:8080/v1/chat/completions",
            "http://10.0.0.5:8000/v1/chat/completions",
            "http://172.16.10.2:8000/v1/chat/completions",
            "http://llm-server:8080/v1/chat/completions",
            "http://llm-server.lan:8080/v1/chat/completions",
        ],
    )
    def test_private_and_loopback_allowed(self, url):
        assert is_local_endpoint(url) is True

    @pytest.mark.parametrize(
        "url",
        [
            "https://api.openai.com/v1/chat/completions",
            "https://generativelanguage.googleapis.com/v1/chat/completions",
            "http://8.8.8.8:8080/v1/chat/completions",
            "ftp://localhost:8080/v1",
            "not-a-url",
        ],
    )
    def test_public_or_invalid_endpoints_rejected(self, url):
        assert is_local_endpoint(url) is False
