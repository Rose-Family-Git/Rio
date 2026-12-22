# test_classifier_golden_fixtures.py — CLASS-00 golden fixtures for the auto-lap merge.

"""Schema, synthetic labels, and baseline classify() checks that pass on
main before CLASS-01. The expected-contract check is skipped until
engines.normalize defines AUTOLAP_GAPS_VERSION.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.classify import classify
from engines import normalize

FIXTURES = ROOT / "tests" / "fixtures" / "classifier_golden"
GAP_IDS = tuple(f"G{n}" for n in range(1, 10))
STRUCTURED_IDS = (
    "manual-5x1000-rest",
    "km-reps-positive-rest-s",
    "rest-lap-between-km",
    "progression-4x1000",
    "fartlek-km-6-00-4-50",
    "tempo-2easy-4tempo-1cooldown",
    "float-cruise-1000-200",
    "easy-6km-strides-manual",
    "G8",
)
OUTCOME_FIELDS = ("merged", "family", "auto_laps_merged", "confidence")
BASELINE_FIELDS = OUTCOME_FIELDS + ("reason_codes",)


def _load(name: str) -> dict:
    path = FIXTURES / name
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise AssertionError(name)
    return payload


def _file_cases(name: str) -> list[dict]:
    payload = _load(name)
    if payload.get("synthetic") is not True or payload.get("label") != "synthetic":
        raise AssertionError(name)
    cases = payload.get("cases")
    if not isinstance(cases, list) or not cases:
        raise AssertionError(name)
    return cases


def _all_cases() -> list[dict]:
    rows: list[dict] = []
    for name in ("autolap_gaps.json", "structured_keep.json"):
        rows.extend(_file_cases(name))
    return rows


def _unique_cases() -> list[dict]:
    found: dict[str, dict] = {}
    for case in _all_cases():
        case_id = case["id"]
        previous = found.get(case_id)
        if previous is None:
            found[case_id] = case
            continue
        if case_id != "G8":
            raise AssertionError(("duplicate id", case_id))
        for key in ("inputs", "expected", "baseline_on_main", "athlete", "on"):
            if previous.get(key) != case.get(key):
                raise AssertionError(("G8 copies differ", key))
    return list(found.values())


def _observed(case: dict) -> dict:
    result = classify(case["inputs"], case["athlete"], case["on"])
    codes = list(result.get("reason_codes") or [])
    merged = "auto_laps_merged" in codes
    return {
        "merged": merged,
        "family": result["family"],
        "auto_laps_merged": merged,
        "confidence": result["confidence"],
        "reason_codes": codes,
        "raw": result,
    }


def test_manifest_and_files_load_with_required_schema() -> None:
    manifest = _load("manifest.json")
    if manifest.get("synthetic") is not True or manifest.get("label") != "synthetic":
        raise AssertionError(manifest)
    if manifest.get("spec_id") != "CLASS-00":
        raise AssertionError(manifest)
    if manifest.get("files") != ["autolap_gaps.json", "structured_keep.json"]:
        raise AssertionError(manifest.get("files"))
    required = manifest.get("required_case_fields")
    if required != [
        "id",
        "spec",
        "description",
        "athlete",
        "on",
        "inputs",
        "expected",
        "synthetic",
        "label",
    ]:
        raise AssertionError(required)

    gap_ids = [case["id"] for case in _file_cases("autolap_gaps.json")]
    structured_ids = [case["id"] for case in _file_cases("structured_keep.json")]
    if gap_ids != list(GAP_IDS):
        raise AssertionError(gap_ids)
    if structured_ids != list(STRUCTURED_IDS):
        raise AssertionError(structured_ids)
    if len(gap_ids) != len(set(gap_ids)) or len(structured_ids) != len(set(structured_ids)):
        raise AssertionError((gap_ids, structured_ids))

    cases = _unique_cases()
    ids = [case["id"] for case in cases]
    if ids != manifest.get("case_ids"):
        raise AssertionError((ids, manifest.get("case_ids")))
    if len(ids) != len(set(ids)):
        raise AssertionError(ids)
    missing_gaps = [gap_id for gap_id in GAP_IDS if gap_id not in ids]
    if missing_gaps:
        raise AssertionError(missing_gaps)

    for case in _all_cases():
        missing = [field for field in required if field not in case]
        if missing:
            raise AssertionError((case.get("id"), missing))
        if "baseline_on_main" not in case:
            raise AssertionError(case.get("id"))
        if case["synthetic"] is not True or case["label"] != "synthetic":
            raise AssertionError(case["id"])
        if case["spec"] != "CLASS-00":
            raise AssertionError(case["id"])
        if not str(case["description"]).strip():
            raise AssertionError(case["id"])
        if not isinstance(case["athlete"], dict) or case["athlete"].get("profile_mark") != "2:10.0":
            raise AssertionError(case["id"])
        if case["athlete"].get("easy_pace") != "6:00/km":
            raise AssertionError(case["id"])
        if not isinstance(case["inputs"], dict) or not isinstance(case["inputs"].get("laps"), list):
            raise AssertionError(case["id"])
        if not isinstance(case["expected"], dict) or not isinstance(case["baseline_on_main"], dict):
            raise AssertionError(case["id"])
        for field in OUTCOME_FIELDS:
            if field not in case["expected"] or field not in case["baseline_on_main"]:
                raise AssertionError((case["id"], field))
        for lap in case["inputs"]["laps"]:
            if not isinstance(lap, dict):
                raise AssertionError(case["id"])
            if "role" not in lap or "distance_m" not in lap or "seconds" not in lap:
                raise AssertionError((case["id"], lap))

    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    if "synthetic" not in readme or "G1" not in readme or "G9" not in readme:
        raise AssertionError("README must say the cases are synthetic and name G1–G9")
    if "AUTOLAP_GAPS_VERSION" not in readme:
        raise AssertionError("README must name the CLASS-01 contract marker")


def test_classify_matches_baseline_on_main() -> None:
    for case in _unique_cases():
        observed = _observed(case)
        baseline = case["baseline_on_main"]
        got = {field: observed[field] for field in BASELINE_FIELDS}
        want = {field: baseline[field] for field in BASELINE_FIELDS}
        if got != want:
            raise AssertionError((case["id"], got, want))
        raw = observed["raw"]
        if "score" in raw or "probability" in raw or "readiness" in raw:
            raise AssertionError(raw)


def test_expected_contract_when_autolap_gaps_land() -> None:
    if not hasattr(normalize, "AUTOLAP_GAPS_VERSION"):
        pytest.skip("CLASS-01 marker AUTOLAP_GAPS_VERSION is absent")
    for case in _unique_cases():
        observed = _observed(case)
        expected = case["expected"]
        got = {field: observed[field] for field in OUTCOME_FIELDS}
        want = {field: expected[field] for field in OUTCOME_FIELDS}
        if got != want:
            raise AssertionError((case["id"], got, want))
