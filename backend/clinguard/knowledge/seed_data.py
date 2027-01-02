"""Canonical seed knowledge for ClinGuard AI.

Single source of truth used both by ``data/seed_drugs.py`` (populates
PostgreSQL schema ``knowledge``) and by the in-memory :class:`KnowledgeBase`
fallback (tests, offline demo).  Content is clinically plausible reference
data for demonstration and MUST be reviewed by a pharmacist / clinical team
before any real-world deployment.
"""
from __future__ import annotations

from typing import Any, Dict, List

from clinguard.knowledge.official_templates import OFFICIAL_RECORD_TEMPLATES
from clinguard.knowledge.folder_templates import FOLDER_RECORD_TEMPLATES

# ---------------------------------------------------------------------------
# 10 common drugs (9 single generics + Augmentin = Amoxicillin/Clavulanic acid)
# Columns mirror knowledge.drugs.
# ---------------------------------------------------------------------------
DRUGS: List[Dict[str, Any]] = [
    {
        "generic_name": "Paracetamol",
        "allergy_class": "paracetamol",
        "pediatric_mg_kg_day": 60.0,
        "max_adult_mg_day": 4000.0,
        "renal_crcl_threshold": 30.0,
        "renal_adjust_note": (
            "CrCl < 30 ml/phút: giãn khoảng liều tối thiểu 6 giờ và không vượt quá 3 g/ngày; "
            "thận trọng ở bệnh nhân suy gan."
        ),
    },
    {
        "generic_name": "Ibuprofen",
        "allergy_class": "nsaid",
        "pediatric_mg_kg_day": 30.0,
        "max_adult_mg_day": 2400.0,
        "renal_crcl_threshold": 30.0,
        "renal_adjust_note": (
            "CrCl < 30 ml/phút: tránh NSAID do nguy cơ suy thận cấp và xuất huyết tiêu hóa; "
            "cân nhắc thay thế bằng Paracetamol."
        ),
    },
    {
        "generic_name": "Amoxicillin",
        "allergy_class": "penicillin",
        "pediatric_mg_kg_day": 50.0,
        "max_adult_mg_day": 3000.0,
        "renal_crcl_threshold": 30.0,
        "renal_adjust_note": (
            "CrCl < 30 ml/phút: giảm liều hoặc giãn khoảng liều (ví dụ 250–500 mg mỗi 12 giờ); "
            "theo dõi chức năng thận."
        ),
    },
    {
        "generic_name": "Amoxicillin/Clavulanic acid",
        "allergy_class": "penicillin",
        "pediatric_mg_kg_day": 45.0,
        "max_adult_mg_day": 3000.0,
        "renal_crcl_threshold": 30.0,
        "renal_adjust_note": (
            "CrCl < 30 ml/phút: không dùng gói 625 mg hoặc 1 g; giảm liều theo thành phần "
            "amoxicillin và giãn khoảng liều mỗi 12–24 giờ."
        ),
    },
    {
        "generic_name": "Azithromycin",
        "allergy_class": "macrolide",
        "pediatric_mg_kg_day": 10.0,
        "max_adult_mg_day": 500.0,
        "renal_crcl_threshold": 10.0,
        "renal_adjust_note": (
            "CrCl < 10 ml/phút: thận trọng, theo dõi khi dùng kéo dài; "
            "không cần chỉnh liều thông thường."
        ),
    },
    {
        "generic_name": "Levofloxacin",
        "allergy_class": "fluoroquinolone",
        "pediatric_mg_kg_day": None,  # not recommended in children
        "max_adult_mg_day": 750.0,
        "renal_crcl_threshold": 50.0,
        "renal_adjust_note": (
            "CrCl < 50 ml/phút: giảm liều/giãn khoảng liều — CrCl 20–49: 750 mg mỗi 48 giờ "
            "hoặc 500 mg liều đầu rồi 250 mg mỗi 24 giờ; CrCl 10–19: giảm liều tiếp theo; "
            "theo dõi QT và gân."
        ),
    },
    {
        "generic_name": "Ceftriaxone",
        "allergy_class": "cephalosporin",
        "pediatric_mg_kg_day": 75.0,
        "max_adult_mg_day": 4000.0,
        "renal_crcl_threshold": None,  # no adjustment for renal impairment alone
        "renal_adjust_note": None,
    },
    {
        "generic_name": "Aspirin",
        "allergy_class": "nsaid",
        "pediatric_mg_kg_day": None,  # Reye syndrome risk in children
        "max_adult_mg_day": 4000.0,
        "renal_crcl_threshold": 30.0,
        "renal_adjust_note": (
            "CrCl < 30 ml/phút: tránh liều chống viêm; liều kháng kết tập tiểu cầu thấp "
            "(81 mg) chỉ cân nhắc khi lợi ích lớn hơn nguy cơ."
        ),
    },
    {
        "generic_name": "Warfarin",
        "allergy_class": "coumarin",
        "pediatric_mg_kg_day": None,
        "max_adult_mg_day": 10.0,
        "renal_crcl_threshold": None,
        "renal_adjust_note": None,
    },
    {
        "generic_name": "Metformin",
        "allergy_class": "biguanide",
        "pediatric_mg_kg_day": None,
        "max_adult_mg_day": 2000.0,
        "renal_crcl_threshold": 45.0,
        "renal_adjust_note": (
            "CrCl < 45 ml/phút: không khởi trị; nếu CrCl 30–44 giảm liều tối đa 1000 mg/ngày; "
            "ngừng thuốc khi CrCl < 30 ml/phút do nguy cơ toan lactic."
        ),
    },
]

