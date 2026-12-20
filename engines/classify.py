# classify.py — deterministic session labels from normalized laps. No LLM.

"""Plain if-thens. No language model. If a session matches none of the rules, say unsure.

Pace is compared with the runner's reference 800, the number
reference_800() returns. The bands in rio/v0.3/pace.yml cover every
pace ratio. A continuous run takes the one band its pace falls in
when no earlier rule matched, so the run is not unsure because of
its pace. The goal file is not read.
"""

from __future__ import annotations

import importlib
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from engines.normalize import prepare_classify_payload
from engines.pace import family_fraction, reference_800
from engines.pace_config import get_pace_config
from engines.pace_config import print_ontology_version as print_pace_ontology

# rio/v0.3. Every classification carries this.
ONTOLOGY_VERSION = "rio/v0.3"

# Every family classify() returns. unsure has no row in capacities.yml.
RULE_FAMILIES = frozenset(
    {
        "max_velocity",
        "speed",
        "speed_endurance",
        "anaerobic_capacity",
        "aerobic_power",
        "threshold",
        "steady",
        "aerobic",
        "tempo",
        "long_run",
        "race_readiness",
        "unsure",
    }
)

# A continuous run that no rep rule claimed takes the band of its pace.
_BAND_FAMILY = {
    "max_velocity": "max_velocity",
    "speed": "speed",
    "race": "race_readiness",
    "speed_endurance": "speed_endurance",
    "anaerobic": "anaerobic_capacity",
    "aerobic_power": "aerobic_power",
    "threshold": "threshold",
    "steady": "steady",
    "easy": "aerobic",
}
_BAND_PACE_REASON = {
    "anaerobic": "pace_band_anaerobic",
    "aerobic_power": "pace_line_aerobic_power",
    "threshold": "pace_line_threshold",
    "steady": "pace_band_steady",
    "easy": "pace_easy_cutoff_1_55",
}
_CONTINUOUS_PACE = "continuous_pace"

# Near the reference 800: within 5% of the race band, faster or slower.
NEAR_REFERENCE_TOLERANCE = 0.05

# "Strong but slower": slower than that near band, and not slower than this.
# 1.40 x reference pace is the private limit. It is not in the pace file.
STRONG_SLOWER_MAX = 1.40

# "Could be done while talking": 1.9 x the reference 800. The private limit.
# A continuous run at the easy cutoff is easy even when it is faster than this.
TALKABLE_PACE_RATIO = 1.9

_EASY_REASON = "pace_easy_cutoff_1_55"
_AP_LINE = "pace_line_aerobic_power"
_ANAEROBIC_REASON = "pace_band_anaerobic"
_THRESHOLD_REASON = "pace_line_threshold"

BROKEN_800_SHORT_M = 200
EIGHT_HUNDRED_M = 800
_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ROOT = Path(__file__).resolve().parent.parent
PROFILE_MARK_PATH = ROOT / "rio" / "v0.1" / "goal.yml"

try:
    normalize = importlib.import_module("engines.normalize").normalize
except ModuleNotFoundError:
    normalize = importlib.import_module("normalize").normalize


def print_ontology_version() -> None:
    """The pace contract version. The prescriber and the ledger print this line."""
    print_pace_ontology()


