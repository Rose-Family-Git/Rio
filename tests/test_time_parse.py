# test_time_parse.py — one clock parser, and Start's 800 check.

"""1:75 is not a time. An 800 outside 1:30–4:10 gets one plain sentence.
A leading 3 × 800 is structure. The parser returns the text it read.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.pace import parse_mark
from engines.season import _parse_time, sequence
from engines.time_parse import (
    TIME_800_OUT_OF_RANGE,
    TIME_READ_AS_STRUCTURE,
    TIME_SECONDS_INVALID,
    TimeError,
    parse_line,
    plain_range_message,
    require_800,
)
from ui.profile import clean_goal, goal_error
from ui.result import goal_seconds, judge, parse_result

START = date(2026, 4, 19)
GOAL_DAY = date(2027, 3, 19)
PLAIN = "An 800 is between 1:30 and 4:10."
REP = "se_400_r90_x6"


def test_one_seventy_five_is_rejected() -> None:
    """Seconds past 59 are not carried into the next minute."""
    for sample in ("1:75", "1:75.0", " 1:75 "):
        try:
            parse_line(sample)
        except TimeError as exc:
            if exc.reason != TIME_SECONDS_INVALID:
                raise AssertionError((sample, exc.reason)) from exc
        else:
            raise AssertionError(sample)
        if _parse_time_reason(sample, "current_time") != TIME_SECONDS_INVALID:
            raise AssertionError(sample)
        if parse_mark_reason(sample) != TIME_SECONDS_INVALID:
            raise AssertionError(sample)
        if clean_goal(sample) is not None or goal_seconds(sample) is not None:
            raise AssertionError(sample)
        if parse_result(sample) is not None:
            raise AssertionError(sample)
    try:
        parse_mark("1:75")
    except TimeError:
        pass
    else:
        raise AssertionError("1:75 became 2:15")


def test_an_800_outside_the_range_gets_a_plain_sentence() -> None:
    """1:30 and 4:10 stay. Faster or slower than that is the same sentence."""
    if plain_range_message() != PLAIN:
        raise AssertionError(plain_range_message())
    for sample in ("1:30", "1:30.0", "4:10", "4:10.0", "1:55.0", "2:02.9"):
        reading = require_800(sample, invalid_message="current_time is not an 800 time")
        if reading.text != sample.strip() or reading.reason != "time_clock":
            raise AssertionError((sample, reading))
    for sample in ("1:29.9", "0:01", "4:10.1", "4:11", "12:00.50", "9:00"):
        reason = _parse_time_reason(sample, "goal_time")
        if reason != TIME_800_OUT_OF_RANGE:
            raise AssertionError((sample, reason))
        if goal_error(sample) != PLAIN or clean_goal(sample) is not None:
            raise AssertionError(sample)
        if goal_seconds(sample) is not None:
            raise AssertionError(sample)
        try:
            sequence(sample, START, "1:55.0", GOAL_DAY)
        except TimeError as exc:
            if str(exc) != PLAIN or exc.reason != TIME_800_OUT_OF_RANGE:
                raise AssertionError(exc) from exc
        else:
            raise AssertionError(sample)


def test_structure_prefix_is_not_a_time() -> None:
    """3 × 800 is three reps of 800 m. The 800 is not seconds."""
    line = parse_line("3 × 800")
    if line.reason != TIME_READ_AS_STRUCTURE or line.clocks:
        raise AssertionError(line)
    if line.structure is None or line.structure.text != "3 × 800":
        raise AssertionError(line)
    if line.structure.count != 3 or line.structure.meters != 800:
        raise AssertionError(line)
    if line.text != "3 × 800":
        raise AssertionError(line.text)
    tight = parse_line("3×800")
    if tight.structure is None or tight.structure.text != "3×800" or tight.clocks:
        raise AssertionError(tight)
    ascii_mark = parse_line("3 x 800m")
    if ascii_mark.structure is None or ascii_mark.structure.meters != 800 or ascii_mark.clocks:
        raise AssertionError(ascii_mark)
    bare = parse_result("3 x 800")
    if not isinstance(bare, dict) or bare.get("kind") != "structure" or bare.get("times") or 800 in bare.get("numbers", []):
        raise AssertionError(bare)
    followed = parse_line("3 × 800 2:05, 2:08")
    if followed.structure is None or tuple(clock.text for clock in followed.clocks) != ("2:05", "2:08"):
        raise AssertionError(followed)
    if any(clock.total == 800 or clock.total == 3 for clock in followed.clocks):
        raise AssertionError(followed)
    parsed = parse_result("3 × 800")
    if not isinstance(parsed, dict) or parsed.get("kind") != "structure" or parsed.get("times"):
        raise AssertionError(parsed)
    if parsed.get("numbers"):
        raise AssertionError(parsed)
    graded = parse_result("3 × 800 in 2:05, 2:08")
    if graded is None or graded.get("times") != [125, 128] or 800 in graded.get("numbers", []):
        raise AssertionError(graded)
    if judge(REP, "3 × 800", goal_seconds("1:55.0")) is not None:
        raise AssertionError("structure was graded as a time")
    if _parse_time_reason("3 × 800", "current_time") == TIME_READ_AS_STRUCTURE:
        raise AssertionError("Start stored a structure as an 800")


def test_the_parser_returns_the_text_it_read() -> None:
    """A stored 800 is the written clock, not a padded or decimal rewrite."""
    reading = parse_line(" 1:55.0 ")
    if reading.text != "1:55.0" or reading.clocks[0].text != "1:55.0":
        raise AssertionError(reading)
    if reading.clocks[0].total != Decimal("115.0"):
        raise AssertionError(reading.clocks[0].total)
    if parse_line("1:55").text != "1:55" or parse_line("1:55").clocks[0].total != Decimal("115"):
        raise AssertionError("1:55 was rewritten")
    if parse_mark("2:02.9") != Decimal("122.9") or parse_mark("1:55") != Decimal("115"):
        raise AssertionError("a mark no longer matches the written clock")
    kept = _parse_time(" 4:10 ", "goal_time")
    if kept != "4:10":
        raise AssertionError(kept)
    plan = sequence("1:30", START, "4:10", GOAL_DAY)
    race = [row for row in plan["sessions"] if row["template_id"] == "rr_800_r0_x1"]
    if len(race) != 1 or "for 4:10" not in race[0]["target_outcome"]:
        raise AssertionError(race)
    if "4:10.00" in race[0]["target_outcome"] or "250" in race[0]["target_outcome"]:
        raise AssertionError(race[0]["target_outcome"])


def test_fixture_parity() -> None:
    """The shared fixture is the contract the TypeScript twin reads too."""
    payload = json.loads((ROOT / "tests" / "fixtures" / "time_parse.json").read_text(encoding="utf-8"))
    from engines.pace_config import get_pace_config

    cfg = get_pace_config()
    bounds = payload["plausible_800_s"]
    if bounds["min"] != cfg.plausible_min or bounds["max"] != cfg.plausible_max:
        raise AssertionError((bounds, cfg.plausible_min, cfg.plausible_max))
    if payload["range_message"] != plain_range_message():
        raise AssertionError(payload["range_message"])
    for case in payload["cases"]:
        _assert_fixture_case(case)


def _clock_dict(reading) -> dict:
    return {
        "text": reading.text,
        "minutes": reading.minutes,
        "seconds": reading.seconds,
        "fraction": reading.fraction,
        "total": str(reading.total),
        "reason": reading.reason,
    }


def _assert_fixture_case(case: dict) -> None:
    name = case["id"]
    try:
        if case["op"] == "parse_line":
            found = parse_line(case["input"])
            got = {
                "text": found.text,
                "reason": found.reason,
                "structure": None
                if found.structure is None
                else {
                    "text": found.structure.text,
                    "count": found.structure.count,
                    "meters": found.structure.meters,
                    "reason": found.structure.reason,
                },
                "clocks": [_clock_dict(clock) for clock in found.clocks],
            }
            expect = case.get("line")
        elif case["op"] == "require_800":
            got = _clock_dict(require_800(case["input"], invalid_message=case["invalid_message"]))
            expect = case.get("clock")
        else:
            raise AssertionError((name, case["op"]))
    except TimeError as exc:
        if exc.reason != case["error"]["reason"] or str(exc) != case["error"]["message"]:
            raise AssertionError((name, exc.reason, str(exc), case["error"])) from exc
        return
    if "error" in case:
        raise AssertionError((name, got))
    if got != expect:
        raise AssertionError((name, got, expect))


def _parse_time_reason(sample: str, name: str) -> str:
    try:
        _parse_time(sample, name)
    except TimeError as exc:
        return exc.reason
    raise AssertionError(sample)


def parse_mark_reason(sample: str) -> str:
    try:
        parse_mark(sample)
    except TimeError as exc:
        return exc.reason
    raise AssertionError(sample)


if __name__ == "__main__":
    test_one_seventy_five_is_rejected()
    test_an_800_outside_the_range_gets_a_plain_sentence()
    test_structure_prefix_is_not_a_time()
    test_the_parser_returns_the_text_it_read()
    test_fixture_parity()
    print("time parse ok")
