"""Optional local WeSpeaker ONNX embeddings for two-speaker consultations."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import threading

import numpy as np

from clinguard.core.config import settings

SAMPLE_RATE = 16000
_SESSION_LOCK = threading.Lock()


@lru_cache(maxsize=1)
def _session(path: str):
    import onnxruntime as ort

    if not Path(path).is_file():
        raise FileNotFoundError(f"Local speaker ONNX weights not found: {path}")
    options = ort.SessionOptions()
    options.inter_op_num_threads = 1
    options.intra_op_num_threads = 1
    return ort.InferenceSession(path, sess_options=options, providers=["CPUExecutionProvider"])


def _fbank_features(audio: np.ndarray) -> np.ndarray:
    import kaldi_native_fbank as knf

    options = knf.FbankOptions()
    options.frame_opts.samp_freq = SAMPLE_RATE
    options.frame_opts.frame_length_ms = 25
    options.frame_opts.frame_shift_ms = 10
    options.frame_opts.dither = 0
    options.frame_opts.window_type = "hamming"
    options.frame_opts.snip_edges = True
    options.mel_opts.num_bins = 80
    options.mel_opts.debug_mel = False
    options.use_energy = False
    extractor = knf.OnlineFbank(options)
    extractor.accept_waveform(SAMPLE_RATE, (audio * 32768).tolist())
    extractor.input_finished()
    if extractor.num_frames_ready == 0:
        raise ValueError("Không đủ âm thanh để trích xuất đặc trưng speaker.")
    features = np.stack(
        [extractor.get_frame(index) for index in range(extractor.num_frames_ready)]
    )
    return (features - features.mean(axis=0, keepdims=True)).astype(np.float32)


def _embed_audio(audio: np.ndarray) -> np.ndarray:
    if len(audio) < SAMPLE_RATE // 2:
        raise ValueError("Speaker encoder cần ít nhất 0,5 giây tiếng nói.")
    with _SESSION_LOCK:
        session = _session(settings.asr_speaker_model_path)

    vectors = []
    for start in range(0, len(audio), SAMPLE_RATE * 3):
        window = audio[start : start + SAMPLE_RATE * 3]
        if len(window) < SAMPLE_RATE // 2:
            continue
        features = _fbank_features(window)
        input_name = session.get_inputs()[0].name
        vector = np.asarray(session.run(None, {input_name: features[None]})[0]).reshape(-1)
        norm = np.linalg.norm(vector)
        if not np.isfinite(vector).all() or norm <= 1e-12:
            raise ValueError("Speaker encoder trả embedding không hợp lệ.")
        vectors.append(vector / norm)
    return np.mean(vectors, axis=0)


def _cluster_embeddings(embeddings: list[np.ndarray]) -> list[str] | None:
    vectors = np.asarray(embeddings, dtype=np.float64)
    if vectors.ndim != 2 or len(vectors) < 2 or not np.isfinite(vectors).all():
        return None
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if np.any(norms <= 1e-12):
        return None
    vectors /= norms

    first = int(np.argmin(vectors @ vectors[0]))
    second = int(np.argmin(vectors @ vectors[first]))
    centers = vectors[[first, second]].copy()
    for _ in range(30):
        labels = np.argmax(vectors @ centers.T, axis=1)
        if len(set(labels)) < 2:
            return None
        updated = np.stack([vectors[labels == index].mean(axis=0) for index in range(2)])
        center_norms = np.linalg.norm(updated, axis=1, keepdims=True)
        if np.any(center_norms <= 1e-12):
            return None
        updated /= center_norms
        if np.allclose(updated, centers):
            centers = updated
            break
        centers = updated

    distance = 1 - float(centers[0] @ centers[1])
    if distance < settings.asr_speaker_distance:
        return None
    labels = np.argmax(vectors @ centers.T, axis=1)
    first_label = labels[0]
    return [
        "SPEAKER_00" if label == first_label else "SPEAKER_01"
        for label in labels
    ]


def diarize_regions(regions: list[np.ndarray]) -> list[str | None] | None:
    """Return anonymous identities, or None when the recording cannot support a split."""
    if not settings.asr_speaker_model_path or len(regions) < 2:
        return None

    reliable = [index for index, audio in enumerate(regions) if len(audio) >= SAMPLE_RATE // 2]
    if len(reliable) < 2:
        return None
    embeddings = {index: _embed_audio(regions[index]) for index in reliable}
    reliable_ids = _cluster_embeddings([embeddings[index] for index in reliable])
    if reliable_ids is None:
        return None

    assigned = dict(zip(reliable, reliable_ids))
    for index, audio in enumerate(regions):
        if index in assigned:
            continue
        # Very short replies cannot reliably identify a voice. Repeating them
        # creates artificial evidence, so leave them available for confirmation.
        assigned[index] = None
    return [assigned[index] for index in range(len(regions))]
