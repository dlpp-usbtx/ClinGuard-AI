"""Shared pytest fixtures. All tests run without PostgreSQL, network or LLM."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

import pytest

ROOT = Path(__file__).resolve().parents[1]
for _path in (ROOT / "backend", ROOT / "data", ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from knowledge import KnowledgeBase  # noqa: E402
from schemas import (  # noqa: E402
    DrugOrderItem,
    GroundedEntity,
    PatientDemographics,
    PrescriptionCheckRequest,
)


@pytest.fixture(scope="session")
def kb() -> KnowledgeBase:
    return KnowledgeBase.from_seed()


@pytest.fixture(autouse=True)
def _isolate_llm_runtime_config(tmp_path, monkeypatch):
    """Prevent tests from reading or modifying a real work/llm_runtime.json file."""
    import dataclasses

    import config
    import extractor
    import main
    import role_classifier

    isolated_path = str(tmp_path / "llm_runtime.json")
    for module in (config, extractor, main, role_classifier):
        monkeypatch.setattr(
            module,
            "settings",
            dataclasses.replace(module.settings, llm_runtime_config_path=isolated_path),
        )
    main._DOCTOR_SESSIONS.clear()
    yield
    main._DOCTOR_SESSIONS.clear()


@pytest.fixture
def audit_db_session():
    """SQLite in-memory stand-in for the ``audit`` schema (no PostgreSQL needed).

    The SQLite connection gets an attached database named ``audit`` so the
    real ORM model (schema-qualified ``audit.audit_logs``) can be exercised.
    """
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from models import AuditLog

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _attach_audit_schema(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("ATTACH DATABASE ':memory:' AS audit")
        cursor.close()

    AuditLog.__table__.create(engine)
    TestSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False, future=True)
    session = TestSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def make_patient(
    age: Optional[int] = None,
    sex: Optional[str] = None,
    weight_kg: Optional[float] = None,
    scr: Optional[float] = None,
) -> PatientDemographics:
    return PatientDemographics(
        age=age, sex=sex, weight_kg=weight_kg, serum_creatinine_mg_dl=scr
    )


def make_order(
    brand_name: str,
    generic_name: str,
    dose_mg_per_day: float,
    frequency_per_day: int = 2,
) -> DrugOrderItem:
    return DrugOrderItem(
        brand_name=brand_name,
        generic_name=generic_name,
        dose_mg_per_day=dose_mg_per_day,
        frequency_per_day=frequency_per_day,
    )


def make_allergy(
    value: str,
    quote: Optional[str] = None,
    utterance_id: str = "utt_04",
    verified: bool = True,
) -> GroundedEntity:
    return GroundedEntity(
        value=value,
        quote=quote or f"Tôi bị dị ứng {value}",
        utterance_id=utterance_id,
        verified=verified,
    )


def make_current_med(
    value: str,
    quote: Optional[str] = None,
    utterance_id: str = "utt_07",
    verified: bool = True,
) -> GroundedEntity:
    return GroundedEntity(
        value=value,
        quote=quote or f"Tôi đang uống {value}",
        utterance_id=utterance_id,
        verified=verified,
    )


def make_request(
    demographics: Optional[PatientDemographics] = None,
    allergies: Optional[List[GroundedEntity]] = None,
    current_meds: Optional[List[GroundedEntity]] = None,
    orders: Optional[List[DrugOrderItem]] = None,
) -> PrescriptionCheckRequest:
    return PrescriptionCheckRequest(
        demographics=demographics or PatientDemographics(),
        allergies=allergies or [],
        current_meds=current_meds or [],
        orders=orders or [],
    )
