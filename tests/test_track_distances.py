# test_track_distances.py — ladders and pyramids print track marks.

"""Shaped templates carry an explicit distance list.

The printer uses that list. load_menu refuses a list that is missing,
does not match the id, or contains a meter that is not a track mark.
67, 93, 225, 233, and 317 are the even-split artifacts.
"""

from __future__ import annotations

import re
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.pace import workout_recipe, workout_times
from engines.prescribe import (
    BAD_DISTANCE_LIST,
    BANNED_METERS,
    PARAMETER_KEYS,
    TRACK_METERS,
    explicit_distances,
    load_menu,
)
from ui.library import focus_card

MENU = ROOT / "rio" / "templates" / "800m"
START = date(2026, 1, 1)
GOAL_DAY = date(2026, 1, 11)

# The meters already written on each shaped recipe.
EXPECTED = {
    "mv_up_40to120_r150_x4": (40, 60, 80, 120),
    "rr_up_150to300_r180_x3": (150, 200, 300),
    "rr_up_150to400_r180_x4": (150, 200, 300, 400),
    "spd_py_150to300_r150_x5": (150, 200, 300, 200, 150),
    "se_py_200to400_r90_x5": (200, 300, 400, 300, 200),
    "an_dn_800to400_r180_x3": (800, 600, 400),
    "an_up_400to800_r180_x3": (400, 600, 800),
    "thr_up_800to1600_r60_x3": (800, 1200, 1600),
    "ap_py_400to800_r90_x5": (400, 600, 800, 600, 400),
}

_BANNED_PRINT = re.compile(r"(?<!\d)(?:67|93|225|233|317)\s*m\b", re.I)


def _printed(template_id: str) -> str:
    clock = workout_times(
        template_id,
        current_mark="2:00.0",
        goal_mark="1:50.0",
        start=START,
        goal_date=GOAL_DAY,
        on=START,
    )
    if clock is None:
        raise AssertionError(f"{template_id} did not print")
    steps = " ".join(f"{row['meters']} m" for row in clock["reps"])
    return f"{clock['line']} {steps}"


def test_shaped_templates_print_track_distances() -> None:
    """No menu template prints 67, 93, 225, 233, or 317 m."""
    if BANNED_METERS & TRACK_METERS:
        raise AssertionError("a banned meter is listed as a track mark")
    if BANNED_METERS != frozenset({67, 93, 225, 233, 317}):
        raise AssertionError(BANNED_METERS)
    menu = load_menu()
    shaped = [item["id"] for item in menu if item["id"] in EXPECTED]
    if shaped != sorted(EXPECTED):
        raise AssertionError(shaped)
    for item in menu:
        template_id = item["id"]
        if "distances" in item or tuple(item) != PARAMETER_KEYS:
            raise AssertionError(f"{template_id} copied distances onto the recipe")
        for key in ("name", "default_structure", "constraints"):
            if _BANNED_PRINT.search(str(item[key])):
                raise AssertionError(f"{template_id} {key} prints a banned meter")
        line = _printed(template_id)
        if _BANNED_PRINT.search(line):
            raise AssertionError(f"{template_id} prints {line}")
        recipe = workout_recipe(template_id)
        if recipe is None:
            raise AssertionError(template_id)
        if _BANNED_PRINT.search(" ".join(f"{meter} m" for meter in recipe["distances"])):
            raise AssertionError(recipe["distances"])
    for template_id, meters in EXPECTED.items():
        if explicit_distances(template_id) != meters:
            raise AssertionError(explicit_distances(template_id))
        recipe = workout_recipe(template_id)
        if recipe is None or tuple(recipe["distances"]) != meters:
            raise AssertionError(recipe)
        clock = workout_times(
            template_id,
            current_mark="2:00.0",
            goal_mark="1:50.0",
            start=START,
            goal_date=GOAL_DAY,
            on=START,
        )
        shown = tuple(row["meters"] for row in clock["reps"])
        if shown != meters:
            raise AssertionError((template_id, shown))
        card = focus_card(template_id)
        if card is None or card["steps"] != [f"{meter} m" for meter in meters]:
            raise AssertionError(card)
        for meter in meters:
            if f"{meter} m" not in clock["line"]:
                raise AssertionError(clock["line"])
    if explicit_distances("spd_150_r150_x8") is not None:
        raise AssertionError("a flat rep was given a distance list")
    for meter in BANNED_METERS:
        if meter in TRACK_METERS:
            raise AssertionError(meter)


