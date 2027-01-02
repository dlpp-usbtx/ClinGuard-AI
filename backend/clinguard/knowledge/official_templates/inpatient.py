"""Inpatient forms 02–14/BV1, Appendix XXVIII, PDF pages 7–60."""

from .common import (
    CORE_HISTORY,
    EXAM_CONCLUSION,
    GENERAL_EXAM,
    ORGAN_EXAM,
    RECORD_HANDOVER,
    complaint,
    field,
    history,
    inpatient_clinical,
    inpatient_exam,
    inpatient_header,
    narrative,
    section,
    shared,
    template,
)


CHILD_HISTORY = (
    narrative("birth_order", "Con thứ mấy, tiền thai của mẹ (PARA)"),
    narrative("birth_details", "Tuổi thai, cách sinh và tình trạng khi sinh"),
    narrative("birth_weight", "Cân nặng lúc sinh"),
    narrative("congenital_anomaly", "Dị tật bẩm sinh"),
    narrative("infant_feeding", "Chế độ nuôi dưỡng và thời điểm cai sữa"),
    narrative("growth_development", "Phát triển thể chất, vận động và tinh thần"),
    narrative("vaccination_history", "Tiêm chủng và các mũi đã tiêm"),
)

GYNECOLOGIC_HISTORY = (
    narrative("menstrual_history", "Kinh nguyệt – tuổi có kinh, chu kỳ, số ngày, lượng kinh và kỳ kinh cuối"),
    narrative("menopause_history", "Mãn kinh và tuổi mãn kinh"),
    narrative("gynecologic_history", "Bệnh, thủ thuật và phẫu thuật phụ khoa trước đây"),
    narrative("obstetric_history", "Tiền sử sản khoa – PARA và diễn biến các thai kỳ trước"),
)

_PELVIC_EXAM = (
    narrative("external_pelvic_exam", "Khám ngoài – âm hộ, tầng sinh môn"),
    narrative("vaginal_exam", "Khám âm đạo và túi cùng"),
    narrative("cervical_exam", "Khám cổ tử cung"),
    narrative("uterine_exam", "Khám thân tử cung"),
    narrative("adnexal_exam", "Khám phần phụ hai bên"),
)

_DENTAL_EXAM = (
    narrative("maxillofacial_exam", "Khám mặt, hàm và khớp thái dương hàm"),
    narrative("oral_cavity_exam", "Môi, niêm mạc, lưỡi, vòm miệng và họng"),
    narrative("maxillary_dentition", "Răng, lợi và tổn thương hàm trên"),
    narrative("mandibular_dentition", "Răng, lợi và tổn thương hàm dưới"),
    narrative("occlusion", "Khớp cắn"),
    field("dental_lesion_diagram", "Ghi chú sơ đồ răng và vị trí tổn thương", "list"),
)

_ENT_EXAM = (
    narrative("right_ear_exam", "Tai và màng nhĩ phải"),
    narrative("left_ear_exam", "Tai và màng nhĩ trái"),
    narrative("anterior_nose_exam", "Mũi trước"),
    narrative("posterior_nose_exam", "Mũi sau"),
    narrative("pharyngeal_exam", "Họng"),
    narrative("laryngeal_exam", "Thanh quản"),
    narrative("neck_exam", "Cổ và hạch vùng cổ"),
    field("ent_diagram", "Ghi chú hình vẽ tổn thương tai mũi họng", "list"),
)


