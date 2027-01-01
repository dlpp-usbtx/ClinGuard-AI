"""Tests for the append-only audit trail and SHA-256 hash chain."""
from __future__ import annotations

import hashlib

import pytest
from sqlalchemy import text

from clinguard.audit.audit_log import (
    OverrideValidationError,
    canonical_json,
    compute_entry_hash,
    get_chain,
    record_override,
    validate_override_request,
    verify_chain,
)
from clinguard.core.config import settings
from clinguard.core.schemas import OverrideLogRequest

LONG_JUSTIFICATION = "Bệnh nhân đã dung nạp thuốc trước đây, theo dõi sát bệnh viện."


def make_override(**overrides) -> OverrideLogRequest:
    data = dict(
        session_id="sess-001",
        doctor_id="BS_001",
        alert_id="ALR-000000000001",
        severity="CRITICAL",
        reason_code="BENEFIT_OUTWEIGHS_RISK",
        justification_text=LONG_JUSTIFICATION,
        time_to_dismiss_ms=2500,
    )
    data.update(overrides)
    return OverrideLogRequest(**data)


# ---------------------------------------------------------------------------
# Validation policy
# ---------------------------------------------------------------------------
class TestValidation:
    def test_critical_requires_at_least_15_characters(self):
        validate_override_request(make_override(justification_text="a" * 15))  # boundary ok
        with pytest.raises(OverrideValidationError) as exc:
            validate_override_request(make_override(justification_text="a" * 14))
        assert "15" in str(exc.value)

    def test_critical_whitespace_does_not_count(self):
        with pytest.raises(OverrideValidationError):
            validate_override_request(make_override(justification_text="   ngắn gọn   "))

    def test_warning_allows_short_but_non_empty_reason(self):
        validate_override_request(make_override(severity="WARNING", justification_text="Đã xem xét"))
        validate_override_request(make_override(severity="WARNING", justification_text="x"))
        with pytest.raises(OverrideValidationError):
            validate_override_request(make_override(severity="WARNING", justification_text="   "))

    def test_reason_code_must_be_in_whitelist(self):
        validate_override_request(make_override(reason_code="previously_tolerated"))  # case-insensitive
        with pytest.raises(OverrideValidationError):
            validate_override_request(make_override(reason_code="JUST_BECAUSE"))

    def test_pydantic_rejects_negative_dismiss_time(self):
        with pytest.raises(Exception):
            make_override(time_to_dismiss_ms=-1)

    def test_pydantic_rejects_info_severity(self):
        with pytest.raises(Exception):
            make_override(severity="INFO")


# ---------------------------------------------------------------------------
# Hashing primitives
# ---------------------------------------------------------------------------
class TestHashing:
    def test_canonical_json_is_key_order_independent(self):
        assert canonical_json({"b": 1, "a": 2}) == canonical_json({"a": 2, "b": 1}) == '{"a":2,"b":1}'

    def test_compute_entry_hash_matches_sha256(self):
        payload = {"a": 1, "text": "Tiếng Việt"}
        prev = "0" * 64
        expected_doc = '{"a":1,"prev_hash":"' + prev + '","text":"Tiếng Việt"}'
        expected = hashlib.sha256(expected_doc.encode("utf-8")).hexdigest()
        assert compute_entry_hash(prev, payload) == expected
        assert len(compute_entry_hash(prev, payload)) == 64

    def test_hash_depends_on_prev_hash(self):
        payload = {"a": 1}
        assert compute_entry_hash("0" * 64, payload) != compute_entry_hash("1" * 64, payload)


