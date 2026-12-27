"""Package an allowlist of role source + synthetic data for Colab upload."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = ["backend/config.py", "backend/schemas.py", "backend/extractor.py", "backend/role_classifier.py",
         "scripts/benchmark_role_classifier.py", "scripts/generate_role_dataset.py",
         "data/role_classifier/train.jsonl", "data/role_classifier/val.jsonl",
         "data/role_classifier/test.jsonl", "data/role_classifier/manifest.json"]


def build():
    target = ROOT / "work/role_colab_bundle.zip"
    target.parent.mkdir(exist_ok=True)
    with ZipFile(target, "w", ZIP_DEFLATED) as archive:
        for filename in FILES:
            archive.write(ROOT / filename, filename)
    return target


if __name__ == "__main__":
    print(build())
