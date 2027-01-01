# ClinGuard AI — System Architecture & Implementation Specification

> **Role for AI Coding Agent:** Bạn là Senior Full-Stack & AI Systems Engineer. Hãy tuân thủ nghiêm ngặt kiến trúc **Neuro-Symbolic**, nguyên tắc **Zero-Data-Egress (Offline / On-premise)**, **Tech Stack bắt buộc** và các **Ràng buộc an toàn y khoa (Safety Invariants)** dưới đây khi sinh code cho dự án này.

---

## 1. Tổng quan, Tech Stack & Nguyên tắc cốt lõi (Core Invariants)

**ClinGuard AI** là ứng dụng Desktop độc lập (Offline / On-premise LAN) hỗ trợ bác sĩ:
1. Ghi nhận hội thoại khám bệnh → tự động điền trực tiếp vào đúng mẫu bệnh án chuẩn của Bộ Y tế (trong 29 mẫu chuyên khoa) có **neo bằng chứng nguyên văn (Provenance Tracking)**.
2. Kiểm tra an toàn toa thuốc theo thời gian thực bằng **Deterministic Rules** (không dùng LLM để làm toán hay suy diễn liều lượng).
3. Lưu vết kiểm toán bất biến (**Immutable Audit Trail**) mọi cảnh báo và thao tác ghi đè (*Override*) của bác sĩ.

### Tech Stack bắt buộc
- **Backend:** Python (3.10+) + **FastAPI** + Pydantic v2 + SQLAlchemy / `psycopg`
- **Frontend:** **HTML, CSS, React** (Vite + Axios gọi API nội bộ `http://localhost:8000`)
- **Database:** **PostgreSQL** (chạy cục bộ/On-premise qua Docker Compose hoặc dịch vụ nội bộ, tách 2 schema: `knowledge` cho tri thức tĩnh và `audit` cho nhật ký kiểm toán)
- **AI / Local Models:** PhoWhisper qua `faster-whisper`/CTranslate2 (ASR cục bộ), MedGemma-4B GGUF 4-bit qua llama.cpp

### Bắt buộc tuân thủ (Hard Constraints)
- **KHÔNG** gọi API đám mây bên thứ ba (OpenAI, Gemini, Anthropic, v.v.) cho dữ liệu bệnh nhân.
- **KHÔNG** dùng LLM để tính toán chỉ số sinh lý ($CrCl$, liều `mg/kg`, liều tối đa/ngày) hoặc kiểm tra tương tác thuốc. Mọi logic định lượng bắt buộc viết bằng **Python thuần + Unit Test**.
- **KHÔNG** giữ lại thực thể y khoa nào từ LLM nếu trường `quote` không vượt qua bước kiểm tra chuỗi con (`substring verification`) trên transcript gốc.
- **KHÔNG** khóa chết quyền kê đơn của bác sĩ; mọi cảnh báo Đỏ (Cấp 3) đều cho phép ghi đè nếu có **lý do chuyên môn + xác nhận lần 2** và phải ghi vào bảng Audit Log chỉ-thêm (`append-only`).

---

## 2. Cấu trúc thư mục dự án (Repository Layout)

