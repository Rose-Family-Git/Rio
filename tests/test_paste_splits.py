# test_paste_splits.py — a pasted list, read the same way as the web app.

"""Python and TypeScript share tests/fixtures/paste_splits.json.
A paste is not saved here. 1:75 is still not a time.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.time_parse import TimeError, read_paste


def test_fixture_parity() -> None:
    """The shared fixture is the contract the TypeScript twin reads too."""
    payload = json.loads((ROOT / "tests" / "fixtures" / "paste_splits.json").read_text(encoding="utf-8"))
    for case in payload["cases"]:
        _assert_case(case)


def _assert_case(case: dict) -> None:
    name = case["id"]
    try:
        reading = read_paste(case["input"])
    except TimeError as exc:
        if exc.reason != case["error"]["reason"] or str(exc) != case["error"]["message"]:
            raise AssertionError((name, exc.reason, str(exc), case["error"])) from exc
        return
    if "error" in case:
        raise AssertionError((name, reading))
    got = {
        "text": reading.text,
        "reason": reading.reason,
        "splits": [
            {"text": split.text, "seconds": split.seconds, "reason": split.reason}
            for split in reading.splits
        ],
    }
    if got != case["paste"]:
        raise AssertionError((name, got, case["paste"]))


if __name__ == "__main__":
    test_fixture_parity()
    print("paste splits ok")
