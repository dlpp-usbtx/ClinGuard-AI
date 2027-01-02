"""Digital forms for the 22 BA and 7 CK documents in Phu luc 2. Mau benh an."""

from clinguard.knowledge.official_templates import OFFICIAL_RECORD_TEMPLATES
from clinguard.knowledge.official_templates.common import (
    CORE_HISTORY, GENERAL_EXAM, complaint, field, history, narrative, outpatient_summary, section,
)

_BASE = {int(t["schema_json"]["official_code"].split("/")[0]): t for t in OFFICIAL_RECORD_TEMPLATES}

# The source filenames are also used as an allowlist by the Word download endpoint.
_SPECS = (
    ("BA-01. Benh an Nội khoa.docx", "Nội khoa", 1),
    ("BA-02. Benh an Ngoai khoa.docx", "Ngoại khoa", 10),
    ("BA-03. Benh an san khoa.doc", "Sản khoa", 5),
    ("BA-04. Benh an Nhi khoa.doc", "Nhi khoa", 2),
    ("BA-05. Benh an so sinh.docx", "Sơ sinh", 6),
    ("BA-06. Benh an phu khoa.docx", "Phụ khoa", 4),
    ("BA-07. Benh an Bong.docx", "Bỏng", 11),
    ("BA-08. Benh an ung buou.docx", "Ung bướu", 12),
    ("BA-09. Benh an Tam than.docx", "Tâm thần", 7),
    ("BA-10. Benh an Da lieu.docx", "Da liễu", 8),
    ("BA-11. Benh an Mat.docx", "Mắt", 22),
    ("BA-12. Benh an RHM.docx", "Răng Hàm Mặt", 13),
    ("BA-13. Benh an TMH.docx", "Tai Mũi Họng", 14),
    ("BA-14. Benh an PHCN.docx", "Phục hồi chức năng", 27),
    ("BA-15. Benh an PHCN Nhi.doc", "Phục hồi chức năng nhi", 28),
    ("BA-16. Benh an ngoai tru.docx", "Ngoại trú", 15),
    ("BA-17. Benh an ngoai tru Mat.docx", "Ngoại trú Mắt", 22),
    ("BA-18. Benh an ngoai tru RHM.docx", "Ngoại trú Răng Hàm Mặt", 16),
    ("BA-19. Benh an ngoai tru PHCN.docx", "Ngoại trú Phục hồi chức năng", 29),
    ("BA-20. Benh an Cap cuu.docx", "Cấp cứu", 1),
    ("BA-21. Benh an Cap cuu Ngoai vien.docx", "Cấp cứu ngoại viện", 1),
    ("BA-22. Benh an tuyen xa phuong.docx", "dùng cho tuyến xã/phường", 17),
    ("CK-01. Bệnh án Mắt Lác vận nhãn (Trung chỉnh).docx", "Mắt (Lác vận nhãn)", 25),
    ("CK-02. Bệnh án Mắt Chấn thương (Trung chỉnh).docx", "Mắt (Chấn thương)", 21),
    ("CK-03. Bệnh án Mắt Glocom (Trung chỉnh).docx", "Mắt (Glôcôm)", 24),
    ("CK-04. Bệnh án Mắt đục T3 (Trung chỉnh).docx", "Mắt (Thể thủy tinh)", 22),
    ("CK-05. Bệnh án Mắt đáy mắt (Trung chỉnh) - for merge.docx", "Mắt (Đáy mắt)", 23),
    ("CK-06. Bệnh án Mắt Bán phần trước (Trung chỉnh).doc", "Mắt (Bán phần trước)", 22),
    ("CK-07. Bệnh án Mắt Khúc xạ (Trung chỉnh).docx", "Mắt (Phẫu thuật khúc xạ)", 22),
)


def _update(original, *, label=None, fields=None):
    return {**original, "label": label or original["label"],
            "fields": list(original["fields"] if fields is None else fields)}


def _fields(sections, key):
    return next((s["fields"] for s in sections if s["key"] == key), [])