def classify(payload: dict | list, athlete: object = None, on: object = None) -> dict:
    """Return family, reason_codes, confidence, and ontology_version.

    Confidence is "high" when one rule matches cleanly, "medium" when the
    match uses a merged lap, a GPS edge, or the outer part of a band, and
    "unsure" when the family is unsure.
    Pace rules use reference_800(athlete, on) and the bands in the pace file.
    A continuous run that no rep rule claimed takes the band of its pace.
    A session matches one family or none.
    """
    get_pace_config()
    prepared, merged, original = prepare_classify_payload(payload)
    laps = normalize(prepared)["laps"]

    if not laps:
        return _kept(_result("unsure", ["no_pattern"]), merged, original, laps, None, None)

    # If rest is missing, family = unsure. Do not guess.
    if _interval_rests(laps) is None:
        return _kept(_result("unsure", ["rest_missing"]), merged, original, laps, None, None)

    ratios, reference_s = _ratios_against_reference(laps, payload, athlete, on)
    anaerobic = _anaerobic_codes(laps, ratios)
    threshold = _threshold_codes(laps, ratios, reference_s)
    matched: list[dict] = []
    pace = get_pace_config()
    rest = pace.classification["rest"]

    # Work steps are 30–150 m, rest is at least 90 s, pace is at or faster
    # than the race-rep floor against the reference 800.
    if (
        len(laps) >= 2
        and _share_in_range(laps, 30, 150)
        and _rest_at_least(_rep_rests(laps), rest["max_velocity_min_s"])
        and ratios is not None
        and _share_true(ratio <= float(pace.race_rep_floor) + 1e-9 for ratio in ratios)
    ):
        matched.append(_result("max_velocity", ["work_30_150m", "rest_ge_90s", "pace_mv_ratio"]))

    # Work steps are 150–300 m, rest is at least 2 minutes, pace is near the reference 800.
    if (
        len(laps) >= 2
        and _share_in_range(laps, 150, 300)
        and _rest_at_least(_rep_rests(laps), rest["speed_min_s"])
        and ratios is not None
        and _share_near_reference(ratios)
    ):
        matched.append(
            _result(
                "speed",
                ["work_150_300m", "rest_ge_2min", "pace_near_reference_800"],
            )
        )

    # Work steps are 300–500 m, rest is 60–120 seconds, pace is near the reference 800.
    if (
        len(laps) >= 2
        and _share_in_range(laps, 300, 500)
        and _rest_between_values(
            _rep_rests(laps),
            rest["speed_endurance_min_s"],
            rest["speed_endurance_max_s"],
        )
        and ratios is not None
        and _share_near_reference(ratios)
    ):
        matched.append(
            _result(
                "speed_endurance",
                ["work_300_500m", "rest_60_120s", "pace_near_reference_800"],
            )
        )

    # 500–600 m hard, a broken 800, or straight 800 m reps, at the anaerobic band.
    if anaerobic is not None:
        matched.append(_result("anaerobic_capacity", anaerobic))

    # At least two work steps of 600–1000 m, at or slower than the aerobic-power
    # line, and faster than the threshold band. A session the anaerobic or
    # threshold rule already claimed is not this one either.
    if (
        len(laps) >= 2
        and _share_in_range(laps, 600, 1000)
        and ratios is not None
        and _share_aerobic_power(ratios, reference_s)
        and anaerobic is None
        and threshold is None
    ):
        matched.append(_result("aerobic_power", _aerobic_power_codes()))

    # Cruise reps at the threshold line. Longer than a straight 800.
    if threshold is not None:
        matched.append(_result("threshold", threshold))

    # One continuous easy run. The easy cutoff is the shared band.
    easy_codes = _easy_reason_codes(laps, ratios)
    if easy_codes is not None:
        matched.append(_result("aerobic", easy_codes))

    # A single 800 m race effort: one 800 m at or faster than the near band.
    if (
        len(laps) == 1
        and _is_800_m(laps[0]["distance_m"])
        and ratios is not None
        and ratios[0] <= _race_center() + NEAR_REFERENCE_TOLERANCE + 1e-9
    ):
        matched.append(_result("race_readiness", ["single_800m", "race_effort"]))

    if len(matched) == 1:
        chosen = matched[0]
        if chosen["family"] == "aerobic":
            chosen = _maybe_long_run(laps, chosen)
        return _kept(chosen, merged, original, laps, ratios, reference_s)
    # Two rules fired. Do not guess.
    if len(matched) > 1:
        return _kept(
            _result("unsure", ["conflicting_rules"]),
            merged,
            original,
            laps,
            ratios,
            reference_s,
        )
    # One continuous run. The bands meet, so the pace names one family.
    covered = _continuous_from_band(laps, reference_s)
    if covered is not None:
        covered = _split_continuous(laps, covered)
        return _kept(covered, merged, original, laps, ratios, reference_s)
    return _kept(_result("unsure", ["no_pattern"]), merged, original, laps, ratios, reference_s)


