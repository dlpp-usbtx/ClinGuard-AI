"""Seed PostgreSQL schema ``knowledge`` for ClinGuard AI.

Usage (from project root, with the PostgreSQL container running):

    python data/seed_drugs.py
    # or with a custom connection string:
    DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/db python data/seed_drugs.py

Idempotent: drugs / brands / templates are upserted; interactions and cross
allergies are replaced by the canonical dataset. Also installs the append-only
trigger protecting ``audit.audit_logs``.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import text  # noqa: E402
from sqlalchemy.dialects.postgresql import insert as pg_insert  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402

from appointments import CLINIC_TIME_ZONE  # noqa: E402
from clinguard.core import db as db_module  # noqa: E402
from clinguard.core.models import (  # noqa: E402
    AuditLog,
    Appointment,
    ClinicalRecord,
    CrossAllergy,
    Drug,
    DrugBrand,
    DrugInteraction,
    MedicalRecordTemplate,
    Patient,
    Prescription,
    QueueTicket,
)
from clinguard.knowledge.seed_data import (  # noqa: E402
    CROSS_ALLERGIES,
    DRUGS,
    DRUG_BRANDS,
    DRUG_INTERACTIONS,
    MEDICAL_RECORD_TEMPLATES,
)

APPEND_ONLY_DDL = """
CREATE OR REPLACE FUNCTION audit.prevent_audit_mutation()
RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit.audit_logs is append-only: % is not allowed', TG_OP;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_audit_logs_append_only ON audit.audit_logs;
CREATE TRIGGER trg_audit_logs_append_only
BEFORE UPDATE OR DELETE ON audit.audit_logs
FOR EACH ROW EXECUTE FUNCTION audit.prevent_audit_mutation();