# ---------------------------------------------------------------------------
# Chain append + verification
# ---------------------------------------------------------------------------
class TestHashChain:
    def test_first_entry_links_to_genesis_hash(self, audit_db_session):
        entry = record_override(audit_db_session, make_override())
        assert entry.id == 1
        assert entry.prev_hash == settings.genesis_hash == "0" * 64
        assert len(entry.entry_hash) == 64
        assert entry.reason_code == "BENEFIT_OUTWEIGHS_RISK"
        assert entry.justification_text == LONG_JUSTIFICATION
        assert verify_chain(audit_db_session) == (True, None)

    def test_three_entries_form_an_unbroken_chain(self, audit_db_session):
        e1 = record_override(audit_db_session, make_override(alert_id="ALR-1"))
        e2 = record_override(
            audit_db_session,
            make_override(alert_id="ALR-2", severity="WARNING", justification_text="Đã xem xét lại"),
        )
        e3 = record_override(audit_db_session, make_override(alert_id="ALR-3", reason_code="OTHER"))

        assert [e1.id, e2.id, e3.id] == [1, 2, 3]
        assert e2.prev_hash == e1.entry_hash
        assert e3.prev_hash == e2.entry_hash
        assert len({e1.entry_hash, e2.entry_hash, e3.entry_hash}) == 3
        assert verify_chain(audit_db_session) == (True, None)
        assert len(get_chain(audit_db_session)) == 3

    def test_empty_chain_is_valid(self, audit_db_session):
        assert verify_chain(audit_db_session) == (True, None)

    def test_tampering_with_a_row_breaks_verification(self, audit_db_session):
        record_override(audit_db_session, make_override(alert_id="ALR-1"))
        second = record_override(audit_db_session, make_override(alert_id="ALR-2"))
        record_override(audit_db_session, make_override(alert_id="ALR-3"))

        # Simulate a privileged attacker editing the justification directly in SQL.
        audit_db_session.execute(
            text("UPDATE audit.audit_logs SET justification_text = :j WHERE id = :id"),
            {"j": "Lý do bị sửa sau khi ghi", "id": second.id},
        )
        audit_db_session.commit()

        is_valid, broken_id = verify_chain(audit_db_session)
        assert is_valid is False
        assert broken_id == second.id

    def test_deleting_an_entry_breaks_the_next_prev_hash(self, audit_db_session):
        first = record_override(audit_db_session, make_override(alert_id="ALR-1"))
        second = record_override(audit_db_session, make_override(alert_id="ALR-2"))
        record_override(audit_db_session, make_override(alert_id="ALR-3"))

        audit_db_session.execute(text("DELETE FROM audit.audit_logs WHERE id = :id"), {"id": second.id})
        audit_db_session.commit()

        is_valid, broken_id = verify_chain(audit_db_session)
        assert is_valid is False
        assert broken_id == 3  # third row still points to the deleted row's hash

    def test_fast_dismissal_is_flagged_in_snapshot(self, audit_db_session):
        fast = record_override(audit_db_session, make_override(time_to_dismiss_ms=120))
        normal = record_override(audit_db_session, make_override(time_to_dismiss_ms=1800))

        assert fast.payload_snapshot_json["fast_dismissal"] is True
        assert fast.payload_snapshot_json["fast_dismissal_threshold_ms"] == 500
        assert normal.payload_snapshot_json["fast_dismissal"] is False
        assert fast.payload_snapshot_json["override"]["alert_id"] == "ALR-000000000001"
        assert verify_chain(audit_db_session) == (True, None)

    def test_reason_code_normalized_and_payload_snapshot_stored(self, audit_db_session):
        entry = record_override(
            audit_db_session,
            make_override(reason_code="previously_tolerated", justification_text="  " + LONG_JUSTIFICATION + "  "),
        )
        assert entry.reason_code == "PREVIOUSLY_TOLERATED"
        assert entry.justification_text == LONG_JUSTIFICATION
        assert entry.payload_snapshot_json["override"]["reason_code"] == "PREVIOUSLY_TOLERATED"
        assert entry.payload_snapshot_json["override"]["justification_text"] == LONG_JUSTIFICATION

    def test_invalid_override_is_not_persisted(self, audit_db_session):
        with pytest.raises(OverrideValidationError):
            record_override(audit_db_session, make_override(justification_text="quá ngắn"))
        assert get_chain(audit_db_session) == []

    def test_same_payload_twice_produces_different_hashes(self, audit_db_session):
        e1 = record_override(audit_db_session, make_override())
        e2 = record_override(audit_db_session, make_override())
        assert e1.entry_hash != e2.entry_hash
        assert verify_chain(audit_db_session) == (True, None)
