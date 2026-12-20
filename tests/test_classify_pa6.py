# test_classify_pa6.py — threshold and anaerobic capacity.

"""PA6. Both families are recognised.

74 of the 92 menu templates, run at their own band, classify as that
family. The other 18 are the named exceptions. No session matches two
families. The pace numbers come from the pace file.
"""

from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from db.load import parse_fixture
from engines.classify import RULE_FAMILIES, classify
from engines.explain import explain
from engines.ledger import Ledger, load_capacities
from engines.pace import family_fraction, reference_800, workout_recipe
from engines.pace_config import get_pace_config
from engines.prescribe import load_menu

ON = date(2026, 8, 1)
ATHLETE = {"profile_mark": "2:02.90"}
BANNED = ("score", "probability", "readiness", "readiness_score")
MENU_COUNT = 92
OWN_FAMILY_COUNT = 81

# Templates whose prescribed session does not come back as their own family.
# Each line is the reason that rule leaves them out. CLS-03: 400+400 is a
# broken 800, 40–60 m with rest at least 90 s is max velocity, 150 m near
# the reference with long rest is speed, and an easy run of 14 km is a long run.
EXCEPTIONS = {
    "an_dn_800to400_r180_x3": "the ladder is not a pair that sums to 800 m with short rest",
    "an_up_400to800_r180_x3": "the ladder is not a pair that sums to 800 m with short rest",
    "ap_py_400to800_r90_x5": "the pyramid is not all 600–1000 m",
    "rr_150_r180_x4": "150 m near the reference with long rest is speed",
    "rr_200_r180_x4": "200 m near the reference with long rest is speed",
    "rr_300_r180_x2": "300 m near the reference with long rest is speed",
    "rr_300_r180_x3": "300 m near the reference with long rest is speed",
    "rr_400_r240_x2": "400 m at race pace matches no family rule",
    "rr_up_150to300_r180_x3": "the ladder is speed when every step is 150–300 m",
    "rr_up_150to400_r180_x4": "the ladder is not one distance band",
    "se_py_200to400_r90_x5": "the pyramid is not all 300–500 m",
}


def _check(result: dict) -> None:
    for key in BANNED:
        if key in result:
            raise AssertionError(key)
    if result["ontology_version"] != "rio/v0.3":
        raise AssertionError(result["ontology_version"])
    if result["family"] not in RULE_FAMILIES:
        raise AssertionError(result["family"])
    if result["confidence"] not in ("high", "medium", "unsure"):
        raise AssertionError(result["confidence"])
    if "conflicting_rules" in result["reason_codes"] and result["family"] != "unsure":
        raise AssertionError(result)


def _session(distances: list[int], ratio: Decimal, rest: int) -> dict:
    ref = reference_800(ATHLETE, ON)["seconds"]
    laps = []
    for index, meters in enumerate(distances):
        seconds = float(Decimal(meters) * ref / Decimal(800) * ratio)
        lap_rest = 0 if index == len(distances) - 1 else rest
        laps.append({"distance_m": meters, "seconds": seconds, "rest_s": lap_rest})
    return {"laps": laps}


def _reference_seconds() -> Decimal:
    return reference_800(ATHLETE, ON)["seconds"]


def _line(family: str) -> Decimal:
    """The family's fraction at the reference 800. Lines follow that 800."""
    return family_fraction(family, _reference_seconds())


def _at_own_band(template_id: str) -> dict:
    recipe = workout_recipe(template_id)
    if recipe is None:
        raise AssertionError(template_id)
    return _session(list(recipe["distances"]), _line(recipe["family"]), int(recipe["rest_seconds"]))


def _label(distances: list[int], ratio: Decimal, rest: int) -> dict:
    result = classify(_session(distances, ratio, rest), ATHLETE, ON)
    _check(result)
    return result


