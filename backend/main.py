"""ClinGuard AI — FastAPI entrypoint (offline / on-premise only).

Run locally:
    uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
"""
from __future__ import annotations

import logging
import secrets
import threading
from functools import lru_cache
from typing import Dict, List, Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi import Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy import select

import asr
import audit_log
from models import AuditLog, ClinicalRecord, Patient, Prescription, QueueTicket
from config import (
    get_default_llm_base_url,
    normalize_llm_base_url,
    reset_runtime_llm_base_url,
    set_runtime_llm_base_url,
    settings,
)
from db import get_db, ping_db
from extractor import ExtractorError, extract_medical_record, is_local_endpoint, probe_llm_status
from knowledge import KnowledgeBase
from safety_engine import check_prescription as run_prescription_check
from schemas import (
    ExtractRequest,
    ExtractedMedicalRecord,
    HealthResponse,
    LLMConfigUpdateRequest,
    LLMConfigUpdateResponse,
    LLMStatusResponse,
    OverrideLogRequest,
    OverrideLogResponse,
    PrescriptionCheckRequest,
    PrescriptionCheckResponse,
    TemplateSummary,
    Utterance,
)
from template_engine import (
    get_seed_template,
    get_template_from_db,
    list_seed_templates,
    list_templates_from_db,
)

logger = logging.getLogger("clinguard")

# In-memory demo doctor sessions (replace with hospital IAM/OIDC in production).
_DOCTOR_SESSIONS_LOCK = threading.Lock()
_DOCTOR_SESSIONS: Dict[str, Dict[str, str]] = {}


def _issue_doctor_session(doctor_id: str) -> tuple[str, Dict[str, str]]:
    doctor = {"id": doctor_id, "name": "Bác sĩ demo", "role": "Bác sĩ"}
    token = secrets.token_urlsafe(32)
    with _DOCTOR_SESSIONS_LOCK:
        _DOCTOR_SESSIONS[token] = doctor
    return token, doctor


def _extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def require_doctor_session(authorization: Optional[str] = Header(default=None)) -> Dict[str, str]:
    token = _extract_bearer_token(authorization)
    if not token:
        raise HTTPException(
            status_code=401,
            detail="Yêu cầu phiên đăng nhập bác sĩ hợp lệ để thực hiện thao tác này.",
        )
    with _DOCTOR_SESSIONS_LOCK:
        doctor = _DOCTOR_SESSIONS.get(token)
    if doctor is None:
        raise HTTPException(
            status_code=401,
            detail="Phiên đăng nhập bác sĩ không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại.",
        )
    return doctor

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Offline clinical documentation & deterministic medication safety guardrail.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Knowledge / template loading with explicit offline-demo fallback
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _seed_knowledge() -> KnowledgeBase:
    return KnowledgeBase.from_seed()


def _safe_rollback(db: Session) -> None:
    try:
        db.rollback()
    except Exception:  # pragma: no cover - defensive
        pass


def get_knowledge(db: Session = Depends(get_db)) -> KnowledgeBase:
    """Load static knowledge from PostgreSQL schema ``knowledge``.

    If PostgreSQL is unreachable or the schema has not been seeded yet, the
    identical in-memory seed dataset is used (unless ALLOW_SEED_FALLBACK=false).
    """
    try:
        kb = KnowledgeBase.from_db(db)
        if kb.drugs:
            return kb
        if not settings.allow_seed_fallback:
            raise HTTPException(
                status_code=503,
                detail="Schema 'knowledge' chưa được nạp dữ liệu. Chạy: python data/seed_drugs.py",
            )
        logger.warning("Schema knowledge trống — dùng dữ liệu seed trong bộ nhớ.")
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        _safe_rollback(db)
        if not settings.allow_seed_fallback:
            raise HTTPException(
                status_code=503,
                detail="Không kết nối được PostgreSQL cho schema 'knowledge'.",
            ) from exc
        logger.warning("PostgreSQL không khả dụng (%s) — dùng dữ liệu seed trong bộ nhớ.", exc.__class__.__name__)
    return _seed_knowledge()


