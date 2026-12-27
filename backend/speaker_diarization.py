"""Optional offline WeSpeaker ONNX embeddings + deterministic two-cluster cosine fit.

No Torch, sklearn, HF token, download, or GPU at runtime. Replace embed_audio for
another fine-tuned speaker encoder, keeping 16 kHz mono input and a 1D output.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import threading

import numpy as np

from config import settings

_SESSION_LOCK = threading.Lock()


@lru_cache(maxsize=1)
def _session(path: str):
    import onnxruntime as ort
    if not Path(path).is_file():
        raise FileNotFoundError("Local speaker ONNX weights missing")
    options = ort.SessionOptions()
    options.inter_op_num_threads = 1
    options.intra_op_num_threads = 1
    return ort.InferenceSession(path, sess_options=options, providers=["CPUExecutionProvider"])


def fbank_features(audio: np.ndarray, sample_rate: int = 16000) -> np.ndarray:
    """WeSpeaker frontend: Kaldi 80-bin fbank, PCM scale, Hamming, mean normalization."""
    import kaldi_native_fbank as knf
    opts = knf.FbankOptions()
    opts.frame_opts.samp_freq = sample_rate
    opts.frame_opts.frame_length_ms = 25
    opts.frame_opts.frame_shift_ms = 10
    opts.frame_opts.dither = 0
    opts.frame_opts.window_type = "hamming"
    opts.frame_opts.snip_edges = True
    opts.mel_opts.num_bins = 80
    opts.mel_opts.debug_mel = False
    opts.use_energy = False
    extractor = knf.OnlineFbank(opts)
    extractor.accept_waveform(sample_rate, (audio * 32768).tolist())
    extractor.input_finished()
    if extractor.num_frames_ready == 0:
        raise ValueError("Audio too short for speaker features")
    features = np.stack([extractor.get_frame(i) for i in range(extractor.num_frames_ready)])
    return (features - features.mean(axis=0, keepdims=True)).astype(np.float32)


def embed_audio(audio: np.ndarray, sample_rate: int = 16000) -> np.ndarray:
    if sample_rate != 16000 or len(audio) < sample_rate // 2:
        raise ValueError("Speaker encoder needs >=0.5s of 16 kHz speech")
    # Bound memory/latency for very long uninterrupted VAD chunks; average windows.
    with _SESSION_LOCK:
        session = _session(settings.asr_speaker_model_path)
    vectors = []
    for start in range(0, len(audio), sample_rate * 3):
        window = audio[start:start + sample_rate * 3]
        if len(window) < sample_rate // 2:
            continue
        feats = fbank_features(window, sample_rate)
        vector = np.asarray(session.run(None, {session.get_inputs()[0].name: feats[None]})[0]).reshape(-1)
        norm = np.linalg.norm(vector)
        if not np.isfinite(vector).all() or norm <= 1e-12:
            raise ValueError("Invalid speaker embedding")
        vectors.append(vector / norm)
    return np.mean(vectors, axis=0)


def cluster_embeddings(embeddings, min_distance: float = 0.35):
    """Return canonical identities, or None when evidence supports only one voice.

    A configurable centroid cosine distance rejects a forced split of one voice.
    Threshold must be calibrated on local microphones/speakers, not treated as a
    speaker-count guarantee. No NxN distance matrix is allocated.
    """
    x = np.asarray(embeddings, dtype=np.float64)
    if x.ndim != 2 or len(x) < 2 or not np.isfinite(x).all():
        return None
    norms = np.linalg.norm(x, axis=1, keepdims=True)
    if np.any(norms <= 1e-12):
        return None
    x = x / norms
    # Farthest-point initialization, independent of pause/utterance count.
    first = int(np.argmin(x @ x[0]))
    second = int(np.argmin(x @ x[first]))
    centers = x[[first, second]].copy()
    for _ in range(30):
        labels = np.argmax(x @ centers.T, axis=1)
        if len(set(labels)) < 2:
            return None
        updated = np.stack([x[labels == k].mean(axis=0) for k in range(2)])
        center_norms = np.linalg.norm(updated, axis=1, keepdims=True)
        if np.any(center_norms <= 1e-12):
            return None
        updated /= center_norms
        if np.allclose(updated, centers):
            centers = updated
            break
        centers = updated
    if 1 - float(centers[0] @ centers[1]) < min_distance:
        return None
    labels = np.argmax(x @ centers.T, axis=1)
    first_label = labels[0]
    return ["SPEAKER_00" if k == first_label else "SPEAKER_01" for k in labels]


def diarize_audio(audio, segments: list[dict], sample_rate: int = 16000):
    if len(segments) < 2 or not settings.asr_speaker_model_path:
        return None
    chunks = [np.asarray(audio[int(s["start"] * sample_rate):int(s["end"] * sample_rate)])
              for s in segments]
    reliable = [i for i, chunk in enumerate(chunks) if len(chunk) >= sample_rate // 2]
    vectors = {i: np.asarray(embed_audio(chunks[i], sample_rate)) for i in reliable}
    labels = cluster_embeddings([vectors[i] for i in reliable], settings.asr_speaker_distance)
    if labels is None:
        return None
    assigned = dict(zip(reliable, labels))
    # Brief acknowledgements (e.g. "dạ") must not disable the entire conversation.
    # Fit clusters only on longer speech, then assign short padded crops to them.
    centers = np.stack([np.mean([vectors[i] for i in reliable if assigned[i] == label], axis=0)
                        for label in ("SPEAKER_00", "SPEAKER_01")])
    centers /= np.maximum(np.linalg.norm(centers, axis=1, keepdims=True), 1e-12)
    for i, chunk in enumerate(chunks):
        if i not in assigned:
            if len(chunk) == 0:
                return None
            padded = np.tile(chunk, int(np.ceil((sample_rate // 2) / len(chunk))))[:sample_rate // 2]
            vector = np.asarray(embed_audio(padded, sample_rate))
            assigned[i] = ("SPEAKER_00", "SPEAKER_01")[int(np.argmax(centers @ vector))]
    result = [assigned[i] for i in range(len(chunks))]
    # Canonical identity 00 always denotes the first observed voice.
    first = result[0]
    return ["SPEAKER_00" if label == first else "SPEAKER_01" for label in result]
