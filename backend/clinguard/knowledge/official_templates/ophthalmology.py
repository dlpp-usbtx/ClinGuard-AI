"""Ophthalmology forms 21–26/BV1, Appendix XXVIII, PDF pages 91–131."""

from .common import (
    GENERAL_EXAM,
    ORGAN_EXAM,
    RECORD_HANDOVER,
    complaint,
    field,
    history,
    inpatient_header,
    narrative,
    section,
    template,
)


_VISION = (
    ("visual_acuity_uncorrected", "Thị lực không kính"),
    ("pinhole_acuity", "Thị lực qua lỗ"),
    ("visual_acuity_corrected", "Thị lực có kính"),
    ("intraocular_pressure", "Nhãn áp – giá trị và phương pháp đo"),
)
_STRUCTURES = (
    ("eyelid", "Mi mắt"),
    ("conjunctiva", "Kết mạc"),
    ("cornea", "Giác mạc"),
    ("sclera", "Củng mạc"),
    ("anterior_chamber", "Tiền phòng"),
    ("iris", "Mống mắt và thể mi"),
    ("pupil", "Đồng tử và phản xạ"),
    ("lens", "Thể thủy tinh"),
    ("vitreous", "Dịch kính"),
    ("fundus", "Đáy mắt và võng mạc"),
)


def _eye_sections(label, measurements, findings):
    # The form repeats each measure for both eyes. Keep laterality explicit for manual review.
    sections = []
    for side, name in (("right", "Mắt phải"), ("left", "Mắt trái")):
        fields = [
            narrative(f"eye_{side}_{key}", f"{title} · {name}", extract=False)
            for key, title in (*measurements, *findings)
        ]
        sections.append(section(f"eye_{side}", f"{label} · {name}", fields))
    return tuple(sections)


def _eye_general_exam(label):
    return section("examination", f"{label} · Toàn thân", (
        *GENERAL_EXAM,
        *ORGAN_EXAM,
        narrative("ophthalmic_exam", "Nhận xét khám mắt được nêu trong hội thoại"),
    ))


_EYE_HISTORY = (
    narrative("eye_personal_history", "Tiền sử bệnh mắt, chấn thương và điều trị trước đây"),
    narrative("eye_family_history", "Bệnh mắt trong gia đình"),
)


def _eye_summary():
    return section("summary", "C. Tổng kết bệnh án", (
        field("final_ophthalmic_diagnosis", "Chẩn đoán bệnh chính – lâm sàng và nguyên nhân", "textarea"),
        field("summary_discharge_diagnosis", "Chẩn đoán khi ra viện và mã"),
        field("treatment_given", "Quá trình và phương pháp điều trị", "textarea"),
        field("ophthalmic_operations", "Ngày phẫu thuật · thủ thuật/phẫu thuật · phẫu thuật viên", "list"),
        field("right_discharge_vision", "Thị lực và nhãn áp ra viện · Mắt phải"),
        field("left_discharge_vision", "Thị lực và nhãn áp ra viện · Mắt trái"),
        field("discharge_condition", "Tình trạng ra viện và kết quả điều trị", "textarea"),
        field("follow_up_plan", "Hướng điều trị tiếp và tái khám", "textarea"),
        *RECORD_HANDOVER,
    ))


def _monitoring():
    return section("treatment_monitoring", "Theo dõi điều trị", (
        field("eye_monitoring", "Ngày giờ · xét nghiệm · diễn biến bệnh · y lệnh", "list"),
    ))


def _eye_next_steps():
    return (
        section("paraclinical", "B.IV. Các xét nghiệm cần làm", (
            narrative("tests_to_order", "Xét nghiệm và thăm dò chuyên khoa cần làm"),
            field("eye_test_results", "Kết quả xét nghiệm và hình ảnh", "textarea"),
        )),
        section("clinical_summary", "B.V. Tóm tắt bệnh án", (
            narrative("clinical_summary", "Tóm tắt bệnh án"),
        )),
        section("diagnosis", "B.VI. Chẩn đoán", (
            narrative("primary_diagnosis", "Bệnh chính"),
            narrative("additional_diagnoses", "Bệnh kèm theo"),
            narrative("differential_diagnoses", "Chẩn đoán phân biệt"),
        )),
        section("prognosis", "B.VII. Tiên lượng", (narrative("prognosis", "Tiên lượng"),)),
        section("plan", "B.VIII. Điều trị", (
            narrative("treatment_plan", "Hướng và phương pháp điều trị"),
            field("record_author", "Họ tên bác sĩ làm bệnh án"),
        )),
        _eye_summary(),
    )


