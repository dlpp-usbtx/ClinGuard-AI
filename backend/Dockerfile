# ClinGuard AI backend image (FastAPI + local ASR/LLM clients, offline runtime).
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/backend

WORKDIR /app

# libgomp1 is required by CTranslate2 (PhoWhisper via faster-whisper).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt backend/requirements.txt
COPY backend/requirements-diarization.txt backend/requirements-diarization.txt
RUN pip install --no-cache-dir \
    -r backend/requirements.txt \
    -r backend/requirements-diarization.txt

COPY backend ./backend
COPY data ./data

EXPOSE 8000

# Binds inside the compose network; the compose file publishes 127.0.0.1:8000 only.
CMD ["uvicorn", "main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
