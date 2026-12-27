"""Dataset split integrity and benchmark failure accounting."""
import json
from pathlib import Path

import pytest

from scripts.benchmark_role_classifier import evaluate, load_rows
from scripts.generate_role_dataset import generate

ROOT = Path(__file__).resolve().parents[1]


def test_dataset_groups_are_disjoint_balanced_and_reproducible(tmp_path):
    expected = generate(tmp_path)
    assert {key: len(value) for key, value in expected.items()} == {"train": 168, "val": 36, "test": 36}
    seen = set()
    for split, rows in expected.items():
        stored = load_rows(ROOT / "data/role_classifier" / f"{split}.jsonl")
        assert stored == rows
        groups = {row["group_id"] for row in rows}
        assert not groups & seen
        seen |= groups
        assert len({row["specialty"] for row in rows}) == 12
        assert sum(row["mapping"]["SPEAKER_00"] == "BS" for row in rows) == len(rows) // 2
        for row in rows:
            identities = [u["speaker"] for u in row["utterances"]]
            assert any(a == b for a, b in zip(identities, identities[1:]))
    assert len(seen) == 120


def test_raw_invalid_outputs_count_as_wrong():
    rows = load_rows(ROOT / "data/role_classifier/test.jsonl")[:2]
    metrics, details = evaluate(rows, lambda us: "{}", "invalid", warmup=0)
    assert metrics["accuracy"] == metrics["macro_f1"] == metrics["json_valid_rate"] == 0
    assert metrics["average_latency_ms"] >= 0
    assert all(d["error"] == "InvalidMapping" for d in details)


def test_request_errors_count_once_per_dialogue():
    rows = load_rows(ROOT / "data/role_classifier/test.jsonl")[:2]
    calls = []
    def broken(us):
        calls.append(us)
        raise TimeoutError()
    metrics, details = evaluate(rows, broken, "offline", warmup=0)
    assert len(calls) == metrics["request_errors"] == 2
    assert metrics["accuracy"] == metrics["json_valid_rate"] == 0


def test_perfect_and_reversed_predictions_have_expected_metrics():
    rows = load_rows(ROOT / "data/role_classifier/test.jsonl")[:1]
    metrics, _ = evaluate(rows, lambda us: json.dumps(rows[0]["mapping"]), "perfect", warmup=0)
    assert metrics["accuracy"] == metrics["macro_f1"] == metrics["json_valid_rate"] == 1
    swapped = {s: "BN" if r == "BS" else "BS" for s, r in rows[0]["mapping"].items()}
    metrics, _ = evaluate(rows, lambda us: json.dumps(swapped), "wrong", warmup=0)
    assert metrics["accuracy"] == metrics["macro_f1"] == 0
    assert metrics["json_valid_rate"] == 1
