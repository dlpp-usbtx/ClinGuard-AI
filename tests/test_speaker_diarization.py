"""Synthetic/mocked speaker encoder tests; no weights or network required."""
import dataclasses
import sys
import types

import numpy as np
import pytest

import asr
import speaker_diarization as speakers


def test_cluster_consecutive_speech_is_not_alternating():
    vectors = [[1, 0, .01], [1, .01, 0], [0, 1, .01], [.01, 1, 0], [1, 0, 0]]
    assert speakers.cluster_embeddings(vectors) == [
        "SPEAKER_00", "SPEAKER_00", "SPEAKER_01", "SPEAKER_01", "SPEAKER_00"]


@pytest.mark.parametrize("vectors", [[], [[1, 0]], [[1, 0], [1, .01]], [[0, 0], [1, 0]],
                                     [[float("nan"), 0], [1, 0]]])
def test_single_or_invalid_voice_rejects_forced_split(vectors):
    assert speakers.cluster_embeddings(vectors) is None


def test_threshold_is_configurable():
    assert speakers.cluster_embeddings([[1, 0], [.8, .6]], .1) is not None
    assert speakers.cluster_embeddings([[1, 0], [.8, .6]], .3) is None


def test_real_fbank_frontend_synthetic_audio():
    audio = np.sin(2 * np.pi * 200 * np.arange(16000) / 16000).astype(np.float32) * .1
    features = speakers.fbank_features(audio)
    assert features.shape[1] == 80
    assert features.dtype == np.float32
    assert np.isfinite(features).all()
    np.testing.assert_allclose(features.mean(axis=0), 0, atol=1e-4)


def test_encoder_onnx_contract(monkeypatch):
    calls = []
    class Session:
        def get_inputs(self):
            return [types.SimpleNamespace(name="feats")]
        def run(self, _, feed):
            calls.append(feed["feats"].shape)
            return [np.array([[3., 4.]])]
    monkeypatch.setattr(speakers, "_session", lambda path: Session())
    result = speakers.embed_audio(np.ones(16000, dtype=np.float32))
    assert calls[0][0] == 1 and calls[0][2] == 80
    np.testing.assert_allclose(result, [.6, .8])


def test_synthetic_two_speakers_use_unpadded_boundaries(monkeypatch):
    audio = np.concatenate([np.ones(16000), np.ones(16000), -np.ones(16000), -np.ones(16000)])
    monkeypatch.setattr(speakers, "settings", dataclasses.replace(speakers.settings, asr_speaker_model_path="fake.onnx"))
    monkeypatch.setattr(speakers, "embed_audio", lambda wav, sr: [1, 0] if wav.mean() > 0 else [0, 1])
    segments = [{"start": i, "end": i + 1} for i in range(4)]
    assert speakers.diarize_audio(audio, segments) == ["SPEAKER_00", "SPEAKER_00", "SPEAKER_01", "SPEAKER_01"]


@pytest.fixture
def vad_runtime(monkeypatch):
    audio = np.ones(80000, dtype=np.float32)
    audio_module = types.ModuleType("faster_whisper.audio")
    audio_module.decode_audio = lambda *a, **kw: audio
    vad_module = types.ModuleType("faster_whisper.vad")
    vad_module.VadOptions = lambda **kw: kw
    vad_module.get_speech_timestamps = lambda *a, **kw: [
        {"start": 1600, "end": 17600}, {"start": 32000, "end": 48000}, {"start": 56000, "end": 72000}]
    package = types.ModuleType("faster_whisper")
    monkeypatch.setitem(sys.modules, "faster_whisper", package)
    monkeypatch.setitem(sys.modules, "faster_whisper.audio", audio_module)
    monkeypatch.setitem(sys.modules, "faster_whisper.vad", vad_module)
    class Model:
        def transcribe(self, audio, **kw):
            return iter([{"text": "Lời nói thử nghiệm"}]), None
    return Model()


def test_vad_preserves_real_timestamps_and_identity(monkeypatch, vad_runtime):
    monkeypatch.setattr(asr, "settings", dataclasses.replace(asr.settings, asr_diarization_enabled=True))
    monkeypatch.setattr(speakers, "diarize_audio", lambda *a: ["SPEAKER_00", "SPEAKER_00", "SPEAKER_01"])
    result = asr._transcribe_with_vad(vad_runtime, "unused.wav", {}, .8)
    assert [s["start"] for s in result] == [.1, 2., 3.5]
    assert [s["end"] for s in result] == [1.1, 3., 4.5]
    assert [s["speaker"] for s in result] == ["SPEAKER_00", "SPEAKER_00", "SPEAKER_01"]


@pytest.mark.parametrize("mode", ["disabled", "missing_dependency", "missing_weights", "single_voice"])
def test_vad_fallback_matches_legacy(monkeypatch, vad_runtime, mode):
    monkeypatch.setattr(asr, "settings", dataclasses.replace(asr.settings, asr_diarization_enabled=mode != "disabled"))
    def encoder(*a):
        if mode == "disabled":
            pytest.fail("Disabled encoder must not run")
        if mode == "missing_dependency":
            raise ImportError("optional encoder missing")
        if mode == "missing_weights":
            raise FileNotFoundError("local weights missing")
        return None
    monkeypatch.setattr(speakers, "diarize_audio", encoder)
    result = asr._transcribe_with_vad(vad_runtime, "unused.wav", {}, .8)
    assert all("speaker" not in s for s in result)
    assert [u.speaker for u in asr.diarize_segments(result, .8)] == ["BS", "BN", "BN"]


def test_missing_vad_keeps_direct_asr_fallback(monkeypatch):
    monkeypatch.setattr(asr, "_transcribe_with_vad", lambda *a: (_ for _ in ()).throw(ImportError()))
    class Model:
        def transcribe(self, *a, **kw):
            return iter([{"start": .1, "end": 1, "text": "Xin chào"}]), None
    monkeypatch.setattr(asr, "_load_model", lambda: Model())
    assert asr.transcribe_file("unused.wav")[0].speaker == "BS"


def test_short_acknowledgement_does_not_disable_diarization(monkeypatch):
    audio = np.concatenate([-np.ones(4000), np.ones(16000), -np.ones(16000)])
    monkeypatch.setattr(speakers, "settings", dataclasses.replace(speakers.settings, asr_speaker_model_path="fake.onnx"))
    calls = []
    def embed(wav, sr):
        calls.append(len(wav))
        assert len(wav) >= sr // 2
        return [1, 0] if wav.mean() > 0 else [0, 1]
    monkeypatch.setattr(speakers, "embed_audio", embed)
    segments = [{"start": 0, "end": .25}, {"start": .25, "end": 1.25}, {"start": 1.25, "end": 2.25}]
    assert speakers.diarize_audio(audio, segments) == ["SPEAKER_00", "SPEAKER_01", "SPEAKER_00"]
    assert calls == [16000, 16000, 8000]
