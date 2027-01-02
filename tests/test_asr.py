"""Tests for timestamped local ASR output and mock mode. No model/network needed."""
from __future__ import annotations

import dataclasses
import wave

import numpy as np
import pytest

from clinguard.asr import transcriber as asr
from clinguard.asr.transcriber import (
    ASRError,
    iter_transcribe_file,
    segments_to_utterances,
    transcribe_wav_bytes,
)


class FakeSegment:
    def __init__(self, start, end, text):
        self.start = start
        self.end = end
        self.text = text


class TestASRSegments:
    def test_vad_splits_short_pauses_with_less_silence_padding(self, monkeypatch):
        import sys
        import types

        captured = {}

        class FakeVadOptions:
            def __init__(self, **options):
                captured.update(options)

        fake_package = types.ModuleType("faster_whisper")
        fake_package.__path__ = []
        fake_vad = types.ModuleType("faster_whisper.vad")
        fake_vad.VadOptions = FakeVadOptions
        fake_vad.get_speech_timestamps = lambda *_args, **_kwargs: []
        monkeypatch.setitem(sys.modules, "faster_whisper", fake_package)
        monkeypatch.setitem(sys.modules, "faster_whisper.vad", fake_vad)
        monkeypatch.setattr(asr, "settings", dataclasses.replace(
            asr.settings, asr_vad_min_silence_ms=300
        ))

        assert asr._find_speech_regions(np.zeros(16000, dtype=np.float32)) == []
        assert captured["min_silence_duration_ms"] == 300
        assert captured["speech_pad_ms"] == 100

    def test_segments_keep_timestamps_without_guessing_speaker_from_pauses(self):
        segments = [
            FakeSegment(0.0, 2.0, "Chào bác."),
            FakeSegment(2.3, 4.0, "Hôm nay bác thấy thế nào?"),
            FakeSegment(5.2, 8.0, "Tôi bị đau đầu."),
            FakeSegment(8.4, 11.0, "Đau từ hôm qua."),
            FakeSegment(13.0, 15.0, "Bác có sốt không?"),
        ]
        utterances = list(segments_to_utterances(segments))
        assert [u.speaker for u in utterances] == [None] * 5
        assert [u.utterance_id for u in utterances] == ["utt_01", "utt_02", "utt_03", "utt_04", "utt_05"]
        assert utterances[0].start_time == 0.0
        assert utterances[2].end_time == 8.0
        assert utterances[2].text == "Tôi bị đau đầu."

    def test_empty_text_segments_are_skipped(self):
        segments = [
            {"start": 0.0, "end": 1.0, "text": "  "},
            {"start": 2.0, "end": 3.0, "text": "Câu đầu tiên"},
            {"start": 3.1, "end": 4.0, "text": ""},
        ]
        utterances = list(segments_to_utterances(segments))
        assert len(utterances) == 1
        assert utterances[0].utterance_id == "utt_01"
        assert utterances[0].speaker is None

    def test_empty_segments(self):
        assert list(segments_to_utterances([])) == []

    def test_zero_duration_transcript_segment_is_not_emitted(self):
        segments = [
            {"start": 1.0, "end": 1.0, "text": "Câu không có thời lượng."},
            {"start": 2.0, "end": 2.4, "text": "Câu có âm thanh."},
        ]

        assert [item.text for item in segments_to_utterances(segments)] == ["Câu có âm thanh."]

    def test_iter_transcribe_file_uses_vad_regions_and_offsets_timestamps(self, monkeypatch):
        class FakeModel:
            def __init__(self):
                self.calls = 0

            def transcribe(self, _audio, **options):
                self.calls += 1
                assert options["vad_filter"] is False
                assert options["condition_on_previous_text"] is False
                assert options["temperature"] == 0.0
                assert options["no_speech_threshold"] == 0.6
                assert options["hallucination_silence_threshold"] == 2.0
                return iter([FakeSegment(0.1, 0.9, f"Lượt {self.calls}.")]), None

        monkeypatch.setattr(asr, "_load_model", lambda: FakeModel())
        monkeypatch.setattr(asr, "_decode_audio", lambda _path: np.zeros(64000, dtype=np.float32))
        monkeypatch.setattr(asr, "_find_speech_regions", lambda _audio: [
            {"start": 0, "end": 16000},
            {"start": 32000, "end": 48000},
        ])
        utterances = iter_transcribe_file("unused.wav")
        result = list(utterances)
        assert [item.text for item in result] == ["Lượt 1.", "Lượt 2."]
        assert [item.start_time for item in result] == [0.1, 2.1]
        assert [item.speaker for item in result] == [None, None]
        assert [item.speaker_id for item in result] == [None, None]

    def test_low_confidence_or_non_speech_segments_are_discarded(self, monkeypatch):
        class FakeModel:
            def transcribe(self, _audio, **_options):
                return iter([
                    {
                        "start": 0.0,
                        "end": 0.8,
                        "text": "Câu nghe rõ.",
                        "no_speech_prob": 0.1,
                        "avg_logprob": -0.3,
                        "compression_ratio": 1.2,
                    },
                    {
                        "start": 0.8,
                        "end": 1.6,
                        "text": "Câu bịa do im lặng.",
                        "no_speech_prob": 0.9,
                        "avg_logprob": -0.4,
                        "compression_ratio": 1.1,
                    },
                    {
                        "start": 1.6,
                        "end": 2.4,
                        "text": "Lặp lặp lặp lặp lặp lặp.",
                        "no_speech_prob": 0.1,
                        "avg_logprob": -1.4,
                        "compression_ratio": 2.8,
                    },
                ]), None

        monkeypatch.setattr(asr, "_load_model", lambda: FakeModel())
        monkeypatch.setattr(asr, "_decode_audio", lambda _path: np.zeros(48000, dtype=np.float32))
        monkeypatch.setattr(asr, "_find_speech_regions", lambda _audio: [{"start": 0, "end": 48000}])

        result = asr.transcribe_file("unused.wav")
        assert [item.text for item in result] == ["Câu nghe rõ."]

    def test_implausible_zero_duration_word_alignment_is_discarded(self):
        segment = {
            "start": 2.0,
            "end": 2.1,
            "text": "Thiếu sóng tính toán cơ thể truyền thông tới Triều Tiên.",
            "no_speech_prob": 0.0,
            "avg_logprob": -0.5,
            "compression_ratio": 1.0,
            "words": [
                {"word": word, "start": 2.0, "end": 2.0, "probability": 0.9}
                for word in ("Thiếu", "sóng", "tính", "toán", "cơ", "thể", "Triều", "Tiên")
            ],
        }

        assert asr._is_reliable_segment(segment) is False

    def test_zero_duration_segment_is_discarded(self):
        assert asr._is_reliable_segment({
            "start": 2.0,
            "end": 2.0,
            "text": "Câu không có tiếng.",
        }) is False

    def test_short_hallucinated_word_is_discarded_but_normal_alignment_is_kept(self):
        segment = {
            "text": "Thiên.",
            "no_speech_prob": 0.0,
            "avg_logprob": -0.5,
            "compression_ratio": 1.0,
            "words": [
                {"word": "Thiên.", "start": 2.0, "end": 2.06, "probability": 0.36}
            ],
        }
        normal_segment = {
            **segment,
            "text": "Dạ vâng.",
            "words": [
                {"word": "Dạ", "start": 2.0, "end": 2.18, "probability": 0.9},
                {"word": "vâng.", "start": 2.18, "end": 2.4, "probability": 0.9},
            ],
        }

        assert asr._is_reliable_segment(segment) is False
        assert asr._is_reliable_segment(normal_segment) is True

    def test_stream_warns_when_segments_are_filtered(self, monkeypatch):
        items = list(asr.segments_to_utterances([
            {"start": 0.0, "end": 1.0, "text": "Câu nghe rõ."}
        ]))

        def fake_regions(_path, filtered_segment_counts):
            filtered_segment_counts.append(2)
            yield items, np.zeros(16000, dtype=np.float32), 0

        monkeypatch.setattr(asr, "_iter_transcribe_regions", fake_regions)
        events = list(asr.iter_transcribe_events(b"audio bytes"))
        warnings = [event for event in events if event["type"] == "warning"]
        assert len(warnings) == 1
        assert "lược bỏ 2 đoạn" in warnings[0]["detail"]

    def test_transcribe_file_attaches_diarized_identity_to_all_segments(self, monkeypatch):
        from clinguard.asr import speaker_diarization

        monkeypatch.setattr(asr, "_load_model", lambda: object())
        monkeypatch.setattr(asr, "_decode_audio", lambda _path: np.zeros(48000, dtype=np.float32))
        monkeypatch.setattr(asr, "_find_speech_regions", lambda _audio: [
            {"start": 0, "end": 16000},
            {"start": 16000, "end": 32000},
            {"start": 32000, "end": 48000},
        ])

        class FakeModel:
            def transcribe(self, _audio, **_options):
                return iter([FakeSegment(0.0, 0.8, "Câu.")]), None

        monkeypatch.setattr(asr, "_load_model", lambda: FakeModel())
        monkeypatch.setattr(
            speaker_diarization,
            "diarize_regions",
            lambda _regions: ["SPEAKER_00", "SPEAKER_01", "SPEAKER_00"],
        )
        monkeypatch.setattr(
            asr,
            "settings",
            dataclasses.replace(asr.settings, asr_speaker_model_path="speaker.onnx"),
        )

        result = asr.transcribe_file("unused.wav")
        assert [item.speaker_id for item in result] == [
            "SPEAKER_00",
            "SPEAKER_01",
            "SPEAKER_00",
        ]
        assert all(item.speaker is None for item in result)

    def test_no_vad_regions_returns_empty_transcript(self, monkeypatch):
        monkeypatch.setattr(asr, "_load_model", lambda: object())
        monkeypatch.setattr(asr, "_decode_audio", lambda _path: np.zeros(32000, dtype=np.float32))
        monkeypatch.setattr(asr, "_find_speech_regions", lambda _audio: [])

        assert asr.transcribe_file("silence.wav") == []


