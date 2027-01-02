# ClinGuard AI

ClinGuard AI hỗ trợ ghi bệnh án theo mẫu Bộ Y tế, trích xuất hội thoại có neo bằng chứng
và rà soát an toàn toa thuốc trên hạ tầng nội bộ. Hệ thống xử lý dữ liệu bằng ASR, LLM
cục bộ, Python deterministic và PostgreSQL; không gửi dữ liệu bệnh nhân tới dịch vụ đám mây.

> Công cụ hỗ trợ lâm sàng, không thay thế phán đoán của bác sĩ. Dữ liệu demo/dược điển/
> phác đồ cần bệnh viện rà soát và phê duyệt trước khi sử dụng thực tế.

## Thành phần

- React/Vite frontend.
- FastAPI backend.
- PostgreSQL 16.
- PhoWhisper qua faster-whisper/CTranslate2 cho ASR.
- MedGemma-4B 4-bit qua llama.cpp cho trích xuất.
- Rule engine Python cho tính toán CrCl, liều và cảnh báo thuốc.
- Audit log append-only có SHA-256 hash-chain.

## Yêu cầu

- Git.
- Docker Desktop hoặc Docker Engine với Docker Compose v2.
- Node.js 18+ và npm.
- Python 3.10–3.12 nếu chạy backend/test trên host.
- NVIDIA driver + Docker GPU setup nếu chạy llama.cpp GPU.
- Đủ dung lượng cho GGUF, checkpoint ASR và Docker images.

## 1. Tải và cấu hình repository

```bash
git clone <repository-url> ClinGuard_AI
cd ClinGuard_AI
```

Windows PowerShell:

```powershell
New-Item -ItemType Directory -Force models, models/phowhisper | Out-Null
Copy-Item .env.example .env
```

Linux/macOS:

```bash
mkdir -p models/phowhisper
cp .env.example .env
```

Không commit `.env`, GGUF, checkpoint hoặc trọng số model. Kiểm tra license và điều khoản
sử dụng trước khi tải model.

## 2. Cấu hình `.env`

Thông số PostgreSQL:

```dotenv
POSTGRES_DB=clinguard
POSTGRES_USER=clinguard
POSTGRES_PASSWORD=clinguard
DATABASE_URL=postgresql+psycopg2://clinguard:clinguard@localhost:5433/clinguard
```

Compose công bố PostgreSQL `127.0.0.1:5433` ra host, trong container kết nối qua
`postgres:5432`.

Có thể chạy backend không cần LLM để kiểm thử luồng trích xuất giả lập. ASR không có
chế độ hội thoại mẫu; cần PhoWhisper cục bộ để nhận dạng âm thanh:

```dotenv
LLM_MODE=mock
ASR_MODE=local
PHOWHISPER_MODEL_DIR=/models/phowhisper
ALLOW_SEED_FALLBACK=false
```

Chọn mẫu bệnh án ở bước đầu trước khi bắt đầu trích xuất. Nhiễu nền có thể khiến VAD
nối các lượt lời và để ASR diễn giải phần đệm im lặng thành câu; cấu hình mặc định
tách khoảng nghỉ ngắn hơn, giảm phần đệm và bật bộ lọc silence/hallucination của
faster-whisper. Các câu có confidence thấp vẫn bị loại; luôn nghe lại âm thanh và
xác minh transcript trước khi lưu bệnh án.

Chạy model thật:

```dotenv
LLM_MODE=local
LLM_MODEL=medgemma-4b-it
MEDGEMMA_GGUF=medgemma-4b-it-Q4_K_M.gguf
LLAMA_CPP_MODELS_DIR=./models

ASR_MODE=local
PHOWHISPER_MODELS_DIR=./models/phowhisper
PHOWHISPER_MODEL_DIR=/models/phowhisper
ASR_DEVICE=cpu
ASR_COMPUTE_TYPE=int8
ASR_LANGUAGE=vi
```

Trong Docker, backend dùng DNS Compose:

- CPU: `LLM_BASE_URL=http://llama-cpu:8080/v1`
- GPU: `LLM_BASE_URL=http://llama-gpu:8080/v1`

Backend chạy trên host dùng:

```dotenv
LLM_BASE_URL=http://localhost:8080/v1
```

