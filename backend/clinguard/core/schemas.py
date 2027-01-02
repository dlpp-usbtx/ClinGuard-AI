"""Pydantic v2 API contracts for ClinGuard AI (strict typing)."""
from __future__ import annotations

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class Utterance(BaseModel):
    utterance_id: str          # VD: "utt_01"
    speaker: Optional[Literal["BS", "BN"]] = None  # Chỉ có giá trị sau khi được xác nhận
    speaker_id: Optional[str] = None  # Định danh giọng trung tính từ diarization, nếu có
    speaker_suggestion: Optional[Literal["BS", "BN"]] = None  # Gợi ý chưa được xác nhận
    start_time: float          # giây
    end_time: float            # giây
    text: str


class GroundedEntity(BaseModel):
    value: str                 # Tên thực thể chuẩn hóa ngắn gọn
    quote: str                 # Trích nguyên văn từ transcript
    utterance_id: str
    verified: bool = False     # Do hàm verify_quotes() gán, không tin tưởng LLM


class PatientDemographics(BaseModel):
    age: Optional[int] = None
    sex: Optional[Literal["M", "F"]] = None
    weight_kg: Optional[float] = None
    serum_creatinine_mg_dl: Optional[float] = None


class ExtractRequest(BaseModel):
    template_id: str  # Bắt buộc chỉ định mã mẫu chuẩn Bộ Y tế (VD: "BA_01_NOI_KHOA", "BA_02_NHI_KHOA")
    utterances: List[Utterance]


class ExtractedMedicalRecord(BaseModel):
    template_id: str
    template_name: str                       # VD: "Bệnh án Nội khoa"
    demographics: PatientDemographics        # Phần I: Hành chính
    chief_complaint: Optional[GroundedEntity] = None      # Lý do vào viện
    history_of_present_illness: Optional[GroundedEntity] = None  # Quá trình bệnh lý
    past_medical_history: List[GroundedEntity] = Field(default_factory=list)  # Tiền sử bản thân/gia đình
    allergies: List[GroundedEntity] = Field(default_factory=list)             # Tiền sử dị ứng
    current_meds: List[GroundedEntity] = Field(default_factory=list)          # Thuốc đang dùng
    clinical_examination: List[GroundedEntity] = Field(default_factory=list)  # Khám bệnh (Toàn thân & Các cơ quan)
    suggested_icd10: List[str] = Field(default_factory=list)                  # Chẩn đoán sơ bộ/phân biệt (ICD-10)
    specialty_fields: Dict[str, Optional[GroundedEntity]] = Field(default_factory=dict)  # Các mục riêng theo đúng mẫu Bộ Y tế


class ExtractedSectionRecord(BaseModel):
    template_id: str
    template_name: str
    fields: Dict[str, GroundedEntity | List[GroundedEntity]] = Field(default_factory=dict)


class DrugOrderItem(BaseModel):
    brand_name: str            # VD: "Augmentin 625mg"
    generic_name: str          # VD: "Amoxicillin"
    dose_mg_per_day: float = Field(gt=0)
    frequency_per_day: int = Field(default=2, ge=1, le=24)


class SafetyAlert(BaseModel):
    alert_id: str
    severity: Literal["INFO", "WARNING", "CRITICAL"]  # Cấp 1 (Xanh), Cấp 2 (Vàng), Cấp 3 (Đỏ)
    rule_type: Literal["CROSS_ALLERGY", "DDI", "RENAL_DOSE", "WEIGHT_DOSE", "DUPLICATE_INGREDIENT"]
    drug_involved: List[str]
    message: str
    evidence_quote: Optional[str] = None
    recommendation: Optional[str] = None


class PrescriptionCheckRequest(BaseModel):
    demographics: PatientDemographics
    allergies: List[GroundedEntity]
    current_meds: List[GroundedEntity]
    orders: List[DrugOrderItem]


class PrescriptionCheckResponse(BaseModel):
    crcl_ml_min: Optional[float] = None
    alerts: List[SafetyAlert]
    review_notes: List[str] = Field(default_factory=list)
    can_print_directly: bool   # False nếu có ít nhất 1 alert CRITICAL


class OverrideLogRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=120)
    doctor_id: str = Field(min_length=1, max_length=120)
    alert_id: str = Field(min_length=1, max_length=120)
    severity: Literal["WARNING", "CRITICAL"]
    reason_code: str           # VD: "BENEFIT_OUTWEIGHS_RISK", "PREVIOUSLY_TOLERATED"
    justification_text: str    # Bắt buộc >= 15 ký tự đối với CRITICAL
    time_to_dismiss_ms: int = Field(ge=0)  # Phát hiện bấm bỏ qua quá nhanh (< 500ms)


class OverrideLogResponse(BaseModel):
    status: Literal["logged"] = "logged"
    entry_hash: str


# ---------------------------------------------------------------------------
# Supporting contracts (templates, health)
# ---------------------------------------------------------------------------
class AddOnFieldDef(BaseModel):
    key: str
    label: str
    hint: Optional[str] = None


class FormOption(BaseModel):
    value: str
    label: str


class FormFieldDef(BaseModel):
    key: str
    label: str
    kind: Literal["text", "textarea", "number", "integer", "select", "date", "datetime-local", "list", "calculated"]
    extract: bool = False
    options: List[FormOption] = Field(default_factory=list)


class FormSectionDef(BaseModel):
    key: str
    label: str
    default_open: bool = False
    fields: List[FormFieldDef]


class TemplateSummary(BaseModel):
    template_id: str
    name: str
    specialty: str
    sections: List[str] = Field(default_factory=list)
    add_on_fields: List[AddOnFieldDef] = Field(default_factory=list)
    is_active: bool = True
    official_code: Optional[str] = None
    source_code: Optional[str] = None
    source_file: Optional[str] = None
    source: Optional[str] = None
    form_sections: List[FormSectionDef] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    mode: str
    db: str
