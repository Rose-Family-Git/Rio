# test_broken_800.py — an_400 keeps its set rest, block, and race-pace pieces.

"""Broken 800s print sets of (400 + 400).

The ids stay. The 45 s rest stays between the two pieces. The 3 min rest
stays between sets and is counted in the block. Each piece is race pace.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.pace import (
    BROKEN_800_IDS,
    BROKEN_800_REASON,
    PaceLog,
    broken_800,
    display_workout,
    family_fraction,
    workout_times,
)
from engines.prescribe import load_menu
from ui.dashboard import session_facts
from ui.library import focus_card
from ui.workout_text import WORKOUT_TEXT

MENU = ROOT / "rio" / "templates" / "800m"
START = date(2026, 1, 1)
GOAL_DAY = date(2026, 6, 1)
ON = date(2026, 3, 1)
CURRENT = "2:00.0"
GOAL = "1:55.0"


def _times(template_id: str, **extra):
    return workout_times(
        template_id,
        current_mark=CURRENT,
        goal_mark=GOAL,
        start=START,
        goal_date=GOAL_DAY,
        on=ON,
        **extra,
    )


def _block_for(found: dict, grouped: dict) -> Decimal:
    piece = found["reps"][0]["seconds"]
    work = piece * Decimal(len(found["reps"]))
    rests = Decimal(grouped["piece_rest"]) * Decimal(grouped["sets"])
    rests += Decimal(grouped["set_rest"]) * Decimal(grouped["sets"] - 1)
    return work + rests


def test_broken_800s_keep_their_ids() -> None:
    """The menu ids and the recipe files stay an_400_r45_x4 and an_400_r45_x6."""
    if BROKEN_800_IDS != frozenset({"an_400_r45_x4", "an_400_r45_x6"}):
        raise AssertionError(BROKEN_800_IDS)
    menu = {item["id"] for item in load_menu()}
    if not BROKEN_800_IDS <= menu:
        raise AssertionError(menu)
    for template_id in sorted(BROKEN_800_IDS):
        body = (MENU / f"{template_id}.yml").read_text(encoding="utf-8")
        if f'id: "{template_id}"' not in body:
            raise AssertionError(template_id)
        grouped = broken_800(template_id)
        if grouped is None or grouped["template_id"] != template_id:
            raise AssertionError(grouped)
    if broken_800("an_600_r180_x3") is not None:
        raise AssertionError("a straight anaerobic rep was treated as a broken 800")
    if broken_800("se_400_r90_x6") is not None:
        raise AssertionError("speed endurance was treated as a broken 800")


def test_the_printer_keeps_set_rest_block_and_race_pace() -> None:
    """3 × (400 + 400) prints 45 s and 3 min, at race pace, with set rests in the block."""
    found = _times("an_400_r45_x6")
    grouped = broken_800("an_400_r45_x6")
    if found is None or grouped is None:
        raise AssertionError((found, grouped))
    if grouped["sets"] != 3 or grouped["pieces"] != 6 or grouped["piece_rest"] != 45:
        raise AssertionError(grouped)
    if grouped["set_rest"] != 180:
        raise AssertionError(grouped["set_rest"])
    line = found["line"]
    if not line.startswith("3 × (400 + 400) ") or "45 s" not in line or "3 min" not in line:
        raise AssertionError(line)
    if "6 ×" in line:
        raise AssertionError(line)
    if len(found["reps"]) != 6 or found["rest_seconds"] != 45:
        raise AssertionError(found)
    if found["set_rest_seconds"] != 180 or found["block_seconds"] != _block_for(found, grouped):
        raise AssertionError((found["block_seconds"], found["block"]))
    flat = found["reps"][0]["seconds"] * 6 + Decimal(45) * 5
    if found["block_seconds"] <= flat:
        raise AssertionError("the block left the set rests out")
    race = _times("rr_400_r240_x2")
    if race is None or found["reps"][0]["seconds"] != race["reps"][0]["seconds"]:
        raise AssertionError((found["reps"][0], None if race is None else race["reps"][0]))
    if found["fraction"] != family_fraction("rr", found["effective_seconds"]):
        raise AssertionError(found["fraction"])
    if found["fraction"] >= family_fraction("an", found["effective_seconds"]):
        raise AssertionError("the pieces were not faster than the anaerobic band")
    if found["reason_codes"] != [BROKEN_800_REASON]:
        raise AssertionError(found["reason_codes"])
    if found["ontology_version"] != "rio/v0.3":
        raise AssertionError(found["ontology_version"])
    if any(key in found for key in ("score", "probability", "readiness", "readiness_score")):
        raise AssertionError("a score was stored")
    shorter = _times("an_400_r45_x4")
    if shorter is None or not shorter["line"].startswith("2 × (400 + 400) "):
        raise AssertionError(None if shorter is None else shorter["line"])
    if "45 s" not in shorter["line"] or "3 min" not in shorter["line"]:
        raise AssertionError(shorter["line"])
    if shorter["reps"][0]["seconds"] != found["reps"][0]["seconds"]:
        raise AssertionError("the four-piece broken 800 left race pace")
    straight = _times("an_600_r180_x3")
    if straight is None or not straight["line"].startswith("3 × 600 m"):
        raise AssertionError(None if straight is None else straight["line"])
    if "set_rest_seconds" in straight or BROKEN_800_REASON in straight["reason_codes"]:
        raise AssertionError(straight)


def test_a_fast_anchor_still_holds_the_race_floor() -> None:
    """Race-pace pieces do not go faster than the race-rep floor."""
    held = _times("an_400_r45_x6", anchor_seconds="4:00")
    open_pace = _times("an_400_r45_x6")
    if held is None or open_pace is None:
        raise AssertionError((held, open_pace))
    if held["reason_codes"] != [BROKEN_800_REASON, "pace_race_rep_floor_0_90"]:
        raise AssertionError(held["reason_codes"])
    if held["reps"][0]["seconds"] <= open_pace["reps"][0]["seconds"]:
        raise AssertionError((held["reps"][0]["seconds"], open_pace["reps"][0]["seconds"]))


def test_cards_print_the_sets_and_both_rests() -> None:
    """The card, the facts, and a logged run print 3 × (400 + 400) with both rests."""
    label = WORKOUT_TEXT["an_400_r45_x6"]
    if "3 × (400 + 400)" not in label or "45 s" not in label or "3 min" not in label:
        raise AssertionError(label)
    if "race pace" not in label:
        raise AssertionError(label)
    shorter = WORKOUT_TEXT["an_400_r45_x4"]
    if "2 × (400 + 400)" not in shorter or "45 s" not in shorter or "3 min" not in shorter:
        raise AssertionError(shorter)
    facts = session_facts("an_400_r45_x6", label)
    if facts["rest"] != "45 s and 3 min" or facts["reps"] != "6" or facts["pace"] != "Race pace":
        raise AssertionError(facts)
    card = focus_card("an_400_r45_x6")
    if card is None or card["id"] != "an_400_r45_x6":
        raise AssertionError(card)
    if "3 × (400 + 400)" not in card["description"] or "3 × (400 + 400)" not in card["sets_and_reps"]:
        raise AssertionError(card)
    if "45 s" not in card["sets_and_reps"] or "3 min" not in card["sets_and_reps"]:
        raise AssertionError(card["sets_and_reps"])
    found = _times("an_400_r45_x6")
    shown = display_workout(found, {"template_id": "an_400_r45_x6"})
    if "3 × (400 + 400)" not in shown["planned"] or "3 min" not in shown["planned"]:
        raise AssertionError(shown["planned"])


def test_logging_the_anaerobic_time_is_slower_than_race_pace() -> None:
    """A piece logged at the anaerobic band does not move later quality reps."""
    found = _times("an_400_r45_x6")
    if found is None:
        raise AssertionError(found)
    scheduled = found["scheduled_seconds"]
    anaerobic = (Decimal(400) * scheduled / Decimal(800)) * family_fraction("an", scheduled)
    later_on = ON + timedelta(days=8)
    later = workout_times(
        "an_400_r45_x6",
        current_mark=CURRENT,
        goal_mark=GOAL,
        start=START,
        goal_date=GOAL_DAY,
        on=later_on,
        logs=[PaceLog(ON, float(anaerobic), template_id="an_400_r45_x6")],
    )
    plain = workout_times(
        "an_400_r45_x6",
        current_mark=CURRENT,
        goal_mark=GOAL,
        start=START,
        goal_date=GOAL_DAY,
        on=later_on,
    )
    if later is None or plain is None or later["factor"] != 1 or later["status"] != "on track":
        raise AssertionError(None if later is None else (later["factor"], later["status"]))
    if later["reps"] != plain["reps"]:
        raise AssertionError("a quality log moved the broken 800")


def main() -> None:
    test_broken_800s_keep_their_ids()
    test_the_printer_keeps_set_rest_block_and_race_pace()
    test_a_fast_anchor_still_holds_the_race_floor()
    test_cards_print_the_sets_and_both_rests()
    test_logging_the_anaerobic_time_is_slower_than_race_pace()
    print("broken 800 ok")


if __name__ == "__main__":
    main()