Đổi password mặc định trước triển khai ngoài máy development.

## 3. Chuẩn bị model

### MedGemma-4B 4-bit

Đặt GGUF đã được kiểm tra license/kiến trúc trong `models/`:

```text
models/
├── medgemma-4b-it-Q4_K_M.gguf
└── phowhisper/
```

GGUF conversion không được mô tả chi tiết trong README này; nếu cần, dùng toolchain llama.cpp
tương thích kiến trúc MedGemma và chat template của checkpoint. Không dùng GGUF chỉ dựa trên tên
model; cần xác nhận provenance và license.

Compose llama.cpp CPU:

```bash
docker compose --profile llm-cpu up -d llama-cpu
```

Compose llama.cpp GPU:

```dotenv
LLM_BASE_URL=http://llama-gpu:8080/v1
LLAMA_CPP_CUDA_IMAGE=<tag llama.cpp CUDA tương thích>
```

```bash
docker compose --profile llm-gpu up -d llama-gpu
```

Không bật đồng thời hai profile llama.cpp. Với GPU, xác nhận Docker có thể truy cập GPU:

```bash
nvidia-smi
docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi
```

Phiên bản CUDA của image llama.cpp phải tương thích driver.

### PhoWhisper

ASR local cần thư mục CTranslate2 đã chuyển đổi:

```text
models/phowhisper/
├── config.json
├── model.bin
├── tokenizer.json
└── vocabulary.json
```

Checkpoint PhoWhisper Transformers không nhất thiết tương thích trực tiếp; chuyển sang
CTranslate2 bằng công cụ tương thích checkpoint và benchmark kết quả trước khi dùng.

Ghi âm trực tiếp chạy liên tục; nút dừng ngắt micro ngay và chỉ sau đó mới gửi toàn
bản ghi cho ASR. Backend dùng VAD để tìm vùng tiếng nói, tách lượt theo khoảng lặng
(mặc định 300 ms) và giữ timestamp gốc; không còn cắt recorder theo chu kỳ 12 giây.
VAD không tự xác định speaker hay dấu câu. ASR dùng timestamp theo từ để chia câu
ở dấu câu hoặc khoảng nghỉ đủ dài, giữ mốc thời gian gốc. Thư mục model cần
`tokenizer.json` của đúng checkpoint, nếu thiếu backend báo lỗi thay vì tải từ mạng.
Đoạn transcript có thời lượng bắt đầu/kết thúc bằng nhau sẽ bị loại; bác sĩ cũng có
thể xóa thủ công một lượt khỏi transcript mà không thay đổi âm thanh gốc.

Có thể bật diarization cục bộ bằng một WeSpeaker ONNX tương thích, đặt ngoài Git
(ví dụ `models/speaker/`) và cấu hình `ASR_SPEAKER_MODEL_PATH=/models/speaker/<file>.onnx`
trong `.env`. Khi chạy backend trực tiếp, cài thêm
`pip install -r backend/requirements-diarization.txt`; Docker cài dependency này và
mount thư mục model chỉ đọc. Khi model nhận diện được hai giọng, giao diện cho xác nhận BS/BN một lần
cho mỗi speaker và áp dụng cho toàn bộ lượt của giọng đó. Nếu không cấu hình model
hoặc tín hiệu không đủ để tách giọng, speaker ID bị bỏ trống và giao diện giữ xác
nhận theo từng lượt. Đoạn dưới 0,5 giây không được gán giọng bằng cách lặp âm thanh.

Backend có bộ phân loại văn bản nhỏ chạy cục bộ trong
`backend/clinguard/asr/speaker_roles.py`.
Mô hình Naive Bayes học từ tập ví dụ tiếng Việt đi kèm và trả
`speaker_suggestion` (BS, BN hoặc null) như gợi ý chưa xác nhận.
Khi có nhóm giọng, gợi ý được tổng hợp theo nhóm. Luồng
`/api/transcribe/stream` gửi gợi ý ban đầu trong lượt lời và gửi cập nhật qua
sự kiện `role_suggestions` sau khi tách giọng. Trường `speaker` vẫn dành cho
vai trò đã xác nhận. Giao diện hiện tại chưa hiển thị trường gợi ý hoặc xử lý
sự kiện cập nhật này. Cần tích hợp giao diện để bác sĩ xem và xác nhận gợi ý.
Tập ví dụ chưa được đánh giá trên dữ liệu khám thực tế.