def _trauma_or_retina(*, trauma):
    findings = (
        (*_STRUCTURES, ("motility", "Vận nhãn"), ("orbital_exam", "Hốc mắt"))
        if trauma else (
            *_STRUCTURES[:-1],
            ("retinal_vessels", "Mạch máu võng mạc"),
            ("optic_disc", "Đĩa thị và gai thị"),
            ("macula", "Hoàng điểm"),
            ("retinal_periphery", "Võng mạc chu biên, xuất huyết hoặc bong võng mạc"),
            ("motility", "Vận nhãn"),
            ("orbital_exam", "Hốc mắt"),
        )
    )
    history_extra = (
        narrative("ocular_injury", "Nguyên nhân, cơ chế và thời gian chấn thương mắt"),
        narrative("prior_trauma_treatment", "Sơ cứu, điều trị trước đó và diễn biến sau điều trị"),
    ) if trauma else (
        narrative("retinal_symptoms", "Diễn biến giảm thị lực, khuyết thị trường và các triệu chứng tại mắt"),
    )
    return (
        *inpatient_header(surgical=True),
        complaint("B.I. Lý do vào viện", illness_day=True),
        history("B.II. Hỏi bệnh", (*_EYE_HISTORY, *history_extra)),
        *_eye_sections("B.III. Khám mắt", (*_VISION, ("visual_field", "Thị trường")), findings),
        _eye_general_exam("B.III. Khám bệnh"),
        *_eye_next_steps(),
    )


def _anterior_segment():
    return (
        *inpatient_header(surgical=True),
        complaint("B.1. Lý do vào viện"),
        history("B.2–3. Bệnh sử và tiền sử", _EYE_HISTORY),
        *_eye_sections("B.4. Khám mắt", (
            *_VISION, ("near_vision", "Thị lực nhìn gần"), ("motility", "Lác và vận nhãn"),
            ("lacrimal_system", "Lệ đạo – bơm lệ quản và trào lệ"),
        ), (*_STRUCTURES, ("red_reflex", "Ánh đồng tử"))),
        _eye_general_exam("B.4. Khám bệnh"),
        section("paraclinical", "B.5. Cận lâm sàng", (
            narrative("diagnostic_test_results", "Kết quả xét nghiệm, chẩn đoán hình ảnh và thăm dò"),
        )),
        section("clinical_summary", "B.6. Tóm tắt bệnh án", (narrative("clinical_summary", "Tóm tắt bệnh án"),)),
        section("diagnosis", "B.7. Chẩn đoán", (
            narrative("primary_diagnosis", "Chẩn đoán chính"),
            narrative("additional_diagnoses", "Chẩn đoán kèm theo"),
            narrative("differential_diagnoses", "Chẩn đoán phân biệt"),
        )),
        section("plan", "B.8. Hướng điều trị", (narrative("treatment_plan", "Hướng điều trị"),)),
        _monitoring(),
        _eye_summary(),
    )


def _glaucoma():
    return (
        *inpatient_header(surgical=True),
        section("complaint", "B.I. Lý do đi khám", (
            narrative("chief_complaint", "Lý do đi khám"),
            narrative("ocular_pain", "Nhức mắt"),
            narrative("visual_symptoms", "Mờ mắt và cách khởi phát"),
            narrative("photophobia_and_tearing", "Sợ ánh sáng và chảy nước mắt"),
            narrative("red_eye", "Đỏ mắt"),
            narrative("systemic_symptoms", "Triệu chứng toàn thân và triệu chứng khác"),
        ), default_open=True),
        history("B.II. Quá trình bệnh lý", (
            narrative("prior_ophthalmic_facility", "Thời gian xuất hiện và cơ sở đã khám"),
            narrative("prior_glaucoma_procedures", "Phẫu thuật, thủ thuật hoặc laser đã thực hiện"),
            narrative("prior_iop_medication", "Thuốc hạ nhãn áp đã dùng và đường dùng"),
        )),
        section("eye_history", "B.III–V. Tiền sử bệnh mắt, toàn thân và gia đình", _EYE_HISTORY),
        *_eye_sections("B.VI. Khám mắt", _VISION, (
            *_STRUCTURES,
            ("angle", "Góc tiền phòng"),
            ("optic_disc", "Đĩa thị giác, C/D và mạch máu"),
            ("visual_field", "Thị trường"),
            ("motility", "Vận nhãn và lác"),
            ("globe_and_orbit", "Nhãn cầu và hốc mắt"),
        )),
        _eye_general_exam("B.VI. Khám bệnh"),
        section("paraclinical", "B.VII. Các xét nghiệm cần làm", (
            narrative("tests_to_order", "Các xét nghiệm và thăm dò"),
        )),
        section("diagnosis", "B.VIII. Chẩn đoán", (
            narrative("primary_diagnosis", "Bệnh chính"),
            narrative("additional_diagnoses", "Bệnh mắt kèm theo"),
            narrative("systemic_diagnoses", "Bệnh toàn thân"),
        )),
        section("plan", "B.IX. Chỉ định điều trị", (narrative("treatment_plan", "Chỉ định điều trị"),)),
        section("prognosis", "B.X. Tiên lượng", (narrative("prognosis", "Tiên lượng"),)),
        _monitoring(),
        _eye_summary(),
    )


