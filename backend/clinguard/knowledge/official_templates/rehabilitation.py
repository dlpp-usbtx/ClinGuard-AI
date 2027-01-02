"""Rehabilitation forms 27–29/BV1 and their accompanying assessment sheets."""

from .common import (
    GENERAL_EXAM,
    ORGAN_EXAM,
    RECORD_HANDOVER,
    complaint,
    field,
    history,
    inpatient_header,
    narrative,
    outpatient_administrative,
    outpatient_assessment,
    outpatient_summary,
    section,
    template,
)
from .inpatient import CHILD_HISTORY


_REHABILITATION_FINDINGS = (
    narrative("pain_assessment", "Vị trí, tính chất và mức độ đau"),
    narrative("joint_range_and_strength", "Tầm vận động khớp, cột sống và sức cơ"),
    narrative("sensory_and_motor_function", "Cảm giác, trương lực và chức năng vận động"),
    narrative("gait_and_balance", "Dáng đi, thăng bằng và khả năng di chuyển"),
    narrative("functional_limitations", "Hạn chế chức năng và sinh hoạt"),
)

_REHABILITATION_ATTACHMENTS = (
    section("rehab_function_form", "Phiếu 1 · Lượng giá hoạt động chức năng và sự tham gia", (
        field("functional_mobility", "Vận động và di chuyển", "textarea"),
        field("functional_daily_living", "Chức năng sinh hoạt hằng ngày", "textarea"),
        field("functional_cognition", "Nhận thức và giao tiếp", "textarea"),
        field("functional_other", "Các chức năng khác", "textarea"),
        field("functional_participation", "Tham gia hoạt động trong gia đình và xã hội", "textarea"),
        field("functional_environment", "Yếu tố môi trường và tiếp cận", "textarea"),
        field("functional_personal", "Yếu tố cá nhân", "textarea"),
        field("assessment_recheck", "Lần lượng giá khác – ngày, chức năng, mức tham gia và ghi chú", "list"),
        field("functional_assessed_on", "Ngày lượng giá", "date"),
        field("functional_assessed_by", "Người thực hiện"),
    )),
    section("rehab_indication_form", "Phiếu 2 · Khám và chỉ định phục hồi chức năng", (
        field("rehab_specialist_exam", "Khám chuyên khoa phục hồi chức năng", "textarea"),
        field("rehab_specialist_diagnosis", "Chẩn đoán"),
        field("rehab_technique_orders", "Ngày · phương pháp hoặc kỹ thuật · tần suất và thời gian · người chỉ định", "list"),
        field("rehab_ordered_on", "Ngày chỉ định", "date"),
        field("rehab_ordered_by", "Họ tên bác sĩ chỉ định"),
    )),
    section("rehab_performance_form", "Phiếu 3 · Thực hiện kỹ thuật phục hồi chức năng", (
        field("rehab_performance", "Ngày · diễn biến · tên kỹ thuật · thời gian · người thực hiện · bác sĩ · xác nhận", "list"),
    )),
)

_REHAB_PLAN_FIELDS = (
    narrative("rehab_main_difficulties", "Khó khăn chính trong hoạt động chức năng"),
    narrative("rehab_goals", "Mục tiêu phục hồi chức năng"),
    narrative("rehab_intervention", "Chương trình can thiệp phục hồi chức năng"),
    narrative("assistive_devices", "Dụng cụ chỉnh hình, thay thế hoặc trợ giúp"),
    narrative("treatment_plan", "Điều trị bệnh kèm theo và chế độ chăm sóc"),
)


def _rehab_summary():
    return section("summary", "C. Tổng kết bệnh án", (
        field("course_summary", "Quá trình bệnh lý và diễn biến lâm sàng", "textarea"),
        field("summary_test_results", "Kết quả cận lâm sàng có giá trị chẩn đoán, điều trị và phục hồi", "textarea"),
        field("treatment_given", "Phương pháp điều trị và phục hồi chức năng", "textarea"),
        field("discharge_condition", "Tình trạng khi ra viện – tổn thương, hoạt động, tham gia", "textarea"),
        field("follow_up_plan", "Hướng điều trị và phục hồi chức năng sau ra viện", "textarea"),
        *RECORD_HANDOVER,
    ))


def _inpatient_rehab(*, pediatric):
    child_history = (
        narrative("maternal_history", "Tiền sử thai nghén và sản khoa của mẹ"),
        *CHILD_HISTORY,
        narrative("family_development_history", "Số con và bất thường phát triển trong gia đình"),
    ) if pediatric else (
        narrative("disability_history", "Tiền sử bệnh và tình trạng khuyết tật liên quan"),
    )
    child_plan = (
        narrative("social_inclusion_plan", "Hội nhập xã hội, khả năng tham gia và cải tạo môi trường"),
    ) if pediatric else ()
    return (
        *inpatient_header(),
        complaint("B.I. Lý do vào viện"),
        history("B.II. Hỏi bệnh", child_history),
        section("examination", "B.III. Khám bệnh", (*GENERAL_EXAM, *_REHABILITATION_FINDINGS, *ORGAN_EXAM)),
        section("paraclinical", "B.IV. Xét nghiệm và cận lâm sàng", (
            narrative("diagnostic_test_results", "Kết quả xét nghiệm và cận lâm sàng"),
            narrative("tests_to_order", "Xét nghiệm, thăm dò chức năng cần thực hiện"),
        )),
        section("clinical_summary", "B.V. Tóm tắt bệnh án", (
            narrative("clinical_summary", "Tóm tắt bệnh án"),
        )),
        section("diagnosis", "B.VI. Chẩn đoán khi vào điều trị", (
            narrative("primary_diagnosis", "Bệnh chính và tổn thương cơ bản"),
            narrative("additional_diagnoses", "Bệnh lý kèm theo"),
            narrative("functional_diagnosis", "Chẩn đoán chức năng và mức độ hạn chế"),
        )),
        section("plan", "B.VII. Kế hoạch điều trị và phục hồi chức năng", (
            *_REHAB_PLAN_FIELDS,
            *child_plan,
            field("record_written_on", "Ngày lập bệnh án", "date"),
            field("record_author", "Họ tên bác sĩ làm bệnh án"),
        )),
        _rehab_summary(),
        *_REHABILITATION_ATTACHMENTS,
    )


def _outpatient_rehab():
    return (
        outpatient_administrative(),
        complaint("II. Lý do vào viện"),
        history("III. Hỏi bệnh", (
            narrative("disability_history", "Tiền sử bệnh lý liên quan đến khuyết tật"),
        )),
        section("examination", "IV. Khám bệnh", (
            *GENERAL_EXAM,
            *_REHABILITATION_FINDINGS,
            narrative("organ_exam", "Khám các bộ phận"),
            *outpatient_assessment(),
        )),
        section("plan", "Kế hoạch phục hồi chức năng", _REHAB_PLAN_FIELDS),
        outpatient_summary(extra=(
            field("outpatient_rehab_evaluation", "Kết quả lượng giá và diễn biến chức năng sau điều trị", "textarea"),
        )),
        *_REHABILITATION_ATTACHMENTS,
    )


# Pages 132–162. Repeated copies of the outpatient forms use repeatable rows in the app.
REHABILITATION_TEMPLATES = (
    template(27, "phục hồi chức năng", "Phục hồi chức năng", _inpatient_rehab(pediatric=False)),
    template(28, "phục hồi chức năng nhi", "Phục hồi chức năng", _inpatient_rehab(pediatric=True)),
    template(29, "ngoại trú phục hồi chức năng", "Phục hồi chức năng", _outpatient_rehab()),
)