# knowledge.drug_brands: brand_name (PK) -> generic_name (FK)
DRUG_BRANDS: List[Dict[str, str]] = [
    {"brand_name": "Paracetamol 500mg", "generic_name": "Paracetamol"},
    {"brand_name": "Hapacol 500mg", "generic_name": "Paracetamol"},
    {"brand_name": "Panadol 500mg", "generic_name": "Paracetamol"},
    {"brand_name": "Ibuprofen 400mg", "generic_name": "Ibuprofen"},
    {"brand_name": "Ibuprofen 200mg", "generic_name": "Ibuprofen"},
    {"brand_name": "Amoxicillin 500mg", "generic_name": "Amoxicillin"},
    {"brand_name": "Amoxicillin 250mg", "generic_name": "Amoxicillin"},
    {"brand_name": "Augmentin 625mg", "generic_name": "Amoxicillin/Clavulanic acid"},
    {"brand_name": "Augmentin 1g", "generic_name": "Amoxicillin/Clavulanic acid"},
    {"brand_name": "Azithromycin 250mg", "generic_name": "Azithromycin"},
    {"brand_name": "Azithromycin 500mg", "generic_name": "Azithromycin"},
    {"brand_name": "Zithromax 250mg", "generic_name": "Azithromycin"},
    {"brand_name": "Levofloxacin 500mg", "generic_name": "Levofloxacin"},
    {"brand_name": "Levofloxacin 750mg", "generic_name": "Levofloxacin"},
    {"brand_name": "Ceftriaxone 1g", "generic_name": "Ceftriaxone"},
    {"brand_name": "Ceftriaxone 2g", "generic_name": "Ceftriaxone"},
    {"brand_name": "Aspirin 81mg", "generic_name": "Aspirin"},
    {"brand_name": "Aspirin 325mg", "generic_name": "Aspirin"},
    {"brand_name": "Warfarin 5mg", "generic_name": "Warfarin"},
    {"brand_name": "Warfarin 2.5mg", "generic_name": "Warfarin"},
    {"brand_name": "Metformin 500mg", "generic_name": "Metformin"},
    {"brand_name": "Metformin 850mg", "generic_name": "Metformin"},
    {"brand_name": "Glucophage 500mg", "generic_name": "Metformin"},
]

