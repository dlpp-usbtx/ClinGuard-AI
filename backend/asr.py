"""Local PhoWhisper speech-to-text via faster-whisper/CTranslate2.

Audio stays on the machine: a temporary file is transcribed by the cached
Whisper model and deleted afterwards. The optional role classifier sends
transcript text to the configured, explicitly allowed LLM endpoint.

Silero VAD preserves real speech boundaries. Optional local speaker embeddings
cluster identities before a conversation-level BS/BN classifier. Missing weights,
dependencies or single-speaker evidence keep the legacy pause fallback.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Iterable, List, Optional

from config import settings
from schemas import Utterance


class ASRError(RuntimeError):
    """Raised when local ASR cannot run (missing package, model, bad audio...)."""


logger = logging.getLogger(__name__)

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


_VAD_SAMPLE_RATE = 16000
_VAD_SLICE_PAD_SECONDS = 0.15


def _transcribe_with_vad(
    model: Any,
    path: str,
    options: dict,
    pause_threshold: float,
) -> List[dict]:
    """Split audio into speech turns using Silero VAD before running PhoWhisper.

    PhoWhisper checkpoints are fine-tuned without Whisper timestamp tokens and
    often collapse an entire multi-turn recording into a single segment.
    Silero VAD retains real boundaries for the optional speaker encoder and
    for the legacy pause fallback.
    """
    from faster_whisper.audio import decode_audio
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    audio = decode_audio(path, sampling_rate=_VAD_SAMPLE_RATE)
    if len(audio) == 0:
        return []

    min_silence_ms = max(250, int(round(pause_threshold * 1000)) - 100)
    vad_options = VadOptions(
        min_speech_duration_ms=250,
        min_silence_duration_ms=min_silence_ms,
        speech_pad_ms=0,
    )
    speech_chunks = get_speech_timestamps(audio, vad_options, sampling_rate=_VAD_SAMPLE_RATE)
    if not speech_chunks:
        return []

    pad_samples = int(_VAD_SLICE_PAD_SECONDS * _VAD_SAMPLE_RATE)
    total_samples = len(audio)
    segments_out: List[dict] = []

    for idx, chunk in enumerate(speech_chunks):
        start_sample = int(chunk["start"])
        end_sample = int(chunk["end"])
        if end_sample <= start_sample:
            continue

        if idx > 0:
            prev_end = int(speech_chunks[idx - 1]["end"])
            left_bound = prev_end + max(0, (start_sample - prev_end) // 2)
        else:
            left_bound = 0

        if idx + 1 < len(speech_chunks):
            next_start = int(speech_chunks[idx + 1]["start"])
            right_bound = end_sample + max(0, (next_start - end_sample) // 2)
        else:
            right_bound = total_samples

        slice_start = max(left_bound, start_sample - pad_samples)
        slice_end = min(right_bound, end_sample + pad_samples)
        chunk_audio = audio[slice_start:slice_end]

        chunk_segments, _info = model.transcribe(
            chunk_audio,
            condition_on_previous_text=False,
            **options,
        )
        text = " ".join(
            str(_segment_value(seg, "text") or "").strip()
            for seg in chunk_segments
            if str(_segment_value(seg, "text") or "").strip()
        ).strip()
        if text:
            segments_out.append(
                {
                    "start": start_sample / _VAD_SAMPLE_RATE,
                    "end": end_sample / _VAD_SAMPLE_RATE,
                    "text": text,
                }
            )
    if settings.asr_diarization_enabled and segments_out:
        try:
            from speaker_diarization import diarize_audio
            identities = diarize_audio(audio, segments_out, _VAD_SAMPLE_RATE)
            if identities is not None and len(identities) == len(segments_out):
                for segment, identity in zip(segments_out, identities):
                    segment["speaker"] = identity
            else:
                logger.info("Speaker evidence unavailable/single voice; using legacy VAD fallback")
        except Exception as exc:
            # Optional encoder must never make otherwise valid transcription fail.
            logger.warning("Speaker encoder unavailable (%s); using legacy VAD fallback", type(exc).__name__)
    return segments_out


def transcribe_file(path: str) -> List[Utterance]:
    """Transcribe a WAV file on disk with the local faster-whisper model."""
    model = _load_model()
    options: dict = {"beam_size": settings.asr_beam_size}
    if settings.asr_language:
        options["language"] = settings.asr_language
    if settings.asr_initial_prompt:
        options["initial_prompt"] = settings.asr_initial_prompt
    try:
        try:
            segment_list: Any = _transcribe_with_vad(
                model, path, options, settings.asr_pause_threshold
            )
        except ImportError:
            segments, _info = model.transcribe(path, **options)
            segment_list = list(segments)
    except Exception as exc:  # pragma: no cover - depends on local model runtime
        raise ASRError(f"Lỗi nhận dạng giọng nói cục bộ: {exc}") from exc
    if segment_list and all(isinstance(s, dict) and s.get("speaker") in
                            {"SPEAKER_00", "SPEAKER_01"} for s in segment_list):
        from role_classifier import label_utterances
        return label_utterances(segment_list)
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

    fd, tmp_path = tempfile.mkstemp(
        suffix=".wav", prefix="clinguard_asr_", dir=Path(__file__).resolve().parents[1]
    )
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
