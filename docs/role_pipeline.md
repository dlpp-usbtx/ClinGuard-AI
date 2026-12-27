# ClinGuard-AI: diarization và gán vai trò

## Luồng xử lý

`POST /api/transcribe` → PhoWhisper + Silero VAD → embedding WeSpeaker ONNX
→ cosine clustering 2 cụm → `SPEAKER_00` / `SPEAKER_01` → một request role LLM
→ schema `Utterance` cũ với `BS` / `BN`. ASR và HTTP sync chạy trong threadpool,
không chặn event loop. Timestamp lấy từ mẫu audio VAD, không dựng từ độ dài text.

`backend/speaker_diarization.py` tách encoder khỏi clustering, có thể thay
`embed_audio(audio_16khz_mono, sample_rate)` bằng encoder đã fine-tune, trả vector 1D.
Runtime không cần Torch/sklearn/pyannote hoặc HF token. ONNX session được cache,
CPU dùng một thread/session. Fbank 80 bins, frame 25 ms, shift 10 ms, Hamming,
PCM scale 32768, dither=0, trừ mean theo thời gian, theo
[WeSpeaker inference](https://github.com/wenet-e2e/wespeaker/blob/master/wespeaker/bin/infer_onnx.py).
Frontend dùng [kaldi-native-fbank](https://github.com/csukuangfj/kaldi-native-fbank).

Cụm không phụ thuộc số lượt liên tiếp hoặc khoảng nghỉ. Chỉ fit cụm bằng đoạn
ít nhất 0.5 giây; câu ngắn hơn được lặp/pad và gán theo centroid đã fit. Đoạn dài
được chia cửa sổ 3 giây khi lấy embedding rồi lấy trung bình, không sửa timestamp.
Ngưỡng cosine distance chỉ là kiểm tra bằng chứng hai giọng; phải hiệu chỉnh
trên microphone thực. Thiếu dependency, thiếu trọng số, lỗi encoder, hoặc chỉ có
bằng chứng một người → giữ chính xác fallback pause-based cũ. Tắt diarization
cũng giữ fallback cũ. Vì tương thích, fallback này vẫn bắt đầu BS và có thể đổi
vai ở khoảng nghỉ ngay cả với một giọng; không xem đó là kết luận nhận dạng.

Giới hạn: mỗi VAD chunk chỉ được gán một người. Không xử lý lời nói chồng lấn hoặc
hai người đổi lượt không có khoảng lặng trong cùng một chunk. Chưa đo DER hoặc
độ chính xác với giọng nói Việt thật; unit test dùng embedding mock/audio tổng hợp.

## Biến môi trường

Chỉ cập nhật `.env.example`; không sửa `.env` hoặc `frontend/.env.local`.
Backend đọc biến môi trường qua `config.Settings` khi khởi động; với chạy trực tiếp
cần export biến vào shell/process, file `.env` không tự được nạp bởi Python.
Compose đã truyền các biến mới vào backend.

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `ASR_DIARIZATION_ENABLED` | `true` | Bật encoder/clustering nếu có trọng số |
| `ASR_SPEAKER_MODEL_PATH` | rỗng | File WeSpeaker `voxceleb_resnet34.onnx` cục bộ |
| `ASR_SPEAKER_DISTANCE` | `0.35` | Khoảng cách cosine tối thiểu giữa 2 centroid |
| `ASR_INITIAL_PROMPT` | rỗng | Gợi ý từ vựng chung cho ASR; không điền thông tin bệnh nhân |
| `ROLE_LLM_ENABLED` | `true` | `false` dùng heuristic theo nội dung |
| `ROLE_LLM_BASE_URL` | kế thừa `LLM_BASE_URL` | Base URL local/LAN, có hoặc không có `/v1` |
| `ROLE_LLM_MODEL` | kế thừa `LLM_MODEL` | Alias model tại server; nên chọn role model riêng |
| `ROLE_LLM_API_KEY` | kế thừa `LLM_API_KEY` | Key cho role server |
| `ROLE_LLM_TIMEOUT_SECONDS` | `15` | Timeout HTTP, không retry |
| `ROLE_LLM_MAX_TOKENS` | `1024` | Budget output, bao gồm reasoning nếu model dùng |
| `SPEAKER_MODELS_DIR` | `./models` | Chỉ Compose: thư mục host mount read-only `/speaker-models` |

Trọng số tham khảo: [WeSpeaker ResNet34 ONNX](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34/blob/main/voxceleb_resnet34.onnx),
revision `ff1ac5bca8ef11e90662b879aa923979e0bd277b`, khoảng 26.5 MB,
SHA-256 `9fea6516d7ad6bf0a76c7689f5a49b65d330fad6dde96c91bb4435ffbfe056a1`.
Chuẩn bị trọng số trước khi triển khai; ứng dụng không tự tải model qua mạng.
Đường dẫn Windows ví dụ `C:/Users/Ken/Downloads/ClinGuard-AI/models/voxceleb_resnet34.onnx`;
trong Compose dùng `ASR_SPEAKER_MODEL_PATH=/speaker-models/voxceleb_resnet34.onnx`.
Không đưa model hoặc secret vào Git. Docker context cũng loại `models/`, `work/`, `.env*`.

Ví dụ role server riêng:

```dotenv
ASR_DIARIZATION_ENABLED=true
ASR_SPEAKER_MODEL_PATH=/speaker-models/voxceleb_resnet34.onnx
ROLE_LLM_BASE_URL=http://host.docker.internal:9090/v1
ROLE_LLM_MODEL=role-qwen
ROLE_LLM_TIMEOUT_SECONDS=15
ROLE_LLM_MAX_TOKENS=1024
```

Máy chạy trực tiếp có thể dùng `http://localhost:9090/v1`. Trong container,
`localhost` là container backend; dùng hostname server nội bộ đúng thực tế.
Vai trò LLM dùng cùng rào endpoint local/LAN hiện có (`ALLOW_REMOTE_LLM=false`);
không gửi transcript ra endpoint công khai theo mặc định. Một hội thoại có speaker
ID hợp lệ chỉ gọi **tối đa một request**, không retry kể cả khi HTTP/output lỗi.
Model phải trả mapping đủ đúng speaker, chỉ có BS/BN và hai vai khác nhau.
Parser bỏ `<think>...</think>`, hỗ trợ closing tag do template prefill và JSON fence,
đồng thời từ chối duplicate key, thiếu/thừa key, role lạ, hai BS/hai BN.
Khi timeout, HTTP lỗi, JSON lỗi hoặc tắt LLM → heuristic cộng bằng chứng theo từng
speaker trên toàn hội thoại. Không luân phiên vai theo số câu. Log không chứa text
bệnh nhân hoặc nội dung model. ASR mock vẫn trả hội thoại mẫu như trước.

## Dataset và benchmark

```powershell
.venv/Scripts/python scripts/generate_role_dataset.py
.venv/Scripts/python scripts/benchmark_role_classifier.py --heuristic --warmup 0 --output data/role_classifier/benchmark_heuristic
.venv/Scripts/python scripts/build_role_colab_bundle.py
```

`data/role_classifier/`: 240 hội thoại tổng hợp thuộc 12 chuyên khoa, 120 nhóm tình
huống. Train/val/test=168/36/36; mỗi split cân bằng mapping speaker. Có bệnh nhân
nói trước, bác sĩ nói trước, hai người nói nhiều lượt liên tiếp và bệnh nhân đặt
câu hỏi. Hai bản đảo danh tính cùng `group_id` không bao giờ nằm khác split.
Seed 2106 tái tạo chính xác corpus. Mẫu diễn đạt còn dùng chung giữa split, nên
số đo cao trên corpus này không đại diện hội thoại khám bệnh thực.

Upload bundle `work/role_colab_bundle.zip` vào notebook
`colab_finetune_role_llm.ipynb`, chọn T4 và chạy các cell theo thứ tự. Bundle chỉ
lấy allowlist source + dataset; không gồm env, model, hoặc file notebook đang sửa
sẵn. Notebook dùng PEFT QLoRA NF4 double-quant, fp16, LoRA rank 16, batch 1,
gradient accumulation 8, 3 epoch, seed cố định. Chỉ tính loss trên completion.
Validation loss chọn checkpoint; cùng test 36 hội thoại đo Qwen2.5-3B và
DeepSeek-R1-Distill-Qwen-1.5B trước/sau fine-tune, từng model lần lượt.

Notebook lưu adapters/tokenizer, môi trường GPU/package, output thật và bảng
`benchmark.csv`/`benchmark.json`. Chưa chạy fine-tune trên máy này vì không có
phiên Colab/T4 được kết nối. Không tạo số liệu Qwen/DeepSeek giả.

Đo endpoint CPU sau khi serve model (không dùng fallback trong benchmark LLM):

```powershell
.venv/Scripts/python scripts/benchmark_role_classifier.py --base-url http://localhost:9090/v1 --model role-qwen --output work/cpu_qwen
.venv/Scripts/python scripts/benchmark_role_classifier.py --base-url http://localhost:9090/v1 --model role-deepseek --output work/cpu_deepseek
```

`--model` có thể lặp khi server hỗ trợ nhiều alias. Với llama.cpp chỉ phục vụ một
model, đổi server/model trước lần benchmark kế tiếp. Script xuất CSV và JSON cho
mỗi lần chạy. Latency GPU trong notebook và latency HTTP/CPU phải được so sánh
trong cùng phần cứng, budget token và cấu hình server.

Định nghĩa metric:

- **Accuracy:** tỷ lệ speaker có vai đúng, không phải accuracy từng utterance.
- **Macro-F1:** trung bình F1 của BS và BN.
- **JSON valid rate:** mapping hợp lệ cả cú pháp và schema sau cleanup think/fence;
  không phải tỷ lệ raw output thuần JSON trước cleanup.
- **Average Latency (ms/request):** đo toàn bộ request/generation, loại model load
  và warmup; lỗi request vẫn được tính. Notebook synchronize CUDA trước/sau generate.
- Có thêm exact mapping accuracy theo hội thoại và số request lỗi. Output không
  hợp lệ được tính sai cho mọi speaker, không thay bằng heuristic khi chấm LLM.

Baseline heuristic thực đo trong `data/role_classifier/benchmark_heuristic.csv`:
Accuracy 1.0, Macro-F1 1.0, JSON valid rate 1.0 trên 36 hội thoại tổng hợp.
Thời gian rất nhỏ vì chỉ so khớp keyword, không thể dùng làm tốc độ kỳ vọng của LLM.

## Kiểm thử và phạm vi thay đổi

Lệnh local (giữ mọi file tạm trong repo):

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:TEMP="$PWD/work"
$env:TMP="$PWD/work"
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=work/pytest-local
```

Các test PostgreSQL opt-in cần `CLINGUARD_TEST_PG_URL` trỏ đến DB kiểm thử riêng;
không tự dùng DB đang phục vụ ứng dụng. Chi tiết lần chạy cuối xem
`docs/role_pipeline_validation.md`.

File sửa: `README.md`, `.dockerignore`, `.env.example`, `.gitignore`, `backend/asr.py`,
`backend/config.py`, `backend/main.py`, `backend/requirements.txt`, `docker-compose.yml`.
File tạo: `backend/speaker_diarization.py`, `backend/role_classifier.py`, ba script
trong `scripts/`, `colab_finetune_role_llm.ipynb`, dataset/manifest và benchmark
heuristic trong `data/role_classifier/`, ba file test `test_speaker_diarization.py`,
`test_role_classifier.py`, `test_role_benchmark.py`, cùng hai tài liệu trong `docs/`.
Giữ thay đổi có sẵn trong `colab_medgemma.ipynb`; không commit/push.
