# ClinGuard-AI — báo cáo E2E cuối

Nhánh `dev/edward2106`, dự án `C:\Users\Ken\Downloads\ClinGuard-AI`.
Không commit, stage hay push. Không thay đổi nhánh main.
Dữ liệu phiên khám đều là dữ liệu TEST tổng hợp.

## Kết quả

- Pytest cuối: **245 passed, 0 failed, 0 skipped, 15.08s**, bao gồm PostgreSQL integration trên DB riêng `clinguard_e2e_it`. Test này dùng cấu hình LLM mock theo các test sẵn có; kiểm thử model thật được chạy riêng bên dưới.
- Frontend production build PASS; `git diff --check` PASS.
- UI E2E thật **9/9 PASS** bằng Playwright/Brave Chromium headless, fake microphone WAV 16kHz mono. Không mock response API.
- Lượt UI cuối: **0 console errors, 0 HTTP 4xx/5xx**.
- Diarization/VAD/Role LLM: hai kịch bản đều được kiểm tra riêng với speaker encoder thật, một request Role LLM cho mỗi hội thoại, heuristic bị thay bằng hàm báo lỗi để không thể nhầm fallback thành PASS. Nội khoa: 11 lượt, tổng 39.278s, Role LLM 1.456s; nói liên tiếp: 6 lượt, tổng 16.630s, Role LLM 0.750s. Mỗi mapping đúng và chỉ một request. Xem các file `pipeline-*.json`.

| Bước UI | Kết quả | Thời gian toàn bước |
|---|---|---|
| `login_and_select_test_patient` | PASS | 2.624 s |
| `record_button_fake_mic_full_noi_khoa` | PASS | 176.169 s |
| `medgemma_fields_and_verified_quotes` | PASS | 0.438 s |
| `save_record_postgres` | PASS | 0.233 s |
| `prescription_alerts_and_print_lock` | PASS | 1.589 s |
| `override_short_blocked_and_valid_logged_ui` | PASS | 1.449 s |
| `save_prescription_and_verify_postgres` | PASS | 0.227 s |
| `audit_and_sidebar_persisted_data` | PASS | 0.347 s |
| `upload_patient_first_consecutive_and_role_edit` | PASS | 26.564 s |

Thời gian bước ghi âm bao gồm 74.5 giây phát audio thực; các số sau là API riêng trong lượt UI cuối:

| API chậm | HTTP | Thời gian |
|---|---|---|
| `transcribe` | 200 | 90.462 s |
| `extract` | 200 | 9.495 s |
| `transcribe` | 200 | 20.220 s |
| `extract` | 200 | 5.381 s |

Tạo bệnh nhân mới từ UI và kiểm tra Sidebar đã PASS ở preflight (`ui-preflight.json`); lượt cuối đọc lại chính bệnh nhân TEST đó. Tất cả các tab Tổng quan, Bệnh nhân, Bệnh án, Đơn thuốc, Nhật ký kiểm toán đã mở và kiểm tra dữ liệu.

## Các assert đã đạt trong phiên khám

- Ghi âm bằng nút thật, dừng ghi âm, chỉ một POST transcribe cho toàn hội thoại; 11 lượt với các lượt liên tiếp cùng người được giữ đúng BS/BN và timestamp theo vùng speech của fixture.
- Bệnh án Nội khoa `BA_01_NOI_KHOA`: nữ 60 tuổi, 60kg, creatinin 2.5; Penicillin, Warfarin; chief_complaint, history_of_present_illness và hai entity dị ứng/thuốc đều `verified: true`.
- Bệnh án lưu PostgreSQL, đọc lại đúng patient/template/current_meds.
- Augmentin 625mg + Ibuprofen 400mg: CrCl **22.67 mL/phút**, 2 CRITICAL (dị ứng chéo; Warfarin–Ibuprofen), 3 WARNING (thêm tương tác Warfarin–Augmentin và hai cảnh báo thận).
- Nút in disabled khi chưa xử lý cảnh báo; lý do ngắn bị chặn; lý do >=15 ký tự cùng xác nhận lần hai cho CRITICAL được chấp nhận.
- 5 override được ghi, entry_hash 64 ký tự; Audit API và UI đọc lại được. Nút in được mở sau khi xử lý hết. Không gửi lệnh tới máy in thật.
- Đơn thuốc lưu và đọc lại đúng bệnh án/bệnh nhân/2 thuốc.
- Upload kịch bản bệnh nhân nói trước, chuỗi vai trò **BN, BN, BS, BS, BN, BS**; đổi nhãn trên UI rồi đổi lại và gọi extract thành công.

