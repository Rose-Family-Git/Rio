# test_fixtures.py — print family and reason codes for tests/fixtures.

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from db.load import parse_fixture
from engines.classify import classify

FIXTURES_DIR = ROOT / "tests" / "fixtures"


def _paths() -> list[Path]:
    paths = sorted(FIXTURES_DIR.glob("*.yml"))
    shares = FIXTURES_DIR / "shares"
    if shares.is_dir():
        paths.extend(sorted(shares.glob("*.yml")))
    return paths


def classify_fixtures() -> None:
    for path in _paths():
        payload = parse_fixture(path.read_text(encoding="utf-8"))
        result = classify(payload)
        expected = str(payload.get("expected_family") or "").strip()
        print(f"{path.stem}: {result['family']} {result['reason_codes']}")
        if expected and result["family"] != expected:
            raise AssertionError((path.name, result["family"], expected))


def test_classify_fixtures() -> None:
    classify_fixtures()


if __name__ == "__main__":
    classify_fixtures()