# knowledge.drug_interactions (undirected pairs).
DRUG_INTERACTIONS: List[Dict[str, str]] = [
    {
        "drug_a": "Warfarin",
        "drug_b": "Aspirin",
        "severity": "CRITICAL",
        "description": (
            "Warfarin + Aspirin: tăng mạnh nguy cơ xuất huyết nặng (aspirin ức chế kết tập "
            "tiểu cầu cộng thêm tác dụng kháng vitamin K của warfarin)."
        ),
        "recommendation": (
            "Tránh phối hợp. Nếu thực sự cần kháng kết tập tiểu cầu, dùng aspirin liều thấp "
            "nhất và theo dõi sát INR, hemoglobin và dấu hiệu xuất huyết."
        ),
    },
    {
        "drug_a": "Warfarin",
        "drug_b": "Ibuprofen",
        "severity": "CRITICAL",
        "description": (
            "Warfarin + Ibuprofen: NSAID làm tăng nguy cơ xuất huyết tiêu hóa và có thể "
            "làm tăng INR."
        ),
        "recommendation": (
            "Tránh dùng NSAID ở bệnh nhân đang dùng warfarin; ưu tiên Paracetamol để giảm đau, "
            "hạ sốt và theo dõi INR."
        ),
    },
    {
        "drug_a": "Warfarin",
        "drug_b": "Paracetamol",
        "severity": "WARNING",
        "description": (
            "Warfarin + Paracetamol: dùng paracetamol liều cao (> 2 g/ngày) kéo dài nhiều ngày "
            "có thể làm tăng INR."
        ),
        "recommendation": (
            "Dùng paracetamol liều thấp nhất hiệu quả, ngắn ngày; theo dõi INR sau 3–5 ngày."
        ),
    },
    {
        "drug_a": "Warfarin",
        "drug_b": "Azithromycin",
        "severity": "WARNING",
        "description": (
            "Warfarin + Azithromycin: macrolide có thể ức chế chuyển hóa warfarin qua CYP3A4 "
            "và làm tăng INR."
        ),
        "recommendation": "Theo dõi INR trong và sau khi dùng azithromycin; điều chỉnh liều warfarin nếu cần.",
    },
    {
        "drug_a": "Warfarin",
        "drug_b": "Levofloxacin",
        "severity": "WARNING",
        "description": (
            "Warfarin + Levofloxacin: fluoroquinolone có thể làm tăng tác dụng kháng vitamin K "
            "và kéo dài INR."
        ),
        "recommendation": "Theo dõi INR sát trong 3–5 ngày đầu phối hợp; điều chỉnh liều warfarin theo INR.",
    },
    {
        "drug_a": "Warfarin",
        "drug_b": "Amoxicillin",
        "severity": "WARNING",
        "description": (
            "Warfarin + Amoxicillin: kháng sinh beta-lactam có thể làm tăng INR do thay đổi "
            "hệ vi khuẩn đường ruột tổng hợp vitamin K."
        ),
        "recommendation": "Theo dõi INR trong và sau đợt kháng sinh; điều chỉnh liều warfarin theo INR.",
    },
    {
        "drug_a": "Warfarin",
        "drug_b": "Amoxicillin/Clavulanic acid",
        "severity": "WARNING",
        "description": (
            "Warfarin + Amoxicillin/Clavulanic acid: kháng sinh beta-lactam có thể làm tăng INR."
        ),
        "recommendation": "Theo dõi INR trong và sau đợt kháng sinh; điều chỉnh liều warfarin theo INR.",
    },
    {
        "drug_a": "Warfarin",
        "drug_b": "Ceftriaxone",
        "severity": "WARNING",
        "description": (
            "Warfarin + Ceftriaxone: cephalosporin thế hệ 3 có thể làm tăng tác dụng kháng "
            "vitamin K và nguy cơ xuất huyết."
        ),
        "recommendation": "Theo dõi INR và dấu hiệu xuất huyết trong quá trình phối hợp.",
    },
    {
        "drug_a": "Aspirin",
        "drug_b": "Ibuprofen",
        "severity": "WARNING",
        "description": (
            "Aspirin + Ibuprofen: ibuprofen cạnh tranh ức chế COX-1, làm giảm tác dụng kháng "
            "kết tập tiểu cầu của aspirin; đồng thời tăng nguy cơ xuất huyết tiêu hóa."
        ),
        "recommendation": (
            "Tránh dùng đồng thời; nếu bắt buộc, uống aspirin ít nhất 2 giờ trước ibuprofen "
            "và dùng liều NSAID thấp nhất trong thời gian ngắn."
        ),
    },
    {
        "drug_a": "Aspirin",
        "drug_b": "Levofloxacin",
        "severity": "WARNING",
        "description": (
            "Aspirin + Levofloxacin: phối hợp NSAID với fluoroquinolone làm tăng nguy cơ kích "
            "thích thần kinh trung ương và co giật."
        ),
        "recommendation": "Thận trọng ở người có tiền sử động kinh; theo dõi dấu hiệu thần kinh.",
    },
    {
        "drug_a": "Ibuprofen",
        "drug_b": "Levofloxacin",
        "severity": "WARNING",
        "description": (
            "Ibuprofen + Levofloxacin: tăng nguy cơ kích thích thần kinh trung ương và co giật."
        ),
        "recommendation": "Cân nhắc thay thế NSAID; theo dõi dấu hiệu thần kinh ở người có nguy cơ cao.",
    },
    {
        "drug_a": "Ibuprofen",
        "drug_b": "Metformin",
        "severity": "WARNING",
        "description": (
            "Ibuprofen + Metformin: NSAID có thể làm giảm chức năng thận, dẫn tới tích lũy "
            "metformin và tăng nguy cơ toan lactic."
        ),
        "recommendation": (
            "Theo dõi chức năng thận (CrCl) khi dùng NSAID; tránh NSAID kéo dài ở bệnh nhân "
            "suy thận hoặc mất nước."
        ),
    },
    {
        "drug_a": "Azithromycin",
        "drug_b": "Levofloxacin",
        "severity": "WARNING",
        "description": (
            "Azithromycin + Levofloxacin: cả hai thuốc đều kéo dài khoảng QT, phối hợp làm "
            "tăng nguy cơ xoắn đỉnh."
        ),
        "recommendation": (
            "Tránh phối hợp nếu có thể; nếu bắt buộc, làm ECG và theo dõi điện giải (K+, Mg2+)."
        ),
    },
    {
        "drug_a": "Levofloxacin",
        "drug_b": "Metformin",
        "severity": "WARNING",
        "description": (
            "Levofloxacin + Metformin: fluoroquinolone có thể gây rối loạn đường huyết "
            "(hạ hoặc tăng đường huyết)."
        ),
        "recommendation": "Theo dõi glucose máu thường xuyên hơn, đặc biệt ở người cao tuổi và suy thận.",
    },
    {
        "drug_a": "Paracetamol",
        "drug_b": "Ibuprofen",
        "severity": "INFO",
        "description": (
            "Paracetamol + Ibuprofen: phối hợp có thể tăng hiệu quả giảm đau, hạ sốt. "
            "Không có tương tác dược lý bất lợi đáng kể ở liều điều trị."
        ),
        "recommendation": (
            "Có thể phối hợp xen kẽ khi cần; không vượt quá liều tối đa ngày của từng thuốc "
            "và theo dõi chức năng gan, thận."
        ),
    },
]

