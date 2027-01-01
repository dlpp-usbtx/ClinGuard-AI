"""Local appointment contract for a scheduling system or HIS adapter."""
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import AwareDatetime, BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from clinguard.core.db import get_db
from clinguard.core.models import Appointment, Patient

CLINIC_TIME_ZONE = timezone(timedelta(hours=7))
router = APIRouter(prefix="/api/appointments", tags=["appointments"])

PatientCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
AppointmentStatus = Literal["booked", "checked_in", "cancelled"]


class AppointmentUpdate(BaseModel):
    patient_code: PatientCode
    patient_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    patient_id: PatientCode | None = None
    scheduled_at: AwareDatetime
    queue_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)] | None = None
    status: AppointmentStatus


class AppointmentView(AppointmentUpdate):
    id: int
    source: str
    external_id: str
    patient_display_name: str


def appointment_view(row: Appointment, patient_name: str | None) -> AppointmentView:
    return AppointmentView(
        id=row.id,
        source=row.source,
        external_id=row.external_id,
        patient_code=row.patient_code,
        patient_name=row.patient_name,
        patient_id=row.patient_id,
        scheduled_at=row.scheduled_at,
        queue_number=row.queue_number,
        status=row.status,
        patient_display_name=patient_name or row.patient_name,
    )


def appointment_query():
    return select(Appointment, Patient.name).outerjoin(Patient, Patient.id == Appointment.patient_id)


@router.get("", response_model=list[AppointmentView])
def list_appointments(day: date, db: Session = Depends(get_db)):
    start = datetime.combine(day, time.min, CLINIC_TIME_ZONE)
    end = start + timedelta(days=1)
    rows = db.execute(
        appointment_query()
        .where(Appointment.scheduled_at >= start, Appointment.scheduled_at < end)
        .order_by(Appointment.scheduled_at, Appointment.queue_number, Appointment.id)
    )
    return [appointment_view(row, patient_name) for row, patient_name in rows]


@router.get("/{appointment_id}/selection", response_model=AppointmentView)
def select_appointment(appointment_id: int, db: Session = Depends(get_db)):
    result = db.execute(appointment_query().where(Appointment.id == appointment_id)).one_or_none()
    if result is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy lịch hẹn. Hãy tải lại danh sách.")
    row, patient_name = result
    if row.status != "checked_in":
        raise HTTPException(status_code=409, detail="Lịch hẹn chưa được tiếp nhận hoặc đã hủy. Hãy tải lại danh sách.")
    if not row.patient_id or patient_name is None:
        raise HTTPException(status_code=409, detail="Lịch hẹn chưa có hồ sơ bệnh nhân đã đối chiếu.")
    return appointment_view(row, patient_name)


@router.put("/{source}/{external_id}", response_model=AppointmentView)
def upsert_appointment(
    source: Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")],
    external_id: Annotated[str, Path(min_length=1, max_length=120)],
    payload: AppointmentUpdate,
    db: Session = Depends(get_db),
):
    """Receive the full appointment state from a trusted local adapter."""
    if payload.patient_id:
        patient = db.get(Patient, payload.patient_id)
        if patient is None:
            raise HTTPException(status_code=422, detail="Mã hồ sơ ClinGuard AI đã đối chiếu không tồn tại.")
    else:
        patient = None
    values = payload.model_dump()
    insert_row = insert(Appointment).values(source=source, external_id=external_id, **values)
    row = db.scalars(
        insert_row.on_conflict_do_update(
            index_elements=[Appointment.source, Appointment.external_id],
            set_={key: insert_row.excluded[key] for key in values},
        ).returning(Appointment),
        execution_options={"populate_existing": True},
    ).one()
    db.commit()
    return appointment_view(row, patient.name if patient else None)
