# test_support_rules.py — one support session, ACSM rest, Behm stretch.

"""PA8b. The numbers are read from rio/v0.3/support.yml.

A second session is refused. A support family on the ledger is not a
capacity deposit and does not carry a score.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.classify import classify
from engines.ledger import FAMILY_STORED, SUPPORT_REASON, VERSION_KEPT, Ledger
from engines.pace_config import get_pace_config
from engines.prescribe import prescribe
from engines.support_rules import (
    CONFLICTING,
    DEFAULT_PATH,
    DOMAIN_REASON,
    ISOMETRIC_REASON,
    NO_PATTERN,
    ONE_SESSION,
    PROGRAMME_REFUSED,
    REST_OUTSIDE,
    SupportConfigError,
    classify_support,
    get_support_config,
    load_support_config,
    prescribe_support,
)

ON = date(2026, 12, 4)
BANNED = ("score", "probability", "readiness", "readiness_score")


def _cfg():
    return get_support_config()


def _work(reps: list[int] | None = None, holds: list[int] | None = None, **extra) -> dict:
    exercises = []
    for count in reps or []:
        exercises.append({"id": "gm-clamshell", "sets": 3, "reps": count, "load": 0})
    for count in holds or []:
        exercises.append({"id": "ac-iso", "sets": 3, "seconds": count, "load": 0})
    body = {"part": "strength", "exercises": exercises}
    body.update(extra)
    return body


def _assert_clean(row: dict) -> None:
    for key in BANNED:
        if key in row:
            raise AssertionError(key)
    for key in ("weeks", "frequency", "mesocycle", "microcycle", "macrocycle"):
        if key in row:
            raise AssertionError(key)


def test_the_shipped_file_is_the_one_session_table() -> None:
    """ACSM rest, Behm stretch, one session, and the closed reason list."""
    cfg = _cfg()
    if cfg.path.resolve() != DEFAULT_PATH.resolve():
        raise AssertionError(cfg.path)
    if cfg.ontology_version != "rio/v0.3" or cfg.item != "PA8b":
        raise AssertionError((cfg.ontology_version, cfg.item))
    if cfg.domain != get_pace_config().support["domain"]:
        raise AssertionError(cfg.domain)
    if cfg.session_count != 1 or cfg.programme or cfg.running_meters or cfg.hard_sessions:
        raise AssertionError("the file is not one session with no running load")
    if cfg.families != ("strength", "hypertrophy", "power", "endurance", "stretch"):
        raise AssertionError(cfg.families)
    if cfg.isometric_tag != "isometric":
        raise AssertionError(cfg.isometric_tag)
    strength = cfg.acsm_rest["strength"]
    hypertrophy = cfg.acsm_rest["hypertrophy"]
    power = cfg.acsm_rest["power"]
    endurance = cfg.acsm_rest["endurance"]
    if (strength["reps_min"], strength["reps_max"], strength["rest_s_min"], strength["rest_s_max"]) != (1, 6, 180, 300):
        raise AssertionError(strength)
    if (hypertrophy["reps_min"], hypertrophy["reps_max"], hypertrophy["rest_s_min"], hypertrophy["rest_s_max"]) != (6, 12, 60, 120):
        raise AssertionError(hypertrophy)
    if (power["rest_s_min"], power["rest_s_max"]) != (180, 300):
        raise AssertionError(power)
    if (endurance["reps_over"], endurance["rest_s_under"]) != (15, 90):
        raise AssertionError(endurance)
    behm = cfg.behm
    if (behm["prolonged_over_s"], behm["before_power_max_s"], behm["dynamic_at_least_s"]) != (60, 60, 90):
        raise AssertionError(behm)
    if "score" in cfg.raw or "probability" in cfg.raw or "readiness" in cfg.raw:
        raise AssertionError("the support file stored a score")
    again = get_support_config()
    if again is not cfg:
        raise AssertionError("the support config was not cached")


def test_heavy_reps_are_strength_and_the_rest_window_is_prescribed() -> None:
    """1-6 RM, including a session of 6s, uses the 3 to 5 min rest."""
    logged = classify_support(_work([5, 6], rest_s=180))
    if logged["family"] != "strength" or logged["isometric"] or logged["confidence"] != "high":
        raise AssertionError(logged)
    if logged["session_count"] != 1 or logged["programme"]:
        raise AssertionError(logged)
    if logged["ontology_version"] != "rio/v0.3":
        raise AssertionError(logged["ontology_version"])
    if "support_family_strength" not in logged["reason_codes"]:
        raise AssertionError(logged["reason_codes"])
    if "support_acsm_rest_strength" not in logged["reason_codes"] or REST_OUTSIDE in logged["reason_codes"]:
        raise AssertionError(logged["reason_codes"])
    short = classify_support(_work([5], rest_s=120))
    if short["family"] != "strength" or REST_OUTSIDE not in short["reason_codes"]:
        raise AssertionError(short)
    if "support_acsm_rest_strength" in short["reason_codes"]:
        raise AssertionError(short["reason_codes"])
    outside = prescribe_support(short)
    if outside["rest_s_min"] != 180 or outside["rest_s_max"] != 300:
        raise AssertionError(outside)
    if REST_OUTSIDE not in outside["reason_codes"] or "support_acsm_rest_strength" in outside["reason_codes"]:
        raise AssertionError(outside["reason_codes"])
    omitted = classify_support(_work([6]))
    if omitted["family"] != "strength" or "support_acsm_rest_strength" not in omitted["reason_codes"]:
        raise AssertionError(omitted)
    prescribed = prescribe_support(logged)
    _assert_clean(prescribed)
    if prescribed["rest_s_min"] != 180 or prescribed["rest_s_max"] != 300:
        raise AssertionError(prescribed)
    if prescribed["reps_min"] != 1 or prescribed["reps_max"] != 6:
        raise AssertionError(prescribed)
    if prescribed["session_count"] != 1 or prescribed["programme"] or prescribed["running_meters"] or prescribed["hard_sessions"]:
        raise AssertionError(prescribed)
    if prescribed["moves_anchor"] or prescribed["spends_ceiling"] or prescribed["starts_hold"]:
        raise AssertionError(prescribed)
    if ONE_SESSION not in prescribed["reason_codes"] or DOMAIN_REASON not in prescribed["reason_codes"]:
        raise AssertionError(prescribed["reason_codes"])


def test_hypertrophy_endurance_and_a_gap_rep() -> None:
    """6-12 that is not all heavy is hypertrophy. Past 15 is endurance. 13 matches none."""
    mixed = classify_support(_work([6, 12], rest_s=90))
    if mixed["family"] != "hypertrophy" or mixed["isometric"]:
        raise AssertionError(mixed)
    if "support_acsm_rest_hypertrophy" not in mixed["reason_codes"]:
        raise AssertionError(mixed["reason_codes"])
    prescribed = prescribe_support(mixed)
    if (prescribed["rest_s_min"], prescribed["rest_s_max"]) != (60, 120):
        raise AssertionError(prescribed)
    long = classify_support(_work([16, 20], rest_s=89))
    if long["family"] != "endurance" or "support_acsm_rest_endurance" not in long["reason_codes"]:
        raise AssertionError(long)
    edge = classify_support(_work([16], rest_s=90))
    if edge["family"] != "endurance" or REST_OUTSIDE not in edge["reason_codes"]:
        raise AssertionError(edge)
    endurance = prescribe_support(long)
    if endurance["reps_over"] != 15 or endurance["rest_s_under"] != 90:
        raise AssertionError(endurance)
    gap = classify_support(_work([13]))
    if gap["family"] != "unsure" or gap["reason_codes"] != [NO_PATTERN] or gap["confidence"] != "unsure":
        raise AssertionError(gap)
    try:
        prescribe_support(gap)
    except ValueError as exc:
        if str(exc) != NO_PATTERN:
            raise AssertionError(str(exc)) from exc
    else:
        raise AssertionError("a gap rep was prescribed")


def test_plyo_is_power_and_a_hold_is_the_isometric_tag() -> None:
    """The plyo part is power even at heavy reps. A hold sets the tag."""
    plyo = classify_support({"part": "plyo", "exercises": [{"id": "ac-pogo", "sets": 3, "reps": 4, "load": 0}]})
    if plyo["family"] != "power" or plyo["isometric"]:
        raise AssertionError(plyo)
    power = prescribe_support(plyo)
    if (power["rest_s_min"], power["rest_s_max"]) != (180, 300):
        raise AssertionError(power)
    if "reps_min" in power:
        raise AssertionError("power invented a rep band")
    held = classify_support(_work(holds=[30]))
    if held["family"] != "strength" or not held["isometric"]:
        raise AssertionError(held)
    if ISOMETRIC_REASON not in held["reason_codes"]:
        raise AssertionError(held["reason_codes"])
    both = classify_support(_work([12], holds=[30], rest_s=90))
    if both["family"] != "hypertrophy" or not both["isometric"]:
        raise AssertionError(both)
    logged = {
        "part": "strength",
        "items": [{"id": "gm-clamshell"}, {"id": "ac-iso"}],
        "result": [
            {"id": "gm-clamshell", "sets": 3, "reps": 12, "load": 0},
            {"id": "ac-iso", "sets": 3, "seconds": 30, "load": 12.5},
        ],
    }
    from_log = classify_support(logged)
    if from_log["family"] != "hypertrophy" or not from_log["isometric"]:
        raise AssertionError(from_log)
    stored = {
        "part": "strength",
        "result": {
            "ontology_version": "rio/v0.3",
            "reason_code": DOMAIN_REASON,
            "exercises": [{"id": "ac-iso", "sets": 3, "seconds": 20, "load": 0}],
        },
    }
    from_store = classify_support(stored)
    if from_store["family"] != "strength" or not from_store["isometric"]:
        raise AssertionError(from_store)


def test_behm_stretch_bounds() -> None:
    """Under the bound before power, over it, a separate session, and dynamic work."""
    under = classify_support({"stretch": {"kind": "static", "seconds_per_muscle": 60, "before_power": True}})
    over = classify_support({"stretch": {"kind": "static", "seconds_per_muscle": 61, "before_power": True}})
    separate = classify_support({"part": "stretch", "stretch": {"kind": "static", "seconds_per_muscle": 90}})
    dynamic = classify_support({"stretch": {"kind": "dynamic", "seconds_per_muscle": 90}})
    short = classify_support({"stretch": {"kind": "dynamic", "seconds_per_muscle": 89}})
    if under["family"] != "stretch" or "support_behm_static_under_60s" not in under["reason_codes"]:
        raise AssertionError(under)
    if "support_behm_static_over_60s" not in over["reason_codes"]:
        raise AssertionError(over)
    if separate["family"] != "stretch" or "support_behm_static_separate" not in separate["reason_codes"]:
        raise AssertionError(separate)
    if "support_behm_dynamic" not in dynamic["reason_codes"]:
        raise AssertionError(dynamic)
    if "support_behm_dynamic_short" not in short["reason_codes"]:
        raise AssertionError(short)
    for row in (under, over, separate, dynamic, short):
        if row["isometric"] or row["session_count"] != 1 or row["programme"]:
            raise AssertionError(row)
    prescribed = prescribe_support(under)
    _assert_clean(prescribed)
    if (prescribed["prolonged_over_s"], prescribed["before_power_max_s"], prescribed["dynamic_at_least_s"]) != (60, 60, 90):
        raise AssertionError(prescribed)
    if "rest_s_min" in prescribed:
        raise AssertionError("a stretch session was given a lifting rest")


def test_two_families_or_a_programme_is_not_one_session() -> None:
    """Mixed bands, a named zone that disagrees, and a week are refused."""
    mixed = classify_support(_work([4, 10]))
    if mixed["family"] != "unsure" or mixed["reason_codes"] != [CONFLICTING]:
        raise AssertionError(mixed)
    named = classify_support(_work([4], part="hypertrophy"))
    if named["family"] != "unsure" or CONFLICTING not in named["reason_codes"]:
        raise AssertionError(named)
    reps_and_stretch = classify_support({**_work([8]), "stretch": {"kind": "static", "seconds_per_muscle": 30}})
    if reps_and_stretch["family"] != "unsure" or CONFLICTING not in reps_and_stretch["reason_codes"]:
        raise AssertionError(reps_and_stretch)
    week = classify_support({"weeks": 4, "exercises": [{"id": "gm-clamshell", "sets": 3, "reps": 5, "load": 0}]})
    many = classify_support({"sessions": [_work([5]), _work([8])]})
    if week["reason_codes"] != [PROGRAMME_REFUSED] or many["reason_codes"] != [PROGRAMME_REFUSED]:
        raise AssertionError((week, many))
    if not week["programme"] or "session_count" in week or not many["programme"]:
        raise AssertionError((week, many))
    one = classify_support({"sessions": [_work([5])]})
    if one["family"] != "strength" or one["programme"]:
        raise AssertionError(one)
    try:
        prescribe_support({"sessions": [_work([5]), _work([8])]})
    except ValueError as exc:
        if str(exc) != PROGRAMME_REFUSED:
            raise AssertionError(str(exc)) from exc
    else:
        raise AssertionError("a programme was prescribed")
    try:
        classify_support({"exercises": [{"id": "gm-clamshell", "sets": 3, "reps": 5, "load": 0}], "score": 1})
    except ValueError as exc:
        if "score" not in str(exc):
            raise AssertionError(str(exc)) from exc
    else:
        raise AssertionError("a score was classified")


def test_the_ledger_stores_each_support_family_and_not_as_a_deposit() -> None:
    """The tag is stored. The running menu for the next day stays the same."""
    ledger = Ledger()
    speed = {
        "family": "speed",
        "reason_codes": ["work_200_300m"],
        "date": ON - timedelta(days=2),
        "source": "rules",
        "ontology_version": "v0.1",
    }
    old = ledger.record(speed)
    held = list(old["reason_codes"])
    for family, isometric in (
        ("strength", True),
        ("hypertrophy", False),
        ("power", False),
        ("endurance", False),
        ("stretch", False),
    ):
        classified = prescribe_support({"family": family, "isometric": isometric, "reason_codes": []})
        classified["date"] = ON
        classified["source"] = "rules"
        entry = ledger.record(classified)
        if entry["capacity"] != family or entry["domain"] != "support":
            raise AssertionError(entry)
        if entry["isometric"] is not isometric:
            raise AssertionError(entry)
        if entry["dose"] is not None or entry["running_meters"] or entry["hard_sessions"]:
            raise AssertionError(entry)
        if entry["moves_anchor"] or entry["spends_ceiling"] or entry["starts_hold"]:
            raise AssertionError(entry)
        if entry["ontology_version"] != "rio/v0.3":
            raise AssertionError(entry["ontology_version"])
        for code in (SUPPORT_REASON, FAMILY_STORED, VERSION_KEPT, f"support_family_{family}", ONE_SESSION):
            if code not in entry["reason_codes"]:
                raise AssertionError((family, entry["reason_codes"]))
        if isometric and ISOMETRIC_REASON not in entry["reason_codes"]:
            raise AssertionError(entry["reason_codes"])
        if not isometric and ISOMETRIC_REASON in entry["reason_codes"]:
            raise AssertionError(entry["reason_codes"])
        _assert_clean(entry)
    windows = ledger.deposits_on(ON)
    support_entries = [entry for entry in ledger.entries if entry is not old]
    for entry in support_entries:
        if entry in windows["emerging"] or entry in windows["decaying"]:
            raise AssertionError(entry)
    if old not in windows["emerging"] and old not in windows["decaying"]:
        raise AssertionError("the capacity entry dropped out")
    if old["ontology_version"] != "v0.1" or old["reason_codes"] != held:
        raise AssertionError("the v0.1 entry was rewritten")
    if "isometric" in old:
        raise AssertionError(old)
    speed_only = Ledger()
    speed_only.record(dict(speed))
    base = prescribe(speed_only, ON)
    followed = prescribe(ledger, ON)
    if [row["template_id"] for row in base["rows"]] != [row["template_id"] for row in followed["rows"]]:
        raise AssertionError("a support family changed the running menu")
    try:
        ledger.record({**speed, "date": ON, "isometric": True})
    except ValueError as exc:
        if "isometric" not in str(exc):
            raise AssertionError(str(exc)) from exc
    else:
        raise AssertionError("a running family took the isometric tag")


def test_a_running_classification_is_not_a_support_family() -> None:
    """classify() still labels a run. The support file is a different table."""
    result = classify({"laps": [{"distance_m": 5000, "seconds": 1500, "rest_s": 0}]})
    if result["family"] in _cfg().families or result.get("isometric"):
        raise AssertionError(result)
    if result["ontology_version"] != "rio/v0.3":
        raise AssertionError(result["ontology_version"])


def test_a_bad_support_file_fails_at_load(tmp_path: Path) -> None:
    """A second session, or a score, is not a support table."""
    shipped = DEFAULT_PATH.read_text(encoding="utf-8")
    two = tmp_path / "two.yml"
    two.write_text(shipped.replace("count: 1", "count: 2", 1), encoding="utf-8")
    scored = tmp_path / "score.yml"
    scored.write_text(shipped + "\nscore: 1\n", encoding="utf-8")
    for path in (two, scored):
        try:
            load_support_config(path)
        except SupportConfigError:
            continue
        raise AssertionError(f"{path.name} loaded")