Endpoint `/api/transcribe` trả transcript sau khi hoàn tất.
`/api/transcribe/stream` trả từng lượt khi nhận dạng xong vùng VAD, sau đó
trả ánh xạ giọng nếu có. Ghi âm trên trình duyệt vẫn gửi tệp khi dừng ghi.

```bash
ct2-transformers-converter \
  --model <PhoWhisper-Transformers-model> \
  --output_dir models/phowhisper \
  --quantization int8
```

Tên checkpoint, tham số converter và cấu trúc thư mục có thể thay đổi theo tool/release.

## 4. Chạy Docker

Kiểm tra Docker:

```bash
docker --version
docker compose version
docker info
```

Chạy demo/mock:

```bash
docker compose build
docker compose up -d postgres seed backend
```

Chạy model CPU:

```bash
docker compose --profile llm-cpu build backend
docker compose --profile llm-cpu up -d postgres seed llama-cpu backend
```

Chạy model GPU:

```bash
docker compose --profile llm-gpu build backend
docker compose --profile llm-gpu up -d postgres seed llama-gpu backend
```

Kiểm tra:

```bash
docker compose ps
docker compose logs -f backend
curl http://localhost:8000/api/health
curl http://localhost:8000/api/templates
```

Khi thay source backend, rebuild/recreate container:

```bash
docker compose build --no-cache backend
docker compose up -d --force-recreate backend
```

## 5. Chạy frontend

```bash
cd frontend
npm install
npm run dev
```

Mở `http://localhost:5173`.

Frontend mặc định gọi `http://localhost:8000`. Để đổi URL:

```powershell
$env:VITE_API_BASE_URL="http://localhost:8000"
npm run dev
```

Hoặc tạo `frontend/.env.local`:

```dotenv
VITE_API_BASE_URL=http://localhost:8000
```

Origin frontend phải có trong `CORS_ORIGINS` của backend.

Build:

```bash
cd frontend
npm run build
npm run preview
```

Preview mặc định: `http://localhost:4173`.

## 6. Chạy llama.cpp trên host (tùy chọn)

Clone và build llama.cpp release hỗ trợ kiến trúc MedGemma:

```bash
git clone https://github.com/ggerganov/llama.cpp
cd llama.cpp
cmake -B build
cmake --build build --config Release -j
```

CPU:

```bash
./build/bin/llama-server \
  --model ../ClinGuard_AI/models/medgemma-4b-it-Q4_K_M.gguf \
  --alias medgemma-4b-it \
  --host 127.0.0.1 \
  --port 8080 \
  --n-gpu-layers 0
```

GPU:

```bash
./build/bin/llama-server \
  --model ../ClinGuard_AI/models/medgemma-4b-it-Q4_K_M.gguf \
  --alias medgemma-4b-it \
  --host 127.0.0.1 \
  --port 8080 \
  --n-gpu-layers 999
```

Backend Docker trỏ tới llama.cpp host:

```dotenv
LLM_BASE_URL=http://host.docker.internal:8080/v1
```

Backend chạy trên host trỏ tới:

```dotenv
LLM_BASE_URL=http://localhost:8080/v1
```

Kiểm tra:

```bash
curl http://localhost:8080/v1/models
```

## 7. Chạy backend thủ công

Điều kiện PostgreSQL đang chạy ở `localhost:5433`.

Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
$env:DATABASE_URL="postgresql+psycopg2://clinguard:clinguard@localhost:5433/clinguard"
.\.venv\Scripts\python.exe data\seed_drugs.py
.\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Linux/macOS:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
DATABASE_URL=postgresql+psycopg2://clinguard:clinguard@localhost:5433/clinguard \
  python data/seed_drugs.py
python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

## API chính