```text
clinguard-ai/
├── CLINGURAD_SPEC.md           # File đặc tả này
├── docker-compose.yml          # Chạy PostgreSQL nội bộ (On-premise) + Backend
├── data/
│   ├── seed_drugs.py           # Script nạp 10 thuốc phổ biến, DDI, dị ứng chéo vào PostgreSQL
│   └── guidelines/             # Tài liệu phác đồ Bộ Y tế cho Local RAG
├── backend/
│   ├── requirements.txt        # fastapi, uvicorn, pydantic, sqlalchemy, psycopg2-binary, faster-whisper
│   ├── main.py                 # FastAPI entrypoint & CORS cho React Desktop Client
│   ├── config.py               # DATABASE_URL (PostgreSQL), đường dẫn local model, ngưỡng an toàn
│   ├── schemas.py              # Pydantic v2 schemas (Strict typing)
│   ├── db.py                   # Kết nối PostgreSQL (SQLAlchemy Engine & SessionLocal)
│   ├── models.py               # ORM models cho schema `knowledge` và `audit`
│   ├── asr.py                  # faster-whisper + VAD utterances and timestamps
│   ├── speaker_diarization.py  # Optional local WeSpeaker ONNX speaker identities
│   ├── extractor.py            # MedGemma-4B qua llama.cpp + verify_quotes()
│   ├── clinical_calc.py        # Tính CrCl (Cockcroft-Gault), liều mg/kg
│   ├── safety_engine.py        # Guardrail 3 cấp (Dị ứng chéo, DDI, Trùng hoạt chất, Quá liều)
│   └── audit_log.py            # Append-only PostgreSQL + hash-chaining (SHA-256)
├── tests/
│   ├── fixtures/dialogues/     # Fixture hội thoại chỉ dùng trong kiểm thử
│   ├── test_clinical_calc.py   # Pytest cho công thức y khoa
│   ├── test_safety_engine.py   # Pytest cho 3 ca: Nhi, Suy thận, Dị ứng Penicillin
│   └── test_verify_quotes.py   # Pytest chống bịa đặt bằng chứng
└── frontend/                   # Desktop App UI (HTML, CSS, React + Vite)
    ├── index.html
    ├── package.json
    └── src/
        ├── styles/             # CSS thuần / CSS Modules (hoặc Tailwind nếu cấu hình thêm)
        │   └── main.css
        ├── api/client.js       # Axios trỏ về http://localhost:8000
        ├── components/
        │   ├── AudioPanel.jsx          # Ghi âm & phát lại đoạn âm thanh theo timestamp
        │   ├── MedicalRecordForm.jsx   # Hiển thị & điền đúng mẫu bệnh án chuẩn Bộ Y tế + highlight bằng chứng gốc
        │   ├── TemplateSelector.jsx    # Chọn mẫu trong 29 mẫu bệnh án Bộ Y tế (Nội, Nhi, Ngoại, TMH...)
        │   ├── PrescriptionForm.jsx    # Nhập thuốc & gọi /api/check-prescription real-time
        │   └── AlertModal.jsx          # Modal phân tầng ma sát (Cấp 1/2/3) & form Override
        ├── App.jsx
        └── main.jsx
```

---

## 3. Data Schemas (Pydantic Contracts — `backend/schemas.py`)

Agent cần định nghĩa chính xác các schema sau:

```python
from typing import List, Optional, Literal
from pydantic import BaseModel, Field

class Utterance(BaseModel):
    utterance_id: str          # VD: "utt_01"
    speaker: Optional[Literal["BS", "BN"]] = None
    speaker_id: Optional[str] = None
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
    specialty_fields: dict[str, Optional[GroundedEntity]] = Field(default_factory=dict)  # Các mục riêng theo đúng mẫu Bộ Y tế

class DrugOrderItem(BaseModel):
    brand_name: str            # VD: "Augmentin 625mg"
    generic_name: str          # VD: "Amoxicillin"
    dose_mg_per_day: float
    frequency_per_day: int = 2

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
    can_print_directly: bool   # False nếu có ít nhất 1 alert CRITICAL

class OverrideLogRequest(BaseModel):
    session_id: str
    doctor_id: str
    alert_id: str
    severity: Literal["WARNING", "CRITICAL"]
    reason_code: str           # VD: "BENEFIT_OUTWEIGHS_RISK", "PREVIOUSLY_TOLERATED"
    justification_text: str    # Bắt buộc >= 15 ký tự đối với CRITICAL
    time_to_dismiss_ms: int    # Phát hiện bấm bỏ qua quá nhanh (< 500ms)
```

---

## 4. Đặc tả Database PostgreSQL (`backend/models.py`)

Sử dụng 1 instance **PostgreSQL** nội bộ (On-premise) chia làm 2 schema rõ ràng để phân quyền bảo mật:

### Schema `knowledge` (Tri thức y khoa tĩnh — User ứng dụng chỉ có quyền `SELECT` lúc runtime)
- **`knowledge.drugs`**: `generic_name` (PK, VARCHAR), `allergy_class` (VARCHAR), `pediatric_mg_kg_day` (FLOAT), `max_adult_mg_day` (FLOAT), `renal_crcl_threshold` (FLOAT), `renal_adjust_note` (TEXT).
- **`knowledge.drug_brands`**: `brand_name` (PK, VARCHAR), `generic_name` (FK → `knowledge.drugs.generic_name`).
- **`knowledge.drug_interactions`**: `id` (SERIAL PK), `drug_a` (VARCHAR), `drug_b` (VARCHAR), `severity` (`INFO` | `WARNING` | `CRITICAL`), `description` (TEXT), `recommendation` (TEXT).
- **`knowledge.cross_allergies`**: `id` (SERIAL PK), `patient_allergy_term` (VARCHAR), `blocked_class` (VARCHAR), `severity` (VARCHAR).
- **`knowledge.medical_record_templates`**: `template_id` (PK, VARCHAR, VD: `BA_NOI_KHOA`, `BA_NHI_KHOA`), `name` (VARCHAR), `specialty` (VARCHAR), `schema_json` (JSONB — định nghĩa danh sách `sections` và các trường đặc thù `add_on_fields` theo chuẩn 29 mẫu bệnh án Bộ Y tế), `is_active` (BOOLEAN, default `true`).