## Lỗi đã phát hiện và sửa

1. AudioPanel trước đây cắt ghi âm mỗi 12s: mất từ ở ranh giới và reset speaker, khiến một người bị đổi vai. Sửa thu liên tục, ghép blob và nhận dạng toàn hội thoại sau khi dừng; khóa thao tác trong lúc xử lý. Probe thật trước/sau được lưu riêng.
2. Nút in trước đây chỉ bị chặn trong handler, trạng thái disabled chưa phản ánh cảnh báo. Nay disabled khi còn cảnh báo chưa xử lý.
3. Extractor nhầm câu hỏi bác sĩ thiếu dấu '?' thành thuốc đang dùng. Bổ sung nhận diện câu hỏi và loại entity trích từ câu hỏi; có regression tests.
4. LLM sửa chính tả quote dị ứng nên verify false. Chỉ khôi phục quote nguyên văn khi tìm được phát biểu dị ứng khẳng định cùng thuật ngữ chính xác trong transcript; không nới lỏng verify_quotes. Test vẫn chặn dị ứng bịa Sulfonamide.
5. PhoWhisper nhận sai Warfarin thành 'ua phần'. Thêm cấu hình tùy chọn ASR_INITIAL_PROMPT, chạy profile kiểm thử bằng faster-whisper-small CPU int8 với gợi ý thuật ngữ; không sửa hậu kỳ transcript. Trọng số PhoWhisper ban đầu được giữ nguyên.
6. Notebook MedGemma thiếu OPENAI_BASE_URL ở cell smoke-test; bản local đã thêm khai báo sau public_url. Bản cloud đã có cell chẩn đoán đặt biến này, kiểm tra Ollama dùng 100% GPU T4.

## Colab và lần chạy không đạt

URL bali do người dùng cung cấp đã được cấu hình và đã hoạt động trong các lượt trước, sau đó Cloudflare trả 530/1033 vì runtime Colab ngắt do không hoạt động/thời lượng tối đa. Đã tự reconnect T4, tải lại model và chạy notebook, lấy tunnel mới và recreate backend:

`LLM_BASE_URL=https://rand-original-touched-softball.trycloudflare.com/v1`

Lần đầu gọi Role LLM trên runtime mới bị timeout 120s; test cấm fallback đã FAIL đúng như dự kiến và giữ evidence `pipeline-noi_khoa-failure.json`. Chạy lại sau khi model nóng là bằng chứng để kết luận kết quả cuối. Các lần UI thất bại trước do tunnel/quote/harness selector được giữ ở `ui-full-attempt*.json`; không xóa để che lỗi.

## Audio, model và giới hạn kết quả

- edge-tts miễn phí nhiều lần đóng WebSocket (1006); hai câu hai giọng NamMinh/HoaiMy đã tạo được và dùng cho probe ban đầu.
- Hai kịch bản đầy đủ dùng **gTTS tiếng Việt miễn phí + resampling để mô phỏng hai chất giọng**, BS ratio 0.8, BN 1.0. Đây không phải hai giọng neural độc lập. WeSpeaker vẫn phân tách đúng các fixture này. Cần audio hai người thật để đánh giá độ tổng quát ngoài fixture.
- `noi_khoa.wav` 74.589s/11 lượt, `consecutive.wav` 34.882s/6 lượt; mono 16kHz PCM16; khoảng lặng 1.5s. Manifest ghi rõ nguồn, resampling, vai trò và timestamp.
- WeSpeaker ONNX 26,534,127 bytes; SHA256 `9fea6516d7ad6bf0a76c7689f5a49b65d330fad6dde96c91bb4435ffbfe056a1`; CPU embedding 256 chiều, norm1.
- ASR hiện dùng `Systran/faster-whisper-small` CPU int8 trong `work/e2e/whisper-small`. Không xóa thư mục này khi còn dùng cấu hình runtime hiện tại. Có thể khôi phục profile cũ bằng PHOWHISPER_MODELS_DIR=./models/phowhisper rồi recreate backend.
- ASR còn lỗi chính tả, ví dụ 'hò có đầm xanh' thay vì 'ho có đờm xanh'. Các thông số và tên thuốc cần cho kịch bản đã đúng; kết quả PASS là kiểm tra chức năng trong các kịch bản nêu trên, **không phải độ chính xác từng từ 100% hay xác nhận y khoa**. Thông tin LLM/ICD vẫn cần bác sĩ duyệt.
- Dataset 240 hội thoại tổng hợp đa chuyên khoa và notebook so sánh Qwen/DeepSeek QLoRA đã tạo; chưa chạy hai lần fine-tune trên T4. Benchmark heuristic trên dataset tổng hợp không được coi là điểm benchmark model thật.