| Method/path | Mô tả |
|---|---|
| `GET /api/health` | Trạng thái backend/PostgreSQL |
| `GET /api/templates` | Danh mục mẫu bệnh án |
| `POST /api/transcribe` | ASR `.wav` |
| `POST /api/extract` | Trích xuất bệnh án theo mẫu |
| `POST /api/check-prescription` | Tính CrCl và guardrail |
| `POST /api/override-log` | Ghi override audit |
| `GET/POST /api/patients` | Danh bạ bệnh nhân |
| `GET/POST /api/records` | Bệnh án workflow |
| `GET/POST /api/prescriptions` | Đơn thuốc workflow |
| `GET /api/audit` | Sự kiện kiểm toán |

### Lịch hẹn trong Phiên khám

Mở **Phiên khám → Chọn bệnh nhân → Lịch đặt trước** để xem số thứ tự, giờ hẹn và mã bệnh nhân theo ngày. Bệnh nhân khám trực tiếp có thể chọn từ **Danh bạ bệnh nhân**. Dịch vụ `seed` tạo lịch mẫu cho ngày chạy.

Bộ chuyển đổi của hệ thống đặt khám nội bộ có thể ghi hoặc cập nhật lịch qua `PUT /api/appointments/{source}/{external_id}`. Cùng nguồn và mã lịch hẹn sẽ cập nhật cùng một bản ghi. Ví dụ nội dung yêu cầu:

```json
{
  "patient_code": "HIS-104872",
  "patient_name": "Bệnh nhân ví dụ",
  "patient_id": "BN-MOCK-001",
  "scheduled_at": "2027-01-02T08:15:00+07:00",
  "queue_number": "A-017",
  "status": "checked_in"
}
```

`patient_code` là mã hiển thị từ nguồn đặt khám. Chỉ gửi `patient_id` sau khi bộ chuyển đổi đã đối chiếu với hồ sơ ClinGuard AI. Khi chưa đối chiếu, gửi `null`. Trạng thái nhận `booked`, `checked_in` hoặc `cancelled`. Nút **Tiến hành phiên khám** kiểm tra lại lịch trước khi mở hồ sơ và chỉ dùng được khi lịch đã tiếp nhận, hồ sơ đã khớp. Thời gian hẹn cần kèm múi giờ, danh sách hiển thị theo giờ Việt Nam.

## Kiểm thử

```bash
python -m pytest
cd frontend
npm run build
```

PostgreSQL integration cần đặt `CLINGUARD_TEST_PG_URL`.

## Giao diện

Frontend React chính áp dụng shell Medical SaaS: sidebar, tổng quan, phiên khám, bệnh nhân,
bệnh án, đơn thuốc, hàng đợi, guideline và audit.

Luồng phiên khám:

1. Chọn/tải hội thoại.
2. Chạy ASR.
3. Chọn mẫu bệnh án.
4. Trích xuất và kiểm chứng quote.
5. Kê đơn, chạy kiểm tra an toàn.
6. Xử lý/ghi đè cảnh báo và audit.

## Quy tắc an toàn

- Không dùng LLM để tính CrCl, liều hoặc tương tác thuốc.
- Entity chỉ được giữ verified nếu quote là substring của đúng utterance tham chiếu.
- Cảnh báo CRITICAL vẫn cho phép ghi đè có điều kiện và audit.
- `audit.audit_logs` append-only; không dùng hash rút gọn phía frontend thay audit thật.
- Chế độ `mock` chỉ dành cho demo/test.

## Giới hạn

- LLM local/ASR cần model ngoài repository.
- Dữ liệu dược điển và phác đồ demo chưa đủ cho sử dụng lâm sàng thật.
- Phiên bản llama.cpp phải hỗ trợ kiến trúc MedGemma và chat template.
- Phiên bản CTranslate2/faster-whisper phải load được checkpoint PhoWhisper đã chuyển đổi.
- Không coi login demo/chữ ký số UI là xác thực hoặc ký số thực tế.


### Speaker diarization và role LLM (CPU local)

Pipeline tùy chọn dùng WeSpeaker ONNX + clustering sau Silero VAD và một request
LLM cho toàn hội thoại để trả vai BS/BN. Xem [cấu hình, dataset và benchmark](docs/role_pipeline.md)
và [notebook QLoRA T4](colab_finetune_role_llm.ipynb). Thiếu encoder/trọng số sẽ
fallback về VAD pause-based cũ; API và Frontend giữ nguyên schema.
