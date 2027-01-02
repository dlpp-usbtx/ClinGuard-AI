"""REST API tests via FastAPI TestClient.

PostgreSQL is simulated: ``get_db`` is overridden with either a broken session
(verifies graceful seed fallback for knowledge/templates and 503 for audit) or
an in-memory SQLite session attached as schema ``audit``.
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from clinguard.asr import transcriber as asr
import main
from clinguard.audit.audit_log import get_chain, verify_chain
from clinguard.extraction.extractor import ExtractorError

ROOT = Path(__file__).resolve().parents[1]
DIALOGUE_DIR = ROOT / "tests" / "fixtures" / "dialogues"
WAV_HEADER = b"RIFF" + (36).to_bytes(4, "little") + b"WAVEfmt " + b"\x00" * 16 + b"data" + (0).to_bytes(4, "little")


class BrokenSession:
    """Mimics psycopg2/SQLAlchemy raising when PostgreSQL is down."""

    def get_bind(self):
        return None

    def _fail(self, *args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("PostgreSQL unavailable"))

    execute = _fail
    scalars = _fail
    scalar = _fail
    rollback = lambda self: None  # noqa: E731
    close = lambda self: None  # noqa: E731


def load_dialogue_payload(filename: str) -> dict:
    return json.loads((DIALOGUE_DIR / filename).read_text(encoding="utf-8"))


@pytest.fixture
def client():
    main.app.dependency_overrides.clear()
    main.app.dependency_overrides[main.get_db] = lambda: BrokenSession()
    with TestClient(main.app) as test_client:
        yield test_client
    main.app.dependency_overrides.clear()


@pytest.fixture
def audit_client(audit_db_session):
    main.app.dependency_overrides.clear()
    main.app.dependency_overrides[main.get_db] = lambda: audit_db_session
    with TestClient(main.app) as test_client:
        yield test_client
    main.app.dependency_overrides.clear()


def override_payload(**overrides) -> dict:
    data = {
        "session_id": "sess-api-1",
        "doctor_id": "BS_001",
        "alert_id": "ALR-CROSS-1",
        "severity": "CRITICAL",
        "reason_code": "BENEFIT_OUTWEIGHS_RISK",
        "justification_text": "Đã hội chẩn, lợi ích vượt trội nguy cơ và theo dõi sát.",
        "time_to_dismiss_ms": 2500,
    }
    data.update(overrides)
    return data


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
class TestHealth:
    def test_health_ok_when_postgres_answers(self, client, monkeypatch):
        monkeypatch.setattr(main, "ping_db", lambda: True)
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "mode": "offline", "db": "postgresql"}

    def test_health_degraded_when_postgres_down(self, client, monkeypatch):
        monkeypatch.setattr(main, "ping_db", lambda: False)
        response = client.get("/api/health")
        assert response.status_code == 503
        assert response.json() == {"status": "degraded", "mode": "offline", "db": "unavailable"}


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------
class TestTemplates:
    def test_list_official_and_demo_templates_seed_fallback(self, client):
        response = client.get("/api/templates", params={"include_legacy": True})
        assert response.status_code == 200
        templates = response.json()
        assert len(templates) == 87
        by_id = {template["template_id"]: template for template in templates}
        official = by_id["TT32_2023_01_BV1_V1"]
        assert official["official_code"] == "01/BV1"
        sections = official["form_sections"]
        assert [section["label"].split(" ", 1)[0] for section in sections] == [
            "A.I.", "A.II.", "A.III.", "A.IV.",
            "B.I.", "B.II.", "B.III.", "B.IV.", "B.V.", "B.VI.", "C.",
        ]
        examination = next(section for section in sections if section["key"] == "examination")
        assert examination["label"] == "B.III. Khám bệnh"
        keys = [field["key"] for field in examination["fields"]]
        start = keys.index("weight_kg")
        assert keys[start:start + 4] == ["weight_kg", "height_cm", "bmi", "serum_creatinine_mg_dl"]
        first = by_id["BA_01_NOI_KHOA"]
        assert first["name"] == "Bệnh án Nội khoa"
        assert first["specialty"] == "Nội khoa"
        assert first["is_active"] is True
        assert len(first["sections"]) >= 6
        keys = [f["key"] for f in first["add_on_fields"]]
        assert keys == ["diet_sleep", "chronic_disease_management"]
        assert all("label" in f for f in first["add_on_fields"])

    def test_templates_cover_required_specialties(self, client):
        templates = client.get("/api/templates").json()
        names = " | ".join(t["name"] for t in templates)
        for expected in ("Nội khoa", "Nhi khoa", "Ngoại khoa", "Sản khoa", "Tai Mũi Họng", "Mắt"):
            assert expected in names

    def test_appendix_xxviii_catalogue_has_distinct_editable_sections(self, client):
        templates = client.get("/api/templates", params={"include_legacy": True}).json()
        official = {template["official_code"]: template for template in templates if template["official_code"]}
        assert set(official) == {f"{number:02d}/BV1" for number in range(1, 30)}
        expected_specialty_fields = {
            "02/BV1": {"birth_weight", "vaccination_history", "head_circumference_cm"},
            "05/BV1": {"gestational_age", "apgar_5", "postpartum_status"},
            "11/BV1": {"burn_mechanism", "burn_extent", "burn_depth"},
            "18/BV1": {"tongue_coating", "left_pulse", "eight_principles"},
            "22/BV1": {"eye_right_lacrimal_system", "eye_left_anterior_chamber"},
            "25/BV1": {"eye_right_ocular_alignment", "eye_left_levator_function"},
            "28/BV1": {"maternal_history", "functional_daily_living", "rehab_performance"},
            "29/BV1": {"outpatient_number", "assessment_recheck", "rehab_technique_orders"},
        }
        for code, template in official.items():
            sections = template["form_sections"]
            number = code.split("/")[0]
            assert template["template_id"] == f"TT32_2023_{number}_BV1_V1"
            assert sections and all(section["fields"] for section in sections)
            assert len({section["key"] for section in sections}) == len(sections), code
            fields = [field for section in sections for field in section["fields"]]
            by_key = {field["key"]: field for field in fields}
            assert len(by_key) == len(fields), code
            assert by_key["chief_complaint"]["extract"], code
            assert by_key["allergies"]["kind"] == by_key["current_meds"]["kind"] == "list", code
            assert expected_specialty_fields.get(code, set()) <= by_key.keys(), code
        assert official["25/BV1"]["name"] == "Bệnh án Mắt (Lác)"

    def test_folder_catalog_matches_every_source_file(self, client):
        source_directory = ROOT / "data" / "medical_record_template" / "Mau HSBA" / "Phu luc 2. Mau benh an"
        files = {path.name for path in source_directory.iterdir() if path.suffix in {".doc", ".docx"}}
        response = client.get("/api/templates")
        assert response.status_code == 200
        templates = response.json()
        assert len(templates) == len(files) == 29
        assert {template["source_file"] for template in templates} == files
        assert {template["source_code"] for template in templates} == {name[:5] for name in files}
        for template in templates:
            sections = template["form_sections"]
            fields = [field["key"] for section in sections for field in section["fields"]]
            assert len(fields) == len(set(fields)), template["source_code"]
            assert len(sections) == len({section["key"] for section in sections})
            assert {"chief_complaint", "allergies", "current_meds"} <= set(fields)
        by_code = {template["source_code"]: template for template in templates}
        assert by_code["BA-21"]["name"] == "Bệnh án Cấp cứu ngoại viện"
        assert "dispatch" in {section["key"] for section in by_code["BA-21"]["form_sections"]}
        assert by_code["CK-07"]["name"] == "Bệnh án Mắt (Phẫu thuật khúc xạ)"
        for code in ("BA-03", "BA-21", "CK-07"):
            template = by_code[code]
            source = client.get(f"/api/templates/{template['template_id']}/source")
            assert source.status_code == 200
            assert source.content == (source_directory / template["source_file"]).read_bytes()
        assert client.get("/api/templates/TT32_2023_01_BV1_V1/source").status_code == 404


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------
class TestExtract:
    def test_official_template_uses_sparse_fields(self, client):
        dialogue = load_dialogue_payload("noi_khoa_di_ung_penicillin.json")
        response = client.post("/api/extract", json={
            "template_id": "TT32_2023_01_BV1_V1",
            "utterances": dialogue["utterances"],
        })
        assert response.status_code == 200, response.text
        record = response.json()
        assert set(record) == {"template_id", "template_name", "fields"}
        fields = record["fields"]
        assert fields["chief_complaint"]["verified"] is True
        assert fields["weight_kg"]["value"] == "60"
        assert fields["allergies"][0]["value"].lower() == "penicillin"
        assert "discharged_at" not in fields

    def test_extract_penicillin_dialogue_mock_mode(self, client):
        dialogue = load_dialogue_payload("noi_khoa_di_ung_penicillin.json")
        response = client.post(
            "/api/extract",
            json={"template_id": dialogue["suggested_template_id"], "utterances": dialogue["utterances"]},
        )
        assert response.status_code == 200, response.text
        record = response.json()
        assert record["template_id"] == "BA_01_NOI_KHOA"
        assert record["template_name"] == "Bệnh án Nội khoa"
        assert record["demographics"] == {
            "age": 60,
            "sex": "M",
            "weight_kg": 60.0,
            "serum_creatinine_mg_dl": 2.5,
        }
        assert len(record["allergies"]) == 1
        assert record["allergies"][0]["value"].lower() == "penicillin"
        assert record["allergies"][0]["verified"] is True
        assert [m["value"] for m in record["current_meds"]] == ["Warfarin 5mg"]
        assert set(record["specialty_fields"].keys()) == {"diet_sleep", "chronic_disease_management"}
        assert record["specialty_fields"]["diet_sleep"]["verified"] is True
        assert record["specialty_fields"]["chronic_disease_management"] is None
        assert "J18.9" in record["suggested_icd10"]

    def test_extract_pediatric_dialogue_mock_mode(self, client):
        dialogue = load_dialogue_payload("nhi_khoa_sot_ho.json")
        response = client.post(
            "/api/extract",
            json={"template_id": dialogue["suggested_template_id"], "utterances": dialogue["utterances"]},
        )
        assert response.status_code == 200, response.text
        record = response.json()
        assert record["template_id"] == "BA_02_NHI_KHOA"
        assert record["demographics"]["age"] == 6
        assert record["demographics"]["weight_kg"] == 20.0
        assert record["specialty_fields"]["vaccination_history"]["utterance_id"] == "utt_06"
        assert record["specialty_fields"]["feeding_history"] is None

    def test_extract_unknown_template_returns_404(self, client):
        dialogue = load_dialogue_payload("nhi_khoa_sot_ho.json")
        response = client.post(
            "/api/extract",
            json={"template_id": "BA_99_KHONG_TON_TAI", "utterances": dialogue["utterances"]},
        )
        assert response.status_code == 404
        assert "BA_99_KHONG_TON_TAI" in response.json()["detail"]

    def test_extract_empty_utterances_returns_422(self, client):
        response = client.post("/api/extract", json={"template_id": "BA_01_NOI_KHOA", "utterances": []})
        assert response.status_code == 422

    def test_extract_llm_failure_returns_502(self, client, monkeypatch):
        dialogue = load_dialogue_payload("nhi_khoa_sot_ho.json")

        def boom(*args, **kwargs):
            raise ExtractorError("Local LLM không phản hồi")

        monkeypatch.setattr(main, "extract_medical_record", boom)
        response = client.post(
            "/api/extract",
            json={"template_id": dialogue["suggested_template_id"], "utterances": dialogue["utterances"]},
        )
        assert response.status_code == 502
        assert "Local LLM" in response.json()["detail"]

    def test_extract_rejects_malformed_utterance(self, client):
        response = client.post(
            "/api/extract",
            json={
                "template_id": "BA_01_NOI_KHOA",
                "utterances": [{"utterance_id": "utt_01", "speaker": "XX", "start_time": 0, "end_time": 1, "text": "hi"}],
            },
        )
        assert response.status_code == 422


# ---------------------------------------------------------------------------
# Prescription safety check
# ---------------------------------------------------------------------------
class TestCheckPrescription:
    def test_red_alert_scenario_from_penicillin_dialogue(self, client):
        payload = {
            "demographics": {"age": 60, "sex": "M", "weight_kg": 60, "serum_creatinine_mg_dl": 2.5},
            "allergies": [
                {
                    "value": "penicillin",
                    "quote": "Tôi bị dị ứng penicillin",
                    "utterance_id": "utt_04",
                    "verified": True,
                }
            ],
            "current_meds": [
                {"value": "Warfarin 5mg", "quote": "Tôi đang uống Warfarin 5mg", "utterance_id": "utt_07", "verified": True}
            ],
            "orders": [
                {"brand_name": "Augmentin 625mg", "generic_name": "Amoxicillin/Clavulanic acid", "dose_mg_per_day": 1875, "frequency_per_day": 2},
                {"brand_name": "Levofloxacin 750mg", "generic_name": "Levofloxacin", "dose_mg_per_day": 750, "frequency_per_day": 1},
            ],
        }
        response = client.post("/api/check-prescription", json=payload)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["crcl_ml_min"] == pytest.approx(26.67)
        assert body["can_print_directly"] is False
        rules = [a["rule_type"] for a in body["alerts"]]
        assert "CROSS_ALLERGY" in rules
        assert rules.count("RENAL_DOSE") == 2
        assert rules.count("DDI") == 2
        cross = [a for a in body["alerts"] if a["rule_type"] == "CROSS_ALLERGY"][0]
        assert cross["severity"] == "CRITICAL"
        assert cross["evidence_quote"] == "Tôi bị dị ứng penicillin"
        assert cross["alert_id"].startswith("ALR-")
        for alert in body["alerts"]:
            assert set(alert.keys()) == {
                "alert_id",
                "severity",
                "rule_type",
                "drug_involved",
                "message",
                "evidence_quote",
                "recommendation",
            }

    def test_clean_prescription_can_print_directly(self, client):
        payload = {
            "demographics": {"age": 35, "sex": "F", "weight_kg": 55, "serum_creatinine_mg_dl": 0.8},
            "allergies": [],
            "current_meds": [],
            "orders": [
                {"brand_name": "Paracetamol 500mg", "generic_name": "Paracetamol", "dose_mg_per_day": 1500, "frequency_per_day": 3}
            ],
        }
        response = client.post("/api/check-prescription", json=payload)
        assert response.status_code == 200
        body = response.json()
        assert body["alerts"] == []
        assert body["can_print_directly"] is True
        assert body["crcl_ml_min"] > 50

    def test_pediatric_weight_dose_alert_via_api(self, client):
        payload = {
            "demographics": {"age": 6, "sex": None, "weight_kg": 20, "serum_creatinine_mg_dl": None},
            "allergies": [],
            "current_meds": [],
            "orders": [
                {"brand_name": "Amoxicillin 500mg", "generic_name": "Amoxicillin", "dose_mg_per_day": 1500, "frequency_per_day": 3}
            ],
        }
        body = client.post("/api/check-prescription", json=payload).json()
        assert [a["rule_type"] for a in body["alerts"]] == ["WEIGHT_DOSE"]
        assert body["alerts"][0]["severity"] == "WARNING"
        assert body["can_print_directly"] is True

    def test_invalid_order_dose_returns_422(self, client):
        payload = {
            "demographics": {},
            "allergies": [],
            "current_meds": [],
            "orders": [{"brand_name": "X", "generic_name": "Y", "dose_mg_per_day": 0, "frequency_per_day": 2}],
        }
        assert client.post("/api/check-prescription", json=payload).status_code == 422


# ---------------------------------------------------------------------------
# Override log
# ---------------------------------------------------------------------------
class TestOverrideLog:
    def test_critical_with_short_justification_returns_422(self, client):
        response = client.post("/api/override-log", json=override_payload(justification_text="quá ngắn"))
        assert response.status_code == 422
        assert "15" in response.json()["detail"]

    def test_invalid_reason_code_returns_422(self, client):
        response = client.post("/api/override-log", json=override_payload(reason_code="BECAUSE_I_SAID_SO"))
        assert response.status_code == 422
        assert "reason_code" in response.json()["detail"]

    def test_negative_dismiss_time_returns_422(self, client):
        assert client.post("/api/override-log", json=override_payload(time_to_dismiss_ms=-5)).status_code == 422

    def test_db_unavailable_returns_503_and_does_not_pretend_logged(self, client):
        response = client.post("/api/override-log", json=override_payload())
        assert response.status_code == 503
        assert "audit" in response.json()["detail"].lower() or "PostgreSQL" in response.json()["detail"]

    def test_valid_override_logged_with_hash(self, audit_client, audit_db_session):
        response = audit_client.post("/api/override-log", json=override_payload())
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["status"] == "logged"
        assert len(body["entry_hash"]) == 64
        int(body["entry_hash"], 16)  # valid hex

        rows = get_chain(audit_db_session)
        assert len(rows) == 1
        assert rows[0].entry_hash == body["entry_hash"]
        assert rows[0].prev_hash == "0" * 64
        assert verify_chain(audit_db_session) == (True, None)

    def test_warning_override_accepts_short_reason_and_chains(self, audit_client, audit_db_session):
        first = audit_client.post("/api/override-log", json=override_payload(alert_id="ALR-1"))
        second = audit_client.post(
            "/api/override-log",
            json=override_payload(
                alert_id="ALR-2",
                severity="WARNING",
                reason_code="previously_tolerated",
                justification_text="Đã xem xét",
                time_to_dismiss_ms=150,
            ),
        )
        assert first.status_code == 200 and second.status_code == 200
        assert first.json()["entry_hash"] != second.json()["entry_hash"]

        rows = get_chain(audit_db_session)
        assert [r.alert_id for r in rows] == ["ALR-1", "ALR-2"]
        assert rows[1].prev_hash == rows[0].entry_hash
        assert rows[1].reason_code == "PREVIOUSLY_TOLERATED"
        assert rows[1].payload_snapshot_json["fast_dismissal"] is True
        assert rows[0].payload_snapshot_json["fast_dismissal"] is False
        assert verify_chain(audit_db_session) == (True, None)


# ---------------------------------------------------------------------------
# Transcription upload validation & ASR modes
# ---------------------------------------------------------------------------
class TestTranscribe:
    def test_non_wav_extension_rejected(self, client):
        response = client.post("/api/transcribe", files={"file": ("audio.mp3", b"ID3....", "audio/mpeg")})
        assert response.status_code == 400
        assert ".wav" in response.json()["detail"]

    def test_empty_file_rejected(self, client):
        response = client.post("/api/transcribe", files={"file": ("audio.wav", b"", "audio/wav")})
        assert response.status_code == 400

    def test_invalid_wav_header_rejected(self, client):
        response = client.post("/api/transcribe", files={"file": ("audio.wav", b"not a real wav file", "audio/wav")})
        assert response.status_code == 400
        assert "WAV" in response.json()["detail"]

    def test_mock_asr_mode_rejects_canned_transcripts(self, client, monkeypatch):
        monkeypatch.setattr(asr, "settings", dataclasses.replace(asr.settings, asr_mode="mock"))
        response = client.post("/api/transcribe", files={"file": ("audio.wav", WAV_HEADER, "audio/wav")})
        assert response.status_code == 503
        assert "chỉ hỗ trợ 'local'" in response.json()["detail"]

    def test_transcribe_returns_unknown_speaker_without_inference(self, client, monkeypatch):
        monkeypatch.setattr(
            main.asr,
            "transcribe_wav_bytes",
            lambda _data: [
                asr.Utterance(
                    utterance_id="utt_01",
                    speaker=None,
                    start_time=0,
                    end_time=1,
                    text="Xin chào.",
                )
            ],
        )
        response = client.post("/api/transcribe", files={"file": ("audio.wav", WAV_HEADER, "audio/wav")})
        assert response.status_code == 200, response.text
        assert response.json()[0]["speaker"] is None

    def test_asr_error_returns_503(self, client, monkeypatch):
        def boom(_data):
            raise asr.ASRError("faster-whisper chưa được cài đặt")

        monkeypatch.setattr(main.asr, "transcribe_wav_bytes", boom)
        response = client.post("/api/transcribe", files={"file": ("audio.wav", WAV_HEADER, "audio/wav")})
        assert response.status_code == 503
        assert "faster-whisper" in response.json()["detail"]


# ---------------------------------------------------------------------------
# CORS for the React desktop client
# ---------------------------------------------------------------------------
class TestCORS:
    def test_preflight_allows_react_dev_origin(self, client):
        response = client.options(
            "/api/health",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"

    def test_unknown_origin_not_allowed(self, client):
        response = client.options(
            "/api/health",
            headers={
                "Origin": "http://evil.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.headers.get("access-control-allow-origin") is None
