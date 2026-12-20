# test_classify_shares.py — an_600 at the anaerobic share is not aerobic power.

"""PA4b. The callers classify on the session date.

A 600 at the anaerobic share of the reference 800 is not aerobic power.
The same distance at the aerobic-power share still is. The numbers come
from rio/v0.3/pace.yml. This file does not copy them.
"""

from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.fixture_routes import classify_session, present_session
from db.load import parse_fixture
from engines.classify import classify
from engines.ledger import Ledger
from engines.normalize import normalize
from engines.pace import family_fraction, reference_800
from engines.pace_config import get_pace_config

ON = date(2026, 10, 16)
SHARES = ROOT / "tests" / "fixtures" / "shares" / "an_600.yml"
_CLOSE = Decimal("0.01")


def _share_seconds(reference: Decimal, share: Decimal, meters: int) -> Decimal:
    return reference * share * Decimal(meters) / Decimal(800)


def test_an_600_at_real_shares_is_not_aerobic_power() -> None:
    """3 x 600 at the anaerobic share is not aerobic power.

    The ledger and the fixture page classify that file on the session
    date. A 600 at the aerobic-power share keeps the aerobic-power label.
    """
    payload = parse_fixture(SHARES.read_text(encoding="utf-8"))
    goal = Ledger().goal
    reference = reference_800(goal, ON)
    pace = get_pace_config()
    laps = normalize(payload)["laps"]
    if len(laps) != 3 or laps[0]["distance_m"] != 600 or laps[0]["rest_s"] != 180:
        raise AssertionError(laps)
    expected = _share_seconds(reference["seconds"], pace.multipliers["an"], 600)
    got = Decimal(str(laps[0]["seconds"]))
    if abs(got - expected) > _CLOSE:
        raise AssertionError((got, expected))

    result = classify(payload, goal, ON)
    if result["family"] == "aerobic_power":
        raise AssertionError(result)
    if result["family"] != "anaerobic_capacity" or result["family"] != payload["expected_family"]:
        raise AssertionError(result)
    if result["reason_codes"] != ["work_500_600m", "pace_band_anaerobic"]:
        raise AssertionError(result)
    if result["ontology_version"] != "rio/v0.3":
        raise AssertionError(result)
    for banned in ("score", "probability", "readiness"):
        if banned in result:
            raise AssertionError(result)

    entry = Ledger().record_fixture(SHARES, ON)
    if entry["capacity"] == "aerobic_power":
        raise AssertionError(entry)
    if entry["date"] != ON.isoformat():
        raise AssertionError(entry)
    if "pace_line_aerobic_power" in entry["reason_codes"]:
        raise AssertionError(entry)

    shown = present_session(payload, "miles", "FIXTURE", on=ON)
    if shown["family"] == "aerobic_power":
        raise AssertionError(shown)
    routed = classify_session(payload, on=ON)
    if routed["family"] == "aerobic_power":
        raise AssertionError(routed)

    ap_share = family_fraction("ap", reference["seconds"])
    ap_seconds = _share_seconds(reference["seconds"], ap_share, 600)
    ap_payload = {
        "source": "fixture",
        "laps": 3,
        "distance_m": 600,
        "seconds": float(ap_seconds),
        "rest_s": 75,
    }
    labeled = classify(ap_payload, goal, ON)
    if labeled["family"] != "aerobic_power":
        raise AssertionError(labeled)
    if "pace_line_aerobic_power" not in labeled["reason_codes"]:
        raise AssertionError(labeled)
    if "pace_strong_slower_than_reference_800" not in labeled["reason_codes"]:
        raise AssertionError(labeled)


def test_fixture_files_match_their_expected_family() -> None:
    """Each practice fixture, including the share file, matches its label."""
    paths = sorted((ROOT / "tests" / "fixtures").glob("*.yml"))
    paths.extend(sorted((ROOT / "tests" / "fixtures" / "shares").glob("*.yml")))
    if not any(path.name == "an_600.yml" for path in paths):
        raise AssertionError("an_600 fixture is missing")
    for path in paths:
        payload = parse_fixture(path.read_text(encoding="utf-8"))
        result = classify(payload)
        expected = str(payload.get("expected_family") or "").strip()
        if expected and result["family"] != expected:
            raise AssertionError((path.name, result["family"], expected))
