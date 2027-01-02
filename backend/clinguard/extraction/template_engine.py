"""Load versioned and demo medical record templates.

Templates are stored in ``knowledge.medical_record_templates`` (JSONB). The
seed dataset is used as an identical in-memory fallback when PostgreSQL is not
reachable (see ``config.allow_seed_fallback``).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from clinguard.core.schemas import AddOnFieldDef, TemplateSummary
from clinguard.knowledge.seed_data import MEDICAL_RECORD_TEMPLATES


def _to_summary(row: Dict[str, Any]) -> TemplateSummary:
    schema_json = row.get("schema_json") or {}
    sections = [str(section) for section in schema_json.get("sections", [])]
    add_ons = [
        AddOnFieldDef(
            key=str(field["key"]),
            label=str(field.get("label") or field["key"]),
            hint=field.get("hint"),
        )
        for field in schema_json.get("add_on_fields", [])
        if isinstance(field, dict) and field.get("key")
    ]
    return TemplateSummary(
        template_id=str(row["template_id"]),
        name=str(row["name"]),
        specialty=str(row.get("specialty") or ""),
        sections=sections,
        add_on_fields=add_ons,
        is_active=bool(row.get("is_active", True)),
        official_code=schema_json.get("official_code"),
        source_code=schema_json.get("source_code"),
        source_file=schema_json.get("source_file"),
        source=schema_json.get("source"),
        form_sections=schema_json.get("form_sections", []),
    )


def list_seed_templates(include_inactive: bool = False) -> List[TemplateSummary]:
    return [
        _to_summary(row)
        for row in MEDICAL_RECORD_TEMPLATES
        if include_inactive or row.get("is_active", True)
    ]


def get_seed_template(template_id: str) -> Optional[TemplateSummary]:
    for summary in list_seed_templates(include_inactive=True):
        if summary.template_id == template_id:
            return summary
    return None


def list_templates_from_db(session, include_inactive: bool = False) -> List[TemplateSummary]:
    from sqlalchemy import select

    from clinguard.core.models import MedicalRecordTemplate

    stmt = select(MedicalRecordTemplate).order_by(MedicalRecordTemplate.template_id)
    if not include_inactive:
        stmt = stmt.where(MedicalRecordTemplate.is_active.is_(True))
    rows = session.scalars(stmt).all()
    return [
        _to_summary(
            {
                "template_id": row.template_id,
                "name": row.name,
                "specialty": row.specialty,
                "schema_json": row.schema_json,
                "is_active": row.is_active,
            }
        )
        for row in rows
    ]


def get_template_from_db(session, template_id: str) -> Optional[TemplateSummary]:
    from sqlalchemy import select

    from clinguard.core.models import MedicalRecordTemplate

    row = session.scalar(
        select(MedicalRecordTemplate).where(MedicalRecordTemplate.template_id == template_id)
    )
    if row is None:
        return None
    return _to_summary(
        {
            "template_id": row.template_id,
            "name": row.name,
            "specialty": row.specialty,
            "schema_json": row.schema_json,
            "is_active": row.is_active,
        }
    )