# knowledge.cross_allergies: (patient_allergy_term, blocked_class, severity)
CROSS_ALLERGIES: List[Dict[str, str]] = [
    {"patient_allergy_term": "penicillin", "blocked_class": "penicillin", "severity": "CRITICAL"},
    {"patient_allergy_term": "amoxicillin", "blocked_class": "penicillin", "severity": "CRITICAL"},
    {"patient_allergy_term": "ampicillin", "blocked_class": "penicillin", "severity": "CRITICAL"},
    {"patient_allergy_term": "beta-lactam", "blocked_class": "penicillin", "severity": "CRITICAL"},
    {"patient_allergy_term": "beta-lactam", "blocked_class": "cephalosporin", "severity": "CRITICAL"},
    {"patient_allergy_term": "cephalosporin", "blocked_class": "cephalosporin", "severity": "CRITICAL"},
    {"patient_allergy_term": "ceftriaxone", "blocked_class": "cephalosporin", "severity": "CRITICAL"},
    {"patient_allergy_term": "nsaid", "blocked_class": "nsaid", "severity": "CRITICAL"},
    {"patient_allergy_term": "aspirin", "blocked_class": "nsaid", "severity": "CRITICAL"},
    {"patient_allergy_term": "salicylate", "blocked_class": "nsaid", "severity": "CRITICAL"},
    {"patient_allergy_term": "ibuprofen", "blocked_class": "nsaid", "severity": "CRITICAL"},
    {"patient_allergy_term": "azithromycin", "blocked_class": "macrolide", "severity": "CRITICAL"},
    {"patient_allergy_term": "macrolide", "blocked_class": "macrolide", "severity": "CRITICAL"},
    {"patient_allergy_term": "levofloxacin", "blocked_class": "fluoroquinolone", "severity": "CRITICAL"},
    {"patient_allergy_term": "fluoroquinolone", "blocked_class": "fluoroquinolone", "severity": "CRITICAL"},
    {"patient_allergy_term": "ciprofloxacin", "blocked_class": "fluoroquinolone", "severity": "CRITICAL"},
    {"patient_allergy_term": "paracetamol", "blocked_class": "paracetamol", "severity": "CRITICAL"},
    {"patient_allergy_term": "warfarin", "blocked_class": "coumarin", "severity": "CRITICAL"},
    {"patient_allergy_term": "metformin", "blocked_class": "biguanide", "severity": "CRITICAL"},
]