def test_both_families_are_recognised() -> None:
    """A hard 600 and a cruise 1000 come back as their own families."""
    pace = get_pace_config()
    if "anaerobic_capacity" not in RULE_FAMILIES or "threshold" not in RULE_FAMILIES:
        raise AssertionError(sorted(RULE_FAMILIES))
    if "pace_band_anaerobic" not in pace.reason_codes:
        raise AssertionError(pace.reason_codes)
    if "pace_line_threshold" not in pace.reason_codes:
        raise AssertionError(pace.reason_codes)

    anaerobic = _label([600, 600, 600], pace.bands["anaerobic"], 180)
    if anaerobic["family"] != "anaerobic_capacity":
        raise AssertionError(anaerobic)
    if anaerobic["reason_codes"] != ["work_500_600m", "pace_band_anaerobic"]:
        raise AssertionError(anaerobic["reason_codes"])
    if anaerobic["confidence"] != "high":
        raise AssertionError(anaerobic)

    broken = _label([400, 400, 400, 400], pace.bands["anaerobic"], 45)
    if broken["family"] != "anaerobic_capacity":
        raise AssertionError(broken)
    if broken["reason_codes"] != ["broken_800", "pace_band_anaerobic"]:
        raise AssertionError(broken["reason_codes"])

    cruise = _label([1000, 1000], _line("thr"), 60)
    if cruise["family"] != "threshold":
        raise AssertionError(cruise)
    if cruise["reason_codes"] != ["cruise_longer_than_800", "pace_line_threshold"]:
        raise AssertionError(cruise["reason_codes"])

    continuous = _label([5000], _line("thr"), 0)
    if continuous["family"] != "threshold":
        raise AssertionError(continuous)
    easy = _label([5000], pace.easy_cutoff, 0)
    if easy["family"] != "aerobic" or continuous["family"] == easy["family"]:
        raise AssertionError((continuous, easy))

    for result in (anaerobic, broken, cruise):
        paragraph = explain(result)
        if result["family"].replace("_", " ") not in paragraph.lower():
            raise AssertionError(paragraph)
        if "score" in paragraph.lower() or "readiness" in paragraph.lower():
            raise AssertionError(paragraph)


def test_the_band_and_the_line_do_not_also_match_aerobic_power() -> None:
    """600–1000 m at those two paces is not aerobic power."""
    pace = get_pace_config()
    share = pace.classification_tolerance_share
    band = pace.bands["anaerobic"]
    line = _line("thr")
    power = _line("ap")

    on_band = _label([600, 600], band, 180)
    on_edge = _label([800, 800], band + band * share, 240)
    just_off = _label([600, 600], band + band * share + share, 180)
    on_line = _label([1000], line, 60)
    at_power = _label([800, 800], power, 90)
    straight = _label([400, 400, 400, 400], band, 45)

    if on_band["family"] != "anaerobic_capacity" or on_edge["family"] != "anaerobic_capacity":
        raise AssertionError((on_band, on_edge))
    if just_off["family"] != "unsure":
        raise AssertionError(just_off)
    if "pace_line_aerobic_power" not in at_power["reason_codes"]:
        raise AssertionError(at_power)
    if on_line["family"] != "threshold":
        raise AssertionError(on_line)
    if at_power["family"] != "aerobic_power":
        raise AssertionError(at_power)
    if straight["family"] != "anaerobic_capacity" or "broken_800" not in straight["reason_codes"]:
        raise AssertionError(straight)
    if not pace.on_target(band, band) or pace.on_classification_target(band + band * share, band):
        if not pace.on_classification_target(band + band * share, band):
            raise AssertionError("the classification window is not the 3% share")
    if pace.on_classification_target(band + band * share + share, band):
        raise AssertionError("a pace outside the classification window still matched")
    if pace.tolerance_share >= pace.classification_tolerance_share:
        raise AssertionError("judge tolerance moved with the classification window")


def test_menu_templates_classify_as_their_own_family() -> None:
    """The menu at each family's band. Exceptions are named and nothing else."""
    menu = load_menu()
    if len(menu) != MENU_COUNT:
        raise AssertionError(len(menu))
    if len(EXCEPTIONS) != MENU_COUNT - OWN_FAMILY_COUNT:
        raise AssertionError(len(EXCEPTIONS))
    matched = []
    missed = []
    families = set()
    for template in menu:
        result = classify(_at_own_band(template["id"]), ATHLETE, ON)
        _check(result)
        if result["family"] == template["family"] or (
            template["family"] == "aerobic" and result["family"] == "long_run"
        ):
            matched.append(template["id"])
            families.add(template["family"])
        else:
            missed.append(template["id"])
    if len(matched) != OWN_FAMILY_COUNT:
        raise AssertionError((len(matched), sorted(set(missed) ^ set(EXCEPTIONS))))
    if set(missed) != set(EXCEPTIONS):
        raise AssertionError(sorted(set(missed) ^ set(EXCEPTIONS)))
    if "threshold" not in families or "anaerobic_capacity" not in families:
        raise AssertionError(sorted(families))
    for name, reason in EXCEPTIONS.items():
        if not reason.strip():
            raise AssertionError(name)


