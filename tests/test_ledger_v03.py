# test_ledger_v03.py — the ledger accepts rio/v0.3 and the support domain.

"""PA7. There is no v0.1-only check.

Every family the rules return is stored. An entry already stored keeps
its version. The support domain is stored and is not a capacity deposit.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.classify import RULE_FAMILIES, classify
from engines.ledger import (
    FAMILY_STORED,
    ONTOLOGY_VERSION,
    SUPPORT_REASON,
    VERSION_KEPT,
    Ledger,
)
from engines.pace_config import get_pace_config
from engines.prescribe import prescribe

ON = date(2026, 10, 17)
PACE_VERSION = "rio/v0.3"


def _row(family: str, version: str, codes: list[str] | None = None) -> dict:
    return {
        "family": family,
        "reason_codes": ["noted"] if codes is None else list(codes),
        "date": ON,
        "source": "rules",
        "ontology_version": version,
    }


def test_rio_v03_is_stored_and_old_entries_keep_v01() -> None:
    ledger = Ledger()
    old = ledger.record_fixture(ROOT / "tests" / "fixtures" / "easy.yml", ON - timedelta(days=1))
    if old["ontology_version"] != "rio/v0.3" or ONTOLOGY_VERSION != "v0.1":
        raise AssertionError(old["ontology_version"])
    if VERSION_KEPT not in old["reason_codes"] or FAMILY_STORED in old["reason_codes"]:
        raise AssertionError(old["reason_codes"])
    held_codes = list(old["reason_codes"])
    pace = get_pace_config().ontology_version
    if pace != PACE_VERSION:
        raise AssertionError(pace)

    fresh = ledger.record(_row("aerobic", PACE_VERSION, ["continuous_easy"]))
    if fresh["ontology_version"] != PACE_VERSION:
        raise AssertionError(fresh["ontology_version"])
    if fresh["dose"] != ledger.capacities["aerobic"]["dose"]:
        raise AssertionError(fresh["dose"])
    if VERSION_KEPT not in fresh["reason_codes"]:
        raise AssertionError(fresh["reason_codes"])
    if old["ontology_version"] != "rio/v0.3" or old["reason_codes"] != held_codes:
        raise AssertionError("the stored fixture entry was rewritten")
    if any(key in fresh for key in ("score", "probability", "readiness", "readiness_score")):
        raise AssertionError(fresh)


def test_every_family_the_rules_return_is_stored() -> None:
    pace = get_pace_config()
    support = str(pace.support["domain"])
    ledger = Ledger()
    families = sorted(set(RULE_FAMILIES) | set(ledger.capacities) | {support})
    for family in families:
        entry = ledger.record(_row(family, "v0.1"))
        if entry["capacity"] != family:
            raise AssertionError(entry)
    stored = {entry["capacity"] for entry in ledger.entries}
    if stored != set(families):
        raise AssertionError(sorted(stored ^ set(families)))
    unsure = classify({"laps": []})
    if unsure["family"] not in RULE_FAMILIES:
        raise AssertionError(unsure)
    unsure["date"] = ON
    unsure["source"] = "rules"
    recorded = ledger.record(unsure)
    if recorded["capacity"] != "unsure" or recorded["ontology_version"] != "rio/v0.3":
        raise AssertionError(recorded)
    if recorded["dose"] is not None or FAMILY_STORED not in recorded["reason_codes"]:
        raise AssertionError(recorded)
    try:
        ledger.record(_row("not_a_family", "v0.1"))
    except ValueError as exc:
        if "not one the rules return" not in str(exc):
            raise AssertionError(str(exc)) from exc
    else:
        raise AssertionError("an unknown family was stored")


def test_support_domain_is_stored_and_is_not_a_deposit() -> None:
    pace = get_pace_config()
    domain = str(pace.support["domain"])
    ledger = Ledger()
    speed = _row("speed", "v0.1", ["work_200_300m"])
    speed["date"] = ON - timedelta(days=2)
    old = ledger.record(speed)
    support = ledger.record(_row(domain, PACE_VERSION, ["noted"]))
    if support["domain"] != domain or support["ontology_version"] != PACE_VERSION:
        raise AssertionError(support)
    if support["moves_anchor"] or support["spends_ceiling"] or support["starts_hold"]:
        raise AssertionError(support)
    if support["dose"] is not None or support["decay_days"] is not None:
        raise AssertionError(support)
    if SUPPORT_REASON not in support["reason_codes"] or FAMILY_STORED not in support["reason_codes"]:
        raise AssertionError(support["reason_codes"])
    if VERSION_KEPT not in support["reason_codes"]:
        raise AssertionError(support["reason_codes"])
    windows = ledger.deposits_on(ON)
    if support in windows["emerging"] or support in windows["decaying"]:
        raise AssertionError(windows)
    if old not in windows["emerging"] and old not in windows["decaying"]:
        raise AssertionError("the capacity entry dropped out of the deposit lists")
    if old["ontology_version"] != "v0.1":
        raise AssertionError(old["ontology_version"])
    for banned in ("score", "probability", "readiness", "readiness_score"):
        if banned in support:
            raise AssertionError(banned)
    try:
        ledger.record({**_row(domain, PACE_VERSION), "readiness": 1})
    except ValueError as exc:
        if "readiness" not in str(exc):
            raise AssertionError(str(exc)) from exc
    else:
        raise AssertionError("readiness was accepted")


def test_a_support_entry_does_not_block_the_next_day() -> None:
    on = ON
    empty = prescribe(Ledger(), on)
    book = Ledger()
    yesterday = _row(str(get_pace_config().support["domain"]), PACE_VERSION)
    yesterday["date"] = on - timedelta(days=1)
    book.record(yesterday)
    result = prescribe(book, on)
    left = [row["template_id"] for row in empty["rows"]]
    right = [row["template_id"] for row in result["rows"]]
    if left != right:
        raise AssertionError((left, right))
    if result["ontology_version"] != "v0.1":
        raise AssertionError(result["ontology_version"])
    if book.entries[0]["ontology_version"] != PACE_VERSION:
        raise AssertionError(book.entries[0]["ontology_version"])
    if len(book.entries) != 1:
        raise AssertionError("prescribe wrote on the caller's ledger")


def test_a_version_outside_the_ledger_is_refused() -> None:
    ledger = Ledger()
    try:
        ledger.record(_row("aerobic", "v0.2"))
    except ValueError as exc:
        text = str(exc)
        if "ledger version" not in text or "v0.1" in text:
            raise AssertionError(text) from exc
    else:
        raise AssertionError("v0.2 was stored")
    if ledger.entries:
        raise AssertionError(ledger.entries)