## File đã tạo/sửa

Pipeline mới: `backend/speaker_diarization.py`, `backend/role_classifier.py`.
Tích hợp/cấu hình: `backend/asr.py`, `backend/main.py`, `backend/config.py`, `backend/requirements.txt`, `docker-compose.yml`, `.env.example`, `.dockerignore`, `.gitignore`, `README.md`.
Vá E2E: `backend/extractor.py`, `frontend/src/App.jsx`, `frontend/src/components/AudioPanel.jsx`, `frontend/src/components/PrescriptionForm.jsx`, `colab_medgemma.ipynb` (giữ các thay đổi có sẵn của người dùng).
Test: `tests/test_asr.py`, `tests/test_extraction_history.py`, `tests/test_speaker_diarization.py`, `tests/test_role_classifier.py`, `tests/test_role_benchmark.py`.
Dataset/scripts: `data/role_classifier/`, `scripts/generate_role_dataset.py`, `scripts/benchmark_role_classifier.py`, `scripts/build_role_colab_bundle.py`, `colab_finetune_role_llm.ipynb`.
Tài liệu: `docs/role_pipeline.md`, `docs/role_pipeline_validation.md`, báo cáo này và `docs/e2e_autopilot_progress.md`.
File local bỏ qua Git: `.env`, trọng số `models/voxceleb_resnet34.onnx`, toàn bộ `work/e2e/`; không sửa `frontend/.env.local`.

## Biến môi trường

| Biến | Giá trị/chức năng |
|---|---|
| LLM_BASE_URL | URL tunnel mới nêu trên, tạm thời theo phiên Colab |
| ASR_DIARIZATION_ENABLED | true để dùng encoder; false để giữ VAD luân phiên cũ |
| ASR_SPEAKER_MODEL_PATH | /speaker-models/voxceleb_resnet34.onnx trong Docker |
| ASR_SPEAKER_DISTANCE | 0.35 mặc định; ngưỡng từ chối tách khi không đủ khác biệt |
| ROLE_LLM_ENABLED | true |
| ROLE_LLM_BASE_URL / ROLE_LLM_MODEL | để trống thì kế thừa LLM_BASE_URL / LLM_MODEL; có thể trỏ riêng model fine-tune |
| ROLE_LLM_TIMEOUT_SECONDS | 120 trong phiên thử; mỗi hội thoại chỉ một request, không retry |
| ROLE_LLM_MAX_TOKENS | 1024 mặc định |
| ASR_INITIAL_PROMPT | Penicillin, Warfarin, Amoxicillin, Ibuprofen, Amlodipine, creatinin, rung nhĩ. |
| PHOWHISPER_MODELS_DIR | ./work/e2e/whisper-small, host mount chỉ cho profile test hiện tại |
| PHOWHISPER_MODEL_DIR | /models/phowhisper, đường dẫn container giữ theo giao diện cũ |
| ALLOW_REMOTE_LLM | true do người dùng yêu cầu Colab; transcript tổng hợp được gửi tới endpoint này, audio vẫn xử lý local |

## Bằng chứng và dữ liệu TEST giữ lại

`work/e2e/ui-full.json`, `full-*.png`, `pytest-full.txt`, `pipeline-noi_khoa.json`, `pipeline-consecutive.json`, `role-llm-real.json`, `extraction-after-fix.json`, `asr-test-profile.json`, audio/manifest và script kiểm thử trong `work/e2e/` (Git ignored).

Patient: `BN-978182CF-02C6-4B23-BCF4-C43`.
Record: `rec_85ce0e4a-9045-45c2-808c-8fd9b01241e5`.
Prescription: `rx_8ada5c3c-6250-4098-98f0-d316185a8e20`.
Các entry audit TEST được giữ nguyên để review. Không xóa lịch sử audit.

Chờ người dùng xem thay đổi và xác nhận trước mọi git commit / git push.