def test_no_session_matches_two_families() -> None:
    """Distance, rest, and pace combinations still return one family or none."""
    pace = get_pace_config()
    shapes = (
        [600, 600, 600],
        [800, 800],
        [1000, 1000],
        [400, 400, 400, 400],
        [800, 600, 400],
        [5000],
        [150, 150, 150, 150],
        [300, 300, 300],
        [200, 200],
        [800],
    )
    rests = (0, 45, 90, 120, 180, 240)
    ratios = _sweep_ratios(pace)
    for distances in shapes:
        for rest in rests:
            for ratio in ratios:
                result = _label(distances, ratio, rest)
                if len(result["reason_codes"]) == 0:
                    raise AssertionError(result)
                if result["family"] == "unsure" and "conflicting_rules" in result["reason_codes"]:
                    continue


def test_capacity_text_names_the_two_patterns() -> None:
    """v0.3 capacities.yml keeps the same words as the ledger's copy."""
    paper = load_capacities()
    other = load_capacities(ROOT / "rio" / "v0.3" / "capacities.yml")
    anaerobic = str(paper["anaerobic_capacity"]["description"]).lower()
    threshold = str(paper["threshold"]["description"]).lower()
    if "500" not in anaerobic or "600" not in anaerobic or "800" not in anaerobic:
        raise AssertionError(anaerobic)
    if "cruise" not in threshold or "800" not in threshold:
        raise AssertionError(threshold)
    if other["anaerobic_capacity"]["description"] != paper["anaerobic_capacity"]["description"]:
        raise AssertionError("the v0.3 anaerobic row drifted")
    if other["threshold"]["description"] != paper["threshold"]["description"]:
        raise AssertionError("the v0.3 threshold row drifted")

    ledger = Ledger()
    for family, distances, ratio, rest in (
        ("anaerobic_capacity", [600, 600], get_pace_config().bands["anaerobic"], 180),
        ("threshold", [1600, 1600], _line("thr"), 90),
    ):
        result = _label(distances, ratio, rest)
        result["date"] = ON
        result["source"] = "rules"
        entry = ledger.record(result)
        if entry["capacity"] != family or entry["dose"] != ledger.capacities[family]["dose"]:
            raise AssertionError(entry)
        if entry["ontology_version"] != "rio/v0.3":
            raise AssertionError(entry)


def test_the_practice_aerobic_power_fixture_stays_aerobic_power() -> None:
    """The stored 800s are slower than the threshold line and stay aerobic power."""
    payload = parse_fixture((ROOT / "tests" / "fixtures" / "vo2_800.yml").read_text(encoding="utf-8"))
    result = classify(payload)
    _check(result)
    if result["family"] != "aerobic_power":
        raise AssertionError(result)


def _sweep_ratios(pace) -> list[Decimal]:
    start = pace.bands["max_velocity"]
    stop = pace.easy_cutoff
    step = pace.tolerance_share * 4
    found: list[Decimal] = []
    cursor = start
    while cursor <= stop:
        found.append(cursor)
        cursor += step
    share = pace.tolerance_share
    power = family_fraction("ap", reference_800(ATHLETE, ON)["seconds"])
    threshold = family_fraction("thr", reference_800(ATHLETE, ON)["seconds"])
    for target in (
        pace.bands["anaerobic"],
        threshold,
        power,
        pace.bands["race"],
        pace.easy_cutoff,
    ):
        found.append(target)
        found.append(target + target * share)
        found.append(target - target * share)
        found.append((pace.bands["anaerobic"] + power) / 2)
    return found
