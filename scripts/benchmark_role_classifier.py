"""Benchmark RAW classifier outputs, without hiding failures behind fallback.

Accuracy is per speaker. Macro-F1 averages BS/BN. Invalid/error predictions are
wrong for every speaker. JSON valid rate means schema-valid mapping AFTER the
production <think>/fence cleanup. Latency includes one full generation/request;
model load and warmup excluded. Also reports whole-dialogue exact accuracy.
"""
from __future__ import annotations
import argparse
import csv
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import role_classifier as roles


def load_rows(path):
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("Empty benchmark dataset")
    for row in rows:
        roles.parse_mapping(json.dumps(row["mapping"]), sorted({u["speaker"] for u in row["utterances"]}))
    return rows


def evaluate(rows, predict, model_name: str, warmup: int = 1):
    if not rows:
        raise ValueError("Empty benchmark dataset")
    for _ in range(warmup):
        try:
            predict(rows[0]["utterances"])
        except Exception:
            pass
    gold, predicted, latencies, details = [], [], [], []
    valid = exact = errors = 0
    for row in rows:
        started = time.perf_counter()
        mapping, error, raw = {}, None, None
        try:
            raw = predict(row["utterances"])
        except Exception as exc:
            error = type(exc).__name__
            errors += 1
        elapsed = (time.perf_counter() - started) * 1000
        latencies.append(elapsed)
        if error is None:
            try:
                mapping = roles.parse_mapping(raw, sorted(row["mapping"]))
                valid += 1
            except (ValueError, TypeError):
                error = "InvalidMapping"
        exact += int(mapping == row["mapping"])
        for speaker, expected in sorted(row["mapping"].items()):
            gold.append(expected)
            predicted.append(mapping.get(speaker, "INVALID"))
        details.append({"id": row["id"], "raw": raw, "prediction": mapping,
                        "expected": row["mapping"], "error": error, "latency_ms": elapsed})
    f1 = []
    for label in ("BS", "BN"):
        tp = sum(g == label and p == label for g, p in zip(gold, predicted))
        fp = sum(g != label and p == label for g, p in zip(gold, predicted))
        fn = sum(g == label and p != label for g, p in zip(gold, predicted))
        f1.append(2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0)
    metrics = {"model": model_name, "conversations": len(rows),
               "accuracy": sum(g == p for g, p in zip(gold, predicted)) / len(gold),
               "macro_f1": sum(f1) / 2, "json_valid_rate": valid / len(rows),
               "average_latency_ms": sum(latencies) / len(latencies),
               "exact_mapping_accuracy": exact / len(rows), "request_errors": errors}
    return metrics, details


def write_results(results, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(results[0]["metrics"]))
        writer.writeheader()
        writer.writerows(result["metrics"] for result in results)
    path.with_suffix(".json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/role_classifier/test.jsonl")
    parser.add_argument("--model", action="append", help="Repeat to compare models hosted at the same endpoint")
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--heuristic", action="store_true")
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--output", type=Path, default=ROOT / "data/role_classifier/benchmark")
    args = parser.parse_args()
    rows, results = load_rows(args.data), []
    if args.base_url:
        roles.settings = replace(roles.settings, role_llm_base_url=args.base_url)
    for model in (["heuristic"] if args.heuristic else args.model or [roles.settings.role_llm_model or roles.settings.llm_model]):
        roles.settings = replace(roles.settings, role_llm_model=model)
        predict = (lambda us: json.dumps(roles.heuristic_mapping(us))) if args.heuristic else roles.request_role_llm
        metrics, details = evaluate(rows, predict, model, max(0, args.warmup))
        results.append({"metrics": metrics, "predictions": details})
        print(json.dumps(metrics, ensure_ascii=False))
    write_results(results, args.output)


if __name__ == "__main__":
    main()