def _ratios_against_reference(
    laps: list[dict],
    payload: object,
    athlete: object,
    on: object,
) -> tuple[list[float] | None, Decimal]:
    """Rep pace divided by the reference 800 pace, and that 800 in seconds.

    1.0 is the race band. The aerobic-power line and the threshold line
    are read at these seconds.
    """
    who = athlete if athlete is not None else _athlete_from_payload(payload)
    if who is None:
        who = {"profile_mark": _paper_profile_mark()}
    day = on if on is not None else _payload_day(payload)
    if day is None:
        day = date.today()
    seconds = reference_800(who, day)["seconds"]
    if not isinstance(seconds, Decimal):
        seconds = Decimal(str(seconds))
    pace = float(seconds) / 800.0
    return _pace_ratios(laps, pace), seconds


def _athlete_from_payload(payload: object) -> dict | None:
    if not isinstance(payload, dict):
        return None
    nested = payload.get("athlete")
    if isinstance(nested, dict):
        return nested
    picked = {}
    for key in ("profile_mark", "current_mark", "current_800", "efforts", "marks"):
        if key in payload:
            picked[key] = payload[key]
    return picked or None


def _paper_profile_mark() -> str:
    """The Profile mark on rio/v0.1/goal.yml. The target time is not read."""
    text = PROFILE_MARK_PATH.read_text(encoding="utf-8")
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("current_mark:"):
            continue
        value = line.split(":", 1)[1].strip().strip("\"'")
        if value:
            return value
    raise ValueError("profile mark is missing")


def _payload_day(payload: object):
    if not isinstance(payload, dict):
        return None
    raw = payload.get("date")
    if raw is None:
        raw = payload.get("on")
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str) and _ISO_DAY.fullmatch(raw.strip()):
        return raw.strip()
    return None


def _result(family: str, reason_codes: list[str], confidence: str | None = None) -> dict:
    if family not in RULE_FAMILIES:
        raise ValueError(f"family {family} is not one the rules return")
    if confidence is None:
        confidence = "unsure" if family == "unsure" else "high"
    return {
        "family": family,
        "reason_codes": list(reason_codes),
        "confidence": confidence,
        "ontology_version": ONTOLOGY_VERSION,
    }


def _kept(
    result: dict,
    merged: bool,
    original: list,
    laps: list[dict] | None,
    ratios: list[float] | None,
    reference_s: Decimal | None,
) -> dict:
    """Record an auto-lap merge and keep the laps as they arrived."""
    kept = dict(result)
    codes = list(kept.get("reason_codes") or [])
    if merged:
        if "auto_laps_merged" not in codes:
            codes.append("auto_laps_merged")
        kept["original_laps"] = original
        if kept.get("family") != "unsure" and kept.get("confidence") == "high":
            kept["confidence"] = "medium"
    kept["reason_codes"] = codes
    if kept.get("family") != "unsure" and kept.get("confidence") == "high":
        if _borderline(laps, ratios, reference_s, kept):
            kept["confidence"] = "medium"
    return kept