def _prehospital(admin):
    keys = {"full_name", "age", "address", "phone", "sex", "occupation"}
    return [
        section("administrative", "Thông tin về người bệnh", [f for f in admin if f["key"] in keys]),
        section("dispatch", "Thời gian, địa điểm, quãng đường cấp cứu", (
            field("call_at", "Thời điểm nhận cuộc gọi", "datetime-local"),
            field("arrival_scene_at", "Thời điểm đến hiện trường", "datetime-local"),
            field("hospital_at", "Thời điểm đến bệnh viện", "datetime-local"),
            field("return_at", "Thời điểm quay về cơ sở", "datetime-local"),
            field("scene_type", "Hiện trường cấp cứu"), field("scene_address", "Địa chỉ cấp cứu"),
            field("distances", "Quãng đường (km) — xuất phát đến hiện trường, hiện trường đến bệnh viện, bệnh viện đến trạm", "list"),
        )),
        complaint("Lý do gọi cấp cứu", field_label="Lý do gọi cấp cứu"),
        section("injury", "Vị trí và nguyên nhân tổn thương", (
            narrative("injury_location", "Vị trí tổn thương"), narrative("injury_cause", "Nguyên nhân hoặc nhóm bệnh lý"),
        )),
        history("Tiền sử, bệnh sử", fields=CORE_HISTORY),
        section("examination", "Khám và chẩn đoán", (
            *GENERAL_EXAM, field("glasgow", "Điểm Glasgow", "integer"),
            field("spo2", "SpO₂ (%)", "number"),
            narrative("primary_diagnosis", "Chẩn đoán ban đầu"),
        )),
        section("plan", "Xử trí cấp cứu", (narrative("treatment_plan", "Xử trí đã thực hiện"),)),
        section("outcome", "Kết quả xử trí và tình trạng sau cấp cứu", (
            field("initial_outcome", "Kết quả xử trí ban đầu"), field("post_glasgow", "Glasgow sau cấp cứu", "integer"),
            field("post_vitals", "Mạch, huyết áp, nhịp thở, SpO₂, nhiệt độ sau cấp cứu"),
        )),
        section("handover", "Đến cơ sở y tế và bàn giao", (
            field("receiving_facility", "Nơi tiếp nhận"), field("handover_at", "Thời điểm bàn giao", "datetime-local"),
            field("receiving_staff", "Người tiếp nhận"), field("transporting_staff", "Người chuyển người bệnh"),
        )),
    ]


_OUTPATIENT = {"BA-16", "BA-17", "BA-18", "BA-19", "BA-22"}
_EYE = {"BA-11", "BA-17", *(f"CK-{i:02d}" for i in range(1, 8))}
_DEATH = {"death_at", "death_within_admission", "death_cause"}
_CONFIRMED_DIAGNOSIS = (
    narrative("primary_diagnosis", "Chẩn đoán lúc vào viện"),
    field("admission_icd", "Mã ICD lúc vào viện"),
    narrative("differential_diagnoses", "Chẩn đoán phân biệt"),
    narrative("confirmed_diagnosis", "Chẩn đoán xác định và bệnh kèm theo"),
    field("confirmed_icd", "Mã ICD xác định"),
)
_EYE_DETAILS = {
    "CK-04": (
        ("lens_opacity", "Độ đục và vị trí đục thể thủy tinh"),
        ("lens_biometry", "Sinh trắc nhãn cầu và công suất thể thủy tinh nhân tạo"),
        ("iol", "Loại thể thủy tinh nhân tạo và kết quả sau mổ"),
    ),
    "CK-07": (
        ("refraction", "Khúc xạ chủ quan và khách quan – cầu, trụ, trục"),
        ("corneal_topography", "Bản đồ giác mạc và độ dày giác mạc"),
        ("refractive_surgery", "Phương pháp phẫu thuật khúc xạ, thông số và kết quả"),
    ),
    "BA-11": (("corrected_vision_review", "Thị lực chỉnh kính khi đánh giá"),),
    "BA-17": (("corrected_vision_review", "Thị lực chỉnh kính khi khám ngoại trú"),),
}