### Schema `audit` (Chỉ ghi thêm — User ứng dụng chỉ có quyền `INSERT` và `SELECT`, cấm `UPDATE`/`DELETE`)
- **`audit.audit_logs`**: `id` (SERIAL PK), `timestamp_iso` (TIMESTAMPTZ), `session_id` (VARCHAR), `doctor_id` (VARCHAR), `alert_id` (VARCHAR), `severity` (VARCHAR), `reason_code` (VARCHAR), `justification_text` (TEXT), `time_to_dismiss_ms` (INTEGER), `payload_snapshot_json` (JSONB), `prev_hash` (VARCHAR(64)), `entry_hash` (VARCHAR(64)).

### Schema `clinical` (Workflow ứng dụng)
- **`clinical.patients`**: danh bạ bệnh nhân tối thiểu (mã, họ tên, DOB, giới tính, điện thoại, dị ứng, trạng thái).
- **`clinical.medical_records`**: liên kết bệnh nhân/mẫu bệnh án, trạng thái và payload record JSON.
- **`clinical.prescriptions`**: liên kết bệnh nhân/bệnh án, trạng thái và payload đơn thuốc/kết quả rà soát JSON.

---

## 5. Đặc tả Logic Lõi (Core Algorithms)

### 5.1. Kiểm tra bằng chứng (`backend/extractor.py`)
- Hàm `verify_quotes(record: ExtractedMedicalRecord, utterances: List[Utterance]) -> ExtractedMedicalRecord`:
  - Chuẩn hóa chữ thường, bỏ khoảng trắng thừa của `quote` và `utterance.text`.
  - Đối chiếu theo `utterance_id` cho **toàn bộ các mục lõi** (lý do vào viện, bệnh sử, tiền sử, dị ứng, khám lâm sàng) và **các trường đặc thù** trong `specialty_fields`.
  - Nếu `quote` là chuỗi con của `utterance.text`, đặt `verified = True`; ngược lại đặt `verified = False` (hiển thị viền cảnh báo trên UI React).

### 5.2. Công cụ tính toán lâm sàng (`backend/clinical_calc.py`)
- **`calculate_crcl(age, weight_kg, sex, scr_mg_dl)`** (Cockcroft-Gault):
  $$CrCl = \frac{(140 - \text{age}) \times \text{weight\_kg}}{72 \times \text{scr\_mg\_dl}} \times (0.85 \text{ nếu sex == 'F'})$$
  Trả về `None` nếu thiếu bất kỳ tham số nào (tuyệt đối không tự điền giá trị mặc định).
- **`calculate_weight_dose(weight_kg, mg_per_kg_day)`**: Trả về tổng liều khuyến cáo/ngày (làm tròn 1 chữ số thập phân).

### 5.3. Bộ kiểm tra an toàn 3 cấp (`backend/safety_engine.py`)
Chạy 5 luật độc lập theo thứ tự:
1. **`CROSS_ALLERGY` (`CRITICAL`)**: Kiểm tra `allergy_class` của thuốc kê có nằm trong danh sách cấm từ `allergies` của bệnh nhân không.
2. **`DUPLICATE_INGREDIENT` (`CRITICAL`)**: Gom nhóm theo `generic_name` (tra qua `knowledge.drug_brands` nếu cần); nếu ≥ 2 thuốc trùng hoạt chất thì cảnh báo đỏ.
3. **`DDI` (`CRITICAL` / `WARNING` / `INFO`)**: Tra cặp đôi giữa các thuốc trong `orders` và `current_meds`.
4. **`RENAL_DOSE` (`WARNING` / `CRITICAL`)**: Nếu `crcl_ml_min < renal_crcl_threshold`, cảnh báo chỉnh liều kèm `renal_adjust_note`.
5. **`WEIGHT_DOSE` (`WARNING`)**: Nếu `age < 18` và có `weight_kg`, so sánh `dose_mg_per_day` với `pediatric_mg_kg_day * weight_kg` (cho phép sai số ±15%).

