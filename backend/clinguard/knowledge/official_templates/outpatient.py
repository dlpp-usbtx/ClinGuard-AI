"""Outpatient, commune health station and traditional medicine forms, 15–20/BV1."""

from .common import (
    GENERAL_EXAM,
    ORGAN_EXAM,
    RECORD_HANDOVER,
    complaint,
    field,
    history,
    narrative,
    outpatient_administrative,
    outpatient_assessment,
    outpatient_summary,
    section,
    shared,
    template,
)
from .inpatient import CHILD_HISTORY


def _outpatient_sections(*, dental=False):
    findings = (
        (
            narrative("dental_exam", "Khám chuyên khoa – răng, lợi, hàm mặt và niêm mạc miệng"),
            field("dental_lesion_diagram", "Ghi chú hình vẽ và vị trí tổn thương", "list"),
            narrative("clinical_summary", "Tóm tắt bệnh án"),
        )
        if dental else ORGAN_EXAM
    )
    return (
        outpatient_administrative(),
        complaint("II. Lý do vào viện"),
        history("III. Hỏi bệnh"),
        section("examination", "IV. Khám bệnh", (*GENERAL_EXAM, *findings, *outpatient_assessment())),
        outpatient_summary(),
    )


def _commune_sections():
    return (
        shared("administrative", "A. Hành chính", omit=("health_department", "hospital", "archive_number"), extra=(
            field("health_center", "Trung tâm y tế"),
            field("health_station", "Trạm y tế xã, phường"),
            field("station_admission_id", "Số nhập trạm"),
            field("visited_at", "Thời điểm đến khám", "datetime-local"),
        )),
        complaint("B.I. Lý do vào trạm", field_label="Lý do vào trạm", illness_day=True),
        history("B.II. Hỏi bệnh"),
        section("examination", "B.III. Khám bệnh", (
            *GENERAL_EXAM,
            narrative("clinical_examination", "Khám các bộ phận"),
            narrative("clinical_summary", "Tóm tắt bệnh án"),
        )),
        shared("diagnosis", "B.IV. Chẩn đoán khi vào trạm"),
        shared("prognosis"),
        shared("plan"),
    )


def _traditional_header(outpatient):
    if outpatient:
        return (
            outpatient_administrative("Phần I · I. Hành chính"),
            section("patient_management", "Phần I · II. Quản lý người bệnh", (
                field("refer_from", "Nơi giới thiệu"),
                field("outpatient_started_on", "Điều trị ngoại trú từ ngày", "date"),
                field("outpatient_ended_on", "Điều trị ngoại trú đến ngày", "date"),
                field("treatment_days", "Tổng số ngày điều trị", "integer"),
            )),
            shared("administrative_diagnosis", "Phần I · III. Chẩn đoán", omit=(
                "ward_admission_diagnosis", "procedure", "surgery", "adverse_event", "complication",
            ), extra=(field("administrative_traditional_diagnosis", "Chẩn đoán y học cổ truyền và mã"),)),
            section("discharge", "Phần I · IV. Kết quả điều trị", (
                field("treatment_outcome", "Kết quả điều trị"),
                field("follow_up_appointment", "Hẹn khám lại", "date"),
            )),
        )
    return (
        shared("administrative", "Phần I · I. Hành chính"),
        shared("patient_management", "Phần I · II. Quản lý người bệnh"),
        shared("administrative_diagnosis", "Phần I · III. Chẩn đoán", extra=(
            field("administrative_traditional_diagnosis", "Chẩn đoán y học cổ truyền và mã"),
        )),
        shared("discharge", "Phần I · IV. Tình trạng ra viện"),
    )