def _labor_sections():
    return (
        complaint("B.I. Lý do vào viện", illness_day=True),
        history("B.II. Hỏi bệnh", (
            narrative("present_pregnancy", "Quá trình thai kỳ hiện tại"),
            narrative("last_menstrual_period", "Ngày bắt đầu và kết thúc kỳ kinh cuối"),
            narrative("gestational_age", "Tuổi thai"),
            field("expected_delivery_date", "Ngày dự kiến sinh", "date"),
            narrative("prenatal_care", "Nơi khám thai, số lần khám, diễn biến và tiêm phòng"),
            narrative("labor_onset", "Bắt đầu chuyển dạ, dấu hiệu báo chuyển dạ"),
            *GYNECOLOGIC_HISTORY,
            field("previous_pregnancies", "Các lần mang thai – năm, kết quả, cân nặng, cách sinh", "list"),
        ), fields=CORE_HISTORY),
        section("examination", "B.III. Khám bệnh", (
            *GENERAL_EXAM, *ORGAN_EXAM,
            narrative("external_obstetric_exam", "Khám ngoài – chiều cao tử cung, vòng bụng, cơn co"),
            narrative("fetal_exam", "Tim thai, ngôi thai, thế, kiểu thế và độ lọt"),
            narrative("internal_obstetric_exam", "Khám trong – cổ tử cung, ối, phần trình diện và khung chậu"),
            EXAM_CONCLUSION[0],
            narrative("primary_diagnosis", "Chẩn đoán sản khoa"),
            narrative("prognosis", "Tiên lượng mẹ và thai"),
            narrative("treatment_plan", "Hướng điều trị"),
        )),
        section("labor_monitoring", "B.IV. Theo dõi tại buồng đẻ", (
            field("labor_room_at", "Thời điểm vào buồng đẻ", "datetime-local"),
            field("labor_attendant", "Người theo dõi và chức danh"),
            field("labor_monitoring_rows", "Theo dõi chuyển dạ – thời điểm, diễn biến, xử trí", "list"),
            field("delivery_at", "Thời điểm sinh", "datetime-local"),
            field("mode_of_delivery", "Cách sinh"),
            field("newborn_condition", "Đặc điểm và tình trạng trẻ khi sinh", "textarea"),
            field("apgar_1", "Apgar 1 phút", "integer"),
            field("apgar_5", "Apgar 5 phút", "integer"),
            field("apgar_10", "Apgar 10 phút", "integer"),
            field("newborn_weight_g", "Cân nặng trẻ khi sinh (g)", "number"),
            field("newborn_length_cm", "Chiều dài trẻ khi sinh (cm)", "number"),
            field("newborn_head_cm", "Vòng đầu trẻ khi sinh (cm)", "number"),
            field("newborn_resuscitation", "Tình trạng sau đẻ, xử trí và kết quả", "textarea"),
            field("placental_delivery", "Đặc điểm sổ rau – cách sổ, rau, màng rau, dây rốn", "textarea"),
            field("postpartum_status", "Tình trạng sản phụ sau đẻ – sinh hiệu, co hồi tử cung, chảy máu, tầng sinh môn", "textarea"),
            field("obstetric_operation", "Tình hình phẫu thuật, tai biến hoặc biến chứng", "textarea"),
            field("follow_up_plan", "Hướng điều trị và các chế độ tiếp theo", "textarea"),
        )),
        section("handover", "Hồ sơ, phim, ảnh và bàn giao", RECORD_HANDOVER),
    )