def _list_templates(db: Session) -> List[TemplateSummary]:
    try:
        rows = list_templates_from_db(db)
        if rows:
            return rows
        if not settings.allow_seed_fallback:
            raise HTTPException(
                status_code=503,
                detail="Bảng knowledge.medical_record_templates chưa có dữ liệu. Chạy: python data/seed_drugs.py",
            )
        logger.warning("Bảng medical_record_templates trống — dùng 29 mẫu seed trong bộ nhớ.")
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        _safe_rollback(db)
        if not settings.allow_seed_fallback:
            raise HTTPException(status_code=503, detail="Không kết nối được PostgreSQL.") from exc
        logger.warning("PostgreSQL không khả dụng (%s) — dùng mẫu bệnh án seed.", exc.__class__.__name__)
    return list_seed_templates()


def _resolve_template(db: Session, template_id: str) -> Optional[TemplateSummary]:
    try:
        found = get_template_from_db(db, template_id)
        if found is not None:
            return found
        existing = list_templates_from_db(db, include_inactive=True)
        if existing:
            return None  # DB is seeded; the id genuinely does not exist
    except SQLAlchemyError as exc:
        _safe_rollback(db)
        if not settings.allow_seed_fallback:
            raise HTTPException(status_code=503, detail="Không kết nối được PostgreSQL.") from exc
        logger.warning("PostgreSQL không khả dụng (%s) — tra mẫu bệnh án từ seed.", exc.__class__.__name__)
    if not settings.allow_seed_fallback:
        raise HTTPException(status_code=503, detail="Không có dữ liệu mẫu bệnh án.")
    return get_seed_template(template_id)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/health", response_model=HealthResponse)
def health():
    """Backend + PostgreSQL availability (offline posture)."""
    if ping_db():
        return HealthResponse(status="ok", mode="offline", db="postgresql")
    return JSONResponse(
        status_code=503,
        content={"status": "degraded", "mode": "offline", "db": "unavailable"},
    )


@app.get("/api/llm/status", response_model=LLMStatusResponse)
def llm_status(
    url: Optional[str] = None,
    authorization: Optional[str] = Header(default=None),
):
    """Probe ``<active_base_url>/models`` with a short timeout (never exposes API keys)."""
    candidate: Optional[str] = None
    if url is not None and url.strip():
        require_doctor_session(authorization)
        try:
            candidate = normalize_llm_base_url(url)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return probe_llm_status(base_url=candidate, timeout_seconds=4.0)