_TRADITIONAL_ASSESSMENT = (
    section("traditional_observation", "B.I. Vọng chẩn", (
        narrative("body_shape", "Hình thái, tư thế và vận động"),
        narrative("vitality", "Thần"),
        narrative("complexion", "Sắc"),
        narrative("eyes_nose_mouth", "Mắt, mũi, môi miệng và da"),
        narrative("tongue_body", "Chất lưỡi và sắc lưỡi"),
        narrative("tongue_coating", "Rêu lưỡi"),
        narrative("observed_secretions", "Chất tiết hoặc chất thải quan sát được"),
    )),
    section("traditional_listening", "B.II. Văn chẩn", (
        narrative("voice", "Tiếng nói"),
        narrative("breathing_sound", "Tiếng thở, ho và các âm thanh khác"),
        narrative("body_odors", "Mùi cơ thể, hơi thở và chất thải"),
    )),
    section("traditional_inquiry", "B.III. Vấn chẩn", (
        narrative("cold_and_heat", "Hàn nhiệt"),
        narrative("sweating", "Mồ hôi"),
        narrative("traditional_pain", "Đau đầu, đau mình, ngực, bụng, lưng và tay chân"),
        narrative("appetite_and_thirst", "Ăn uống, khẩu vị và khát"),
        narrative("sleep", "Ngủ"),
        narrative("bowel_and_urine", "Đại tiện và tiểu tiện"),
        narrative("menstruation_and_discharge", "Kinh nguyệt, đới hạ"),
        narrative("traditional_other_symptoms", "Các biểu hiện khác"),
    )),
    section("traditional_palpation", "B.IV. Thiết chẩn", (
        narrative("palpation", "Xúc chẩn – da, tay chân, bụng và điểm đau"),
        narrative("left_pulse", "Mạch tay trái – thốn, quan, xích"),
        narrative("right_pulse", "Mạch tay phải – thốn, quan, xích"),
        narrative("macro_pulse", "Đại khán mạch"),
    )),
    section("traditional_summary", "B.V. Tóm tắt tứ chẩn", (
        narrative("four_diagnoses_summary", "Tóm tắt tứ chẩn"),
    )),
    section("traditional_reasoning", "B.VI. Biện chứng luận trị", (
        narrative("pattern_reasoning", "Biện chứng luận trị"),
    )),
    section("traditional_diagnosis", "B.VII. Chẩn đoán Y học cổ truyền", (
        narrative("traditional_disease_name", "Bệnh danh"),
        narrative("eight_principles", "Bát cương"),
        narrative("traditional_etiology", "Nguyên nhân bệnh"),
        narrative("viscera_pattern", "Tạng phủ"),
        narrative("meridian_pattern", "Kinh mạch"),
        narrative("disease_location_pattern", "Định vị theo Vệ, Khí, Dinh, Huyết"),
    )),
    section("traditional_treatment", "C.I. Điều trị Y học cổ truyền", (
        narrative("traditional_treatment_method", "Pháp điều trị"),
        narrative("traditional_prescription", "Phương thuốc"),
        field("non_drug_therapy", "Phương pháp điều trị không dùng thuốc", "list"),
    )),
    section("plan", "C.II. Điều trị Y học hiện đại", (
        narrative("treatment_plan", "Hướng điều trị, chế độ dinh dưỡng và chăm sóc"),
        field("record_written_on", "Ngày lập bệnh án", "date"),
        field("record_author", "Họ tên bác sĩ làm bệnh án"),
    )),
    shared("prognosis", "C.III. Dự hậu (tiên lượng)"),
)


def _traditional_sections(*, outpatient=False, pediatric=False):
    family_history = CHILD_HISTORY if pediatric else ()
    return (
        *_traditional_header(outpatient),
        complaint("A.I. Lý do vào viện"),
        section("present_illness", "A.II. Bệnh sử", (
            narrative("history_of_present_illness", "Diễn biến bệnh sử"),
        ), default_open=True),
        section("history", "A.III. Tiền sử", (
            narrative("personal_history", "Tiền sử bản thân"),
            narrative("family_history", "Tiền sử gia đình"),
            field("allergies", "Dị ứng (dị nguyên)", "list", extract=True),
            narrative("allergy_denial", "Xác nhận không có dị ứng"),
            field("current_meds", "Thuốc đang dùng", "list", extract=True),
            *family_history,
        ), default_open=True),
        section("examination", "A.IV. Khám bệnh", (*GENERAL_EXAM, *ORGAN_EXAM)),
        section("paraclinical", "A.V. Cận lâm sàng", (
            narrative("tests_to_order", "Các xét nghiệm cần làm"),
            narrative("diagnostic_test_results", "Kết quả cận lâm sàng"),
        )),
        section("clinical_summary", "A.VI. Tóm tắt bệnh án và chẩn đoán Y học hiện đại", (
            narrative("clinical_summary", "Tóm tắt bệnh án"),
            narrative("primary_diagnosis", "Bệnh chính theo Y học hiện đại"),
            narrative("additional_diagnoses", "Bệnh kèm theo"),
            narrative("differential_diagnoses", "Chẩn đoán phân biệt"),
        )),
        *_TRADITIONAL_ASSESSMENT,
        section("summary", "Phần III · Tổng kết bệnh án", (
            field("summary_complaint", "Lý do vào viện"),
            field("course_summary", "Diễn biến lâm sàng", "textarea"),
            field("summary_test_results", "Tóm tắt kết quả cận lâm sàng", "textarea"),
            field("summary_admission_diagnosis", "Chẩn đoán vào viện – Y học hiện đại và Y học cổ truyền", "textarea"),
            field("treatment_given", "Phương pháp điều trị", "textarea"),
            field("summary_outcome", "Kết quả điều trị"),
            field("summary_discharge_diagnosis", "Chẩn đoán ra viện – Y học hiện đại và Y học cổ truyền", "textarea"),
            field("discharge_condition", "Tình trạng ra viện, hướng điều trị tiếp và dặn dò", "textarea"),
            *RECORD_HANDOVER,
        )),
    )


# Pages 61–90 of the published annex, in the order of its index.
OUTPATIENT_TEMPLATES = (
    template(15, "Ngoại trú chung", "Ngoại trú", _outpatient_sections()),
    template(16, "Ngoại trú Răng Hàm Mặt", "Răng Hàm Mặt", _outpatient_sections(dental=True)),
    template(17, "dùng cho tuyến xã/phường", "Tuyến xã/phường", _commune_sections()),
    template(18, "Nội trú Y học cổ truyền", "Y học cổ truyền", _traditional_sections()),
    template(19, "Ngoại trú Y học cổ truyền", "Y học cổ truyền", _traditional_sections(outpatient=True)),
    template(20, "Nội trú Nhi Y học cổ truyền", "Y học cổ truyền", _traditional_sections(pediatric=True)),
)
