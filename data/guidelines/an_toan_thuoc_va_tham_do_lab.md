# Rà soát an toàn thuốc & tham số định lượng (tài liệu tham chiếu demo)

> **Miễn trừ:** Tài liệu tóm tắt nguyên tắc phục vụ demo/kiểm thử ClinGuard AI,
> không thay thế phác đồ chính thức, tờ hướng dẫn sử dụng thuốc đã được phê duyệt
> hay phán đoán lâm sàng của bác sĩ.

## 1. Nguyên tắc bất biến của hệ thống

- **Deterministic trước, LLM sau:** LLM không bao giờ tính CrCl, liều mg/kg, liều
  tối đa/ngày hay kiểm tra tương tác thuốc. Các phép tính nằm trong
  `backend/clinguard/clinical/clinical_calc.py`; 5 luật kiểm tra nằm trong
  `backend/clinguard/clinical/safety_engine.py`.
- **Không tự điền giá trị mặc định:** thiếu tuổi / cân nặng / giới tính / creatinin
  thì `calculate_crcl()` trả `None`, không suy đoán.
- **Không khóa chết quyền kê đơn:** cảnh báo Đỏ (CRITICAL) có thể được ghi đè nếu
  bác sĩ nhập lý do chuyên môn (≥ 15 ký tự) + xác nhận lần 2; mọi ghi đè được ghi
  vĩnh viễn vào `audit.audit_logs` (append-only, SHA-256 hash-chain).

## 2. Cockcroft-Gault

$$CrCl\ (\text{mL/phút}) = \frac{(140 - \text{tuổi}) \times \text{cân nặng (kg)}}{72 \times \text{creatinin huyết thanh (mg/dL)}} \times (0{,}85\ \text{nếu nữ})$$

- Điều kiện hợp lệ: `sex ∈ {"M","F"}`, `0 ≤ age < 140`, `weight_kg > 0`,
  `serum_creatinine_mg_dl > 0`; giá trị boolean bị từ chối.
- Kết quả làm tròn 2 chữ số thập phân; không hợp lệ → `None`.

## 3. Năm luật guardrail (theo thứ tự cố định)

| Thứ tự | `rule_type` | Mức độ | Điều kiện kích hoạt (tóm tắt) |
| :-: | :--- | :--- | :--- |
| 1 | `CROSS_ALLERGY` | CRITICAL | Nhóm dị ứng của thuốc kê trùng khớp với tiền sử dị ứng của bệnh nhân (kể cả dị ứng chéo trong `knowledge.cross_allergies`, đối chiếu cả `value` và `quote`). |
| 2 | `DUPLICATE_INGREDIENT` | CRITICAL | ≥ 2 thuốc trong đơn cùng hoạt chất chính (tách thành phần phối hợp theo `/` hoặc `+`, tra qua `knowledge.drug_brands`). |
| 3 | `DDI` | INFO / WARNING / CRITICAL | Cặp thuốc (trong đơn × trong đơn, trong đơn × thuốc đang dùng) có trong `knowledge.drug_interactions`. |
| 4 | `RENAL_DOSE` | WARNING / CRITICAL | `CrCl < renal_crcl_threshold` của thuốc → WARNING; nếu `CrCl < 0,5 × ngưỡng` → CRITICAL. Kèm `renal_adjust_note`. |
| 5 | `WEIGHT_DOSE` | WARNING | Trẻ `< 18 tuổi` có cân nặng: tổng liều/ngày lệch quá ±15 % so với `pediatric_mg_kg_day × weight_kg` (ví dụ mục tiêu). Người lớn `≥ 18 tuổi`: tổng liều vượt `max_adult_mg_day`. |

`can_print_directly = false` khi có ít nhất một cảnh báo CRITICAL chưa được ghi đè.

## 4. Dược điển seed (10 thuốc phổ biến)

`Paracetamol`, `Ibuprofen`, `Amoxicillin`, `Amoxicillin/Clavulanic acid`
(biệt dược Augmentin), `Azithromycin`, `Levofloxacin`, `Ceftriaxone`, `Aspirin`,
`Warfarin`, `Metformin` — 23 biệt dược, 15 cặp tương tác, 19 ánh xạ dị ứng chéo.
Giá trị chi tiết nằm trong `backend/clinguard/knowledge/seed_data.py` và được nạp vào PostgreSQL bởi
`data/seed_drugs.py`.

## 5. Ghi đè & kiểm toán

- `WARNING`: bắt buộc `reason_code` hợp lệ + giải trình không rỗng.
- `CRITICAL`: bắt buộc `reason_code` hợp lệ + giải trình ≥ 15 ký tự (sau khi bỏ
  khoảng trắng đầu/cuối) + xác nhận lần 2 trên giao diện.
- `time_to_dismiss_ms < 500` được đánh dấu `fast_dismissal = true` trong
  `payload_snapshot_json` để hậu kiểm.
- Mỗi bản ghi lưu `prev_hash` (hash bản ghi trước, hoặc 64 số 0 cho bản ghi đầu) và
  `entry_hash = SHA-256(canonical_json(prev_hash + các trường dữ liệu))`.