def _borderline(
    laps: list[dict] | None,
    ratios: list[float] | None,
    reference_s: Decimal | None,
    result: dict,
) -> bool:
    """True when the match sits on a GPS edge or the outer part of a band."""
    if laps:
        share = float(get_pace_config().classification_tolerance_share)
        for lap in laps:
            distance_m = lap.get("distance_m")
            if distance_m is None:
                continue
            gap = abs(float(distance_m) - EIGHT_HUNDRED_M)
            if EIGHT_HUNDRED_M * 0.01 < gap <= EIGHT_HUNDRED_M * share + 1e-9:
                return True
    if ratios and reference_s is not None:
        family = result.get("family")
        pace = get_pace_config()
        share = float(pace.classification_tolerance_share)
        target = None
        if family == "anaerobic_capacity":
            target = float(pace.bands["anaerobic"])
        elif family == "threshold":
            target = float(family_fraction("thr", reference_s))
        if target is not None:
            outer = target * share * 0.5
            if any(abs(ratio - target) > outer + 1e-9 for ratio in ratios):
                return True
        if family in ("steady", "tempo", "aerobic_power", "long_run") and len(ratios) == 1:
            band = pace.band_for_ratio(Decimal(str(ratios[0])), reference_s)
            spans = {span.band: span for span in pace.pace_intervals(reference_s)}
            span = spans.get(band)
            if span is not None and span.low is not None and span.high is not None:
                width = float(span.high - span.low)
                if width > 0:
                    edge = min(ratios[0] - float(span.low), float(span.high) - ratios[0])
                    if edge <= width * 0.2 + 1e-9:
                        return True
    return False


def _pace_ratios(laps: list[dict], reference_pace: float) -> list[float] | None:
    """Rep seconds-per-meter divided by reference seconds-per-meter."""
    if reference_pace <= 0:
        return None
    ratios: list[float] = []
    for lap in laps:
        distance_m = lap.get("distance_m")
        seconds = lap.get("seconds")
        if (
            distance_m is None
            or seconds is None
            or distance_m <= 0
            or seconds <= 0
        ):
            return None
        ratios.append((seconds / distance_m) / reference_pace)
    return ratios


def _race_center() -> float:
    """The race band from the pace file. The bands multiply the reference 800."""
    return float(get_pace_config().bands["race"])


def _all_near_reference(ratios: list[float]) -> bool:
    center = _race_center()
    limit = NEAR_REFERENCE_TOLERANCE + 1e-9
    return all(abs(ratio - center) <= limit for ratio in ratios)


def _share_near_reference(ratios: list[float]) -> bool:
    center = _race_center()
    limit = NEAR_REFERENCE_TOLERANCE + 1e-9
    return _share_true(abs(ratio - center) <= limit for ratio in ratios)


def _all_aerobic_power(ratios: list[float], reference_s: Decimal | float) -> bool:
    """At or slower than the aerobic-power line, and faster than threshold.

    The line is family_fraction for aerobic power at the reference 800.
    A ratio inside the threshold band is not aerobic power.
    """
    line = float(family_fraction("ap", reference_s))
    threshold = float(family_fraction("thr", reference_s))
    share = float(get_pace_config().classification_tolerance_share)
    near = _race_center() + NEAR_REFERENCE_TOLERANCE
    stop = threshold * (1.0 - share)
    return all(ratio > near and ratio + 1e-9 >= line and ratio < stop for ratio in ratios)


def _share_aerobic_power(ratios: list[float], reference_s: Decimal | float) -> bool:
    line = float(family_fraction("ap", reference_s))
    threshold = float(family_fraction("thr", reference_s))
    share = float(get_pace_config().classification_tolerance_share)
    near = _race_center() + NEAR_REFERENCE_TOLERANCE
    stop = threshold * (1.0 - share)
    return _share_true(
        ratio > near and ratio + 1e-9 >= line and ratio < stop for ratio in ratios
    )


def _aerobic_power_codes() -> list[str]:
    """Distance, the strong cap, and the line that set the fast edge."""
    if _AP_LINE not in get_pace_config().reason_codes:
        raise ValueError(f"pace file is missing {_AP_LINE}")
    return [
        "work_600_1000m",
        "pace_strong_slower_than_reference_800",
        _AP_LINE,
    ]


def _anaerobic_codes(laps: list[dict], ratios: list[float] | None) -> list[str] | None:
    """500–600 m hard, a broken 800, or straight 800 m reps, on the anaerobic band.

    Straight 400 m reps are neither. The band is the pace file's anaerobic
    target, within the classification tolerance share. Rest comes from the
    pace file. Aerobic power does not also claim a session this returns.
    """
    if not _share_on_target(ratios, get_pace_config().bands["anaerobic"]):
        return None
    rest = get_pace_config().classification["rest"]
    if _share_in_range(laps, 500, 600) and _anaerobic_rest_ok(laps, rest):
        return ["work_500_600m", _ANAEROBIC_REASON]
    if _broken_800(laps):
        return ["broken_800", _ANAEROBIC_REASON]
    if _straight_800s(laps) and _anaerobic_rest_ok(laps, rest):
        return ["work_800m", _ANAEROBIC_REASON]
    return None