REVOKE UPDATE, DELETE, TRUNCATE ON audit.audit_logs FROM PUBLIC;
"""


def install_append_only_guard(conn) -> None:
    # psycopg2 sends the batch with the simple query protocol, so the plpgsql
    # function body and the trigger creation can be executed together.
    conn.execute(text(APPEND_ONLY_DDL))


def upsert_medical_record_template(conn, row) -> None:
    stmt = pg_insert(MedicalRecordTemplate).values(**row)
    conn.execute(stmt.on_conflict_do_update(
        index_elements=["template_id"],
        set_={key: value for key, value in row.items() if key != "template_id"},
    ))


def seed_all(bind: Engine | None = None) -> Dict[str, int]:
    """Create schemas/tables and load the canonical seed dataset."""
    target = bind or db_module.engine
    db_module.create_schemas(target)
    db_module.Base.metadata.create_all(bind=target)

    with target.begin() as conn:
        mock_patients = [
            {"id":"BN-MOCK-001","name":"Nguyễn Văn An","dob":"1984-05-12","sex":"M","phone":"0901000001","allergies":[],"status":"Đang theo dõi"},
            {"id":"BN-MOCK-002","name":"Trần Thị Bình","dob":"1976-11-23","sex":"F","phone":"0901000002","allergies":["penicillin"],"status":"Có dị ứng"},
            {"id":"BN-MOCK-003","name":"Lê Minh Châu","dob":"2018-03-08","sex":"M","phone":"0901000003","allergies":[],"status":"Đang theo dõi"},
        ]
        for patient in mock_patients:
            stmt = pg_insert(Patient).values(**patient).on_conflict_do_nothing(index_elements=["id"])
            conn.execute(stmt)

        demo_day = datetime.now(CLINIC_TIME_ZONE).date()
        demo_names = {patient["id"]: patient["name"] for patient in mock_patients}
        for hour, minute, ticket, code, status in (
            (8, 15, "A-017", "BN-MOCK-001", "checked_in"),
            (8, 30, "A-018", "BN-MOCK-002", "checked_in"),
            (8, 45, None, "BN-MOCK-003", "booked"),
            (9, 20, "A-022", "BN-MOCK-CHO-DOI-CHIEU", "checked_in"),
        ):
            conn.execute(pg_insert(Appointment).values(
                source="demo",
                external_id=f"{demo_day}-{hour:02d}{minute:02d}",
                patient_code=code,
                patient_name=demo_names.get(code, "Bệnh nhân mẫu cần đối chiếu"),
                patient_id=code if code in demo_names else None,
                scheduled_at=datetime(demo_day.year, demo_day.month, demo_day.day, hour, minute, tzinfo=CLINIC_TIME_ZONE),
                queue_number=ticket,
                status=status,
            ).on_conflict_do_nothing(index_elements=["source", "external_id"]))

        for patient_id in ("BN-MOCK-001", "BN-MOCK-002", "BN-MOCK-003"):
            conn.execute(pg_insert(QueueTicket).values(
                id=f"TK-{patient_id[-3:]}",
                patient_id=patient_id,
                department="Khoa Khám bệnh",
                priority="Thường",
                status="Chờ khám",
                room="P03",
            ).on_conflict_do_nothing(index_elements=["id"]))

        for suffix, patient_id, template_id in (
            ("001", "BN-MOCK-001", "BA_01_NOI_KHOA"),
            ("002", "BN-MOCK-002", "BA_01_NOI_KHOA"),
            ("003", "BN-MOCK-003", "BA_02_NHI_KHOA"),
        ):
            conn.execute(pg_insert(ClinicalRecord).values(
                id=f"BA-MOCK-{suffix}",
                patient_id=patient_id,
                template_id=template_id,
                status="Nháp",
                data_json={"mock": True, "chief_complaint": "Dữ liệu giả để kiểm thử giao diện"},
            ).on_conflict_do_nothing(index_elements=["id"]))
            conn.execute(pg_insert(Prescription).values(
                id=f"DT-MOCK-{suffix}",
                patient_id=patient_id,
                record_id=f"BA-MOCK-{suffix}",
                status="Chờ rà soát",
                data_json={"mock": True, "orders": []},
            ).on_conflict_do_nothing(index_elements=["id"]))

        # --- drugs (upsert) -------------------------------------------------
        for row in DRUGS:
            stmt = pg_insert(Drug).values(**row)
            stmt = stmt.on_conflict_do_update(
                index_elements=["generic_name"],
                set_={key: row[key] for key in row if key != "generic_name"},
            )
            conn.execute(stmt)

        # --- brands (upsert) ------------------------------------------------
        for row in DRUG_BRANDS:
            stmt = pg_insert(DrugBrand).values(**row)
            stmt = stmt.on_conflict_do_update(
                index_elements=["brand_name"],
                set_={"generic_name": row["generic_name"]},
            )
            conn.execute(stmt)

        # --- interactions & cross allergies (replace static list) -----------
        conn.execute(text("DELETE FROM knowledge.drug_interactions"))
        if DRUG_INTERACTIONS:
            conn.execute(DrugInteraction.__table__.insert(), DRUG_INTERACTIONS)

        conn.execute(text("DELETE FROM knowledge.cross_allergies"))
        if CROSS_ALLERGIES:
            conn.execute(CrossAllergy.__table__.insert(), CROSS_ALLERGIES)

        for row in MEDICAL_RECORD_TEMPLATES:
            upsert_medical_record_template(conn, row)

        # --- append-only guard on audit.audit_logs --------------------------
        install_append_only_guard(conn)

    return {
        "drugs": len(DRUGS),
        "drug_brands": len(DRUG_BRANDS),
        "drug_interactions": len(DRUG_INTERACTIONS),
        "cross_allergies": len(CROSS_ALLERGIES),
        "medical_record_templates": len(MEDICAL_RECORD_TEMPLATES),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Nạp dữ liệu mẫu của ClinGuard AI vào PostgreSQL.")
    templates = {row["template_id"]: row for row in MEDICAL_RECORD_TEMPLATES}
    parser.add_argument("--medical-record-template", choices=templates, metavar="TEMPLATE_ID", action="append")
    args = parser.parse_args()
    if args.medical_record_template:
        with db_module.engine.begin() as conn:
            for template_id in dict.fromkeys(args.medical_record_template):
                upsert_medical_record_template(conn, templates[template_id])
        print(f"[seed] Đã nạp {len(set(args.medical_record_template))} mẫu bệnh án")
        return

    counts = seed_all()
    database = db_module.engine.url.render_as_string(hide_password=True)
    print(f"[seed] PostgreSQL: {database}")
    for table, count in counts.items():
        print(f"[seed] knowledge.{table}: {count} rows")


if __name__ == "__main__":
    main()
