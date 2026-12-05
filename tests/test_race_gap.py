# test_race_gap.py — typed splits, the 3% band, and the family on each gap.

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.classify import _BAND_FAMILY
from engines.pace import race_splits
from ui.race_gap import (
    BAND,
    _FAMILY,
    race_gaps,
)

MODEL = "27.5 / 58.0 / 1:29.0 / 2:00.0"
FADE = "25.0 / 55.0 / 1:28.0 / 2:10.0"
ONE_FIFTY = "25.2 / 53.1 / 1:21.6 / 1:50.0"
_BANNED = ("score", "probability", "readiness", "readiness_score")
# The 2:00 model gaps, fast to slow: opening, the second 200, then the close.
_MODEL_FAMILIES = (
    "max_velocity",
    "race_readiness",
    "speed_endurance",
    "speed_endurance",
)


def _raises(call) -> None:
    try:
        call()
    except ValueError:
        return
    raise AssertionError("the call was accepted")


def _walk(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key in _BANNED:
                raise AssertionError(key)
            _walk(item)
    elif isinstance(value, list):
        for item in value:
            _walk(item)


def _gap(row: dict, meters: int) -> dict:
    found = [item for item in row["gaps"] if item["meters"] == meters]
    if len(found) != 1:
        raise AssertionError(meters)
    return found[0]


def test_the_family_map_is_the_continuous_run_map() -> None:
    if _FAMILY != _BAND_FAMILY:
        raise AssertionError(_FAMILY)
    if BAND != Decimal("0.03"):
        raise AssertionError(BAND)


def test_the_two_minute_model_is_on_track_in_each_family() -> None:
    """Typing the 2:00.0 line leaves every gap on that gap's family."""
    found = race_gaps("2:00.0", MODEL)
    if found["model_line"] != MODEL or found["typed_line"] != MODEL:
        raise AssertionError((found["model_line"], found["typed_line"]))
    if found["band"] != "0.03":
        raise AssertionError(found["band"])
    if found["reason_codes"] != ["pace_race_split_goal", "race_gap_typed"]:
        raise AssertionError(found["reason_codes"])
    if found["ontology_version"] != "rio/v0.3":
        raise AssertionError(found["ontology_version"])
    if found["split_meters"] != [200, 400, 600, 800]:
        raise AssertionError(found["split_meters"])
    if [item["mark"] for item in found["gaps"]] != ["on_track"] * 4:
        raise AssertionError([item["mark"] for item in found["gaps"]])
    if tuple(item["family"] for item in found["gaps"]) != _MODEL_FAMILIES:
        raise AssertionError([item["family"] for item in found["gaps"]])
    if tuple(item["model_family"] for item in found["gaps"]) != _MODEL_FAMILIES:
        raise AssertionError([item["model_family"] for item in found["gaps"]])
    clocks = [item["typed_clock"] for item in found["gaps"]]
    if clocks != ["27.5", "30.5", "31.0", "31.0"]:
        raise AssertionError(clocks)
    seconds = [item["typed_seconds"] for item in found["gaps"]]
    if seconds != [Decimal("27.5"), Decimal("30.5"), Decimal("31.0"), Decimal("31.0")]:
        raise AssertionError(seconds)
    opening = found["gaps"][0]
    if opening["from_m"] != 0 or opening["meters"] != 200:
        raise AssertionError((opening["from_m"], opening["meters"]))
    if opening["reason_codes"] != ["race_gap_on_track", "race_gap_family_max_velocity"]:
        raise AssertionError(opening["reason_codes"])
    close = found["gaps"][3]
    if close["reason_codes"] != ["race_gap_on_track", "race_gap_family_speed_endurance"]:
        raise AssertionError(close["reason_codes"])
    listed = race_gaps("2:00.0", ["27.5", "58.0", "1:29.0", "2:00.0"])
    numbered = race_gaps("2:00.0", [Decimal("27.5"), Decimal("58.0"), Decimal("89.0"), Decimal("120")])
    if listed != found or numbered != found:
        raise AssertionError("the same splits moved")
    if race_splits("2:00.0")["line"] != found["model_line"]:
        raise AssertionError("the model left race_splits")
    _walk(found)


def test_the_three_percent_line_stays_on_track() -> None:
    """28.3 and 26.7 stay on track. 28.4 is behind. 26.6 is ahead.

    Exactly 3% of the 27.5 opening, 28.325 and 26.675, stays on track.
    One thousandth past that line leaves it. The other three gaps stay
    the model, so only the opening mark moves.
    """
    held = {
        "28.3 / 58.8 / 1:29.8 / 2:00.8": "on_track",
        "26.7 / 57.2 / 1:28.2 / 1:59.2": "on_track",
        "28.4 / 58.9 / 1:29.9 / 2:00.9": "not_hitting",
        "26.6 / 57.1 / 1:28.1 / 1:59.1": "smashing",
        "28.325 / 58.825 / 1:29.825 / 2:00.825": "on_track",
        "26.675 / 57.175 / 1:28.175 / 1:59.175": "on_track",
        "28.326 / 58.826 / 1:29.826 / 2:00.826": "not_hitting",
        "26.674 / 57.174 / 1:28.174 / 1:59.174": "smashing",
    }
    for text, mark in held.items():
        found = race_gaps("2:00.0", text)
        opening = found["gaps"][0]
        if opening["mark"] != mark or opening["family"] != "max_velocity":
            raise AssertionError((text, opening["mark"], opening["family"]))
        if opening["model_family"] != "max_velocity" or opening["model_seconds"] != Decimal("27.5"):
            raise AssertionError(opening)
        rest = found["gaps"][1:]
        if [item["mark"] for item in rest] != ["on_track"] * 3:
            raise AssertionError((text, [item["mark"] for item in rest]))
        if [item["family"] for item in rest] != list(_MODEL_FAMILIES[1:]):
            raise AssertionError((text, [item["family"] for item in rest]))
    # 28.8 is the speed line, and it is more than 3% slower than 27.5.
    speed = race_gaps("2:00.0", "28.8 / 59.3 / 1:30.3 / 2:01.3")
    opening = speed["gaps"][0]
    if opening["mark"] != "not_hitting" or opening["family"] != "speed":
        raise AssertionError((opening["mark"], opening["family"]))
    if opening["model_family"] != "max_velocity":
        raise AssertionError(opening["model_family"])
    if opening["reason_codes"] != ["race_gap_behind", "race_gap_family_speed"]:
        raise AssertionError(opening["reason_codes"])
    if opening["typed_seconds"] != Decimal("28.8") or opening["typed_clock"] != "28.8":
        raise AssertionError((opening["typed_seconds"], opening["typed_clock"]))


def test_an_off_model_race_names_the_family_it_ran() -> None:
    """25.0 / 55.0 / 1:28.0 / 2:10.0 against the 2:00.0 model.

    The opening is ahead and still max velocity. The second 200 is on
    track at race pace. The third 200 is behind in anaerobic capacity.
    The last 200 is behind in the steady band.
    """
    found = race_gaps("2:00.0", FADE)
    if found["model_line"] != MODEL or found["typed_line"] != FADE:
        raise AssertionError((found["model_line"], found["typed_line"]))
    expect = (
        (200, Decimal("25.0"), "smashing", "max_velocity", "max_velocity", "race_gap_ahead"),
        (400, Decimal("30.0"), "on_track", "race_readiness", "race_readiness", "race_gap_on_track"),
        (600, Decimal("33.0"), "not_hitting", "anaerobic_capacity", "speed_endurance", "race_gap_behind"),
        (800, Decimal("42.0"), "not_hitting", "steady", "speed_endurance", "race_gap_behind"),
    )
    if len(found["gaps"]) != 4:
        raise AssertionError(found["gaps"])
    for gap, (meters, seconds, mark, family, model_family, code) in zip(found["gaps"], expect):
        if gap["meters"] != meters or gap["typed_seconds"] != seconds:
            raise AssertionError((gap["meters"], gap["typed_seconds"]))
        if gap["mark"] != mark or gap["family"] != family or gap["model_family"] != model_family:
            raise AssertionError((gap["mark"], gap["family"], gap["model_family"]))
        if gap["reason_codes"] != [code, f"race_gap_family_{family}"]:
            raise AssertionError(gap["reason_codes"])
    again = race_gaps("2:00.0", [25, 55, 88, 130])
    if again != found:
        raise AssertionError("the same race moved")
    _walk(found)


def test_a_one_fifty_goal_uses_that_race_line() -> None:
    """The 1:50.0 splits stay on track, on the families of that model."""
    found = race_gaps("1:50.0", ONE_FIFTY)
    if found["model_line"] != ONE_FIFTY or found["typed_line"] != ONE_FIFTY:
        raise AssertionError((found["model_line"], found["typed_line"]))
    if found["model_line"] != race_splits("1:50.0")["line"]:
        raise AssertionError(found["model_line"])
    if [item["mark"] for item in found["gaps"]] != ["on_track"] * 4:
        raise AssertionError([item["mark"] for item in found["gaps"]])
    if tuple(item["family"] for item in found["gaps"]) != _MODEL_FAMILIES:
        raise AssertionError([item["family"] for item in found["gaps"]])
    clocks = [item["typed_clock"] for item in found["gaps"]]
    if clocks != ["25.2", "27.9", "28.5", "28.4"]:
        raise AssertionError(clocks)


def test_strava_laps_are_not_splits() -> None:
    """A Strava row and a list of laps contribute no gap and no time."""
    laps = [
        {"distance": 200, "moving_time": 19, "elapsed_time": 19},
        {"distance": 200, "moving_time": 41, "elapsed_time": 41},
        {"distance": 200, "moving_time": 19, "elapsed_time": 19},
        {"distance": 200, "moving_time": 41, "elapsed_time": 41},
    ]
    activity = {
        "id": "strava-19",
        "source": "strava",
        "laps": laps,
        "splits": ["27.5", "58.0", "1:29.0", "2:00.0"],
    }
    for payload in (activity, laps, {"source": "strava", "moving_time": 19}):
        found = race_gaps("2:00.0", payload)
        if found["gaps"] or found["reason_codes"] != ["race_gap_strava_refused"]:
            raise AssertionError(found)
        if found["ontology_version"] != "rio/v0.3" or found["band"] != "0.03":
            raise AssertionError(found)
        text = str(found)
        if "19" in text or "41" in text or "27.5" in text or "model_line" in text:
            raise AssertionError(text)
        _walk(found)
    again = race_gaps("not a goal", activity)
    if again["reason_codes"] != ["race_gap_strava_refused"] or again["gaps"]:
        raise AssertionError("a lap row reached the goal check")


def test_untyped_and_short_lists_are_refused() -> None:
    """Anything other than four increasing typed times is not a race."""
    samples = (
        None,
        "",
        "27.5",
        "27.5 / 58.0 / 1:29.0",
        "27.5 / 58.0 / 1:29.0 / 2:00.0 / 2:05.0",
        "58.0 / 27.5 / 1:29.0 / 2:00.0",
        "1:75 / 58.0 / 1:29.0 / 2:00.0",
        ["27.5", "58.0", "1:29.0"],
        [27.5, 58.0, 58.0, 120],
        [True, 58, 89, 120],
        {"seconds": 27.5},
    )
    for sample in samples:
        found = race_gaps("2:00.0", sample)
        if found["gaps"] or found["reason_codes"] != ["race_gap_not_typed"]:
            raise AssertionError((sample, found))
        _walk(found)
    _raises(lambda: race_gaps("", MODEL))
    _raises(lambda: race_gaps("1:75", MODEL))
    _raises(lambda: race_gaps("0:50.0", MODEL))


def test_the_module_does_not_call_a_service() -> None:
    source = (ROOT / "ui" / "race_gap.py").read_text(encoding="utf-8")
    for banned in ("import strava", "ui.strava", "requests", "openai", "explain"):
        if banned in source:
            raise AssertionError(banned)
