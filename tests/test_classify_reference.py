# test_classify_reference.py — the reference 800 and the shared bands.

"""PA4a. classify() reads reference_800(), not the goal file.

A runner whose 800 is 5% or more off a goal still gets race-pace labels
for work at that reference. The fallback easy pace, the easy band times
the reference, classifies as easy.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from db.load import parse_fixture
from engines.classify import classify
from engines.pace import parse_mark, reference_800
from engines.pace_config import get_pace_config

ON = date(2026, 8, 1)
BANNED = ("score", "probability", "readiness", "readiness_score")
CODE_SUFFIX = "goal" + ".md"


def _session(laps: int, meters: float, seconds: float, rest: float) -> dict:
    return {
        "laps": laps,
        "distance_m": meters,
        "seconds": seconds,
        "rest_s": rest,
    }


def _seconds(mark: Decimal, meters: int) -> float:
    """Meters at the race band of this reference 800."""
    race = get_pace_config().bands["race"]
    return float(Decimal(meters) * mark / Decimal(800) * race)


def _family(payload: dict, athlete: object, on: date = ON) -> str:
    result = classify(payload, athlete, on)
    _no_score(result)
    if result["ontology_version"] != "rio/v0.3":
        raise AssertionError(result["ontology_version"])
    if result["confidence"] not in ("high", "medium", "unsure"):
        raise AssertionError(result["confidence"])
    return result["family"]


def _no_score(result: dict) -> None:
    for key in BANNED:
        if key in result:
            raise AssertionError(key)


def test_profile_mark_when_the_window_is_empty() -> None:
    athlete = {"profile_mark": "2:02.90", "goal_mark": "1:55.0", "target_time": "1:55.00"}
    found = reference_800(athlete, ON)
    if found["seconds"] != Decimal("122.90"):
        raise AssertionError(found)
    if found["effort_on"] is not None:
        raise AssertionError(found["effort_on"])
    if found["reason_codes"] != ["pace_anchor_profile_mark"]:
        raise AssertionError(found["reason_codes"])
    if found["ontology_version"] != "rio/v0.3":
        raise AssertionError(found["ontology_version"])
    _no_score(found)
    again = reference_800(athlete, ON)
    if again != found:
        raise AssertionError("the same athlete and date did not match")


def test_fastest_rio_800_in_the_window_beats_the_profile_and_a_tie_keeps_the_later_day() -> None:
    window = int(get_pace_config().anchor["window_days"])
    first = ON - timedelta(days=window - 1)
    outside = ON - timedelta(days=window)
    athlete = {
        "profile_mark": "2:00.0",
        "efforts": [
            {"on": outside, "seconds": 100, "distance_m": 800, "source": "rio", "kind": "time_trial"},
            {"on": first, "mark": "2:05.0", "distance_m": 800, "source": "rio_record", "kind": "time_trial"},
            {"on": ON - timedelta(days=3), "seconds": 125, "distance_m": 800, "source": "manual", "kind": "time_trial"},
            {"on": ON, "seconds": 140, "distance_m": 800, "source": "activity_manual_run", "kind": "time_trial"},
            {"on": ON - timedelta(days=1), "seconds": 110, "distance_m": 5000, "source": "rio", "kind": "time_trial"},
        ],
    }
    found = reference_800(athlete, ON)
    if found["seconds"] != Decimal(125):
        raise AssertionError(found)
    if found["effort_on"] != ON - timedelta(days=3):
        raise AssertionError(found["effort_on"])
    if found["reason_codes"] != ["pace_anchor_rio_800"]:
        raise AssertionError(found["reason_codes"])
    if "pace_anchor_rio_800" not in get_pace_config().reason_codes:
        raise AssertionError("the anchor code is not in the pace file")


def test_strava_does_not_set_the_reference_until_the_runner_confirms_it() -> None:
    slower = {
        "profile_mark": "2:10.0",
        "efforts": [
            {"on": ON, "seconds": 121, "distance_m": 800, "source": "rio", "kind": "time_trial"},
            {"on": ON, "seconds": 110, "distance_m": 800, "source": "strava", "kind": "strava"},
        ],
    }
    found = reference_800(slower, ON)
    if found["seconds"] != Decimal(121):
        raise AssertionError(found)
    if found["reason_codes"] != ["pace_anchor_rio_800", "pace_strava_excluded"]:
        raise AssertionError(found["reason_codes"])
    quiet = {
        "profile_mark": "2:10.0",
        "efforts": [
            {"on": ON, "seconds": 121, "distance_m": 800, "source": "rio", "kind": "time_trial"},
            {"on": ON, "seconds": 130, "distance_m": 800, "source": "strava_derived", "kind": "strava"},
        ],
    }
    if reference_800(quiet, ON)["reason_codes"] != ["pace_anchor_rio_800"]:
        raise AssertionError(reference_800(quiet, ON))
    confirmed = {
        "profile_mark": "2:10.0",
        "efforts": [
            {
                "date": ON.isoformat(),
                "seconds": 118,
                "distance_m": 800,
                "source": "strava",
                "kind": "strava",
                "confirmed": True,
            }
        ],
    }
    held = reference_800(confirmed, ON)
    if held["seconds"] != Decimal(118) or held["reason_codes"] != ["pace_anchor_rio_800"]:
        raise AssertionError(held)
    only_strava = {
        "current_mark": "2:08.0",
        "efforts": [
            {"on": ON, "time": "1:50.0", "distance_m": 800, "source": "strava", "kind": "strava"},
        ],
    }
    left = reference_800(only_strava, ON)
    if left["seconds"] != parse_mark("2:08.0"):
        raise AssertionError(left)
    if left["reason_codes"] != ["pace_anchor_profile_mark", "pace_strava_excluded"]:
        raise AssertionError(left["reason_codes"])


def test_a_faster_race_and_a_faster_typed_rep_are_not_the_reference() -> None:
    """Race re-anchoring is off. A typed rep is not proof. The time trial is."""
    athlete = {
        "profile_mark": "2:10.0",
        "efforts": [
            {"on": ON, "seconds": 120, "meters": 800, "source": "rio", "kind": "race"},
            {"on": ON, "seconds": 115, "meters": 800, "source": "rio", "kind": "typed_rep"},
            {"on": ON - timedelta(days=2), "seconds": 130, "meters": 800, "source": "runner_confirmed", "kind": "time_trial"},
        ],
    }
    found = reference_800(athlete, ON)
    if found["seconds"] != Decimal(130) or found["effort_on"] != ON - timedelta(days=2):
        raise AssertionError(found)
    if found["reason_codes"] != [
        "pace_anchor_rio_800",
        "progress_typed_rep_excluded",
        "progress_race_reanchor_off",
    ]:
        raise AssertionError(found["reason_codes"])


def test_support_and_a_longer_run_do_not_supply_the_anchor() -> None:
    athlete = {
        "profile_mark": "2:04.0",
        "marks": [
            {"on": ON, "seconds": 100, "distance_m": 800, "source": "rio", "kind": "time_trial", "domain": "support"},
            {"on": ON, "seconds": 101, "distance_m": 800, "source": "rio", "kind": "support"},
            {"on": ON, "seconds": 102, "distance_m": 800, "support": True, "source": "rio", "kind": "time_trial"},
        ],
    }
    found = reference_800(athlete, ON)
    if found["seconds"] != parse_mark("2:04.0"):
        raise AssertionError(found)
    if found["reason_codes"] != ["pace_anchor_profile_mark"]:
        raise AssertionError(found["reason_codes"])


def test_a_runner_five_percent_off_any_goal_keeps_race_pace_labels() -> None:
    """Work at the reference is race pace. Work at a goal 6% or more away is not."""
    goals = ("1:48.0", "1:55.0", "2:05.0", "2:16.0")
    factors = (
        Decimal(105) / Decimal(100),
        Decimal(108) / Decimal(100),
        Decimal(94) / Decimal(100),
        Decimal(9) / Decimal(10),
    )
    for goal in goals:
        goal_s = parse_mark(goal)
        for factor in factors:
            ref = goal_s * factor
            if ref < 90 or ref > 250:
                raise AssertionError((goal, factor, ref))
            gap = abs(ref - goal_s) / goal_s
            if gap < Decimal("0.05"):
                raise AssertionError((goal, factor, gap))
            athlete = {
                "profile_mark": ref,
                "goal_mark": goal,
                "target_time": goal,
            }
            found = reference_800(athlete, ON)
            if found["seconds"] != ref:
                raise AssertionError((goal, factor, found))
            if _family(_session(6, 250, _seconds(ref, 250), 180), athlete) != "race_readiness":
                raise AssertionError((goal, factor, "race readiness"))
            if _family(_session(6, 400, _seconds(ref, 400), 90), athlete) != "speed_endurance":
                raise AssertionError((goal, factor, "speed endurance"))
            if _family(_session(1, 800, _seconds(ref, 800), 0), athlete) != "race_readiness":
                raise AssertionError((goal, factor, "race"))
            if gap <= Decimal("0.055"):
                continue
            goal_reps = _session(6, 400, _seconds(goal_s, 400), 90)
            labeled = _family(goal_reps, athlete)
            if labeled == "speed_endurance":
                raise AssertionError((goal, factor, labeled))


def test_the_fallback_easy_pace_classifies_as_easy() -> None:
    """No saved easy pace. The easy band times the reference is easy."""
    athlete = {"profile_mark": "2:00.0"}
    ref = reference_800(athlete, ON)["seconds"]
    cutoff = get_pace_config().easy_cutoff
    if cutoff != get_pace_config().bands["easy"] or cutoff != get_pace_config().multipliers["aer"]:
        raise AssertionError(cutoff)
    if "pace_easy_cutoff_1_55" not in get_pace_config().reason_codes:
        raise AssertionError("the easy cutoff code is not in the pace file")

    def at(ratio: Decimal) -> dict:
        seconds = float(Decimal(5000) * ref / Decimal(800) * ratio)
        return classify(_session(1, 5000, seconds, 0), athlete, ON)

    easy = at(cutoff)
    if easy["family"] != "aerobic":
        raise AssertionError(easy)
    if easy["reason_codes"] != ["continuous_easy", "pace_easy_cutoff_1_55"]:
        raise AssertionError(easy["reason_codes"])
    between = at(Decimal("1.70"))
    if between["family"] != "aerobic" or "talkable" in between["reason_codes"]:
        raise AssertionError(between)
    if "pace_easy_cutoff_1_55" not in between["reason_codes"]:
        raise AssertionError(between)
    talkable = at(Decimal("1.90"))
    if talkable["family"] != "aerobic" or talkable["reason_codes"] != ["continuous_easy", "talkable"]:
        raise AssertionError(talkable)
    faster = at(cutoff * Decimal("0.99"))
    if faster["family"] == "aerobic":
        raise AssertionError(faster)
    _no_score(easy)


def test_the_paper_profile_is_the_reference_when_no_athlete_is_passed() -> None:
    """2:02.90 is more than 5% off the paper target 1:55.00."""
    profile = classify(_session(4, 400, 61.45, 90))
    target = classify(_session(4, 400, 57.5, 90))
    if profile["family"] != "speed_endurance":
        raise AssertionError(profile)
    if "pace_near_reference_800" not in profile["reason_codes"]:
        raise AssertionError(profile)
    if target["family"] == "speed_endurance":
        raise AssertionError(target)
    folder = ROOT / "tests" / "fixtures"
    for path in sorted(folder.glob("*.yml")):
        payload = parse_fixture(path.read_text(encoding="utf-8"))
        result = classify(payload)
        if result["family"] != payload["expected_family"]:
            raise AssertionError((path.name, result))
        if result["ontology_version"] != "rio/v0.3":
            raise AssertionError(result)


def test_no_code_reads_goal_md() -> None:
    offenders = []
    skip = {"node_modules", ".git", "__pycache__", ".next"}
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if skip.intersection(path.parts):
            continue
        if path.suffix not in {".py", ".ts", ".tsx", ".js"}:
            continue
        if path.name == "test_classify_reference.py":
            continue
        text = path.read_text(encoding="utf-8")
        if CODE_SUFFIX in text:
            offenders.append(path.relative_to(ROOT).as_posix())
    if offenders:
        raise AssertionError(offenders)
    real = Path.read_text

    def guarded(self: Path, *args, **kwargs):
        if self.name == CODE_SUFFIX:
            raise AssertionError(self)
        return real(self, *args, **kwargs)

    Path.read_text = guarded  # type: ignore[method-assign]
    try:
        classify(parse_fixture((ROOT / "tests" / "fixtures" / "race_800.yml").read_text(encoding="utf-8")))
        reference_800({"profile_mark": "2:00.0"}, ON)
    finally:
        Path.read_text = real  # type: ignore[method-assign]


def test_a_missing_reference_is_refused() -> None:
    try:
        reference_800({}, ON)
    except ValueError:
        return
    raise AssertionError("an empty athlete returned a reference")
