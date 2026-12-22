"""Local PhoWhisper speech-to-text via faster-whisper/CTranslate2.

Nothing leaves the machine: audio is written to a temporary file, transcribed
by the locally cached Whisper model, and deleted immediately afterwards.

Diarization is a lightweight pause-based heuristic (faster-whisper itself does
not provide speaker diarization): the speaker alternates between ``BS`` (bác
sĩ) and ``BN`` (bệnh nhân) whenever the silence between two segments reaches
``ASR_PAUSE_THRESHOLD`` seconds (default 0.8 s), starting with the doctor.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Iterable, List, Optional

from config import settings
from schemas import Utterance


class ASRError(RuntimeError):
    """Raised when local ASR cannot run (missing package, model, bad audio...)."""


_MODEL: Optional[Any] = None
_MODEL_LOCK = threading.Lock()


def _load_model():
    """Lazily load the faster-whisper model (int8 on CPU by default)."""
    global _MODEL
    if _MODEL is not None:
        return _MODEL
    with _MODEL_LOCK:
        if _MODEL is not None:
            return _MODEL
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:  # pragma: no cover - depends on environment
            raise ASRError(
                "faster-whisper chưa được cài đặt. Chạy: pip install -r backend/requirements.txt"
            ) from exc
        model_ref = settings.phowhisper_model_dir
        if not model_ref:
            raise ASRError(
                "PHOWHISPER_MODEL_DIR chưa được cấu hình. Hãy chỉ định thư mục "
                "CTranslate2 của PhoWhisper đã chuyển đổi và tải sẵn."
            )
        try:
            _MODEL = WhisperModel(
                model_ref,
                device=settings.asr_device,
                compute_type=settings.asr_compute_type,
            )
        except Exception as exc:  # pragma: no cover - depends on local weights
            raise ASRError(
                f"Không tải được mô hình PhoWhisper/CTranslate2 '{model_ref}'. "
                "Hãy đặt sẵn trọng số CTranslate2 cục bộ và cấu hình PHOWHISPER_MODEL_DIR. "
                f"Chi tiết: {exc}"
            ) from exc
        return _MODEL


def _segment_value(segment: Any, key: str):
    if isinstance(segment, dict):
        return segment[key]
    return getattr(segment, key)


def diarize_segments(
    segments: Iterable[Any],
    pause_threshold: Optional[float] = None,
) -> List[Utterance]:
    """Convert raw ASR segments into timestamped, speaker-labelled utterances.

    ``segments`` may contain objects with ``start``/``end``/``text`` attributes
    (faster-whisper ``Segment``) or equivalent dictionaries.
    """
    threshold = settings.asr_pause_threshold if pause_threshold is None else pause_threshold
    utterances: List[Utterance] = []
    speaker = "BS"
    previous_end: Optional[float] = None
    counter = 0

    for segment in segments:
        text = str(_segment_value(segment, "text") or "").strip()
        if not text:
            continue
        start = float(_segment_value(segment, "start"))
        end = float(_segment_value(segment, "end"))
        if previous_end is not None and (start - previous_end) + 1e-9 >= threshold:
            speaker = "BN" if speaker == "BS" else "BS"
        counter += 1
        utterances.append(
            Utterance(
                utterance_id=f"utt_{counter:02d}",
                speaker=speaker,  # type: ignore[arg-type]
                start_time=round(start, 2),
                end_time=round(end, 2),
                text=text,
            )
        )
        previous_end = end
    return utterances


def transcribe_file(path: str) -> List[Utterance]:
    """Transcribe a WAV file on disk with the local faster-whisper model."""
    model = _load_model()
    options: dict = {"beam_size": settings.asr_beam_size}
    if settings.asr_language:
        options["language"] = settings.asr_language
    try:
        segments, _info = model.transcribe(path, **options)
        segment_list = list(segments)
    except Exception as exc:  # pragma: no cover - depends on local model runtime
        raise ASRError(f"Lỗi nhận dạng giọng nói cục bộ: {exc}") from exc
    return diarize_segments(segment_list, settings.asr_pause_threshold)


def _mock_transcript() -> List[Utterance]:
    """Canned dialogue for ASR_MODE=mock (UI demo / automated tests)."""
    sample = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "sample_dialogues"
        / "noi_khoa_di_ung_penicillin.json"
    )
    try:
        data = json.loads(sample.read_text(encoding="utf-8"))
        return [Utterance(**item) for item in data["utterances"]]
    except Exception as exc:
        raise ASRError("Không đọc được hội thoại mẫu cho ASR_MODE=mock.") from exc


def transcribe_wav_bytes(data: bytes) -> List[Utterance]:
    """Transcribe raw WAV bytes (mock mode returns the canned demo dialogue)."""
    mode = (settings.asr_mode or "local").strip().lower()
    if mode == "mock":
        return _mock_transcript()
    if mode != "local":
        raise ASRError(f"ASR_MODE không hợp lệ: '{mode}' (chỉ hỗ trợ 'local' hoặc 'mock').")

    fd, tmp_path = tempfile.mkstemp(suffix=".wav", prefix="clinguard_asr_")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        return transcribe_file(tmp_path)
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def reset_model_cache() -> None:
    """Release the cached model (used on shutdown / in tests)."""
    global _MODEL
    with _MODEL_LOCK:
        _MODEL = None
