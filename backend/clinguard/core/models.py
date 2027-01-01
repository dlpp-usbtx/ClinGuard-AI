"""SQLAlchemy ORM models for the two PostgreSQL schemas.

* ``knowledge`` — static medical knowledge (read-only for the runtime user).
* ``audit``     — append-only audit trail protected by a DB trigger and a
                  SHA-256 hash chain (see ``audit_log.py``).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from clinguard.core.db import Base

# JSONB on PostgreSQL; plain JSON keeps lightweight test doubles working.
JSON_TYPE = JSON().with_variant(JSONB, "postgresql")


# ---------------------------------------------------------------------------
# Schema: knowledge
# ---------------------------------------------------------------------------
class Drug(Base):
    __tablename__ = "drugs"
    __table_args__ = {"schema": "knowledge"}

    generic_name: Mapped[str] = mapped_column(String(120), primary_key=True)
    allergy_class: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    pediatric_mg_kg_day: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    max_adult_mg_day: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    renal_crcl_threshold: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    renal_adjust_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class DrugBrand(Base):
    __tablename__ = "drug_brands"
    __table_args__ = {"schema": "knowledge"}

    brand_name: Mapped[str] = mapped_column(String(160), primary_key=True)
    generic_name: Mapped[str] = mapped_column(
        String(120), ForeignKey("knowledge.drugs.generic_name"), nullable=False
    )


class DrugInteraction(Base):
    __tablename__ = "drug_interactions"
    __table_args__ = (
        CheckConstraint("severity IN ('INFO', 'WARNING', 'CRITICAL')", name="ck_ddi_severity"),
        {"schema": "knowledge"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    drug_a: Mapped[str] = mapped_column(
        String(120), ForeignKey("knowledge.drugs.generic_name"), nullable=False
    )
    drug_b: Mapped[str] = mapped_column(
        String(120), ForeignKey("knowledge.drugs.generic_name"), nullable=False
    )
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class CrossAllergy(Base):
    __tablename__ = "cross_allergies"
    __table_args__ = (
        CheckConstraint("severity IN ('INFO', 'WARNING', 'CRITICAL')", name="ck_cross_allergy_severity"),
        {"schema": "knowledge"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patient_allergy_term: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    blocked_class: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)


class MedicalRecordTemplate(Base):
    __tablename__ = "medical_record_templates"
    __table_args__ = {"schema": "knowledge"}

    template_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    specialty: Mapped[str] = mapped_column(String(120), nullable=False)
    # {"sections": [str, ...], "add_on_fields": [{"key", "label", "hint"}, ...]}
    schema_json: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


# ---------------------------------------------------------------------------
# Schema: audit (append-only)
# ---------------------------------------------------------------------------
class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint("severity IN ('WARNING', 'CRITICAL')", name="ck_audit_severity"),
        {"schema": "audit"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp_iso: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    session_id: Mapped[str] = mapped_column(String(120), nullable=False)
    doctor_id: Mapped[str] = mapped_column(String(120), nullable=False)
    alert_id: Mapped[str] = mapped_column(String(120), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    justification_text: Mapped[str] = mapped_column(Text, nullable=False)
    time_to_dismiss_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False)
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)


# ---------------------------------------------------------------------------
# Schema: clinical (application workflow records)
# ---------------------------------------------------------------------------
class Patient(Base):
    __tablename__ = "patients"
    __table_args__ = {"schema": "clinical"}

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    dob: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    sex: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    allergies: Mapped[list[Any]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Đang theo dõi")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ClinicalRecord(Base):
    __tablename__ = "medical_records"
    __table_args__ = {"schema": "clinical"}

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    patient_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("clinical.patients.id"), nullable=False, index=True
    )
    template_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Nháp")
    data_json: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Prescription(Base):
    __tablename__ = "prescriptions"
    __table_args__ = {"schema": "clinical"}

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    patient_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("clinical.patients.id"), nullable=False, index=True
    )
    record_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("clinical.medical_records.id"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Chờ rà soát")
    data_json: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class QueueTicket(Base):
    __tablename__ = "queue_tickets"
    __table_args__ = {"schema": "clinical"}

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    patient_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("clinical.patients.id"), nullable=False, index=True
    )
    department: Mapped[str] = mapped_column(String(120), nullable=False)
    priority: Mapped[str] = mapped_column(String(32), nullable=False, default="Thường")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Chờ khám")
    room: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (UniqueConstraint("source", "external_id"), {"schema": "clinical"})

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    external_id: Mapped[str] = mapped_column(String(120), nullable=False)
    patient_code: Mapped[str] = mapped_column(String(64), nullable=False)
    patient_name: Mapped[str] = mapped_column(String(200), nullable=False)
    patient_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("clinical.patients.id", ondelete="SET NULL"), nullable=True
    )
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    queue_number: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
