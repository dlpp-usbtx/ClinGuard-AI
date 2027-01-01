from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import main
from clinguard.core.models import ClinicalRecord, Patient, Prescription


def test_review_status_persists_and_rejects_invalid_changes():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    ).execution_options(schema_translate_map={"clinical": None})
    for model in (Patient, ClinicalRecord, Prescription):
        model.__table__.create(engine)
    with Session(engine, expire_on_commit=False) as db:
        db.add(Patient(id="p1", name="Bệnh nhân"))
        db.add(ClinicalRecord(id="r1", patient_id="p1", template_id="t1", status="Nháp", data_json={}))
        db.add(Prescription(id="rx1", patient_id="p1", record_id="r1", status="Chờ rà soát", data_json={}))
        db.commit()
        main.app.dependency_overrides[main.get_db] = lambda: db
        try:
            with TestClient(main.app) as client:
                assert client.patch("/api/records/r1/status", json={"status": "Đã duyệt"}).status_code == 200
                assert client.patch("/api/prescriptions/rx1/status", json={"status": "Đã rà soát"}).status_code == 200
                assert client.get("/api/records").json()[0]["status"] == "Đã duyệt"
                assert client.get("/api/prescriptions").json()[0]["status"] == "Đã rà soát"
                assert client.patch("/api/records/r1/status", json={"status": "Khác"}).status_code == 422
                assert client.patch("/api/prescriptions/missing/status", json={"status": "Đã rà soát"}).status_code == 404
        finally:
            main.app.dependency_overrides.pop(main.get_db, None)
    engine.dispose()
