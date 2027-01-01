# 29 mẫu bệnh án chuẩn Bộ Y tế — Cơ chế ánh xạ của ClinGuard AI

> Tài liệu tham chiếu cho Local RAG & đối chiếu kỹ thuật. Bản đồ dưới đây phản ánh
> đúng dữ liệu seed trong `backend/clinguard/knowledge/seed_data.py` (bảng `knowledge.medical_record_templates`).

## 1. Kiến trúc: 1 Lõi chung + Các mục đặc thù

ClinGuard AI không dùng mẫu SOAP tự do. Mỗi bệnh án được trích xuất theo:

- **Lõi chung** (giống nhau cho cả 29 mẫu):
  1. Hành chính & nhân trắc (`demographics`: tuổi, giới tính, cân nặng, creatinin máu).
  2. Lý do vào viện (`chief_complaint`).
  3. Quá trình bệnh lý (`history_of_present_illness`).
  4. Tiền sử bản thân/gia đình, dị ứng, thuốc đang dùng.
  5. Khám bệnh toàn thân & các cơ quan (`clinical_examination`).
  6. Chẩn đoán sơ bộ — ICD-10 (`suggested_icd10`).
- **Mục đặc thù theo chuyên khoa** (`specialty_fields`, add-on): mỗi mục là một
  `GroundedEntity` hoặc `null`. Mục không xuất hiện trong hội thoại **bắt buộc để
  `null`** — không suy diễn, không bịa.

Mỗi thực thể có `quote` nguyên văn và `utterance_id`; `verify_quotes()` đối chiếu
chuỗi con trên chính utterance đó rồi gán `verified = true/false`.

## 2. Danh sách 29 mẫu

