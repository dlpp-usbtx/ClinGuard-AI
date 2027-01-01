"""Local PhoWhisper speech-to-text via faster-whisper/CTranslate2."""
from __future__ import annotations

import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Iterable, Iterator, List, Optional, Tuple

import numpy as np

from clinguard.core.config import settings
from clinguard.core.schemas import Utterance
from clinguard.asr.speaker_roles import attach_role_suggestions

SAMPLE_RATE = 16000
_MODEL: Optional[Any] = None
_MODEL_LOCK = threading.Lock()


class ASRError(RuntimeError):
    """Raised when local ASR cannot run (missing package, model, bad audio...)."""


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
        if not (Path(model_ref) / "tokenizer.json").is_file():
            raise ASRError(
                "Thư mục PhoWhisper cục bộ phải chứa tokenizer.json cùng model.bin. "
                "Hãy sao chép tokenizer từ đúng mô hình nguồn."
            )
        try:
            _MODEL = WhisperModel(
                model_ref,
                device=settings.asr_device,
                compute_type=settings.asr_compute_type,
                local_files_only=True,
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


def _word_value(word: Any, key: str):
    if isinstance(word, dict):
        return word.get(key)
    return getattr(word, key, None)


def segments_to_utterances(
    segments: Iterable[Any],
    offset_seconds: float = 0.0,
    first_index: int = 0,
) -> Iterator[Utterance]:
    """Convert faster-whisper segments to timestamped utterances."""
    counter = first_index

    for segment in segments:
        text = str(_segment_value(segment, "text") or "").strip()
        if not text:
            continue
        start = float(_segment_value(segment, "start")) + offset_seconds
        end = float(_segment_value(segment, "end")) + offset_seconds
        words = segment.get("words") if isinstance(segment, dict) else getattr(segment, "words", None)
        pieces = _split_words(words, offset_seconds) if words else []
        for part_start, part_end, part_text in pieces or [(start, end, text)]:
            if round(part_end, 2) <= round(part_start, 2):
                continue
            counter += 1
            yield Utterance(
                utterance_id=f"utt_{counter:02d}",
                speaker=None,
                start_time=round(part_start, 2),
                end_time=round(part_end, 2),
                text=part_text,
            )


def _split_words(words: list, offset: float) -> list[tuple[float, float, str]]:
    """Split at sentence punctuation or a pause, keeping original word timestamps."""
    def value(word, key):
        return word.get(key) if isinstance(word, dict) else getattr(word, key, None)

    if any(value(word, key) is None for word in words for key in ("start", "end", "word")):
        return []
    pieces = []
    current = []
    for index, word in enumerate(words):
        current.append(word)
        start = float(value(current[0], "start"))
        end = float(value(word, "end"))
        token = str(value(word, "word"))
        next_start = float(value(words[index + 1], "start")) if index + 1 < len(words) else end
        sentence_end = token.rstrip().endswith(("?", "!", "."))
        # Avoid splitting decimal quantities and short abbreviations on a full stop.
        if token.rstrip().endswith(".") and index + 1 < len(words):
            sentence_end = len(current) >= 4 and next_start - end >= 0.15
        boundary = (sentence_end and end - start >= 0.6) or next_start - end >= 0.8
        if boundary or index == len(words) - 1:
            text = "".join(str(value(w, "word")) for w in current).strip()
            if text:
                pieces.append((start + offset, end + offset, text))
            current = []
    return pieces


def _decode_audio(path: str) -> np.ndarray:
    try:
        from faster_whisper.audio import decode_audio
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise ASRError("Không tìm thấy bộ giải mã âm thanh của faster-whisper.") from exc
    return decode_audio(path, sampling_rate=SAMPLE_RATE)


def _find_speech_regions(audio: np.ndarray) -> list[dict]:
    try:
        from faster_whisper.vad import VadOptions, get_speech_timestamps
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise ASRError("Phiên bản faster-whisper hiện tại không hỗ trợ VAD.") from exc

    options = VadOptions(
        min_silence_duration_ms=settings.asr_vad_min_silence_ms,
        min_speech_duration_ms=250,
        speech_pad_ms=100,
    )
    return get_speech_timestamps(audio, vad_options=options, sampling_rate=SAMPLE_RATE)


def _is_reliable_segment(segment: Any) -> bool:
    """Reject segments whose Whisper confidence metadata indicates likely hallucination."""
    try:
        start = float(_segment_value(segment, "start"))
        end = float(_segment_value(segment, "end"))
    except (AttributeError, KeyError, TypeError, ValueError):
        pass
    else:
        if round(end, 2) <= round(start, 2):
            return False

    for key, threshold, reject_when in (
        ("no_speech_prob", 0.6, lambda value, limit: value >= limit),
        ("avg_logprob", -1.0, lambda value, limit: value < limit),
        ("compression_ratio", 2.4, lambda value, limit: value > limit),
    ):
        try:
            value = _segment_value(segment, key)
        except (AttributeError, KeyError):
            continue
        if value is None:
            continue
        try:
            score = float(value)
        except (TypeError, ValueError):
            return False
        if reject_when(score, threshold):
            return False

    try:
        words = _segment_value(segment, "words")
    except (AttributeError, KeyError):
        words = None
    aligned_words = []
    for word in words or []:
        token = str(_word_value(word, "word") or "").strip()
        start = _word_value(word, "start")
        end = _word_value(word, "end")
        probability = _word_value(word, "probability")
        if (
            not any(character.isalnum() for character in token)
            or start is None
            or end is None
            or probability is None
        ):
            continue
        try:
            aligned_words.append((float(end) - float(start), float(probability)))
        except (TypeError, ValueError):
            return False
    aligned_words = aligned_words[:8]
    if aligned_words:
        anomaly_score = sum(
            (1.0 if probability < 0.15 else 0.0)
            + max(0.0, (0.133 - duration) * 15)
            + max(0.0, duration - 2.0)
            for duration, probability in aligned_words
        )
        if anomaly_score >= 3 or anomaly_score + 0.01 >= len(aligned_words):
            return False
    return True


def _iter_transcribe_regions(
    path: str,
    filtered_segment_counts: Optional[List[int]] = None,
) -> Iterator[Tuple[List[Utterance], np.ndarray, int]]:
    model = _load_model()
    audio = _decode_audio(path)
    if audio.size == 0:
        return

    regions = _find_speech_regions(audio)
    utterance_index = 0
    for region in regions:
        start_sample = max(0, int(region["start"]))
        end_sample = min(len(audio), int(region["end"]))
        if end_sample <= start_sample:
            continue
        region_audio = audio[start_sample:end_sample]
        options: dict = {
            "beam_size": settings.asr_beam_size,
            "temperature": 0.0,
            "condition_on_previous_text": False,
            "vad_filter": False,
            "word_timestamps": True,
            "compression_ratio_threshold": 2.4,
            "log_prob_threshold": -1.0,
            "no_speech_threshold": 0.6,
            "hallucination_silence_threshold": 2.0,
        }
        if settings.asr_language:
            options["language"] = settings.asr_language
        if settings.asr_initial_prompt:
            options["initial_prompt"] = settings.asr_initial_prompt
        segments, _ = model.transcribe(region_audio, **options)
        raw_segments = list(segments)
        accepted_segments = [segment for segment in raw_segments if _is_reliable_segment(segment)]
        rejected_count = len(raw_segments) - len(accepted_segments)
        if filtered_segment_counts is not None and rejected_count:
            filtered_segment_counts.append(rejected_count)
        converted = list(
            segments_to_utterances(
                accepted_segments,
                offset_seconds=start_sample / SAMPLE_RATE,
                first_index=utterance_index,
            )
        )
        if not converted:
            continue
        utterance_index += len(converted)
        yield converted, region_audio, start_sample


def _utterance_audio(
    utterance: Utterance,
    region_audio: np.ndarray,
    region_start_sample: int,
) -> np.ndarray:
    start = max(0, int(round(utterance.start_time * SAMPLE_RATE)) - region_start_sample)
    end = min(len(region_audio), int(round(utterance.end_time * SAMPLE_RATE)) - region_start_sample)
    return region_audio[start:end]


def iter_transcribe_file(path: str) -> Iterator[Utterance]:
    """Yield timestamped ASR segments as each VAD speech region is processed."""
    try:
        for utterances, _, _ in _iter_transcribe_regions(path):
            attach_role_suggestions(utterances)
            yield from utterances
    except Exception as exc:  # pragma: no cover - depends on local model runtime
        if isinstance(exc, ASRError):
            raise
        raise ASRError(f"Lỗi nhận dạng giọng nói cục bộ: {exc}") from exc


def transcribe_file(path: str) -> List[Utterance]:
    """Transcribe VAD regions and optionally attach anonymous speaker identities."""
    try:
        groups = list(_iter_transcribe_regions(path))
        if not groups:
            return []

        if settings.asr_speaker_model_path:
            from clinguard.asr.speaker_diarization import diarize_regions

            utterances = [utterance for group, _, _ in groups for utterance in group]
            audio_segments = [
                _utterance_audio(utterance, audio, start_sample)
                for group, audio, start_sample in groups
                for utterance in group
            ]
            try:
                speaker_ids = diarize_regions(audio_segments)
            except Exception:
                # Optional diarization must not discard a successful transcript.
                speaker_ids = None
            if speaker_ids is not None and len(speaker_ids) == len(utterances):
                for utterance, speaker_id in zip(utterances, speaker_ids):
                    utterance.speaker_id = speaker_id

        result = [utterance for utterances, _, _ in groups for utterance in utterances]
        attach_role_suggestions(result)
        return result
    except Exception as exc:  # pragma: no cover - depends on local model runtime
        if isinstance(exc, ASRError):
            raise
        raise ASRError(f"Lỗi nhận dạng giọng nói cục bộ: {exc}") from exc


def iter_transcribe_events(data: bytes) -> Iterator[dict]:
    """Yield stable utterances before final diarization for overlapping extraction."""
    mode = (settings.asr_mode or "local").strip().lower()
    if mode != "local":
        raise ASRError(f"ASR_MODE không hợp lệ: '{mode}' (chỉ hỗ trợ 'local').")

    fd, tmp_path = tempfile.mkstemp(suffix=".wav", prefix="clinguard_asr_stream_")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        groups: list[Tuple[List[Utterance], np.ndarray, int]] = []
        filtered_segment_counts: List[int] = []
        for utterances, audio, start_sample in _iter_transcribe_regions(
            tmp_path, filtered_segment_counts
        ):
            groups.append((utterances, audio, start_sample))
            attach_role_suggestions(utterances)
            for utterance in utterances:
                yield {"type": "utterance", "utterance": utterance.model_dump()}

        rejected_count = sum(filtered_segment_counts)
        if rejected_count:
            yield {
                "type": "warning",
                "detail": (
                    f"Đã lược bỏ {rejected_count} đoạn có confidence hoặc căn chỉnh từ bất thường. "
                    "Hãy nghe lại các vùng tương ứng trước khi dùng transcript."
                ),
            }

        if settings.asr_speaker_model_path and groups:
            from clinguard.asr.speaker_diarization import diarize_regions

            utterances = [utterance for group, _, _ in groups for utterance in group]
            audio_segments = [
                _utterance_audio(utterance, audio, start_sample)
                for group, audio, start_sample in groups
                for utterance in group
            ]
            try:
                speaker_ids = diarize_regions(audio_segments)
            except Exception as exc:
                speaker_ids = None
                yield {"type": "warning", "detail": f"Không tách được giọng nói. Transcript vẫn được giữ. {exc}"}
            if speaker_ids is not None and len(speaker_ids) == len(utterances):
                assignments = {}
                for utterance, speaker_id in zip(utterances, speaker_ids):
                    assignments[utterance.utterance_id] = speaker_id
                yield {"type": "speaker_mapping", "assignments": assignments}
                for utterance in utterances:
                    utterance.speaker_id = assignments.get(utterance.utterance_id)
                attach_role_suggestions(utterances)
                yield {"type": "role_suggestions", "assignments": {
                    u.utterance_id: u.speaker_suggestion for u in utterances
                }}
        yield {"type": "complete"}
    except Exception as exc:  # pragma: no cover - depends on local model runtime
        if isinstance(exc, ASRError):
            raise
        raise ASRError(f"Lỗi nhận dạng giọng nói cục bộ: {exc}") from exc
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def transcribe_wav_bytes(data: bytes) -> List[Utterance]:
    """Transcribe raw WAV bytes with the configured local ASR model."""
    mode = (settings.asr_mode or "local").strip().lower()
    if mode != "local":
        raise ASRError(f"ASR_MODE không hợp lệ: '{mode}' (chỉ hỗ trợ 'local').")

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
