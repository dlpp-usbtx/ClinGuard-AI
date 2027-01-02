"""PostgreSQL integration tests (opt-in).

Skipped unless ``CLINGUARD_TEST_PG_URL`` points to a disposable PostgreSQL
database, e.g.::

    CLINGUARD_TEST_PG_URL=postgresql+psycopg2://postgres@127.0.0.1:55432/clinguard_it
    pytest tests/test_postgres_integration.py

The suite verifies the real ``knowledge`` / ``audit`` schemas, JSONB storage,
the append-only trigger, the SHA-256 hash chain round-trip through TIMESTAMPTZ
and concurrent appends under the PostgreSQL advisory lock.
"""
from __future__ import annotations

import os
import threading
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

import main
import seed_drugs
from clinguard.audit.audit_log import get_chain, record_override, verify_chain
from conftest import make_allergy, make_current_med, make_order, make_patient, make_request
from clinguard.extraction.extractor import extract_medical_record
from clinguard.knowledge.knowledge import KnowledgeBase
from clinguard.clinical.safety_engine import check_prescription
from clinguard.core.schemas import ExtractRequest, OverrideLogRequest, Utterance
from clinguard.extraction.template_engine import get_template_from_db, list_templates_from_db

PG_URL = os.getenv("CLINGUARD_TEST_PG_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="CLINGUARD_TEST_PG_URL not set")


@pytest.fixture(scope="module")
def pg_engine():
    engine = create_engine(PG_URL, future=True, pool_pre_ping=True)
    seed_drugs.seed_all(engine)  # idempotent: also safe if the DB was seeded before
    yield engine
    engine.dispose()


@pytest.fixture
def pg_session(pg_engine):
    Session = sessionmaker(bind=pg_engine, autoflush=False, expire_on_commit=False, future=True)
    with pg_engine.begin() as conn:
        conn.execute(text("TRUNCATE audit.audit_logs RESTART IDENTITY"))
    session = Session()
    try:
        yield session
    finally:
        session.close()


def make_override(alert_id: str, **overrides) -> OverrideLogRequest:
    data = dict(
        session_id="sess-pg",
        doctor_id="BS_PG",
        alert_id=alert_id,
        severity="CRITICAL",
        reason_code="BENEFIT_OUTWEIGHS_RISK",
        justification_text="Hội chẩn với chuyên khoa, lợi ích vượt trội nguy cơ, theo dõi sát.",
        time_to_dismiss_ms=1800,
    )
    data.update(overrides)
    return OverrideLogRequest(**data)


class TestSeed:
    def test_seed_is_idempotent_and_counts_match(self, pg_engine):
        counts = seed_drugs.seed_all(pg_engine)  # second run
        assert counts == {
            "drugs": 10,
            "drug_brands": 23,
            "drug_interactions": 15,
            "cross_allergies": 19,
            "medical_record_templates": 87,
        }
        with pg_engine.connect() as conn:
            expected = {
                "knowledge.drugs": 10,
                "knowledge.drug_brands": 23,
                "knowledge.drug_interactions": 15,
                "knowledge.cross_allergies": 19,
                "knowledge.medical_record_templates": 87,
            }
            for table, count in expected.items():
                actual = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
                assert actual == count, table

    def test_jsonb_template_roundtrip(self, pg_session):
        template = get_template_from_db(pg_session, "BA_02_NHI_KHOA")
        assert template is not None
        assert template.name == "Bệnh án Nhi khoa"
        assert [f.key for f in template.add_on_fields] == [
            "birth_history",
            "feeding_history",
            "vaccination_history",
            "development_history",
        ]
        assert len(list_templates_from_db(pg_session)) == 87
        official = get_template_from_db(pg_session, "TT32_2023_01_BV1_V1")
        assert official.official_code == "01/BV1"
        assert official.form_sections[0].key == "administrative"
        rehab = get_template_from_db(pg_session, "TT32_2023_29_BV1_V1")
        assert rehab.official_code == "29/BV1"
        assert {"rehab_function_form", "rehab_indication_form", "rehab_performance_form"} <= {
            section.key for section in rehab.form_sections
        }

    def test_knowledge_base_from_postgres(self, pg_session):
        kb = KnowledgeBase.from_db(pg_session)
        seed_kb = KnowledgeBase.from_seed()
        assert len(kb.drugs) == 10
        assert set(kb.drugs) == set(seed_kb.drugs)
        assert kb.resolve_order("Augmentin 625mg", "Amoxicillin") == "Amoxicillin/Clavulanic acid"
        assert kb.matching_cross_allergies("dị ứng penicillin", "penicillin") == ["penicillin"]
        assert len(kb.interactions) == len(seed_kb.interactions) == 15
        assert len(kb.cross_allergies) == len(seed_kb.cross_allergies) == 19

        request = make_request(
            demographics=make_patient(age=60, sex="M", weight_kg=60, scr=2.5),
            allergies=[make_allergy("penicillin", "Tôi bị dị ứng penicillin.")],
            current_meds=[make_current_med("Warfarin 5mg")],
            orders=[
                make_order("Augmentin 625mg", "Amoxicillin/Clavulanic acid", 1875),
                make_order("Levofloxacin 750mg", "Levofloxacin", 750, frequency_per_day=1),
            ],
        )
        from_db_result = check_prescription(request, kb).model_dump()
        from_seed_result = check_prescription(request, seed_kb).model_dump()
        assert from_db_result == from_seed_result
        assert from_db_result["crcl_ml_min"] == pytest.approx(26.67)
        assert from_db_result["can_print_directly"] is False


def test_appointment_import_and_revalidated_selection(pg_session):
    source = f"test-{uuid4().hex}"
    endpoint = f"/api/appointments/{source}/HIS-42"
    payload = {
        "patient_code": "HIS-AN",
        "patient_name": "Bệnh nhân thử nghiệm",
        "patient_id": None,
        "scheduled_at": "2040-06-03T18:15:00+00:00",
        "queue_number": None,
        "status": "booked",
    }
    main.app.dependency_overrides[main.get_db] = lambda: pg_session
    try:
        with TestClient(main.app) as client:
            created = client.put(endpoint, json=payload)
            assert created.status_code == 200, created.text
            appointment_id = created.json()["id"]
            selection = f"/api/appointments/{appointment_id}/selection"
            assert client.get(selection).status_code == 409

            scheduled = client.get("/api/appointments", params={"day": "2040-06-04"}).json()
            assert any(row["id"] == appointment_id for row in scheduled)
            previous_day = client.get("/api/appointments", params={"day": "2040-06-03"}).json()
            assert all(row["id"] != appointment_id for row in previous_day)

            checked_in = {**payload, "status": "checked_in", "queue_number": "A-017"}
            assert client.put(endpoint, json=checked_in).status_code == 200
            assert client.get(selection).status_code == 409
            assert client.put(endpoint, json={**checked_in, "patient_id": "UNKNOWN"}).status_code == 422

            matched = client.put(endpoint, json={**checked_in, "patient_id": "BN-MOCK-001"})
            assert matched.status_code == 200, matched.text
            assert matched.json()["id"] == appointment_id
            assert matched.json()["patient_display_name"] == "Nguyễn Văn An"
            confirmed = client.get(selection)
            assert confirmed.status_code == 200, confirmed.text
            assert confirmed.json()["patient_id"] == "BN-MOCK-001"
            assert confirmed.json()["patient_code"] == "HIS-AN"
            assert confirmed.json()["queue_number"] == "A-017"

            assert client.put(endpoint, json={**checked_in, "status": "cancelled"}).status_code == 200
            assert client.get(selection).status_code == 409
            assert client.put(endpoint, json={**payload, "scheduled_at": "2040-06-04T01:15:00"}).status_code == 422
    finally:
        main.app.dependency_overrides.pop(main.get_db, None)


class TestAuditOnPostgres:
    def test_hash_chain_roundtrips_through_timestamptz(self, pg_engine, pg_session):
        e1 = record_override(pg_session, make_override("ALR-PG-1"))
        e2 = record_override(pg_session, make_override("ALR-PG-2", severity="WARNING", justification_text="Đã xem xét lại"))
        e3 = record_override(pg_session, make_override("ALR-PG-3", time_to_dismiss_ms=90))

        assert e1.prev_hash == "0" * 64
        assert e2.prev_hash == e1.entry_hash
        assert e3.prev_hash == e2.entry_hash
        assert e3.payload_snapshot_json["fast_dismissal"] is True

        # Fresh session => rows reloaded from PostgreSQL with TIMESTAMPTZ values
        Session = sessionmaker(bind=pg_engine, future=True)
        with Session() as fresh:
            rows = get_chain(fresh)
            assert [r.alert_id for r in rows] == ["ALR-PG-1", "ALR-PG-2", "ALR-PG-3"]
            assert rows[0].timestamp_iso.tzinfo is not None
            assert verify_chain(fresh) == (True, None)

    def test_update_and_delete_are_blocked_by_trigger(self, pg_engine, pg_session):
        entry = record_override(pg_session, make_override("ALR-PG-TRIGGER"))
        with pytest.raises(DBAPIError) as update_exc:
            with pg_engine.begin() as conn:
                conn.execute(
                    text("UPDATE audit.audit_logs SET justification_text = 'hacked' WHERE id = :id"),
                    {"id": entry.id},
                )
        assert "append-only" in str(update_exc.value)

        with pytest.raises(DBAPIError) as delete_exc:
            with pg_engine.begin() as conn:
                conn.execute(text("DELETE FROM audit.audit_logs WHERE id = :id"), {"id": entry.id})
        assert "append-only" in str(delete_exc.value)

        Session = sessionmaker(bind=pg_engine, future=True)
        with Session() as fresh:
            assert verify_chain(fresh) == (True, None)
            assert len(get_chain(fresh)) == 1

    def test_concurrent_appends_are_serialized_by_advisory_lock(self, pg_engine, pg_session):
        Session = sessionmaker(bind=pg_engine, autoflush=False, expire_on_commit=False, future=True)
        errors = []
        barrier = threading.Barrier(5)

        def worker(index: int):
            try:
                barrier.wait(timeout=10)
                with Session() as session:
                    record_override(
                        session,
                        make_override(f"ALR-CONC-{index}", justification_text=f"Lý do đồng thời số {index} đủ dài để hợp lệ."),
                    )
            except Exception as exc:  # pragma: no cover - failure path
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)

        assert errors == []
        with Session() as fresh:
            rows = get_chain(fresh)
            assert len(rows) == 5
            assert len({r.prev_hash for r in rows}) == 5  # every entry linked to a distinct predecessor
            assert verify_chain(fresh) == (True, None)


