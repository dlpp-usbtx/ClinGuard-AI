# Xác minh thay đổi diarization / role LLM

Nhánh: `dev/edward2106`. Workspace: `C:/Users/Ken/Downloads/ClinGuard-AI`.
Không commit hoặc push. Không sửa `.env`, `frontend/.env.local`, `models/`;
không chuyển/sửa nhánh `main`. Giữ nguyên thay đổi đã có ở `colab_medgemma.ipynb`.

## Kết quả test thực chạy

| Môi trường | Passed | Skipped | Failed |
|---|---:|---:|---:|
| Bộ test cũ, Windows Python 3.12 | 189 | 8 | 0 |
| Bộ cũ + 44 test mới, Windows Python 3.12 | 233 | 8 | 0 |
| Bộ cũ + 44 test mới, Docker Python 3.11 | 233 | 8 | 0 |

Tám test bị skip là PostgreSQL integration opt-in do chưa cấu hình
`CLINGUARD_TEST_PG_URL`. Toàn bộ 189 unit test cũ và 44 test mới đều pass.
Windows có một cảnh báo deprecation `httpx`/Starlette từ dependency; Docker không có.

Lệnh local đã chạy:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:TEMP="$PWD/work"
$env:TMP="$PWD/work"
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=work/pytest-local
```

Lệnh Docker đã chạy:

```powershell
docker build -f backend/Dockerfile -t clinguard-ai-role-check .
docker run --rm --mount 'type=bind,source=C:\Users\Ken\Downloads\ClinGuard-AI,target=/app' -w /app -e TMPDIR=/app/work -e TEMP=/app/work -e TMP=/app/work clinguard-ai-role-check python -m pytest -p no:cacheprovider --basetemp=/app/work/pytest-docker
docker compose config --quiet
```

Image build thành công và Compose config hợp lệ. Smoke test trên image thật:
Silero VAD trả `[]` cho 1 giây silence, frontend Kaldi trả fbank `(98, 80)` hữu hạn
cho tín hiệu sin 1 giây. Không cần tải PhoWhisper weights để chạy test.
Đã kiểm tra AST tất cả code cell của notebook và source Python mới. Bundle Colab
chỉ chứa 10 file theo allowlist, không chứa env/model.

## Benchmark đã đo

| Phương pháp | Test dialogs | Accuracy | Macro-F1 | JSON valid rate | Average latency ms |
|---|---:|---:|---:|---:|---:|
| Heuristic CPU | 36 | 1.0000 | 1.0000 | 1.0000 | 0.0240 |

Nguồn số đo: `data/role_classifier/benchmark_heuristic.csv` và `.json`.
Corpus này là dữ liệu tổng hợp 120 tình huống × 2 bản đổi speaker; chưa thể kết
luận chất lượng trên hội thoại y khoa thực tế.

## Chưa thực chạy / giới hạn kiểm chứng

- Chưa fine-tune hay đo Qwen/DeepSeek trên T4: không có phiên GPU Colab kết nối.
  Notebook đã có đầy đủ luồng base/QLoRA cho hai model, chọn checkpoint bằng val
  loss và xuất metric/output khi người dùng chạy. Chưa đo latency LLM CPU.
- Chưa đo chất lượng diarization/DER trên audio người Việt thật. Test dùng
  synthetic/mock embeddings, có test frontend thực và mock contract ONNX.
- Thử tải WeSpeaker ONNX pinned vào `work/` để smoke test encoder thật bị lỗi
  kết nối TLS `WinError 10054`; chưa có trọng số tải thành công. Ứng dụng không
  tự tải trọng số khi chạy; cần chuẩn bị model và cấu hình đường dẫn trước.
- Một VAD chunk chỉ gán một người, chưa tách lời nói chồng lấn/đổi người không
  có khoảng lặng. Khi thiếu bằng chứng hoặc encoder lỗi, giữ fallback cũ.

Cấu hình và danh sách file đầy đủ xem `docs/role_pipeline.md`.