def _threshold_codes(
    laps: list[dict],
    ratios: list[float] | None,
    reference_s: Decimal,
) -> list[str] | None:
    """Cruise work on the threshold line at the reference 800.

    Every step is at least 800 m and one step is longer than 800 m.
    A straight set of 800s is not a cruise. The line is the pace file's
    threshold line at that 800, within the classification tolerance share.
    """
    line = family_fraction("thr", reference_s)
    if not _share_on_target(ratios, line):
        return None
    if not _cruise(laps):
        return None
    if not _threshold_rest_ok(laps):
        return None
    return ["cruise_longer_than_800", _THRESHOLD_REASON]


def _all_on_target(ratios: list[float] | None, target: object) -> bool:
    if not ratios:
        return False
    pace = get_pace_config()
    return all(pace.on_classification_target(ratio, target) for ratio in ratios)


def _share_on_target(ratios: list[float] | None, target: object) -> bool:
    if not ratios:
        return False
    pace = get_pace_config()
    return _share_true(pace.on_classification_target(ratio, target) for ratio in ratios)


def _broken_800(laps: list[dict]) -> bool:
    """Consecutive pieces whose distances sum to 800 m, with short rest."""
    distances = _distances_m(laps)
    if distances is None or len(distances) < 2:
        return False
    rest = get_pace_config().classification["rest"]
    share = float(get_pace_config().classification_tolerance_share)
    slack = EIGHT_HUNDRED_M * share
    found = False
    index = 0
    while index < len(laps) - 1:
        total = 0.0
        cursor = index
        matched_here = False
        while cursor < len(laps):
            piece = distances[cursor]
            if piece + 1e-9 < BROKEN_800_SHORT_M or _is_800_m(piece) or piece > EIGHT_HUNDRED_M:
                break
            total += piece
            if cursor > index:
                between = laps[cursor - 1].get("rest_s")
                if between is None or between > rest["broken_piece_max_s"]:
                    break
            if abs(total - EIGHT_HUNDRED_M) <= slack + 1e-9 and cursor > index:
                matched_here = True
                found = True
                index = cursor + 1
                break
            if total > EIGHT_HUNDRED_M + slack:
                break
            cursor += 1
        if not matched_here:
            index += 1
    return found and _broken_rest_ok(laps, rest)


def _broken_rest_ok(laps: list[dict], rest: dict) -> bool:
    rests = _interval_rests(laps)
    if not rests:
        return False
    pieces = [value for value in rests if value < rest["set_break_min_s"]]
    if not pieces:
        return False
    return all(value <= rest["broken_piece_max_s"] + 1e-9 for value in pieces)


def _straight_800s(laps: list[dict]) -> bool:
    distances = _distances_m(laps)
    if distances is None or len(distances) < 2:
        return False
    return all(_is_800_m(distance) for distance in distances)


def _cruise(laps: list[dict]) -> bool:
    """Every step is at least 800 m, and one step is longer."""
    distances = _distances_m(laps)
    if distances is None:
        return False
    share = float(get_pace_config().classification_tolerance_share)
    floor = EIGHT_HUNDRED_M * (1.0 - share)
    longer = EIGHT_HUNDRED_M * (1.0 + share)
    if any(distance + 1e-9 < floor for distance in distances):
        return False
    return any(distance > longer + 1e-9 for distance in distances)


def _distances_m(laps: list[dict]) -> list[float] | None:
    distances: list[float] = []
    for lap in laps:
        distance_m = lap.get("distance_m")
        if distance_m is None:
            return None
        distances.append(distance_m)
    if not distances:
        return None
    return distances