def _neonatal_sections():
    return (
        shared("administrative", omit=("age", "occupation", "workplace"), extra=(
            field("neonatal_age", "Tuổi sơ sinh (giờ hoặc ngày)"),
            field("maternal_name", "Họ tên mẹ"),
            field("maternal_age", "Tuổi mẹ", "integer"),
            field("paternal_name", "Họ tên cha"),
            field("birthplace", "Nơi sinh"),
        )),
        shared("patient_management", extra=(field("newborn_transfer_by", "Họ tên và chức danh người chuyển sơ sinh"),)),
        shared("administrative_diagnosis"),
        shared("discharge"),
        complaint("B.I. Lý do vào viện"),
        history("B.II. Hỏi bệnh", (
            narrative("maternal_pregnancy_history", "Tình hình thai nghén của mẹ"),
            narrative("maternal_delivery_condition", "Tình hình sản phụ trong khi đẻ"),
            narrative("gestational_age", "Tuổi thai lúc sinh"),
            narrative("delivery_method", "Phương pháp sinh"),
            narrative("newborn_at_birth", "Khóc ngay, ngạt và tình trạng sơ sinh lúc sinh"),
            field("apgar_1", "Apgar 1 phút", "integer"),
            field("apgar_5", "Apgar 5 phút", "integer"),
            field("apgar_10", "Apgar 10 phút", "integer"),
            field("birth_weight_g", "Cân nặng lúc sinh (g)", "number"),
            narrative("neonatal_resuscitation", "Phương pháp hồi sinh ngay sau đẻ"),
        ), fields=CORE_HISTORY),
        section("examination", "B.III. Khám bệnh", (
            GENERAL_EXAM[0], *GENERAL_EXAM[1:7],
            narrative("congenital_anomaly", "Dị tật bẩm sinh và tình trạng hậu môn"),
            narrative("newborn_skin_and_umbilicus", "Da, vàng da và tình trạng rốn"),
            narrative("newborn_reflexes", "Trương lực và phản xạ sơ sinh"),
            narrative("neonatal_respiratory_exam", "Khám hô hấp sơ sinh"),
            field("silverman_rows", "Silverman – di động ngực bụng, co kéo, cánh mũi, tiếng rên", "list"),
            *ORGAN_EXAM, *EXAM_CONCLUSION,
            narrative("neonatal_monitoring", "Chỉ định theo dõi"),
        )),
        shared("summary", extra=(field("newborn_discharge_status", "Tình trạng sơ sinh ra viện", "textarea"),)),
    )


def _transfusion_fields():
    products = (
        ("red_cells", "Khối hồng cầu"), ("washed_cells", "Hồng cầu rửa"),
        ("platelets", "Khối tiểu cầu"), ("granulocytes", "Khối bạch cầu hạt"),
        ("plasma", "Huyết tương"), ("fresh_frozen_plasma", "Huyết tương tươi đông lạnh"),
        ("cryoprecipitate", "Tủa VIII"), ("whole_blood", "Truyền máu toàn phần"),
    )
    return (
        field("blood_group", "Nhóm máu ABO và Rh"),
        *(field(f"{key}_transfusion_count", f"{label} – số lần", "integer") for key, label in products),
        field("transfusion_reactions", "Phản ứng khi truyền máu", "textarea"),
    )


