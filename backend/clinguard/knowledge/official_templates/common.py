"""Shared sections for the digital forms in Appendix XXVIII of Circular 32/2023."""

from clinguard.knowledge.internal_medicine_template import INTERNAL_MEDICINE_TEMPLATE, field


_PILOT_SECTIONS = {
    item["key"]: item for item in INTERNAL_MEDICINE_TEMPLATE["schema_json"]["form_sections"]
}
_EXAM_FIELDS = _PILOT_SECTIONS["examination"]["fields"]
GENERAL_EXAM = tuple(_EXAM_FIELDS[:9])
ORGAN_EXAM = tuple(_EXAM_FIELDS[9:-2])
EXAM_CONCLUSION = tuple(_EXAM_FIELDS[-2:])
_HISTORY_FIELDS = _PILOT_SECTIONS["history"]["fields"]
CORE_HISTORY = tuple(_HISTORY_FIELDS[:6])
RECORD_HANDOVER = tuple(_PILOT_SECTIONS["summary"]["fields"][5:])


def narrative(key, label, *, extract=True):
    return field(key, label, "textarea", extract=extract)


def section(key, label, fields, *, default_open=False):
    return {"key": key, "label": label, "fields": list(fields), "default_open": default_open}


def shared(key, label=None, *, omit=(), extra=()):
    original = _PILOT_SECTIONS[key]
    fields = [item for item in original["fields"] if item["key"] not in omit]
    return section(key, label or original["label"], [*fields, *extra], default_open=original.get("default_open", False))


def template(number, name, specialty, sections):
    return {
        "template_id": f"TT32_2023_{number:02d}_BV1_V1",
        "name": f"Bệnh án {name}",
        "specialty": specialty,
        "is_active": True,
        "schema_json": {
            "official_code": f"{number:02d}/BV1",
            "source": INTERNAL_MEDICINE_TEMPLATE["schema_json"]["source"],
            "form_sections": list(sections),
        },
    }


def complaint(label, *, field_label="Lý do vào viện", illness_day=False):
    fields = [narrative("chief_complaint", field_label)]
    if illness_day:
        fields.append(field("illness_day", "Ngày thứ mấy của bệnh khi đến khám", "integer"))
    return section("complaint", label, fields, default_open=True)


def history(label, extra=(), *, fields=CORE_HISTORY):
    return section("history", label, (*fields, *extra), default_open=True)


_SURGERY_FIELDS = (
    field("preoperative_diagnosis", "Chẩn đoán trước phẫu thuật và mã"),
    field("postoperative_diagnosis", "Chẩn đoán sau phẫu thuật và mã"),
)


def inpatient_header(*, administrative_extra=(), management_extra=(), diagnosis_extra=(), surgical=False):
    return (
        shared("administrative", extra=administrative_extra),
        shared("patient_management", extra=management_extra),
        shared("administrative_diagnosis", extra=(*(_SURGERY_FIELDS if surgical else ()), *diagnosis_extra)),
        shared("discharge"),
    )


def inpatient_exam(extra=(), *, organs=ORGAN_EXAM, conclusion=EXAM_CONCLUSION):
    return section("examination", "B.III. Khám bệnh", (*GENERAL_EXAM, *extra, *organs, *conclusion))


def inpatient_clinical(
    exam, *, history_extra=(), diagnosis_extra=(), plan_label=None, before_summary=(), summary_extra=(), illness_day=True
):
    return (
        complaint("B.I. Lý do vào viện", illness_day=illness_day),
        history("B.II. Hỏi bệnh", history_extra, fields=_HISTORY_FIELDS),
        exam,
        shared("diagnosis", extra=diagnosis_extra),
        shared("prognosis"),
        shared("plan", plan_label),
        *before_summary,
        shared("summary", extra=summary_extra),
    )


def outpatient_administrative(label="I. Hành chính", *, extra=()):
    return shared("administrative", label, omit=("ward_bed",), extra=(
        field("outpatient_number", "Số ngoại trú"),
        field("visit_at", "Thời điểm đến khám", "datetime-local"),
        field("referral_source", "Nơi giới thiệu"),
        field("referral_findings", "Chẩn đoán và xử trí của nơi giới thiệu"),
        *extra,
    ))


def outpatient_assessment(extra=()):
    return (
        narrative("diagnostic_test_results", "Tóm tắt kết quả cận lâm sàng"),
        narrative("primary_diagnosis", "Chẩn đoán ban đầu"),
        narrative("previous_management", "Đã xử trí (thuốc, chăm sóc)"),
        field("outpatient_discharge_diagnosis", "Chẩn đoán khi ra viện và mã"),
        field("outpatient_started_on", "Điều trị ngoại trú từ ngày", "date"),
        field("outpatient_ended_on", "Điều trị ngoại trú đến ngày", "date"),
        *extra,
        field("record_written_on", "Ngày lập bệnh án", "date"),
        field("record_author", "Họ tên bác sĩ khám bệnh"),
        field("hospital_director", "Họ tên giám đốc bệnh viện"),
    )


def outpatient_summary(label="Tổng kết bệnh án", *, extra=()):
    return section("summary", label, (
        narrative("course_summary", "Quá trình bệnh lý và diễn biến lâm sàng", extract=False),
        narrative("summary_test_results", "Kết quả cận lâm sàng có giá trị chẩn đoán", extract=False),
        field("summary_discharge_diagnosis", "Chẩn đoán ra viện và mã"),
        narrative("treatment_given", "Phương pháp điều trị", extract=False),
        narrative("discharge_condition", "Tình trạng người bệnh ra viện", extract=False),
        narrative("follow_up_plan", "Hướng điều trị và các chế độ tiếp theo", extract=False),
        *extra,
        *RECORD_HANDOVER,
    ))