def _strabismus_or_pediatric(*, pediatric):
    history_extra = (
        narrative("pregnancy_and_birth_history", "Tiền sử thai nghén, sinh và cân nặng lúc sinh"),
        narrative("developmental_history", "Phát triển vận động và trí tuệ"),
    ) if pediatric else (
        narrative("strabismus_onset", "Lác hoặc sụp mi bẩm sinh hay mắc phải, thời điểm khởi phát"),
        narrative("prior_strabismus_treatment", "Điều trị lác, sụp mi hoặc nhược thị trước đây"),
    )
    motility = (
        ("ocular_motility", "Vận nhãn ngoại lai và vận nhãn nội tại"),
        ("ocular_alignment", "Tư thế, độ lác và điểm cận quy tụ"),
        ("binocular_vision", "Thị giác hai mắt và thị giác lập thể"),
        ("levator_function", "Sụp mi và chức năng cơ nâng mi"),
    )
    return (
        *inpatient_header(surgical=True),
        complaint("B.I. Lý do vào viện"),
        history("B.II. Hỏi bệnh", (*_EYE_HISTORY, *history_extra)),
        *_eye_sections("B.III. Khám mắt", _VISION, (
            *((("lacrimal_system", "Lệ đạo"), *_STRUCTURES, ("globe", "Nhãn cầu")) if pediatric else (
                ("eyelid", "Mi mắt"), ("conjunctiva", "Kết mạc"),
                ("anterior_segment", "Phần trước nhãn cầu"), ("posterior_segment", "Phần sau nhãn cầu"),
            )),
            *motility,
        )),
        _eye_general_exam("B.III. Khám bệnh"),
        section("paraclinical", "B.IV. Xét nghiệm cần làm", (narrative("tests_to_order", "Các xét nghiệm cần làm"),)),
        section("diagnosis", "B.V. Chẩn đoán", (
            narrative("primary_diagnosis", "Bệnh chính"),
            narrative("additional_diagnoses", "Bệnh kèm theo"),
            narrative("differential_diagnoses", "Chẩn đoán phân biệt"),
        )),
        section("plan", "B.VI. Điều trị", (
            narrative("treatment_plan", "Phương pháp điều trị chính"),
            narrative("nutrition_plan", "Chế độ ăn uống"),
            narrative("care_plan", "Chế độ chăm sóc"),
        )),
        section("prognosis", "B.VII. Tiên lượng", (narrative("prognosis", "Tiên lượng"),)),
        _monitoring(),
        _eye_summary(),
    )


# Use the official index code for Lác. Its cover repeats the Glôcôm code.
OPHTHALMOLOGY_TEMPLATES = (
    template(21, "Mắt (chấn thương)", "Mắt", _trauma_or_retina(trauma=True)),
    template(22, "Mắt (Bán phần trước)", "Mắt", _anterior_segment()),
    template(23, "Mắt (Đáy mắt)", "Mắt", _trauma_or_retina(trauma=False)),
    template(24, "Mắt (Glôcôm)", "Mắt", _glaucoma()),
    template(25, "Mắt (Lác)", "Mắt", _strabismus_or_pediatric(pediatric=False)),
    template(26, "Mắt trẻ em", "Mắt", _strabismus_or_pediatric(pediatric=True)),
)