def _sections(code, base):
    original = base["schema_json"]["form_sections"]
    admin = [f for f in _fields(original, "administrative") if f["key"] not in {
        "phone", "nationality", "foreign_national", "insurance_valid_until",
    }]
    admin.extend((
        field("phone", "Điện thoại người bệnh"),
        field("nationality", "Quốc tịch"),
        field("national_id_or_passport", "Căn cước, hộ chiếu hoặc số định danh"),
    ))
    if code in {"BA-04", "BA-15", "BA-19"}:
        admin.extend((field("father_name", "Họ tên bố"), field("mother_name", "Họ tên mẹ")))
    if code == "BA-21":
        return _prehospital(admin)
    sections = []
    for item in original:
        key = item["key"]
        if code in _OUTPATIENT and key in {"patient_management", "administrative_diagnosis", "discharge"}:
            continue
        if code in _EYE and key == "treatment_monitoring":
            continue
        if code in {"BA-14", "BA-15", "BA-19"} and key.startswith("rehab_"):
            if code == "BA-14" and key == "rehab_function_form":
                insert_at = next(i for i, prior in enumerate(sections) if prior["key"] == "diagnosis")
                sections.insert(insert_at, _update(item, label="B.IV. Lượng giá hoạt động chức năng và sự tham gia"))
            continue
        if key == "administrative":
            if code == "BA-17":
                admin.extend((field("outpatient_number", "Số bệnh án ngoại trú"), field("visit_at", "Ngày giờ đến khám", "datetime-local")))
            item = _update(item, label="A. Thông tin chung" if code in _OUTPATIENT else "A.I. Hành chính", fields=admin)
        elif key == "discharge":
            sections.extend((
                _update(item, fields=[field("outcome", "Tình trạng ra viện", "select", options=(
                    ("recovered", "Khỏi"), ("improved", "Đỡ"), ("unchanged", "Không thay đổi"),
                    ("worsened", "Nặng hơn"), ("severe_left", "Tiên lượng nặng xin về"),
                    ("died", "Tử vong"), ("unknown", "Chưa xác định"),
                ))]),
                section("mortality", "A.V. Tình hình tử vong", (
                    *[f for f in item["fields"] if f["key"] in _DEATH],
                    field("administrative_signed_on", "Ngày xác nhận", "date"),
                    field("head_of_ward", "Lãnh đạo khoa"),
                    field("hospital_director", "Đại diện cơ sở khám bệnh, chữa bệnh"),
                )),
            ))
            continue
        elif key == "patient_management":
            item = _update(item, fields=[
                *[f for f in item["fields"] if f["key"] not in {"admission_count", "hospital_transfer_level"}],
                field("referring_facility_code", "Mã cơ sở chuyển đến"),
                field("receiving_facility_code", "Mã cơ sở chuyển đi"),
            ])
        elif key == "administrative_diagnosis":
            item = _update(item, fields=[
                field("ward_admission_diagnosis", "Chẩn đoán vào viện và mã ICD"),
                *[f for f in item["fields"] if f["key"] not in {"ward_admission_diagnosis", "referral_diagnosis", "emergency_diagnosis"}],
                field("pathology", "Giải phẫu bệnh khi có sinh thiết"),
            ])
        elif key == "complaint":
            item = complaint("B.I. Lý do vào viện, vấn đề sức khỏe", field_label="Lý do vào viện, vấn đề sức khỏe")
        elif key == "examination" and code in _OUTPATIENT:
            item = _update(item, label="B.III. Khám bệnh")
        elif key == "examination" and code == "BA-02":
            item = _update(item, label="B.III. Khám lâm sàng")
        elif key == "history":
            item = _update(item, label="B.II. Hỏi bệnh", fields=[
                *item["fields"], narrative("prior_care", "Chẩn đoán và điều trị tại cơ sở khác trước khi đến"),
            ])
        elif key == "diagnosis":
            common_keys = {"primary_diagnosis", "differential_diagnoses", "additional_diagnoses"}
            item = _update(item, fields=[*_CONFIRMED_DIAGNOSIS, *[f for f in item["fields"] if f["key"] not in common_keys]])
        elif key == "summary":
            item = _update(item, label="C. Tổng kết bệnh án", fields=[
                *item["fields"], field("summary_main_findings", "Những dấu hiệu lâm sàng chính đã ghi nhận", "textarea"),
            ])
        elif key == "plan":
            if code == "BA-14":
                item = _update(item, label="B.VII. Kế hoạch điều trị, phục hồi chức năng")
            elif code == "BA-15":
                item = _update(item, label="B.VI. Kế hoạch điều trị, phục hồi chức năng")
            elif code.startswith("BA-"):
                item = _update(item, label="B.VI. Kế hoạch điều trị")
        if code in _EYE and key.startswith("eye_"):
            side = "right" if key == "eye_right" else "left"
            item = _update(item, fields=[
                *item["fields"], *(field(f"eye_{side}_{k}", label, "textarea") for k, label in _EYE_DETAILS.get(code, ())),
            ])
        sections.append(item)

    if code == "BA-20":
        sections = [s for s in sections if s["key"] != "prognosis"]
        for i, item in enumerate(sections):
            if item["key"] == "diagnosis":
                sections[i] = _update(item, label="B.IV. Chẩn đoán khi vào khoa cấp cứu")
            elif item["key"] == "plan":
                sections[i] = section("plan", "B.V. Kế hoạch điều trị", (
                    narrative("treatment_plan", "Điều trị tại khoa cấp cứu"),
                    narrative("emergency_treatment_given", "Điều trị đã thực hiện"),
                    narrative("emergency_conclusion", "Kết luận sau điều trị"),
                    field("outpatient_disposition", "Chuyển sang khám ngoại trú"),
                    field("admission_reason", "Yêu cầu và lý do nhập viện"),
                    field("transfer_facility", "Cơ sở chuyển đến và tình trạng khi chuyển"),
                ))
    elif code == "BA-03":
        index = next(i for i, s in enumerate(sections) if s["key"] == "examination")
        sections[index] = section("examination", "B.III. Thông tin tại khoa khám bệnh", _fields(sections, "examination"))
        labor = next(i for i, s in enumerate(sections) if s["key"] == "labor_monitoring")
        sections.insert(labor, section("delivery_ward", "B.IV. Thông tin tại khoa đẻ", (
            field("delivery_ward_admitted_at", "Thời điểm vào khoa đẻ", "datetime-local"),
            narrative("delivery_ward_obstetric_exam", "Khám sản khoa tại khoa đẻ"),
            narrative("delivery_ward_tests", "Xét nghiệm, cận lâm sàng cần làm"),
            narrative("delivery_ward_summary", "Tóm tắt bệnh án tại khoa đẻ"),
            narrative("delivery_ward_diagnosis", "Chẩn đoán tại khoa đẻ và mã ICD"),
            narrative("delivery_ward_prognosis", "Tiên lượng sinh"),
            narrative("delivery_ward_plan", "Kế hoạch điều trị tại khoa đẻ"),
        )))
        sections[labor + 1] = _update(sections[labor + 1], label="C. Tổng kết bệnh án – Mẹ và trẻ sơ sinh")
    elif code == "BA-05":
        index = next(i for i, s in enumerate(sections) if s["key"] == "summary")
        sections[index:index] = [
            section("diagnosis", "B.IV. Chẩn đoán khi vào khoa điều trị", _CONFIRMED_DIAGNOSIS),
            section("prognosis", "B.V. Tiên lượng", (narrative("prognosis", "Tiên lượng"),)),
            section("plan", "B.VI. Hướng điều trị tiếp theo", (narrative("treatment_plan", "Hướng điều trị tiếp theo"),)),
        ]
        index = next(i for i, s in enumerate(sections) if s["key"] == "history")
        item = sections[index]
        sections[index] = _update(item, fields=[
            *item["fields"], narrative("birth_fluid", "Tình hình thai và ối trong khi sinh"),
            narrative("neonatal_injections", "Trẻ đã được tiêm sau sinh"),
            narrative("neonatal_feeding", "Tình trạng dinh dưỡng sau sinh"),
        ])
    elif code == "BA-09":
        index = next(i for i, s in enumerate(sections) if s["key"] == "history")
        item = sections[index]
        sections[index:index+1] = [
            section("present_illness", "B.II. Bệnh sử", (
                narrative("history_of_present_illness", "Khởi phát, triệu chứng, điều trị trước đây, diễn biến và hiện tại"),
            ), default_open=True),
            _update(item, label="B.III. Tiền sử", fields=[f for f in item["fields"] if f["key"] != "history_of_present_illness"]),
        ]
        index = next(i for i, s in enumerate(sections) if s["key"] == "examination")
        item = sections[index]
        psychiatry = [f for f in item["fields"] if f["key"].startswith("psychiatric_")]
        sections[index:index+1] = [
            section("mental_examination", "B.IV. Khám tâm thần", (
                *psychiatry, narrative("psychiatric_stress", "Stress"),
                narrative("psychiatric_psychosis", "Biểu hiện loạn thần"),
                narrative("psychiatric_eating_sleep", "Ăn uống và giấc ngủ"),
            )),
            _update(item, label="B.V. Đánh giá toàn trạng và các cơ quan", fields=[
                f for f in item["fields"] if f not in psychiatry and f["key"] not in {"tests_to_order", "clinical_summary"}
            ]),
            section("social_assessment", "B.VI. Đánh giá sức khỏe xã hội", (
                narrative("family_social", "Gia đình và cộng đồng"),
                narrative("work_environment", "Môi trường học tập hoặc làm việc"),
                narrative("social_epidemiology", "Yếu tố dịch tễ và yếu tố khác"),
            )),
            section("paraclinical", "B.VII. Đánh giá cận lâm sàng", (
                narrative("tests_to_order", "Sinh hóa phân tử, hình ảnh và chức năng"),
            )),
            section("clinical_summary", "B.VIII. Tóm tắt bệnh án", (narrative("clinical_summary", "Tóm tắt bệnh án"),)),
        ]
        sections = [
            _update(s, label="B.IX. Chẩn đoán khi vào khoa điều trị") if s["key"] == "diagnosis"
            else _update(s, label="B.X. Điều trị") if s["key"] == "plan"
            else s for s in sections if s["key"] != "prognosis"
        ]
    elif code == "BA-18":
        index = next(i for i, s in enumerate(sections) if s["key"] == "examination")
        item = sections[index]
        moved = {"primary_diagnosis", "previous_management", "outpatient_discharge_diagnosis",
                 "outpatient_started_on", "outpatient_ended_on", "record_written_on", "record_author", "hospital_director"}
        sections[index:index+1] = [
            _update(item, fields=[f for f in item["fields"] if f["key"] not in moved]),
            section("diagnosis", "B.IV. Chẩn đoán", _CONFIRMED_DIAGNOSIS),
            section("plan", "B.V. Kế hoạch điều trị", (narrative("treatment_plan", "Kế hoạch điều trị Răng Hàm Mặt"),)),
            section("treatment_monitoring", "B.VI. Quá trình điều trị", (
                field("dental_treatment_rows", "Ngày · diễn biến · xử trí hoặc thủ thuật", "list"),
            )),
            section("treatment_dates", "B.VII. Thời gian điều trị", (
                *[f for f in item["fields"] if f["key"] in moved - {"primary_diagnosis", "previous_management"}],
            )),
        ]
    elif code in {"BA-11", "BA-17", "BA-14", "BA-15"}:
        if code in {"BA-11", "BA-17"}:
            diagnosis_label = "B.VI. Chẩn đoán" if code == "BA-11" else "B.IV. Chẩn đoán"
            prognosis_label = "B.VII. Tiên lượng" if code == "BA-11" else "B.V. Tiên lượng"
            plan_label = "B.VIII. Kế hoạch điều trị" if code == "BA-11" else "B.VI. Kế hoạch điều trị"
            for i, item in enumerate(sections):
                if item["key"] in {"eye_right", "eye_left"}:
                    eye = "Mắt phải" if item["key"] == "eye_right" else "Mắt trái"
                    sections[i] = _update(item, label=f"B.III. Khám bệnh · {eye}")
        else:
            diagnosis_label = "B.V. Chẩn đoán khi vào khoa điều trị" if code == "BA-14" else "B.IV. Chẩn đoán khi vào khoa điều trị"
            prognosis_label = "B.VI. Tiên lượng" if code == "BA-14" else "B.V. Tiên lượng"
            plan_label = "B.VII. Kế hoạch điều trị, phục hồi chức năng" if code == "BA-14" else "B.VI. Kế hoạch điều trị, phục hồi chức năng"
        index = next(i for i, s in enumerate(sections) if s["key"] == "diagnosis")
        sections[index] = _update(sections[index], label=diagnosis_label)
        index = next(i for i, s in enumerate(sections) if s["key"] == "plan")
        sections[index] = _update(sections[index], label=plan_label)
        sections.insert(index, section("prognosis", prognosis_label, (narrative("prognosis", "Tiên lượng"),)))
    elif code == "BA-22":
        sections.extend((
            section("treatment_monitoring", "Phiếu theo dõi điều trị", (
                field("station_treatment_rows", "Ngày giờ · diễn biến bệnh · y lệnh", "list"),
            )),
            outpatient_summary("C. Tổng kết bệnh án", extra=(
                field("station_discharged_at", "Ngày giờ ra trạm", "datetime-local"),
                field("station_treatment_days", "Tổng số ngày điều trị", "integer"),
                field("station_mortality", "Tình hình tử vong"),
            )),
        ))
    elif code == "CK-07":
        index = next(i for i, s in enumerate(sections) if s["key"] == "history")
        item = sections[index]
        sections[index] = _update(item, fields=[
            *item["fields"], narrative("refractive_onset", "Thời điểm phát hiện tật khúc xạ"),
            narrative("contact_lens_history", "Loại kính, thời gian đeo và thời điểm dừng kính tiếp xúc"),
            narrative("refraction_stability", "Thời gian ổn định khúc xạ"),
            narrative("previous_refractive_surgery", "Phương pháp phẫu thuật khúc xạ đã thực hiện"),
        ])
    return sections


FOLDER_RECORD_TEMPLATES = tuple(
    {
        "template_id": f"FOLDER_{filename[:5].replace('-', '_')}_V1",
        "name": f"Bệnh án {name}",
        "specialty": _BASE[number]["specialty"],
        "is_active": True,
        "schema_json": {
            "source": "Phu luc 2. Mau benh an",
            "source_code": filename[:5],
            "source_file": filename,
            "form_sections": _sections(filename[:5], _BASE[number]),
        },
    }
    for filename, name, number in _SPECS
)