INPATIENT_TEMPLATES = (
    template(2, "Nhi khoa", "Nhi khoa", (
        *inpatient_header(administrative_extra=(field("guardian_name", "Họ tên cha, mẹ hoặc người giám hộ"),)),
        *inpatient_clinical(
            inpatient_exam((
                field("chest_circumference_cm", "Vòng ngực (cm)", "number"),
                field("head_circumference_cm", "Vòng đầu (cm)", "number"),
                narrative("pediatric_nutrition", "Dinh dưỡng và phát triển"),
            )),
            history_extra=CHILD_HISTORY,
        ),
    )),
    template(3, "Truyền nhiễm", "Truyền nhiễm", (
        *inpatient_header(),
        *inpatient_clinical(inpatient_exam(), history_extra=(
            narrative("epidemiology", "Dịch tễ – nơi ở, đi lại, tiếp xúc và nguồn phơi nhiễm"),
        )),
    )),
    template(4, "Phụ khoa", "Phụ khoa", (
        *inpatient_header(surgical=True),
        *inpatient_clinical(inpatient_exam(_PELVIC_EXAM), history_extra=(
            *GYNECOLOGIC_HISTORY,
            field("previous_pregnancies", "Các lần mang thai – năm, kết quả, cân nặng, cách sinh", "list"),
        ), illness_day=False),
    )),
    template(5, "Sản khoa", "Sản khoa", (*inpatient_header(surgical=True), *_labor_sections())),
    template(6, "Sơ sinh", "Sơ sinh", _neonatal_sections()),
    template(7, "Tâm thần", "Tâm thần", (
        *inpatient_header(),
        *inpatient_clinical(inpatient_exam((
            narrative("psychiatric_presentation", "Dáng vẻ, tiếp xúc và hành vi"),
            narrative("psychiatric_consciousness", "Ý thức và định hướng"),
            narrative("psychiatric_perception", "Tri giác"),
            narrative("psychiatric_affect", "Tình cảm, cảm xúc"),
            narrative("psychiatric_thought", "Tư duy – hình thức và nội dung"),
            narrative("psychiatric_memory", "Trí nhớ"),
            narrative("psychiatric_attention", "Chú ý và trí năng"),
            narrative("psychiatric_activities", "Hoạt động có ý chí và bản năng"),
        ), conclusion=(EXAM_CONCLUSION[0], narrative("clinical_summary", "Tóm tắt triệu chứng và hội chứng")))),
    )),
    template(8, "Da liễu", "Da liễu", (
        *inpatient_header(),
        *inpatient_clinical(inpatient_exam((
            narrative("skin_symptoms", "Triệu chứng cơ năng của da"),
            narrative("skin_lesions", "Thương tổn da – loại, kích thước, màu sắc và phân bố"),
            narrative("mucosal_and_appendage_lesions", "Tổn thương niêm mạc, tóc và móng"),
        ))),
    )),
    template(9, "Huyết học – Truyền máu", "Huyết học – Truyền máu", (
        *inpatient_header(),
        *inpatient_clinical(
            inpatient_exam((narrative("hematology_exam", "Thiếu máu, xuất huyết, hạch và gan lách"),)),
            before_summary=(section("transfusion", "Truyền máu và chế phẩm máu", _transfusion_fields()),),
        ),
    )),
    template(10, "Ngoại khoa", "Ngoại khoa", (
        *inpatient_header(surgical=True),
        *inpatient_clinical(inpatient_exam((
            narrative("surgical_lesion_exam", "Khám bộ phận tổn thương – vị trí, hình thái, mức độ và chức năng"),
        ))),
    )),
    template(11, "Bỏng", "Bỏng", (
        *inpatient_header(surgical=True, management_extra=(field("burn_at", "Thời điểm bị bỏng", "datetime-local"),)),
        *inpatient_clinical(inpatient_exam((
            narrative("burn_location", "Vị trí và phân bố tổn thương bỏng"),
            narrative("burn_extent", "Diện tích bỏng chung và diện tích bỏng sâu"),
            narrative("burn_depth", "Độ sâu tổn thương bỏng"),
            narrative("burn_associated_injury", "Tổn thương phối hợp và bỏng đường hô hấp"),
            field("burn_diagram", "Ghi chú sơ đồ tổn thương bỏng", "list"),
        )), history_extra=(narrative("burn_mechanism", "Tác nhân, hoàn cảnh bị bỏng và sơ cứu"),)),
    )),
    template(12, "Ung bướu", "Ung bướu", (
        *inpatient_header(surgical=True),
        *inpatient_clinical(
            inpatient_exam((
                narrative("tumor_exam", "Bộ phận tổn thương – vị trí, kích thước, mật độ, độ di động"),
                narrative("regional_lymph_nodes", "Hạch vùng và tổn thương tại các cơ quan khác"),
            )),
            diagnosis_extra=(
                field("tumor_t", "TNM – T"),
                field("tumor_n", "TNM – N"),
                field("tumor_m", "TNM – M"),
                field("tumor_stage", "Giai đoạn"),
            ),
            plan_label="B.VI. Hướng dẫn điều trị",
            illness_day=False,
            summary_extra=(
                field("definitive_treatment", "Điều trị triệt để – phẫu thuật, tia xạ, hóa trị và phối hợp", "textarea"),
                field("symptomatic_treatment", "Điều trị triệu chứng", "textarea"),
            ),
        ),
    )),
    template(13, "Răng Hàm Mặt", "Răng Hàm Mặt", (
        *inpatient_header(surgical=True),
        *inpatient_clinical(inpatient_exam(_DENTAL_EXAM), plan_label="B.VI. Hướng dẫn điều trị"),
    )),
    template(14, "Tai Mũi Họng", "Tai Mũi Họng", (
        *inpatient_header(surgical=True),
        *inpatient_clinical(inpatient_exam(_ENT_EXAM), plan_label="B.VI. Hướng dẫn điều trị"),
    )),
)
