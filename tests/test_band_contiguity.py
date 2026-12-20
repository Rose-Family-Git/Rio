# test_band_contiguity.py — the bands meet, and a continuous run is labeled.

"""MB1. The bands cover every pace.

The loader checks the cover for every whole second in range. This file
checks that cover again. A continuous run takes the one band its pace
falls in when no rep rule claimed it, so the run is not unsure because
of its pace. Steady is the open span between the threshold line and the
easy cutoff.
"""

from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.classify import STRONG_SLOWER_MAX, classify
from engines.explain import explain
from engines.ledger import FAMILY_STORED, Ledger, is_capacity_deposit
from engines.pace import family_fraction, parse_mark, reference_800
from engines.pace_config import (
    DEFAULT_PATH,
    PaceConfigError,
    get_pace_config,
    load_pace_config,
    number_text,
)

ON = date(2026, 8, 1)
MARKS = (90, 150, 210, 250)
BANNED = ("score", "probability", "readiness", "readiness_score")
FAMILY = {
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
PACE_CODE = {
    "anaerobic": "pace_band_anaerobic",
    "aerobic_power": "pace_line_aerobic_power",
    "threshold": "pace_line_threshold",
    "steady": "pace_band_steady",
    "easy": "pace_easy_cutoff_1_55",
}


def _clock(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def _athlete(seconds: int) -> dict:
    return {"profile_mark": _clock(seconds)}


def _check(result: dict) -> None:
    for key in BANNED:
        if key in result:
            raise AssertionError(key)
    if result["ontology_version"] != "rio/v0.3":
        raise AssertionError(result["ontology_version"])
    if result["confidence"] not in ("high", "medium", "unsure"):
        raise AssertionError(result["confidence"])
    if "conflicting_rules" in result["reason_codes"]:
        raise AssertionError(result)


def _owners(spans, ratio: Decimal) -> list[str]:
    found = []
    for span in spans:
        if span.low is not None:
            if span.low_inclusive:
                if ratio < span.low:
                    continue
            elif ratio <= span.low:
                continue
        if span.high is not None:
            if span.high_inclusive:
                if ratio > span.high:
                    continue
            elif ratio >= span.high:
                continue
        found.append(span.band)
    return found


def _probe(span, cfg) -> Decimal:
    """A ratio inside the span. Max velocity uses its own fraction."""
    if span.band == "max_velocity":
        return cfg.multipliers["mv"]
    if span.low is not None and span.high is not None and span.low == span.high:
        return span.low
    if span.high is None:
        return span.low
    return (span.low + span.high) / 2


def _run(meters: int, ratio: Decimal, athlete: dict, rest: int = 0, reps: int = 1) -> dict:
    ref = reference_800(athlete, ON)["seconds"]
    laps = []
    for index in range(reps):
        elapsed = float(ref * ratio * Decimal(meters) / Decimal(800))
        lap_rest = 0 if index == reps - 1 else rest
        laps.append({"distance_m": meters, "seconds": elapsed, "rest_s": lap_rest})
    return {"laps": laps}


def _expect_continuous(result: dict, band: str) -> None:
    _check(result)
    if result["family"] == "unsure":
        raise AssertionError((band, result))
    if result["confidence"] not in ("high", "medium"):
        raise AssertionError(result)
    if band == "threshold":
        if result["family"] != "threshold" or "pace_line_threshold" not in result["reason_codes"]:
            raise AssertionError(result)
        if "continuous_pace" in result["reason_codes"]:
            raise AssertionError(result)
        return
    if band == "easy":
        if result["family"] != "aerobic" or "continuous_easy" not in result["reason_codes"]:
            raise AssertionError(result)
        return
    if band == "steady":
        if result["family"] != "steady":
            raise AssertionError(result)
        if result["reason_codes"] != ["continuous_pace", "pace_band_steady"]:
            raise AssertionError(result["reason_codes"])
        return
    if result["family"] != FAMILY[band] or "continuous_pace" not in result["reason_codes"]:
        raise AssertionError((band, result))
    pace_code = PACE_CODE.get(band)
    if pace_code is not None and pace_code not in result["reason_codes"]:
        raise AssertionError(result["reason_codes"])


def test_the_bands_meet_at_every_second() -> None:
    """Fast to slow, every ratio sits in one band. Steady is the open span."""
    cfg = get_pace_config()
    if "pace_band_steady" not in cfg.reason_codes:
        raise AssertionError(cfg.reason_codes)
    clocks = [Decimal(seconds) for seconds in range(cfg.plausible_min, cfg.plausible_max + 1)]
    clocks.append(parse_mark("2:02.90"))
    for seconds in clocks:
        spans = cfg.pace_intervals(seconds)
        if tuple(span.band for span in spans) != tuple(cfg.bands):
            raise AssertionError((seconds, [span.band for span in spans]))
        if spans[0].low is not None or spans[-1].high is not None:
            raise AssertionError("the cover is bounded")
        for left, right in zip(spans, spans[1:]):
            if left.high is None or left.high != right.low:
                raise AssertionError((seconds, left, right))
            if left.high_inclusive == right.low_inclusive:
                raise AssertionError((seconds, left.band, right.band))
        line = family_fraction("thr", seconds)
        by_name = {span.band: span for span in spans}
        steady = by_name["steady"]
        threshold = by_name["threshold"]
        easy = by_name["easy"]
        share = cfg.classification_tolerance_share
        if steady.low != line * (1 + share) or steady.high != cfg.easy_cutoff:
            raise AssertionError((seconds, steady, line))
        if steady.low_inclusive or steady.high_inclusive:
            raise AssertionError(steady)
        if threshold.low != line * (1 - share) or threshold.high != line * (1 + share):
            raise AssertionError(threshold)
        if not threshold.low_inclusive or not threshold.high_inclusive:
            raise AssertionError(threshold)
        if easy.low != cfg.easy_cutoff or easy.high is not None or not easy.low_inclusive:
            raise AssertionError(easy)
        gap = (cfg.multipliers["mv"] + cfg.multipliers["spd"]) / 2
        probes = [gap, cfg.easy_cutoff + cfg.tolerance_share]
        for span in spans:
            probe = _probe(span, cfg)
            probes.append(probe)
            if span.low is not None:
                probes.append(span.low)
            if span.high is not None:
                probes.append(span.high)
        for ratio in probes:
            owners = _owners(spans, ratio)
            labeled = cfg.band_for_ratio(ratio, seconds)
            if owners != [labeled]:
                raise AssertionError((seconds, ratio, owners, labeled))
        if cfg.band_for_ratio(gap, seconds) != "max_velocity":
            raise AssertionError((seconds, gap))
        if cfg.band_for_ratio((line + cfg.easy_cutoff) / 2, seconds) != "steady":
            raise AssertionError(seconds)


def test_a_continuous_run_is_not_unsure_because_of_its_pace() -> None:
    """Every band on a continuous run has a family. The steady span is steady."""
    cfg = get_pace_config()
    for seconds in MARKS:
        athlete = _athlete(seconds)
        ref = reference_800(athlete, ON)["seconds"]
        if ref != Decimal(seconds):
            raise AssertionError((seconds, ref))
        spans = cfg.pace_intervals(seconds)
        for span in spans:
            result = classify(_run(2000, _probe(span, cfg), athlete), athlete, ON)
            _expect_continuous(result, span.band)
        slower = classify(_run(2000, cfg.easy_cutoff + cfg.tolerance_share, athlete), athlete, ON)
        _check(slower)
        if slower["family"] != "aerobic" or slower["confidence"] not in ("high", "medium"):
            raise AssertionError(slower)
        between = (cfg.multipliers["mv"] + cfg.multipliers["spd"]) / 2
        filled = classify(_run(2000, between, athlete), athlete, ON)
        _expect_continuous(filled, "max_velocity")


def test_steady_is_the_span_and_a_rep_there_stays_unlabeled() -> None:
    """1000 m slower than the threshold window is not aerobic power. A 400 m rep stays unsure."""
    cfg = get_pace_config()
    athlete = _athlete(cfg.plausible_max)
    ref = reference_800(athlete, ON)["seconds"]
    line = family_fraction("thr", ref)
    cap = Decimal(str(STRONG_SLOWER_MAX))
    low = line + line * cfg.tolerance_share
    if not (low < cap < cfg.easy_cutoff):
        raise AssertionError((low, cap, cfg.easy_cutoff))
    inside_cap = (low + cap) / 2
    past_cap = (cap + cfg.easy_cutoff) / 2

    power = classify(_run(1000, inside_cap, athlete), athlete, ON)
    _check(power)
    if power["family"] == "aerobic_power":
        raise AssertionError(power)
    steady = classify(_run(2000, inside_cap, athlete), athlete, ON)
    _expect_continuous(steady, "steady")
    paragraph = explain(steady)
    if "steady" not in paragraph.lower() or "band" not in paragraph.lower():
        raise AssertionError(paragraph)
    if "unsure" in paragraph.lower() or "score" in paragraph.lower():
        raise AssertionError(paragraph)

    for meters in (1000, 2000):
        labeled = classify(_run(meters, past_cap, athlete), athlete, ON)
        _expect_continuous(labeled, "steady")

    reps = classify(_run(400, past_cap, athlete, rest=45, reps=4), athlete, ON)
    _check(reps)
    if reps["family"] != "unsure" or reps["reason_codes"] != ["no_pattern"]:
        raise AssertionError(reps)

    ledger = Ledger()
    steady["date"] = ON
    steady["source"] = "rules"
    entry = ledger.record(steady)
    if entry["capacity"] != "steady" or entry["dose"] != ledger.capacities["steady"]["dose"]:
        raise AssertionError(entry)
    if "pace_band_steady" not in entry["reason_codes"] or FAMILY_STORED in entry["reason_codes"]:
        raise AssertionError(entry["reason_codes"])
    if not is_capacity_deposit(entry):
        raise AssertionError(entry)
    windows = ledger.deposits_on(ON)
    if entry in windows["emerging"] or entry in windows["decaying"]:
        raise AssertionError(windows)
    for key in BANNED:
        if key in entry:
            raise AssertionError(key)


def test_a_crossed_line_fails_when_the_file_loads(tmp_path: Path) -> None:
    """A threshold line that is not faster than easy is refused at load."""
    cfg = get_pace_config()
    text = DEFAULT_PATH.read_text(encoding="utf-8")
    old = f"intercept: {number_text(cfg.lines['threshold']['intercept'])}"
    slow = cfg.easy_cutoff + cfg.lines["threshold"]["per_second"] * Decimal(cfg.plausible_max)
    slow += Decimal(1)
    bad = text.replace(old, f"intercept: {number_text(slow)}", 1)
    if bad == text:
        raise AssertionError("the threshold line was not in the file")
    path = tmp_path / "pace.yml"
    path.write_text(bad, encoding="utf-8")
    try:
        load_pace_config(path)
    except PaceConfigError as exc:
        message = str(exc)
        if "out of order" not in message and "gap" not in message:
            raise AssertionError(message) from exc
    else:
        raise AssertionError("a pace file with a gap loaded")