def _easy_reason_codes(laps: list[dict], ratios: list[float] | None) -> list[str] | None:
    """One continuous run at or slower than the easy cutoff.

    The cutoff is the shared easy band. The fallback easy pace is that
    band times the reference 800, and it classifies as easy. A run that
    is also at the private talkable limit keeps that label.
    """
    if len(laps) != 1 or laps[0]["rest_s"] != 0 or ratios is None:
        return None
    cutoff = float(get_pace_config().easy_cutoff)
    if not all(ratio + 1e-9 >= cutoff for ratio in ratios):
        return None
    if all(ratio + 1e-9 >= TALKABLE_PACE_RATIO for ratio in ratios):
        return ["continuous_easy", "talkable"]
    return ["continuous_easy", _EASY_REASON]


def _continuous_from_band(laps: list[dict], reference_s: Decimal) -> dict | None:
    """The band of one continuous run that no rep rule claimed.

    One lap and rest 0. The pace file's bands meet, so the ratio sits in
    one band. Steady is the open span between the threshold window and the
    easy cutoff, and that band emits `pace_band_steady`.
    """
    if len(laps) != 1 or laps[0].get("rest_s") != 0:
        return None
    pace = get_pace_config()
    if not isinstance(reference_s, Decimal) or not pace.plausible(reference_s):
        return None
    ratio = _decimal_ratio(laps[0], reference_s)
    if ratio is None:
        return None
    band = pace.band_for_ratio(ratio, reference_s)
    family = _BAND_FAMILY.get(band)
    if family is None:
        return None
    # A single continuous 1000 m is not aerobic power. That family needs reps.
    if family == "aerobic_power":
        distance_m = laps[0].get("distance_m")
        share = float(pace.classification_tolerance_share)
        if distance_m is not None and float(distance_m) <= 1000 * (1.0 + share) + 1e-9:
            return None
    codes = [_CONTINUOUS_PACE]
    pace_code = _BAND_PACE_REASON.get(band)
    if pace_code is not None:
        if pace_code not in pace.reason_codes:
            raise ValueError(f"pace file is missing {pace_code}")
        codes.append(pace_code)
    return _result(family, codes)


def _maybe_long_run(laps: list[dict], result: dict) -> dict:
    if not _is_long(laps):
        return result
    codes = ["continuous_long", "pace_easy_cutoff_1_55"]
    if "talkable" in result.get("reason_codes", []):
        codes.append("talkable")
    return _result("long_run", codes)


def _split_continuous(laps: list[dict], result: dict) -> dict:
    family = result["family"]
    if family == "aerobic":
        return _maybe_long_run(laps, result)
    if family in ("steady", "threshold") and _is_tempo(laps) and not _is_long(laps):
        codes = list(result.get("reason_codes") or [])
        if "continuous_tempo" not in codes:
            codes.append("continuous_tempo")
        return _result("tempo", codes)
    return result


def _is_long(laps: list[dict]) -> bool:
    rules = get_pace_config().classification
    distance = sum(float(lap.get("distance_m") or 0) for lap in laps)
    seconds = sum(float(lap.get("seconds") or 0) for lap in laps)
    return distance + 1e-9 >= rules["long_run_min_m"] or seconds + 1e-9 >= rules["long_run_min_s"]


def _is_tempo(laps: list[dict]) -> bool:
    rules = get_pace_config().classification
    seconds = sum(float(lap.get("seconds") or 0) for lap in laps)
    return seconds + 1e-9 >= rules["tempo_min_s"]


def _decimal_ratio(lap: dict, reference_s: Decimal) -> Decimal | None:
    """Rep pace divided by the reference 800 pace, as a decimal."""
    distance = lap.get("distance_m")
    seconds = lap.get("seconds")
    if isinstance(distance, bool) or isinstance(seconds, bool):
        return None
    if not isinstance(distance, (int, float, Decimal)) or not isinstance(seconds, (int, float, Decimal)):
        return None
    try:
        meters = distance if isinstance(distance, Decimal) else Decimal(str(distance))
        elapsed = seconds if isinstance(seconds, Decimal) else Decimal(str(seconds))
    except (InvalidOperation, ValueError):
        return None
    if not meters.is_finite() or not elapsed.is_finite():
        return None
    if meters <= 0 or elapsed <= 0 or reference_s <= 0:
        return None
    return elapsed * Decimal(800) / (meters * reference_s)


