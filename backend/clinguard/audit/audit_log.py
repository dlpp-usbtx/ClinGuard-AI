"""Append-only audit trail with SHA-256 hash chaining.

Every override of a WARNING / CRITICAL alert is stored in ``audit.audit_logs``.
Rows are never updated or deleted (enforced by a PostgreSQL trigger created in
``data/seed_drugs.py``). Each entry stores ``prev_hash`` (the previous entry's
``entry_hash``, or 64 zeros for the first entry) and::

    entry_hash = SHA-256( canonical_json({ prev_hash, ...record fields }) )

so any retro-active tampering breaks :func:`verify_chain`.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from clinguard.core.config import ALLOWED_REASON_CODES, settings
from clinguard.core.models import AuditLog
from clinguard.core.schemas import OverrideLogRequest


class OverrideValidationError(ValueError):
    """Raised when an override request violates the clinical/audit policy."""


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def validate_override_request(request: OverrideLogRequest) -> None:
    """Enforce reason code whitelist and justification length policy.

    * CRITICAL: justification must contain at least 15 non-whitespace characters.
    * WARNING : justification must not be empty.
    """
    reason_code = (request.reason_code or "").strip().upper()
    if reason_code not in ALLOWED_REASON_CODES:
        raise OverrideValidationError(
            "reason_code không hợp lệ. Giá trị cho phép: " + ", ".join(ALLOWED_REASON_CODES)
        )
    justification = (request.justification_text or "").strip()
    if request.severity == "CRITICAL":
        minimum = settings.min_critical_justification_len
        if len(justification) < minimum:
            raise OverrideValidationError(
                f"Ghi đè cảnh báo CRITICAL bắt buộc nhập lý do chuyên môn tối thiểu {minimum} ký tự "
                f"(hiện có {len(justification)} ký tự)."
            )
    elif not justification:
        raise OverrideValidationError("Vui lòng nhập lý do ghi đè cảnh báo.")
    if request.time_to_dismiss_ms < 0:
        raise OverrideValidationError("time_to_dismiss_ms không được âm.")


# ---------------------------------------------------------------------------
# Canonical serialization & hashing
# ---------------------------------------------------------------------------
def canonical_timestamp(value: datetime) -> str:
    """UTC ISO-8601 representation that round-trips through PostgreSQL."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    else:
        value = value.astimezone(timezone.utc)
    return value.isoformat()


def canonical_json(payload: Dict[str, Any]) -> str:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def compute_entry_hash(prev_hash: str, record_payload: Dict[str, Any]) -> str:
    """SHA-256 over prev_hash + canonical JSON of the record's hashable fields."""
    document = dict(record_payload)
    document["prev_hash"] = prev_hash
    return hashlib.sha256(canonical_json(document).encode("utf-8")).hexdigest()


def _hashable_payload(
    *,
    timestamp: datetime,
    session_id: str,
    doctor_id: str,
    alert_id: str,
    severity: str,
    reason_code: str,
    justification_text: str,
    time_to_dismiss_ms: int,
    payload_snapshot_json: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "timestamp_iso": canonical_timestamp(timestamp),
        "session_id": session_id,
        "doctor_id": doctor_id,
        "alert_id": alert_id,
        "severity": severity,
        "reason_code": reason_code,
        "justification_text": justification_text,
        "time_to_dismiss_ms": int(time_to_dismiss_ms),
        "payload_snapshot_json": payload_snapshot_json,
    }


# ---------------------------------------------------------------------------
# Append (write) path
# ---------------------------------------------------------------------------
def record_override(session: Session, request: OverrideLogRequest) -> AuditLog:
    """Validate and append one override entry to the hash chain, then commit.

    On PostgreSQL a transaction-scoped advisory lock serializes concurrent
    writers so two requests can never read the same ``prev_hash``.
    """
    validate_override_request(request)

    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        session.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"), {"lock_key": settings.audit_lock_key})

    last_hash = session.scalar(select(AuditLog.entry_hash).order_by(AuditLog.id.desc()).limit(1))
    prev_hash = last_hash or settings.genesis_hash

    timestamp = datetime.now(timezone.utc)
    reason_code = request.reason_code.strip().upper()
    justification = request.justification_text.strip()
    fast_dismissal = request.time_to_dismiss_ms < settings.fast_dismissal_ms

    payload_snapshot_json: Dict[str, Any] = {
        "schema_version": "1.0",
        "recorded_at_utc": canonical_timestamp(timestamp),
        "fast_dismissal": fast_dismissal,
        "fast_dismissal_threshold_ms": settings.fast_dismissal_ms,
        "override": {
            "session_id": request.session_id,
            "doctor_id": request.doctor_id,
            "alert_id": request.alert_id,
            "severity": request.severity,
            "reason_code": reason_code,
            "justification_text": justification,
            "time_to_dismiss_ms": request.time_to_dismiss_ms,
        },
    }

    entry_hash = compute_entry_hash(
        prev_hash,
        _hashable_payload(
            timestamp=timestamp,
            session_id=request.session_id,
            doctor_id=request.doctor_id,
            alert_id=request.alert_id,
            severity=request.severity,
            reason_code=reason_code,
            justification_text=justification,
            time_to_dismiss_ms=request.time_to_dismiss_ms,
            payload_snapshot_json=payload_snapshot_json,
        ),
    )

    entry = AuditLog(
        timestamp_iso=timestamp,
        session_id=request.session_id,
        doctor_id=request.doctor_id,
        alert_id=request.alert_id,
        severity=request.severity,
        reason_code=reason_code,
        justification_text=justification,
        time_to_dismiss_ms=request.time_to_dismiss_ms,
        payload_snapshot_json=payload_snapshot_json,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
    )
    try:
        session.add(entry)
        session.commit()
        session.refresh(entry)
    except Exception:
        session.rollback()
        raise
    return entry


# ---------------------------------------------------------------------------
# Integrity verification
# ---------------------------------------------------------------------------
def verify_chain(session: Session) -> Tuple[bool, Optional[int]]:
    """Recompute the whole chain. Returns ``(is_valid, first_broken_id)``."""
    # Always re-read committed state from the database, never cached ORM state.
    session.expire_all()
    rows = session.scalars(select(AuditLog).order_by(AuditLog.id.asc())).all()
    expected_prev = settings.genesis_hash
    for row in rows:
        if row.prev_hash != expected_prev:
            return False, row.id
        recomputed = compute_entry_hash(
            row.prev_hash,
            _hashable_payload(
                timestamp=row.timestamp_iso,
                session_id=row.session_id,
                doctor_id=row.doctor_id,
                alert_id=row.alert_id,
                severity=row.severity,
                reason_code=row.reason_code,
                justification_text=row.justification_text,
                time_to_dismiss_ms=row.time_to_dismiss_ms,
                payload_snapshot_json=row.payload_snapshot_json,
            ),
        )
        if recomputed != row.entry_hash:
            return False, row.id
        expected_prev = row.entry_hash
    return True, None


def get_chain(session: Session):
    """Return all audit entries ordered by id (read-only helper)."""
    return session.scalars(select(AuditLog).order_by(AuditLog.id.asc())).all()