@app.put("/api/llm/config", response_model=LLMConfigUpdateResponse)
def update_llm_config(
    payload: LLMConfigUpdateRequest,
    doctor: Dict[str, str] = Depends(require_doctor_session),
):
    """Update or reset the runtime LLM base URL without recreating the backend container."""
    default_url = get_default_llm_base_url(settings)
    if payload.reset:
        reset_url = reset_runtime_llm_base_url(current_settings=settings)
        return LLMConfigUpdateResponse(
            status="reset",
            base_url=reset_url,
            source="env",
            default_base_url=default_url,
            message="Đã khôi phục link LLM mặc định theo cấu hình .env.",
        )

    if not payload.base_url or not payload.base_url.strip():
        raise HTTPException(status_code=422, detail="Vui lòng nhập link LLM hợp lệ (http:// hoặc https://).")

    try:
        normalized = normalize_llm_base_url(payload.base_url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if not settings.allow_remote_llm and not is_local_endpoint(normalized):
        raise HTTPException(
            status_code=400,
            detail=(
                "Backend đang bật chế độ nội bộ (ALLOW_REMOTE_LLM=false), không thể áp dụng URL bên ngoài. "
                "Đặt ALLOW_REMOTE_LLM=true trong .env nếu muốn dùng Colab Tunnel."
            ),
        )

    set_runtime_llm_base_url(normalized, updated_by=doctor["id"], current_settings=settings)
    return LLMConfigUpdateResponse(
        status="updated",
        base_url=normalized,
        source="runtime",
        default_base_url=default_url,
        message="Đã áp dụng link LLM mới ngay lập tức.",
    )


@app.delete("/api/llm/config", response_model=LLMConfigUpdateResponse)
def reset_llm_config(doctor: Dict[str, str] = Depends(require_doctor_session)):
    """Reset the runtime LLM base URL back to ``.env`` default."""
    _ = doctor
    default_url = reset_runtime_llm_base_url(current_settings=settings)
    return LLMConfigUpdateResponse(
        status="reset",
        base_url=default_url,
        source="env",
        default_base_url=default_url,
        message="Đã khôi phục link LLM mặc định theo cấu hình .env.",
    )


@app.get("/api/templates", response_model=List[TemplateSummary])
def get_templates(db: Session = Depends(get_db)):
    """List the 29 Ministry-of-Health standard medical record templates."""
    return _list_templates(db)


@app.post("/api/transcribe", response_model=List[Utterance])
async def transcribe(file: UploadFile = File(...)):
    """Run local PhoWhisper/CTranslate2 ASR on an uploaded .wav file."""
    filename = (file.filename or "").lower()
    if not filename.endswith(".wav"):
        raise HTTPException(status_code=400, detail="Chỉ hỗ trợ tệp âm thanh .wav (PCM 16 kHz mono).")

    max_bytes = settings.max_audio_mb * 1024 * 1024
    content = await file.read(max_bytes + 1)
    if not content:
        raise HTTPException(status_code=400, detail="Tệp âm thanh rỗng.")
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Tệp âm thanh vượt quá {settings.max_audio_mb} MB.")
    if len(content) < 12 or content[:4] != b"RIFF" or content[8:12] != b"WAVE":
        raise HTTPException(status_code=400, detail="Tệp không phải định dạng WAV hợp lệ (thiếu header RIFF/WAVE).")

    try:
        return await run_in_threadpool(asr.transcribe_wav_bytes, content)
    except asr.ASRError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/extract", response_model=ExtractedMedicalRecord)
def extract(request: ExtractRequest, db: Session = Depends(get_db)):
    """Extract a grounded medical record for the selected MoH template.

    The local LLM output is validated against the strict contract, template
    identity is forced from the database, and every quote is substring-verified
    against the original transcript (``verify_quotes``).
    """
    if not request.utterances:
        raise HTTPException(status_code=422, detail="Hội thoại rỗng — không có nội dung để trích xuất.")
    template = _resolve_template(db, request.template_id)
    if template is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy mẫu bệnh án '{request.template_id}'.")
    if not template.is_active:
        raise HTTPException(status_code=400, detail=f"Mẫu bệnh án '{request.template_id}' đã ngừng sử dụng.")
    try:
        return extract_medical_record(request, template)
    except ExtractorError as exc:
        return JSONResponse(
            status_code=502,
            content={"detail": str(exc), "error_code": getattr(exc, "error_code", "LLM_ERROR")},
        )


@app.post("/api/check-prescription", response_model=PrescriptionCheckResponse)
def check_prescription(
    request: PrescriptionCheckRequest,
    kb: KnowledgeBase = Depends(get_knowledge),
):
    """Compute Cockcroft-Gault CrCl and run the 5 deterministic guardrail rules."""
    return run_prescription_check(request, kb)


@app.post("/api/override-log", response_model=OverrideLogResponse)
def override_log(request: OverrideLogRequest, db: Session = Depends(get_db)):
    """Validate the doctor's override justification and append it to the audit chain."""
    try:
        audit_log.validate_override_request(request)
    except audit_log.OverrideValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        entry = audit_log.record_override(db, request)
    except audit_log.OverrideValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        _safe_rollback(db)
        logger.exception("Không ghi được audit log")
        raise HTTPException(
            status_code=503,
            detail="Không ghi được nhật ký kiểm toán vào PostgreSQL. Không thể ghi đè cảnh báo lúc này.",
        ) from exc
    return OverrideLogResponse(status="logged", entry_hash=entry.entry_hash)


def _iso(value):
    return value.isoformat() if value is not None else None


@app.get("/api/patients")
def list_patients(db: Session = Depends(get_db)):
    rows = db.scalars(select(Patient).order_by(Patient.created_at.desc())).all()
    return [
        {
            "id": row.id,
            "name": row.name,
            "dob": row.dob,
            "sex": row.sex,
            "phone": row.phone,
            "allergies": row.allergies,
            "status": row.status,
            "created_at": _iso(row.created_at),
        }
        for row in rows
    ]


@app.post("/api/patients")
def create_patient(payload: dict = Body(...), db: Session = Depends(get_db)):
    patient_id = str(payload.get("id") or "").strip()
    name = str(payload.get("name") or "").strip()
    if not patient_id or not name:
        raise HTTPException(status_code=422, detail="id và name là bắt buộc.")
    if db.get(Patient, patient_id):
        raise HTTPException(status_code=409, detail="Bệnh nhân đã tồn tại.")
    row = Patient(
        id=patient_id,
        name=name,
        dob=payload.get("dob"),
        sex=payload.get("sex"),
        phone=payload.get("phone"),
        allergies=payload.get("allergies") or [],
        status=payload.get("status") or "Đang theo dõi",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "name": row.name, "status": row.status}


@app.get("/api/records")
def list_records(db: Session = Depends(get_db)):
    rows = db.scalars(select(ClinicalRecord).order_by(ClinicalRecord.created_at.desc())).all()
    return [
        {
            "id": row.id,
            "patient_id": row.patient_id,
            "template_id": row.template_id,
            "status": row.status,
            "data": row.data_json,
            "created_at": _iso(row.created_at),
        }
        for row in rows
    ]


@app.post("/api/records")
def create_record(payload: dict = Body(...), db: Session = Depends(get_db)):
    record_id = str(payload.get("id") or "").strip()
    patient_id = str(payload.get("patient_id") or "").strip()
    template_id = str(payload.get("template_id") or "").strip()
    if not record_id or not patient_id or not template_id:
        raise HTTPException(status_code=422, detail="id, patient_id và template_id là bắt buộc.")
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy bệnh nhân.")
    row = ClinicalRecord(
        id=record_id,
        patient_id=patient_id,
        template_id=template_id,
        status=payload.get("status") or "Nháp",
        data_json=payload.get("data") or {},
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": row.status}


@app.get("/api/prescriptions")
def list_prescriptions(db: Session = Depends(get_db)):
    rows = db.scalars(select(Prescription).order_by(Prescription.created_at.desc())).all()
    return [
        {
            "id": row.id,
            "patient_id": row.patient_id,
            "record_id": row.record_id,
            "status": row.status,
            "data": row.data_json,
            "created_at": _iso(row.created_at),
        }
        for row in rows
    ]


@app.post("/api/prescriptions")
def create_prescription(payload: dict = Body(...), db: Session = Depends(get_db)):
    prescription_id = str(payload.get("id") or "").strip()
    patient_id = str(payload.get("patient_id") or "").strip()
    if not prescription_id or not patient_id:
        raise HTTPException(status_code=422, detail="id và patient_id là bắt buộc.")
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy bệnh nhân.")
    row = Prescription(
        id=prescription_id,
        patient_id=patient_id,
        record_id=payload.get("record_id"),
        status=payload.get("status") or "Chờ rà soát",
        data_json=payload.get("data") or {},
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": row.status}


@app.patch("/api/records/{record_id}/status")
def update_record_status(record_id: str, payload: dict = Body(...), db: Session = Depends(get_db)):
    row = db.get(ClinicalRecord, record_id)
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy bệnh án.")
    if payload.get("status") != "Đã duyệt":
        raise HTTPException(status_code=422, detail="Trạng thái bệnh án không hợp lệ.")
    if row.status not in ("Nháp", "Đã duyệt"):
        raise HTTPException(status_code=409, detail="Không thể duyệt bệnh án ở trạng thái hiện tại.")
    row.status = "Đã duyệt"
    db.commit()
    return {"id": row.id, "status": row.status}


@app.patch("/api/prescriptions/{prescription_id}/status")
def update_prescription_status(prescription_id: str, payload: dict = Body(...), db: Session = Depends(get_db)):
    row = db.get(Prescription, prescription_id)
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn thuốc.")
    if payload.get("status") != "Đã rà soát":
        raise HTTPException(status_code=422, detail="Trạng thái đơn thuốc không hợp lệ.")
    if row.status not in ("Chờ rà soát", "Đã rà soát"):
        raise HTTPException(status_code=409, detail="Không thể rà soát đơn ở trạng thái hiện tại.")
    row.status = "Đã rà soát"
    db.commit()
    return {"id": row.id, "status": row.status}


@app.get("/api/audit")
def list_audit(db: Session = Depends(get_db), limit: int = 100):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(max(1, min(limit, 500)))).all()
    return [
        {
            "id": row.id,
            "timestamp": _iso(row.timestamp_iso),
            "session_id": row.session_id,
            "doctor_id": row.doctor_id,
            "alert_id": row.alert_id,
            "severity": row.severity,
            "reason_code": row.reason_code,
            "justification_text": row.justification_text,
            "time_to_dismiss_ms": row.time_to_dismiss_ms,
            "entry_hash": row.entry_hash,
        }
        for row in rows
    ]


@app.post("/api/auth/demo-login")
def demo_login(payload: dict = Body(...)):
    """Demo-only local identity; production must integrate hospital IAM."""
    doctor_id = str(payload.get("doctor_id") or "BS_001").strip() or "BS_001"
    token, doctor = _issue_doctor_session(doctor_id)
    return {"status": "ok", "token": token, "doctor": doctor}


@app.post("/api/auth/logout")
def demo_logout(authorization: Optional[str] = Header(default=None)):
    """Revoke the current demo doctor session token if present."""
    token = _extract_bearer_token(authorization)
    if token:
        with _DOCTOR_SESSIONS_LOCK:
            _DOCTOR_SESSIONS.pop(token, None)
    return {"status": "ok"}


@app.get("/api/queue")
def list_queue(db: Session = Depends(get_db)):
    rows = db.scalars(select(QueueTicket).order_by(QueueTicket.created_at.desc())).all()
    return [
        {
            "id": row.id,
            "patient_id": row.patient_id,
            "department": row.department,
            "priority": row.priority,
            "status": row.status,
            "room": row.room,
            "created_at": _iso(row.created_at),
        }
        for row in rows
    ]


@app.post("/api/queue")
def create_queue_ticket(payload: dict = Body(...), db: Session = Depends(get_db)):
    ticket_id = str(payload.get("id") or "").strip()
    patient_id = str(payload.get("patient_id") or "").strip()
    if not ticket_id or not patient_id or not db.get(Patient, patient_id):
        raise HTTPException(status_code=422, detail="id phiếu và patient_id hợp lệ là bắt buộc.")
    row = QueueTicket(
        id=ticket_id,
        patient_id=patient_id,
        department=str(payload.get("department") or "Khoa Khám bệnh"),
        priority=str(payload.get("priority") or "Thường"),
        status=str(payload.get("status") or "Chờ khám"),
        room=payload.get("room"),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": row.status}


@app.get("/api/patients/{patient_id}")
def get_patient(patient_id: str, db: Session = Depends(get_db)):
    row = db.get(Patient, patient_id)
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy bệnh nhân.")
    records = db.scalars(select(ClinicalRecord).where(ClinicalRecord.patient_id == patient_id)).all()
    prescriptions = db.scalars(select(Prescription).where(Prescription.patient_id == patient_id)).all()
    return {
        "id": row.id,
        "name": row.name,
        "dob": row.dob,
        "sex": row.sex,
        "phone": row.phone,
        "allergies": row.allergies,
        "status": row.status,
        "records": [{"id": r.id, "template_id": r.template_id, "status": r.status} for r in records],
        "prescriptions": [{"id": p.id, "status": p.status} for p in prescriptions],
    }


@app.delete("/api/patients/{patient_id}")
def delete_patient(patient_id: str, db: Session = Depends(get_db)):
    row = db.get(Patient, patient_id)
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy bệnh nhân.")
    db.query(Prescription).filter(Prescription.patient_id == patient_id).delete()
    db.query(ClinicalRecord).filter(ClinicalRecord.patient_id == patient_id).delete()
    db.query(QueueTicket).filter(QueueTicket.patient_id == patient_id).delete()
    db.delete(row)
    db.commit()
    return {"status": "deleted", "id": patient_id}


@app.delete("/api/records/{record_id}")
def delete_record(record_id: str, db: Session = Depends(get_db)):
    row = db.get(ClinicalRecord, record_id)
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy bệnh án.")
    db.query(Prescription).filter(Prescription.record_id == record_id).update(
        {Prescription.record_id: None},
        synchronize_session=False,
    )
    db.delete(row)
    db.commit()
    return {"status": "deleted", "id": record_id}


@app.delete("/api/prescriptions/{prescription_id}")
def delete_prescription(prescription_id: str, db: Session = Depends(get_db)):
    row = db.get(Prescription, prescription_id)
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn thuốc.")
    db.delete(row)
    db.commit()
    return {"status": "deleted", "id": prescription_id}


@app.get("/api/guidelines/search")
def search_guidelines(q: str = "", db: Session = Depends(get_db)):
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data" / "guidelines"
    query = q.strip().lower()
    results = []
    if root.exists():
        for path in root.glob("*.md"):
            text = path.read_text(encoding="utf-8", errors="ignore")
            if query and query not in text.lower():
                continue
            excerpt = text[:500].strip()
            results.append({"title": path.name, "excerpt": excerpt})
    return results