def _most_in_range(laps: list[dict], low: float, high: float) -> bool:
    if not laps:
        return False
    inside = 0
    for lap in laps:
        distance_m = lap.get("distance_m")
        if distance_m is not None and low <= distance_m <= high:
            inside += 1
    return inside * 2 > len(laps)


def _all_in_range(laps: list[dict], low: float, high: float) -> bool:
    if not laps:
        return False
    for lap in laps:
        distance_m = lap.get("distance_m")
        if distance_m is None or not (low <= distance_m <= high):
            return False
    return True


def _share_in_range(laps: list[dict], low: float, high: float) -> bool:
    if not laps:
        return False
    flags = []
    for lap in laps:
        distance_m = lap.get("distance_m")
        flags.append(distance_m is not None and low <= distance_m <= high)
    return _share_true(flags)


def _share_true(flags) -> bool:
    values = list(flags)
    if not values:
        return False
    share = float(get_pace_config().classification["rep_share"])
    return (sum(1 for flag in values if flag) / len(values)) + 1e-9 >= share


def _is_800_m(distance_m: float | None) -> bool:
    if distance_m is None:
        return False
    share = float(get_pace_config().classification_tolerance_share)
    return abs(float(distance_m) - EIGHT_HUNDRED_M) <= EIGHT_HUNDRED_M * share + 1e-9


def _interval_rests(laps: list[dict]) -> list[float] | None:
    """Rests the rules read. None means rest is missing.

    One lap uses that lap's rest. Several laps use the rest after each rep
    except a final 0, which means the session stopped.
    """
    if not laps:
        return []
    if len(laps) == 1:
        rest_s = laps[0].get("rest_s")
        if rest_s is None:
            return None
        return [rest_s]

    rests: list[float] = []
    for lap in laps[:-1]:
        rest_s = lap.get("rest_s")
        if rest_s is None:
            return None
        rests.append(rest_s)
    last = laps[-1].get("rest_s")
    if last is not None and last != 0:
        rests.append(last)
    return rests


def _rep_rests(laps: list[dict]) -> list[float] | None:
    """Interval rests, with a long set break left out of the rep-rest check."""
    rests = _interval_rests(laps)
    if not rests:
        return rests
    set_break = get_pace_config().classification["rest"]["set_break_min_s"]
    short = [value for value in rests if value < set_break]
    if short and any(value >= set_break for value in rests):
        return short
    return rests


def _rest_longer_than(laps: list[dict], seconds: float) -> bool:
    rests = _rep_rests(laps)
    if not rests:
        return False
    return all(rest > seconds for rest in rests)


def _rest_at_least(rests: list[float] | None, seconds: float) -> bool:
    if not rests:
        return False
    return all(rest + 1e-9 >= seconds for rest in rests)


def _rest_between(laps: list[dict], low: float, high: float) -> bool:
    rests = _rep_rests(laps)
    if not rests:
        return False
    return all(low <= rest <= high for rest in rests)


def _rest_between_values(rests: list[float] | None, low: float, high: float) -> bool:
    if not rests:
        return False
    return all(low <= rest <= high for rest in rests)


def _anaerobic_rest_ok(laps: list[dict], rest: dict) -> bool:
    if len(laps) == 1:
        return True
    return _rest_between_values(
        _rep_rests(laps),
        rest["anaerobic_min_s"],
        rest["anaerobic_max_s"],
    )


def _threshold_rest_ok(laps: list[dict]) -> bool:
    if len(laps) == 1:
        return True
    rest = get_pace_config().classification["rest"]
    return _rest_between_values(
        _rep_rests(laps),
        rest["threshold_min_s"],
        rest["threshold_max_s"],
    )
