"""Tests for local ASR helpers (diarization + mock mode). No model/network needed."""
from __future__ import annotations

import dataclasses

import pytest

import asr
from asr import ASRError, diarize_segments, transcribe_wav_bytes


class FakeSegment:
    def __init__(self, start, end, text):
        self.start = start
        self.end = end
        self.text = text


class TestDiarization:
    def test_short_pauses_keep_same_speaker_and_long_pauses_alternate(self):
        segments = [
            FakeSegment(0.0, 2.0, "Chào bác."),
            FakeSegment(2.3, 4.0, "Hôm nay bác thấy thế nào?"),   # gap 0.3 -> same BS
            FakeSegment(5.2, 8.0, "Tôi bị đau đầu."),              # gap 1.2 -> BN
            FakeSegment(8.4, 11.0, "Đau từ hôm qua."),             # gap 0.4 -> same BN
            FakeSegment(13.0, 15.0, "Bác có sốt không?"),          # gap 2.0 -> BS
        ]
        utterances = diarize_segments(segments, pause_threshold=0.8)
        assert [u.speaker for u in utterances] == ["BS", "BS", "BN", "BN", "BS"]
        assert [u.utterance_id for u in utterances] == ["utt_01", "utt_02", "utt_03", "utt_04", "utt_05"]
        assert utterances[0].start_time == 0.0
        assert utterances[2].end_time == 8.0
        assert utterances[2].text == "Tôi bị đau đầu."

    def test_gap_equal_to_threshold_alternates(self):
        segments = [
            {"start": 0.0, "end": 2.0, "text": "Một"},
            {"start": 2.8, "end": 4.0, "text": "Hai"},
        ]
        assert [u.speaker for u in diarize_segments(segments, pause_threshold=0.8)] == ["BS", "BN"]

    def test_empty_text_segments_are_skipped(self):
        segments = [
            {"start": 0.0, "end": 1.0, "text": "  "},
            {"start": 2.0, "end": 3.0, "text": "Câu đầu tiên"},
            {"start": 3.1, "end": 4.0, "text": ""},
        ]
        utterances = diarize_segments(segments, pause_threshold=0.8)
        assert len(utterances) == 1
        assert utterances[0].utterance_id == "utt_01"
        assert utterances[0].speaker == "BS"

    def test_first_segment_is_always_doctor(self):
        segments = [{"start": 5.0, "end": 6.0, "text": "Xin chào"}]
        assert diarize_segments(segments)[0].speaker == "BS"

    def test_empty_segments(self):
        assert diarize_segments([]) == []


class TestTranscribeModes:
    def test_mock_mode_returns_bundled_dialogue(self, monkeypatch):
        monkeypatch.setattr(asr, "settings", dataclasses.replace(asr.settings, asr_mode="mock"))
        utterances = transcribe_wav_bytes(b"RIFF....WAVE")
        assert len(utterances) == 11
        assert utterances[0].utterance_id == "utt_01"
        assert utterances[0].speaker == "BS"
        assert "penicillin" in " ".join(u.text for u in utterances).lower()

    def test_invalid_mode_raises_asr_error(self, monkeypatch):
        monkeypatch.setattr(asr, "settings", dataclasses.replace(asr.settings, asr_mode="cloud"))
        with pytest.raises(ASRError):
            transcribe_wav_bytes(b"RIFF....WAVE")

    def test_local_mode_propagates_model_errors(self, monkeypatch):
        monkeypatch.setattr(asr, "settings", dataclasses.replace(asr.settings, asr_mode="local"))

        def broken_model():
            raise ASRError("model missing")

        monkeypatch.setattr(asr, "_load_model", broken_model)
        with pytest.raises(ASRError, match="model missing"):
            transcribe_wav_bytes(b"RIFF....WAVE")

    def test_local_mode_writes_temp_file_and_cleans_up(self, monkeypatch):
        monkeypatch.setattr(asr, "settings", dataclasses.replace(asr.settings, asr_mode="local"))
        seen = {}

        def fake_transcribe(path: str):
            with open(path, "rb") as fh:
                seen["payload"] = fh.read()
            seen["path"] = path
            return diarize_segments([{"start": 0, "end": 1, "text": "xin chào"}])

        monkeypatch.setattr(asr, "transcribe_file", fake_transcribe)
        result = transcribe_wav_bytes(b"RIFF-test-bytes")
        assert result[0].text == "xin chào"
        assert seen["payload"] == b"RIFF-test-bytes"
        import os

        assert not os.path.exists(seen["path"])  # temp file removed


def test_optional_general_vocabulary_prompt_reaches_asr(monkeypatch):
    monkeypatch.setattr(asr, "settings", dataclasses.replace(asr.settings,
        asr_initial_prompt="Penicillin, Warfarin, creatinin."))
    monkeypatch.setattr(asr, "_load_model", lambda: object())
    captured = {}
    def transcribe_vad(model, path, options, threshold):
        captured.update(options)
        return []
    monkeypatch.setattr(asr, "_transcribe_with_vad", transcribe_vad)
    assert asr.transcribe_file("unused.wav") == []
    assert captured["initial_prompt"] == "Penicillin, Warfarin, creatinin."
