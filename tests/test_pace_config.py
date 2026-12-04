# test_pace_config.py — one pace table, checked at load.

"""The shipped file is the contract. A bad file fails before an engine runs."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.pace import FAMILY_FRACTION, PACE_ONTOLOGY_VERSION, WEEKLY_CAP, parse_mark
from engines.time_parse import TIME_800_OUT_OF_RANGE, TimeError
from engines.pace_config import (
    DEFAULT_PATH,
    PaceConfigError,
    get_pace_config,
    load_pace_config,
    number_text,
)


def _mark(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def _bad(tmp_path: Path, text: str) -> None:
    path = tmp_path / "pace.yml"
    path.write_text(text, encoding="utf-8")
    try:
        load_pace_config(path)
    except PaceConfigError:
        return
    raise AssertionError("a bad pace config loaded")


def test_the_shipped_file_is_the_table() -> None:
    """Anchor, multipliers, shares, lines, floor, bands, and the 90–250 range."""
    cfg = get_pace_config()
    if cfg.path.resolve() != DEFAULT_PATH.resolve():
        raise AssertionError(cfg.path)
    if cfg.ontology_version != "rio/v0.3" or PACE_ONTOLOGY_VERSION != cfg.ontology_version:
        raise AssertionError(cfg.ontology_version)
    if cfg.plausible_min != 90 or cfg.plausible_max != 250:
        raise AssertionError((cfg.plausible_min, cfg.plausible_max))
    if not cfg.plausible(90) or not cfg.plausible(250) or cfg.plausible(89) or cfg.plausible(251):
        raise AssertionError("the plausible range is not inclusive")
    if cfg.anchor["window_weeks"] != 8 or cfg.anchor["window_days"] != 56:
        raise AssertionError(cfg.anchor)
    if cfg.anchor["fastest"] != "rio_owned_800" or cfg.anchor["else"] != "profile_mark":
        raise AssertionError(cfg.anchor)
    if cfg.anchor["excluded"] != "strava_derived":
        raise AssertionError(cfg.anchor["excluded"])
    if cfg.anchor["counts"] != ["rio_record", "runner_confirmed"]:
        raise AssertionError(cfg.anchor["counts"])
    if set(FAMILY_FRACTION) != {"mv", "spd", "rr", "se", "an", "ap", "thr", "aer"}:
        raise AssertionError(set(FAMILY_FRACTION))
    for key, fraction in cfg.multipliers.items():
        if FAMILY_FRACTION[key] != fraction:
            raise AssertionError(key)
    if cfg.easy_cutoff != cfg.multipliers["aer"]:
        raise AssertionError("easy drifted from its multiplier")
    if set(cfg.lines) != {"aerobic_power", "threshold"}:
        raise AssertionError(set(cfg.lines))
    for formula in cfg.lines.values():
        if set(formula) != {"intercept", "per_second"}:
            raise AssertionError(formula)
    if cfg.short_rep_families != ("mv", "spd") or cfg.short_rep_pace != "goal":
        raise AssertionError((cfg.short_rep_families, cfg.short_rep_pace))
    if "pace_short_rep_goal" not in cfg.reason_codes:
        raise AssertionError(cfg.reason_codes)
    if cfg.race_rep_floor >= cfg.multipliers["rr"]:
        raise AssertionError(cfg.race_rep_floor)
    if cfg.bands["steady"]["item"] != "MB1" or cfg.support["item"] != "PA8":
        raise AssertionError((cfg.bands["steady"], cfg.support))
    if cfg.support["moves_anchor"] or cfg.support["spends_ceiling"] or cfg.support["starts_hold"]:
        raise AssertionError(cfg.support)
    if WEEKLY_CAP != cfg.weekly_log_cap or cfg.ceiling_per_week >= 1:
        raise AssertionError((WEEKLY_CAP, cfg.ceiling_per_week))
    if cfg.flat_hold_days != 21:
        raise AssertionError(cfg.flat_hold_days)
    if "pace_race_rep_floor_0_90" not in cfg.reason_codes:
        raise AssertionError(cfg.reason_codes)
    if "score" in cfg.raw or "probability" in cfg.raw or "readiness" in cfg.raw:
        raise AssertionError("the pace file stored a score")
    again = get_pace_config()
    if again is not cfg:
        raise AssertionError("the pace config was not cached")
    parse_mark(_mark(cfg.plausible_min))
    parse_mark(_mark(cfg.plausible_max))
    for seconds in (cfg.plausible_min - 1, cfg.plausible_max + 1):
        try:
            parse_mark(_mark(seconds))
        except TimeError as exc:
            if exc.reason != TIME_800_OUT_OF_RANGE or str(exc) != "An 800 is between 1:30 and 4:10.":
                raise AssertionError(exc) from exc
        else:
            raise AssertionError(seconds)


def test_prescriber_classifier_and_ledger_print_the_same_version() -> None:
    """One line, from the pace file, in all three engines."""
    from engines.classify import print_ontology_version as classify_print
    from engines.ledger import print_ontology_version as ledger_print
    from engines.prescribe import print_ontology_version as prescribe_print

    def grab(printer) -> str:
        buf = io.StringIO()
        with redirect_stdout(buf):
            printer()
        return buf.getvalue()

    classify_line = grab(classify_print)
    ledger_line = grab(ledger_print)
    prescribe_line = grab(prescribe_print)
    if not (classify_line == ledger_line == prescribe_line):
        raise AssertionError((classify_line, ledger_line, prescribe_line))
    expected = f"ontology_version: {get_pace_config().ontology_version}\n"
    if classify_line != expected:
        raise AssertionError(classify_line)


def test_a_bad_config_fails_at_startup(tmp_path: Path) -> None:
    """Importing an engine raises when the pace file does not check out."""
    bad = tmp_path / "pace.yml"
    bad.write_text("ontology_version: nope\n", encoding="utf-8")
    env = dict(os.environ)
    env["RIO_PACE_CONFIG"] = str(bad)
    run = subprocess.run(
        [sys.executable, "-c", "import engines.prescribe, engines.pace, engines.classify, engines.ledger"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    if run.returncode == 0:
        raise AssertionError("a bad pace config imported")
    if "ontology_version" not in run.stderr:
        raise AssertionError(run.stderr or run.stdout)


def test_bad_files_are_refused(tmp_path: Path) -> None:
    """Missing pieces, a drifted band, a score key, and an empty range fail."""
    cfg = get_pace_config()
    good = DEFAULT_PATH.read_text(encoding="utf-8")
    _bad(tmp_path, "")
    _bad(tmp_path, good.replace("ontology_version: rio/v0.3", "ontology_version: v0.1", 1))
    _bad(tmp_path, "\t" + good)
    _bad(tmp_path, good.replace("easy_cutoff:", "easy:", 1))
    _bad(tmp_path, good.replace(f"mv: {number_text(cfg.multipliers['mv'])}", "mv: 0.99", 1))
    _bad(tmp_path, good.replace(f"min: {cfg.plausible_min}", f"min: {cfg.plausible_max + 1}", 1))
    _bad(tmp_path, good.replace(f"window_days: {cfg.anchor['window_days']}", "window_days: 40", 1))
    _bad(
        tmp_path,
        good.replace(
            f"race_rep_floor: {number_text(cfg.race_rep_floor)}",
            "race_rep_floor: 1.20",
            1,
        ),
    )
    aerobic = number_text(cfg.lines["aerobic_power"]["intercept"])
    _bad(tmp_path, good.replace(f"intercept: {aerobic}", "intercept: 1.6000", 1))
    _bad(tmp_path, good + "\nscore: 1\n")
    missing = tmp_path / "missing.yml"
    try:
        load_pace_config(missing)
    except PaceConfigError:
        pass
    else:
        raise AssertionError("a missing file loaded")
    loaded = load_pace_config(DEFAULT_PATH)
    if loaded.multipliers["aer"] != Decimal(number_text(get_pace_config().easy_cutoff)):
        raise AssertionError("a second load drifted")


def test_export_prints_the_checked_table() -> None:
    """The export script refuses to run until the file checks out."""
    run = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "export_pace_config.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if run.returncode != 0:
        raise AssertionError(run.stderr)
    payload = json.loads(run.stdout)
    cfg = get_pace_config()
    if payload["ontology_version"] != cfg.ontology_version:
        raise AssertionError(payload["ontology_version"])
    if payload["plausible_800_s"]["min"] != cfg.plausible_min:
        raise AssertionError(payload["plausible_800_s"])
    if payload["multipliers"]["rr"] != number_text(cfg.multipliers["rr"]):
        raise AssertionError(payload["multipliers"])
    if "score" in payload or "probability" in payload or "readiness" in payload:
        raise AssertionError("export added a score")
