import numpy as np

from clinguard.asr.speaker_diarization import _cluster_embeddings


def test_cluster_embeddings_only_returns_two_distinct_voice_groups():
    embeddings = [
        np.array([1.0, 0.0]),
        np.array([0.98, 0.2]),
        np.array([0.0, 1.0]),
        np.array([0.2, 0.98]),
    ]

    labels = _cluster_embeddings(embeddings)

    assert labels is not None
    assert labels[0] == labels[1]
    assert labels[2] == labels[3]
    assert labels[0] != labels[2]


def test_cluster_embeddings_does_not_force_split_for_one_voice():
    embeddings = [
        np.array([1.0, 0.0]),
        np.array([0.99, 0.1]),
        np.array([0.98, 0.2]),
    ]

    assert _cluster_embeddings(embeddings) is None