| # | `template_id` | Tên mẫu | Chuyên khoa | Mục đặc thù (add-on keys) |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `BA_01_NOI_KHOA` | Bệnh án Nội khoa | Nội khoa | `diet_sleep`, `chronic_disease_management` |
| 2 | `BA_02_NHI_KHOA` | Bệnh án Nhi khoa | Nhi khoa | `birth_history`, `feeding_history`, `vaccination_history`, `development_history` |
| 3 | `BA_03_NGOAI_KHOA` | Bệnh án Ngoại khoa | Ngoại khoa | `surgical_history`, `trauma_course`, `wound_status` |
| 4 | `BA_04_SAN_KHOA` | Bệnh án Sản khoa | Sản khoa | `obstetric_history`, `menstrual_history`, `pregnancy_progress`, `labor_progress` |
| 5 | `BA_05_PHU_KHOA` | Bệnh án Phụ khoa | Phụ khoa | `menstrual_history`, `obstetric_history`, `gynecologic_exam`, `contraception_history` |
| 6 | `BA_06_TAI_MUI_HONG` | Bệnh án Tai Mũi Họng | Tai Mũi Họng | `ent_exam`, `hearing_test`, `endoscopy` |
| 7 | `BA_07_MAT` | Bệnh án Mắt | Mắt | `visual_acuity`, `intraocular_pressure`, `eye_exam` |
| 8 | `BA_08_RANG_HAM_MAT` | Bệnh án Răng Hàm Mặt | Răng Hàm Mặt | `dental_exam`, `dental_history`, `occlusion` |
| 9 | `BA_09_DA_LIEU` | Bệnh án Da liễu | Da liễu | `skin_lesions`, `dermoscopy`, `skin_history` |
| 10 | `BA_10_TAM_THAN` | Bệnh án Tâm thần | Tâm thần | `psychiatric_history`, `mental_status_exam`, `risk_assessment` |
| 11 | `BA_11_THAN_KINH` | Bệnh án Thần kinh | Thần kinh | `neurologic_exam`, `consciousness_scale`, `cranial_nerves` |
| 12 | `BA_12_TIM_MACH` | Bệnh án Tim mạch | Tim mạch | `cardiovascular_exam`, `heart_sounds`, `vascular_exam` |
| 13 | `BA_13_HO_HAP` | Bệnh án Hô hấp | Hô hấp | `respiratory_exam`, `lung_auscultation`, `dyspnea_assessment` |
| 14 | `BA_14_TIEU_HOA` | Bệnh án Tiêu hóa | Tiêu hóa | `abdominal_exam`, `digestive_symptoms`, `liver_spleen` |
| 15 | `BA_15_THAN_TIET_NIEU` | Bệnh án Thận – Tiết niệu | Thận – Tiết niệu | `renal_history`, `urological_exam`, `urine_output` |
| 16 | `BA_16_NOI_TIET` | Bệnh án Nội tiết | Nội tiết | `endocrine_history`, `metabolic_syndrome`, `glycemic_control` |
| 17 | `BA_17_CO_XUONG_KHOP` | Bệnh án Cơ xương khớp | Cơ xương khớp | `joint_exam`, `spine_exam`, `functional_limitation` |
| 18 | `BA_18_TRUYEN_NHIEM` | Bệnh án Truyền nhiễm | Truyền nhiễm | `exposure_history`, `fever_pattern`, `rash_exam` |
| 19 | `BA_19_UNG_BUOU` | Bệnh án Ung bướu | Ung bướu | `tumor_history`, `performance_status`, `lymph_nodes`, `cancer_staging` |
| 20 | `BA_20_HUYET_HOC` | Bệnh án Huyết học – Truyền máu | Huyết học – Truyền máu | `bleeding_signs`, `transfusion_history`, `spleen_lymph` |
| 21 | `BA_21_HOI_SUC_CAP_CUU` | Bệnh án Hồi sức cấp cứu | Hồi sức cấp cứu | `admission_condition`, `vital_signs_monitoring`, `resuscitation`, `glasgow_score` |
| 22 | `BA_22_PHUC_HOI_CHUC_NANG` | Bệnh án Phục hồi chức năng | Phục hồi chức năng | `functional_assessment`, `pain_assessment`, `rehabilitation_plan` |
| 23 | `BA_23_Y_HOC_CO_TRUYEN` | Bệnh án Y học cổ truyền | Y học cổ truyền | `four_examinations`, `tongue_pulse`, `syndrome_differentiation` |
| 24 | `BA_24_SO_SINH` | Bệnh án Sơ sinh | Sơ sinh | `gestational_age`, `delivery_history`, `birth_weight`, `neonatal_reflexes`, `jaundice` |
| 25 | `BA_25_DI_UNG_MIEN_DICH` | Bệnh án Dị ứng – Miễn dịch lâm sàng | Dị ứng – Miễn dịch lâm sàng | `allergy_history_detail`, `allergen_exposure`, `allergy_tests` |
| 26 | `BA_26_LAO` | Bệnh án Lao | Lao | `tb_exposure`, `tb_treatment_history`, `sputum_test` |
| 27 | `BA_27_LAO_KHOA` | Bệnh án Lão khoa | Lão khoa | `geriatric_syndrome`, `cognitive_assessment`, `fall_risk`, `polypharmacy` |
| 28 | `BA_28_BONG` | Bệnh án Bỏng | Bỏng | `burn_cause`, `burn_area`, `burn_depth` |
| 29 | `BA_29_CHAN_THUONG_CHINH_HINH` | Bệnh án Chấn thương chỉnh hình | Chấn thương chỉnh hình | `trauma_history`, `fracture_exam`, `neurovascular_exam` |

## 3. Luồng thực thi (template_engine)

1. Bác sĩ chọn `template_id` trên `TemplateSelector` (gọi `GET /api/templates`).
2. Backend đọc mẫu từ `knowledge.medical_record_templates` (PostgreSQL).
3. `build_system_prompt()` inject tên mẫu, các phần chuẩn và danh sách add-on
   fields vào system prompt + JSON schema động của Local LLM.
4. LLM trả JSON; `normalize_extracted_record()` ép đúng `template_id/template_name`
   theo DB, chỉ giữ các khóa add-on hợp lệ, loại bỏ mục bịa.
5. `verify_quotes()` kiểm chứng chuỗi con từng trích dẫn trước khi trả về
   `MedicalRecordForm.jsx`.