# ---------------------------------------------------------------------------
# Demo templates and versioned templates from published forms
# 1 shared core (ExtractedMedicalRecord) + specialty add-on fields.
# ---------------------------------------------------------------------------
STANDARD_SECTIONS: List[str] = [
    "I. Thông tin hành chính",
    "II. Lý do vào viện",
    "III. Quá trình bệnh lý hiện tại",
    "IV. Tiền sử bệnh (bản thân, gia đình, dị ứng, thuốc đang dùng)",
    "V. Khám bệnh (toàn thân và các cơ quan)",
    "VI. Chẩn đoán sơ bộ – phân biệt (ICD-10)",
    "VII. Các mục đặc thù chuyên khoa",
    "VIII. Kế hoạch điều trị, tiên lượng và tư vấn",
]


def _t(template_id: str, name: str, specialty: str, fields: List[tuple]) -> Dict[str, Any]:
    return {
        "template_id": template_id,
        "name": name,
        "specialty": specialty,
        "schema_json": {
            "sections": list(STANDARD_SECTIONS),
            "add_on_fields": [
                {"key": key, "label": label, "hint": hint} for key, label, hint in fields
            ],
        },
        "is_active": True,
    }


MEDICAL_RECORD_TEMPLATES: List[Dict[str, Any]] = [
    *FOLDER_RECORD_TEMPLATES,
    *OFFICIAL_RECORD_TEMPLATES,
    _t("BA_01_NOI_KHOA", "Bệnh án Nội khoa", "Nội khoa", [
        ("diet_sleep", "Ăn, ngủ, đại tiểu tiện", "Mô tả tình trạng ăn uống, giấc ngủ, đại tiểu tiện"),
        ("chronic_disease_management", "Quản lý bệnh mạn tính", "Thuốc, chế độ theo dõi bệnh mạn tính hiện tại"),
    ]),
    _t("BA_02_NHI_KHOA", "Bệnh án Nhi khoa", "Nhi khoa", [
        ("birth_history", "Tiền sử sản khoa", "Sinh đủ tháng/thiếu tháng, cân nặng lúc sinh, biến chứng"),
        ("feeding_history", "Chế độ dinh dưỡng", "Bú mẹ/sữa công thức, ăn dặm, khẩu phần"),
        ("vaccination_history", "Tiền sử tiêm chủng", "Các vắc-xin đã tiêm theo lịch"),
        ("development_history", "Phát triển tâm thần – vận động", "Mốc phát triển lăn, ngồi, đi, nói"),
    ]),
    _t("BA_03_NGOAI_KHOA", "Bệnh án Ngoại khoa", "Ngoại khoa", [
        ("surgical_history", "Tiền sử phẫu thuật – gây mê", "Các phẫu thuật trước đây, phản ứng gây mê"),
        ("trauma_course", "Bệnh sử chấn thương/thương tổn", "Cơ chế, thời gian, diễn biến tổn thương"),
        ("wound_status", "Tình trạng vết mổ/vết thương", "Kích thước, bờ, dịch, nhiễm trùng"),
    ]),
    _t("BA_04_SAN_KHOA", "Bệnh án Sản khoa", "Sản khoa", [
        ("obstetric_history", "Tiền sử sản khoa (PARA)", "Số lần mang thai, sinh thường/sinh mổ, biến chứng"),
        ("menstrual_history", "Tiền sử kinh nguyệt", "Tuổi có kinh, chu kỳ, lượng kinh, ngày đầu kỳ kinh cuối"),
        ("pregnancy_progress", "Diễn biến thai kỳ", "Khám thai, siêu âm, xét nghiệm, biến chứng thai kỳ"),
        ("labor_progress", "Diễn biến chuyển dạ", "Cơn co, ối, độ xóa mở cổ tử cung, tim thai"),
    ]),
    _t("BA_05_PHU_KHOA", "Bệnh án Phụ khoa", "Phụ khoa", [
        ("menstrual_history", "Tiền sử kinh nguyệt", "Tuổi có kinh, chu kỳ, rối loạn kinh nguyệt"),
        ("obstetric_history", "Tiền sử sản khoa", "Số lần mang thai, sinh đẻ, biến chứng"),
        ("gynecologic_exam", "Khám phụ khoa", "Bộ phận sinh dục ngoài, âm đạo, cổ tử cung, tử cung, phần phụ"),
        ("contraception_history", "Tiền sử tránh thai", "Biện pháp đang dùng, thời gian sử dụng"),
    ]),
    _t("BA_06_TAI_MUI_HONG", "Bệnh án Tai Mũi Họng", "Tai Mũi Họng", [
        ("ent_exam", "Khám Tai – Mũi – Họng", "Ống tai, màng nhĩ, niêm mạc mũi, amidan, họng"),
        ("hearing_test", "Kết quả đo thính lực", "Ngưỡng nghe, loại nghe kém"),
        ("endoscopy", "Nội soi tai mũi họng", "Hình ảnh nội soi nếu có"),
    ]),
    _t("BA_07_MAT", "Bệnh án Mắt", "Mắt", [
        ("visual_acuity", "Thị lực", "Thị lực không kính/có kính từng mắt"),
        ("intraocular_pressure", "Nhãn áp", "Nhãn áp hai mắt (mmHg)"),
        ("eye_exam", "Khám mắt chuyên khoa", "Mi mắt, kết mạc, giác mạc, đồng tử, đáy mắt"),
    ]),
    _t("BA_08_RANG_HAM_MAT", "Bệnh án Răng Hàm Mặt", "Răng Hàm Mặt", [
        ("dental_exam", "Khám răng hàm mặt", "Tình trạng răng, lợi, niêm mạc, khớp thái dương hàm"),
        ("dental_history", "Tiền sử điều trị răng", "Trám răng, nhổ răng, chỉnh nha, phục hình"),
        ("occlusion", "Tương quan khớp cắn", "Khớp cắn, cung răng, khớp thái dương hàm"),
    ]),
    _t("BA_09_DA_LIEU", "Bệnh án Da liễu", "Da liễu", [
        ("skin_lesions", "Mô tả tổn thương da", "Vị trí, kích thước, hình thái, phân bố tổn thương"),
        ("dermoscopy", "Kết quả soi da", "Hình ảnh dermoscopy nếu có"),
        ("skin_history", "Tiền sử bệnh da", "Các đợt bệnh da trước đây, yếu tố khởi phát"),
    ]),
    _t("BA_10_TAM_THAN", "Bệnh án Tâm thần", "Tâm thần", [
        ("psychiatric_history", "Tiền sử bệnh tâm thần", "Các đợt bệnh, điều trị, nhập viện trước đây"),
        ("mental_status_exam", "Khám tâm thần (bệnh lý tâm thần)", "Ý thức, cảm xúc, tư duy, hành vi, tri giác"),
        ("risk_assessment", "Đánh giá nguy cơ tự sát/hung hấn", "Ý tưởng, kế hoạch, hành vi nguy hiểm"),
    ]),
    _t("BA_11_THAN_KINH", "Bệnh án Thần kinh", "Thần kinh", [
        ("neurologic_exam", "Khám thần kinh", "Vận động, cảm giác, phản xạ, phối hợp"),
        ("consciousness_scale", "Tri giác – Glasgow", "Điểm Glasgow, tình trạng tri giác"),
        ("cranial_nerves", "Dây thần kinh sọ", "Đánh giá 12 dây thần kinh sọ"),
    ]),
    _t("BA_12_TIM_MACH", "Bệnh án Tim mạch", "Tim mạch", [
        ("cardiovascular_exam", "Khám tim mạch", "Mỏm tim, tiếng tim, tĩnh mạch cổ, phù"),
        ("heart_sounds", "Tiếng tim, âm thổi", "Tần số, cường độ, vị trí âm thổi"),
        ("vascular_exam", "Mạch máu ngoại vi", "Mạch quay, mạch chày, mạch mu chân"),
    ]),
    _t("BA_13_HO_HAP", "Bệnh án Hô hấp", "Hô hấp", [
        ("respiratory_exam", "Khám hô hấp", "Lồng ngực, rung thanh, gõ, di động phổi"),
        ("lung_auscultation", "Nghe phổi", "Rale, rhonchi, tiếng thổi, thông khí"),
        ("dyspnea_assessment", "Đánh giá khó thở (mMRC)", "Mức độ khó thở theo mMRC"),
    ]),
    _t("BA_14_TIEU_HOA", "Bệnh án Tiêu hóa", "Tiêu hóa", [
        ("abdominal_exam", "Khám bụng", "Chướng bụng, ấn đau, đề kháng, dấu hiệu ngoại khoa"),
        ("digestive_symptoms", "Triệu chứng tiêu hóa", "Đau bụng, nôn, tiêu chảy, phân, chán ăn"),
        ("liver_spleen", "Gan lách", "Kích thước gan, lách, dấu hiệu suy chức năng gan"),
    ]),
    _t("BA_15_THAN_TIET_NIEU", "Bệnh án Thận – Tiết niệu", "Thận – Tiết niệu", [
        ("renal_history", "Tiền sử bệnh thận – tiết niệu", "Sỏi thận, viêm cầu thận, nhiễm trùng tiết niệu"),
        ("urological_exam", "Khám tiết niệu", "Cầu bàng quang, điểm niệu quản, bộ phận sinh dục"),
        ("urine_output", "Nước tiểu và bilan", "Số lượng nước tiểu, creatinin, ure, eGFR"),
    ]),
    _t("BA_16_NOI_TIET", "Bệnh án Nội tiết", "Nội tiết", [
        ("endocrine_history", "Tiền sử nội tiết", "Đái tháo đường, tuyến giáp, thượng thận"),
        ("metabolic_syndrome", "Đánh giá hội chứng chuyển hóa", "Vòng bụng, huyết áp, lipid, glucose"),
        ("glycemic_control", "Kiểm soát đường huyết", "Glucose đói, HbA1c, thuốc đang dùng"),
    ]),
    _t("BA_17_CO_XUONG_KHOP", "Bệnh án Cơ xương khớp", "Cơ xương khớp", [
        ("joint_exam", "Khám khớp", "Sưng, nóng, đỏ, đau, hạn chế vận động các khớp"),
        ("spine_exam", "Khám cột sống", "Cong vẹo, đau cột sống, nghiệm pháp chèn ép rễ"),
        ("functional_limitation", "Mức độ hạn chế vận động", "Sinh hoạt hằng ngày, thang điểm chức năng"),
    ]),
    _t("BA_18_TRUYEN_NHIEM", "Bệnh án Truyền nhiễm", "Truyền nhiễm", [
        ("exposure_history", "Tiền sử tiếp xúc – dịch tễ", "Nguồn lây, vùng dịch tễ, thời gian tiếp xúc"),
        ("fever_pattern", "Đặc điểm sốt", "Nhiệt độ, kiểu sốt, ngày sốt"),
        ("rash_exam", "Khám ban da", "Tính chất, vị trí, thời điểm xuất hiện ban"),
    ]),
    _t("BA_19_UNG_BUOU", "Bệnh án Ung bướu", "Ung bướu", [
        ("tumor_history", "Tiền sử bệnh ung thư", "Chẩn đoán, thời gian mắc, điều trị đã nhận"),
        ("performance_status", "Thể trạng (ECOG)", "Điểm ECOG 0–4"),
        ("lymph_nodes", "Hạch ngoại vi", "Vị trí, kích thước, mật độ hạch"),
        ("cancer_staging", "Phân giai đoạn TNM", "T, N, M nếu đã có kết quả"),
    ]),
    _t("BA_20_HUYET_HOC", "Bệnh án Huyết học – Truyền máu", "Huyết học – Truyền máu", [
        ("bleeding_signs", "Dấu hiệu xuất huyết", "Chảy máu cam, chân răng, xuất huyết dưới da"),
        ("transfusion_history", "Tiền sử truyền máu", "Số lần truyền, phản ứng truyền máu"),
        ("spleen_lymph", "Lách và hạch", "Kích thước lách, hạch ngoại vi"),
    ]),
    _t("BA_21_HOI_SUC_CAP_CUU", "Bệnh án Hồi sức cấp cứu", "Hồi sức cấp cứu", [
        ("admission_condition", "Tình trạng lúc vào", "Tri giác, huyết áp, mạch, nhịp thở, SpO2"),
        ("vital_signs_monitoring", "Theo dõi sinh hiệu", "Các thông số sinh hiệu theo giờ"),
        ("resuscitation", "Hồi sức – cấp cứu đã thực hiện", "Thở oxy, dịch truyền, thuốc vận mạch, thủ thuật"),
        ("glasgow_score", "Điểm Glasgow", "Điểm GCS lúc vào và diễn biến"),
    ]),
    _t("BA_22_PHUC_HOI_CHUC_NANG", "Bệnh án Phục hồi chức năng", "Phục hồi chức năng", [
        ("functional_assessment", "Lượng giá chức năng", "Vận động, sinh hoạt hằng ngày, thang điểm Barthel"),
        ("pain_assessment", "Đánh giá đau (VAS)", "Mức độ đau theo thang điểm 0–10"),
        ("rehabilitation_plan", "Kế hoạch phục hồi chức năng", "Vật lý trị liệu, hoạt động trị liệu, ngôn ngữ trị liệu"),
    ]),
    _t("BA_23_Y_HOC_CO_TRUYEN", "Bệnh án Y học cổ truyền", "Y học cổ truyền", [
        ("four_examinations", "Tứ chẩn (Vọng – Văn – Vấn – Thiết)", "Kết quả bốn phương pháp chẩn đoán"),
        ("tongue_pulse", "Chất lưỡi, mạch", "Hình thái lưỡi, chất lưỡi, tính chất mạch"),
        ("syndrome_differentiation", "Biện chứng luận trị", "Thể bệnh theo y học cổ truyền"),
    ]),
    _t("BA_24_SO_SINH", "Bệnh án Sơ sinh", "Sơ sinh", [
        ("gestational_age", "Tuổi thai", "Tuổi thai theo tuần, đủ tháng/thiếu tháng"),
        ("delivery_history", "Tiền sử sinh", "Sinh thường/sinh mổ, ngạt, hồi sức sau sinh"),
        ("birth_weight", "Cân nặng lúc sinh", "Cân nặng, chiều dài, vòng đầu"),
        ("neonatal_reflexes", "Phản xạ sơ sinh", "Moro, mút, nắm, Babinski"),
        ("jaundice", "Vàng da", "Thời điểm xuất hiện, vùng vàng da, bilirubin nếu có"),
    ]),
    _t("BA_25_DI_UNG_MIEN_DICH", "Bệnh án Dị ứng – Miễn dịch lâm sàng", "Dị ứng – Miễn dịch lâm sàng", [
        ("allergy_history_detail", "Tiền sử dị ứng chi tiết", "Dị nguyên, biểu hiện, mức độ nặng, xử trí"),
        ("allergen_exposure", "Yếu tố tiếp xúc dị nguyên", "Thức ăn, thuốc, môi trường, nghề nghiệp"),
        ("allergy_tests", "Xét nghiệm dị ứng", "Test lẩy da, IgE đặc hiệu nếu có"),
    ]),
    _t("BA_26_LAO", "Bệnh án Lao", "Lao", [
        ("tb_exposure", "Tiền sử tiếp xúc lao", "Tiếp xúc nguồn lây, thời gian, yếu tố nguy cơ"),
        ("tb_treatment_history", "Tiền sử điều trị lao", "Phác đồ, thời gian, tuân thủ điều trị"),
        ("sputum_test", "Xét nghiệm đờm", "AFB, Xpert MTB/RIF, nuôi cấy"),
    ]),
    _t("BA_27_LAO_KHOA", "Bệnh án Lão khoa", "Lão khoa", [
        ("geriatric_syndrome", "Hội chứng lão khoa", "Sa sút trí tuệ, són tiểu, suy yếu, loét do tì đè"),
        ("cognitive_assessment", "Đánh giá nhận thức", "MMSE, Mini-Cog nếu có"),
        ("fall_risk", "Nguy cơ té ngã", "Số lần té ngã, yếu tố nguy cơ"),
        ("polypharmacy", "Đa dược", "Số thuốc đang dùng, nguy cơ tương tác"),
    ]),
    _t("BA_28_BONG", "Bệnh án Bỏng", "Bỏng", [
        ("burn_cause", "Nguyên nhân bỏng", "Bỏng nhiệt, hóa chất, điện, thời gian tiếp xúc"),
        ("burn_area", "Diện tích bỏng (quy tắc 9)", "Phần trăm diện tích bỏng theo vùng cơ thể"),
        ("burn_depth", "Độ sâu bỏng", "Độ I, II, III, IV"),
    ]),
    _t("BA_29_CHAN_THUONG_CHINH_HINH", "Bệnh án Chấn thương chỉnh hình", "Chấn thương chỉnh hình", [
        ("trauma_history", "Cơ chế chấn thương", "Tai nạn sinh hoạt, giao thông, thể thao, lực tác động"),
        ("fracture_exam", "Khám chấn thương – xương khớp", "Biến dạng, sưng nề, điểm đau chói, cử động bất thường"),
        ("neurovascular_exam", "Tuần hoàn – thần kinh chi", "Mạch mu chân/quay, cảm giác, vận động ngón"),
    ]),
]

# Consistency guards (fail fast at import time if the dataset is edited wrongly).
assert len(DRUGS) == 10, "Seed dataset must contain exactly 10 drugs"
assert len({d["generic_name"] for d in DRUGS}) == 10
assert len({t["template_id"] for t in MEDICAL_RECORD_TEMPLATES}) == len(MEDICAL_RECORD_TEMPLATES)
_DRUG_NAMES = {d["generic_name"] for d in DRUGS}
for _row in DRUG_BRANDS:
    assert _row["generic_name"] in _DRUG_NAMES, _row
for _row in DRUG_INTERACTIONS:
    assert _row["drug_a"] in _DRUG_NAMES and _row["drug_b"] in _DRUG_NAMES, _row