class TestTranscribeModes:
    def test_mock_mode_does_not_return_a_canned_dialogue(self, monkeypatch):
        monkeypatch.setattr(asr, "settings", dataclasses.replace(asr.settings, asr_mode="mock"))
        with pytest.raises(ASRError, match="chỉ hỗ trợ 'local'"):
            transcribe_wav_bytes(b"RIFF....WAVE")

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
            return list(segments_to_utterances([{"start": 0, "end": 1, "text": "xin chào"}]))

        monkeypatch.setattr(asr, "transcribe_file", fake_transcribe)
        result = transcribe_wav_bytes(b"RIFF-test-bytes")
        assert result[0].text == "xin chào"
        assert seen["payload"] == b"RIFF-test-bytes"
        import os

        assert not os.path.exists(seen["path"])  # temp file removed


def test_optional_general_vocabulary_prompt_reaches_asr(monkeypatch):
    monkeypatch.setattr(asr, "settings", dataclasses.replace(asr.settings,
        asr_initial_prompt="Penicillin, Warfarin, creatinin."))
    captured = {}

    class Model:
        def transcribe(self, _audio, **options):
            captured.update(options)
            return iter(()), None

    monkeypatch.setattr(asr, "_load_model", lambda: Model())
    monkeypatch.setattr(asr, "_decode_audio", lambda _path: np.ones(16000, dtype=np.float32))
    monkeypatch.setattr(asr, "_find_speech_regions", lambda _audio: [{"start": 0, "end": 16000}])
    assert asr.transcribe_file("unused.wav") == []
    assert captured["initial_prompt"] == "Penicillin, Warfarin, creatinin."


def test_decode_audio_accepts_a_wav_file(tmp_path):
    wav_path = tmp_path / "short.wav"
    with wave.open(str(wav_path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(b"\x00\x00" * 16000)

    audio = asr._decode_audio(str(wav_path))

    assert audio.shape == (16000,)
    assert audio.dtype == np.float32
    assert np.isfinite(audio).all()
