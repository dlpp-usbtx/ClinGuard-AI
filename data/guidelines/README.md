# `data/guidelines/` — Kho tài liệu tham chiếu cho Local RAG

Thư mục này chứa các tài liệu phác đồ / hướng dẫn tham chiếu dạng văn bản thuần để
nạp vào một pipeline **Local RAG** (retrieval-augmented generation) hoàn toàn nội bộ,
không gọi dịch vụ đám mây.

| Tệp | Nội dung |
| :--- | :--- |
| `29_mau_benh_an_bo_y_te.md` | Bản đồ 29 mẫu bệnh án chuẩn Bộ Y tế (lõi chung + mục đặc thù) khớp với bảng `knowledge.medical_record_templates`. |
| `an_toan_thuoc_va_tham_do_lab.md` | Nguyên tắc rà soát an toàn thuốc, ngưỡng CrCl tham chiếu và các lưu ý định lượng dùng cho demo. |

## Lưu ý quan trọng

- Đây là **tài liệu tham chiếu phục vụ demo & kiểm thử**, được tóm tắt/phóng theo
  cấu trúc kỹ thuật của ClinGuard AI; **không phải bản sao nguyên văn** văn bản pháp
  quy của Bộ Y tế. Khi triển khai thật, hãy thay thế bằng bản phác đồ chính thức do
  bệnh viện/cơ quan chuyên môn phê duyệt.
- Các tài liệu này **không được dùng làm nguồn tính toán**. Mọi phép tính liều, CrCl,
  tương tác thuốc trong ClinGuard AI do `backend/clinguard/clinical/clinical_calc.py` và
  `backend/clinguard/clinical/safety_engine.py` (Python thuần, có unit test) thực hiện; LLM chỉ trích
  xuất văn bản có neo bằng chứng.
- Không đưa bất kỳ thông tin định danh bệnh nhân nào vào tài liệu RAG.
