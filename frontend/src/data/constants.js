/** Shared UI constants: severity tiers, rule labels, override reason codes. */

export const SEVERITY_META = {
  INFO: {
    level: 1,
    name: "Cấp 1",
    label: "Thông tin",
    description: "Thông tin tham khảo cho bác sĩ — không cản trở kê đơn.",
  },
  WARNING: {
    level: 2,
    name: "Cấp 2",
    label: "Cảnh báo",
    description: "Cần bác sĩ xem xét và ghi lý do chuyên môn nếu vẫn tiếp tục kê đơn.",
  },
  CRITICAL: {
    level: 3,
    name: "Cấp 3",
    label: "Nghiêm trọng (Đỏ)",
    description: "Bắt buộc lý do chuyên môn tối thiểu 15 ký tự và xác nhận lần 2. Mọi ghi đè được lưu vĩnh viễn vào nhật ký kiểm toán.",
  },
};

export const RULE_TYPE_LABELS = {
  CROSS_ALLERGY: "Dị ứng chéo",
  DUPLICATE_INGREDIENT: "Trùng hoạt chất",
  DDI: "Tương tác thuốc",
  RENAL_DOSE: "Chỉnh liều theo chức năng thận",
  WEIGHT_DOSE: "Liều theo cân nặng / quá liều",
};

export const REASON_CODES = [
  { code: "BENEFIT_OUTWEIGHS_RISK", label: "Lợi ích vượt trội nguy cơ" },
  { code: "PREVIOUSLY_TOLERATED", label: "Bệnh nhân đã dung nạp thuốc trước đây" },
  { code: "NO_SAFER_ALTERNATIVE", label: "Không có lựa chọn thay thế an toàn hơn" },
  { code: "PATIENT_CONDITION_REQUIRES", label: "Tình trạng bệnh nhân bắt buộc phải dùng" },
  { code: "DOSE_ADJUSTED_AND_MONITORED", label: "Đã chỉnh liều và theo dõi sát" },
  { code: "OTHER", label: "Lý do khác (giải thích rõ bên dưới)" },
];

export const MIN_CRITICAL_JUSTIFICATION = 15;
export const FAST_DISMISSAL_MS = 500;