def test_load_menu_rejects_a_bad_list() -> None:
    """A bad distance list does not enter the menu."""
    if BAD_DISTANCE_LIST != "bad_distance_list":
        raise AssertionError(BAD_DISTANCE_LIST)
    frozen = explicit_distances("mv_up_40to120_r150_x4")
    if frozen != (40, 60, 80, 120):
        raise AssertionError(frozen)
    source = (MENU / "mv_up_40to120_r150_x4.yml").read_text(encoding="utf-8")
    for meter in BANNED_METERS:
        body = source.replace(
            'distances: "40, 60, 80, 120"',
            f'distances: "40, {meter}, 80, 120"',
        )
        _expect_refuse(body, "mv_up_40to120_r150_x4", str(meter))
    _expect_refuse(
        source.replace('distances: "40, 60, 80, 120"', 'distances: "40, 80, 100, 151"'),
        "mv_up_40to120_r150_x4",
        "151",
    )
    _expect_refuse(
        source.replace('distances: "40, 60, 80, 120"', 'distances: "40, 80, 60, 120"'),
        "mv_up_40to120_r150_x4",
        BAD_DISTANCE_LIST,
    )
    missing = "\n".join(
        line for line in source.splitlines() if not line.startswith("distances:")
    )
    _expect_refuse(missing + "\n", "mv_up_40to120_r150_x4", "no distances")
    drifted = source.replace(
        "4 steps: 40, 60, 80, 120 m",
        "4 steps: 40, 80, 100, 120 m",
    )
    _expect_refuse(drifted, "mv_up_40to120_r150_x4", "structure steps")
    flat = (MENU / "spd_150_r150_x8.yml").read_text(encoding="utf-8")
    _expect_refuse(
        flat.rstrip() + '\ndistances: "150, 200, 150"\n',
        "spd_150_r150_x8",
        "flat template",
    )
    side = _write(
        "mv_up_40to120_r150_x4",
        "\n".join(
            [
                'id: "mv_up_40to120_r150_x4"',
                'name: "Acceleration ladder 40-80-100-120 m"',
                'family: "max_velocity"',
                'primary_stimulus: "max_velocity"',
                'secondary_stimulus: "speed"',
                'default_structure: "4 steps: 40, 80, 100, 120 m. 150 s rest."',
                'constraints: "One ladder only."',
                'distances: "40, 80, 100, 120"',
                "",
            ]
        ),
    )
    menu = load_menu(side)
    if len(menu) != 1 or tuple(menu[0]) != PARAMETER_KEYS:
        raise AssertionError(menu)
    if "probability" in menu[0] or "readiness" in menu[0] or "score" in menu[0]:
        raise AssertionError("a score was added")
    if explicit_distances("mv_up_40to120_r150_x4") != frozen:
        raise AssertionError("a side menu replaced the frozen distances")
    again = _printed("mv_up_40to120_r150_x4")
    if "67 m" in again or "60 m" not in again:
        raise AssertionError(again)


def _expect_refuse(body: str, stem: str, needle: str) -> None:
    folder = _write(stem, body if body.endswith("\n") else body + "\n")
    try:
        load_menu(folder)
    except ValueError as error:
        text = str(error)
        if BAD_DISTANCE_LIST not in text or needle not in text:
            raise AssertionError(text) from error
        return
    raise AssertionError(f"{stem} accepted a bad list")


def _write(stem: str, body: str) -> Path:
    folder = Path(tempfile.mkdtemp(prefix="rio-distances-"))
    (folder / f"{stem}.yml").write_text(body, encoding="utf-8")
    return folder


if __name__ == "__main__":
    test_shaped_templates_print_track_distances()
    test_load_menu_rejects_a_bad_list()
    print("track distances ok")