class TestApiWithRealPostgres:
    def test_override_log_and_templates_use_postgres(self, pg_engine, pg_session):
        Session = sessionmaker(bind=pg_engine, autoflush=False, expire_on_commit=False, future=True)
        main.app.dependency_overrides.clear()

        def override_get_db():
            session = Session()
            try:
                yield session
            finally:
                session.close()

        main.app.dependency_overrides[main.get_db] = override_get_db
        try:
            with TestClient(main.app) as client:
                templates = client.get("/api/templates")
                assert templates.status_code == 200
                assert len(templates.json()) == 29

                response = client.post(
                    "/api/override-log",
                    json={
                        "session_id": "sess-e2e",
                        "doctor_id": "BS_E2E",
                        "alert_id": "ALR-E2E-1",
                        "severity": "CRITICAL",
                        "reason_code": "NO_SAFER_ALTERNATIVE",
                        "justification_text": "Không còn kháng sinh thay thế an toàn, đã hội chẩn và theo dõi sát.",
                        "time_to_dismiss_ms": 3200,
                    },
                )
                assert response.status_code == 200, response.text
                entry_hash = response.json()["entry_hash"]
                assert len(entry_hash) == 64

                short = client.post(
                    "/api/override-log",
                    json={
                        "session_id": "sess-e2e",
                        "doctor_id": "BS_E2E",
                        "alert_id": "ALR-E2E-2",
                        "severity": "CRITICAL",
                        "reason_code": "NO_SAFER_ALTERNATIVE",
                        "justification_text": "ngắn",
                        "time_to_dismiss_ms": 3200,
                    },
                )
                assert short.status_code == 422
        finally:
            main.app.dependency_overrides.clear()

        with Session() as fresh:
            rows = get_chain(fresh)
            assert len(rows) == 1
            assert rows[0].entry_hash == entry_hash
            assert verify_chain(fresh) == (True, None)


class TestExtractionWithDbTemplate:
    def test_extract_against_postgres_template(self, pg_session):
        template = get_template_from_db(pg_session, "BA_01_NOI_KHOA")
        request = ExtractRequest(
            template_id="BA_01_NOI_KHOA",
            utterances=[
                Utterance(utterance_id="utt_01", speaker="BS", start_time=0, end_time=2, text="Bác đến khám vì lý do gì?"),
                Utterance(utterance_id="utt_02", speaker="BN", start_time=2.5, end_time=5, text="Tôi bị đau đầu ba ngày nay."),
            ],
        )
        record = extract_medical_record(request, template, mode="mock")
        assert record.template_name == "Bệnh án Nội khoa"
        assert record.chief_complaint.verified is True
        assert list(record.specialty_fields.keys()) == ["diet_sleep", "chronic_disease_management"]
