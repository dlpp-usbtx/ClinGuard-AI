import numpy as np

from clinguard.asr import transcriber as asr
from clinguard.core.schemas import Utterance
from clinguard.asr.speaker_roles import attach_role_suggestions, suggest_roles


def utterance(id, text, speaker_id=None, speaker=None):
    return Utterance(utterance_id=id, text=text, start_time=0, end_time=1,
                     speaker_id=speaker_id, speaker=speaker)


def test_suggestions_remain_unconfirmed_and_can_abstain():
    items = [
        utterance("1", "Anh có đang uống thuốc gì không?"),
        utterance("2", "Tôi bị đau đầu từ hôm qua."),
        utterance("3", "Vâng ạ."),
    ]
    attach_role_suggestions(items)
    assert [u.speaker_suggestion for u in items] == ["BS", "BN", None]
    assert all(u.speaker is None for u in items)


def test_voice_group_combines_evidence_without_forcing_two_roles():
    items = [
        utterance("1", "Anh có đang uống thuốc gì không?", "SPEAKER_00"),
        utterance("2", "Vâng ạ.", "SPEAKER_00"),
        utterance("3", "Tôi bị đau đầu từ hôm qua.", "SPEAKER_01"),
    ]
    assert suggest_roles(items) == {"1": "BS", "2": "BS", "3": "BN"}
    items[2].speaker = "BS"
    attach_role_suggestions(items)
    assert items[2].speaker == "BS"
    assert items[2].speaker_suggestion is None


def test_word_boundaries_preserve_timestamps_and_ids():
    words = [
        {"word": " Bác", "start": 0, "end": .3},
        {"word": " đau?", "start": .3, "end": .9},
        {"word": " Tôi", "start": 1.2, "end": 1.5},
        {"word": " mệt.", "start": 1.5, "end": 2.1},
    ]
    result = list(asr.segments_to_utterances(
        [{"start": 0, "end": 2.1, "text": "Bác đau? Tôi mệt.", "words": words}],
        offset_seconds=3, first_index=4
    ))
    assert [(u.utterance_id, u.text) for u in result] == [
        ("utt_05", "Bác đau?"), ("utt_06", "Tôi mệt.")
    ]
    assert [(u.start_time, u.end_time) for u in result] == [(3, 3.9), (4.2, 5.1)]


def test_missing_diarization_does_not_drop_transcript(monkeypatch):
    import dataclasses
    from clinguard.asr import speaker_diarization

    items = [utterance("1", "Tôi bị đau đầu từ hôm qua.")]
    monkeypatch.setattr(asr, "settings", dataclasses.replace(
        asr.settings, asr_mode="local", asr_speaker_model_path="missing.onnx"))
    monkeypatch.setattr(asr, "_iter_transcribe_regions",
                        lambda _, _filtered_segment_counts=None: iter([
                            (items, np.zeros(16000, dtype=np.float32), 0)
                        ]))
    def fail(_):
        raise FileNotFoundError("missing")
    monkeypatch.setattr(speaker_diarization, "diarize_regions", fail)
    events = list(asr.iter_transcribe_events(b"test"))
    assert [event["type"] for event in events] == ["utterance", "warning", "complete"]