### 5.4. Cơ chế Ánh xạ Mẫu Chuẩn Bộ Y tế (`backend/template_engine.py`)
- **Nguyên lý:** Không dùng mẫu SOAP tự do. Hệ thống bám sát **cấu trúc 29 mẫu bệnh án chuẩn của Bộ Y tế** thông qua kiến trúc **1 Lõi Chung (các phần dùng chung như Hành chính, Lý do vào viện, Bệnh sử, Tiền sử, Chẩn đoán ICD-10) + Các Mục Đặc Thù (Add-on theo từng chuyên khoa)**.
- **Luồng thực thi:**
  1. Truy vấn `knowledge.medical_record_templates` trong PostgreSQL theo `template_id` bác sĩ chọn.
  2. Inject danh sách các mục chuẩn của Bộ Y tế (`specialty_fields` và tên mục chuẩn trong `schema_json`) vào System Prompt và JSON Schema động của Local LLM.
  3. Mọi mục trong mẫu Bộ Y tế không xuất hiện trong hội thoại **bắt buộc trả về `null`** (tuyệt đối không tự suy diễn/bịa dữ liệu).
  4. Chạy `verify_quotes()` trước khi trả dữ liệu về giao diện `MedicalRecordForm.jsx`.

---

## 6. REST API Endpoints (`backend/main.py` — FastAPI)

| Method | Path | Input | Output | Mô tả |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/transcribe` | `UploadFile (.wav)` | `List[Utterance]` | PhoWhisper/CTranslate2 + VAD; diarization tùy chọn |
| `POST` | `/api/extract` | `List[Utterance]` | `ExtractedSOAP` | Gọi Local LLM + `verify_quotes()` |
| `POST` | `/api/check-prescription` | `PrescriptionCheckRequest` | `PrescriptionCheckResponse` | Tính $CrCl$ + chạy 5 luật Guardrail |
| `POST` | `/api/override-log` | `OverrideLogRequest` | `{ "status": "logged", "entry_hash": "..." }` | Validate độ dài lý do & lưu vào `audit.audit_logs` |
| `GET` | `/api/health` | — | `{ "status": "ok", "mode": "offline", "db": "postgresql" }` | Kiểm tra trạng thái backend & PostgreSQL |
| `GET` | `/api/templates` | — | `List[TemplateSummary]` | Lấy danh sách các mẫu bệnh án chuẩn Bộ Y tế từ PostgreSQL |
| `POST` | `/api/extract` | `ExtractRequest` | `ExtractedMedicalRecord` | Gọi Local LLM theo đúng mẫu Bộ Y tế + `verify_quotes()` |

---

## 7. Hướng dẫn sinh code cho Agent (Execution Order)

Khi được yêu cầu xây dựng dự án, hãy thực hiện tuần tự theo đúng 4 bước sau và **viết kèm unit test** cho từng bước:

1. **Step 1 (Database & Deterministic Core):** Tạo `docker-compose.yml` (PostgreSQL 16), `backend/db.py`, `backend/models.py`, `backend/schemas.py`, `data/seed_drugs.py` (10 thuốc phổ biến: *Paracetamol, Ibuprofen, Amoxicillin, Augmentin, Azithromycin, Levofloxacin, Ceftriaxone, Aspirin, Warfarin, Metformin*), `backend/clinical_calc.py`, `backend/safety_engine.py`, và chạy `pytest tests/test_safety_engine.py`.
2. **Step 2 (Extraction & Verification):** Tạo `backend/extractor.py` (hỗ trợ mock/local `llama.cpp` endpoint và hàm `verify_quotes()`).
3. **Step 3 (FastAPI & Audit Trail):** Tạo `backend/audit_log.py` (ghi vào `audit.audit_logs` kèm hash-chaining `SHA-256`) và `backend/main.py` (FastAPI).
4. **Step 4 (ASR & React Frontend):** Tạo `backend/asr.py` (PhoWhisper qua faster-whisper/CTranslate2, ưu tiên GPU và fallback CPU) và giao diện `frontend/` bằng **HTML, CSS, React** (bố cục 2 cột: trái là hội thoại + highlight bằng chứng, phải là form kê đơn + modal cảnh báo 3 cấp).