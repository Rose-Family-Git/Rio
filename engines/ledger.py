# ledger.py — stored classifications, each with ontology_version.

"""One ledger entry per classification.

Dose, expression window, decay, and recovery cost are copied from capacities.yml.
target_date and limiting_capacities stay unknown, as written in goal.yml.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from db.load import parse_fixture
from engines.classify import RULE_FAMILIES, classify
from engines.pace_config import get_pace_config
from engines.pace_config import print_ontology_version as print_pace_ontology
from engines.support_rules import ISOMETRIC_REASON, get_support_config

ROOT = Path(__file__).resolve().parent.parent
PAPER = ROOT / "rio" / "v0.1"
CAPACITIES_PATH = PAPER / "capacities.yml"
GOAL_PATH = PAPER / "goal.yml"
FIXTURES_DIR = ROOT / "tests" / "fixtures"
ONTOLOGY_VERSION = PAPER.name

_SPAN = re.compile(r"^(\d+)-(\d+)$")
_INT = re.compile(r"^-?\d+$")
_FLOAT = re.compile(r"^-?\d+\.\d+$")
_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# A rio/v0.3 entry keeps the version the classification named.
VERSION_KEPT = "ledger_version_kept"
# A family the rules return is stored even when capacities.yml has no row.
FAMILY_STORED = "ledger_family_stored"
# The support domain leaves the anchor, the ceiling, and the hold alone.
SUPPORT_REASON = "pace_support_domain"
_BANNED_ENTRY_KEYS = ("score", "probability", "readiness", "readiness_score")


def print_ontology_version() -> None:
    """The pace contract version. The prescriber and the classifier print this line."""
    print_pace_ontology()


def accepted_versions() -> frozenset[str]:
    """Versions a ledger entry may keep.

    `v0.1` is the paper folder. `rio/v0.3` is the pace file. A stored
    entry keeps the one it was recorded with.
    """
    return frozenset({ONTOLOGY_VERSION, get_pace_config().ontology_version})


def is_capacity_deposit(entry: dict) -> bool:
    """True when the entry copied a capacity row.

    The support domain and a family with no capacity row are not deposits.
    They do not emerge, decay, or set a recovery cost.
    """
    window = entry.get("expression_window_days")
    decay = entry.get("decay_days")
    cost = entry.get("recovery_cost")
    return window not in (None, "") and decay not in (None, "") and cost not in (None, "")


# Fields copied onto an entry. Description is paper text, not an entry field.
CAPACITY_FIELDS = (
    "dose",
    "expression_window_days",
    "decay_days",
    "recovery_cost",
)


def load_paper(path: Path) -> dict:
    """Read a v0.1 paper file. Values stay as written, including unknown."""
    root: dict = {}
    current: dict | None = None
    text = Path(path).read_text(encoding="utf-8")
    for line_number, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        if "\t" in raw:
            raise ValueError(f"{path} line {line_number}: tab indent")
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        if ":" not in line:
            raise ValueError(f"{path} line {line_number}: expected key: value")
        key, value = line.split(":", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"{path} line {line_number}: missing key")
        value = value.strip()
        if indent == 0:
            if value == "":
                current = {}
                root[key] = current
            else:
                root[key] = _scalar(value)
                current = None
        elif isinstance(current, dict):
            if value == "":
                raise ValueError(f"{path} line {line_number}: nested block")
            current[key] = _scalar(value)
        else:
            raise ValueError(f"{path} line {line_number}: value without a block")
    return root


def load_capacities(path: Path | None = None) -> dict:
    """Capacity rows from capacities.yml. Missing fields are not filled in."""
    paper = CAPACITIES_PATH if path is None else Path(path)
    rows = load_paper(paper)
    for name, body in rows.items():
        if not isinstance(body, dict):
            raise ValueError(f"{name} has no fields in {paper}")
        for field in CAPACITY_FIELDS:
            if field not in body:
                raise ValueError(f"{name} is missing {field} in {paper}")
        if isinstance(body["dose"], bool) or not isinstance(body["dose"], (int, float)):
            raise ValueError(f"{name} dose is not a number in {paper}")
        _span(str(body["expression_window_days"]))
        _span(str(body["decay_days"]))
        if not str(body["recovery_cost"]).strip():
            raise ValueError(f"{name} recovery_cost is empty in {paper}")
    return rows


def load_goal(path: Path | None = None) -> dict:
    """Goal rows from goal.yml. unknown stays the word unknown."""
    paper = GOAL_PATH if path is None else Path(path)
    return load_paper(paper)


class Ledger:
    """Stored classifications. Each entry keeps the version it was recorded with."""

    def __init__(
        self,
        capacities_path: Path | None = None,
        goal_path: Path | None = None,
    ) -> None:
        self.capacities = load_capacities(capacities_path)
        self.goal = load_goal(goal_path)
        self.entries: list[dict] = []

    def record(self, classification: dict) -> dict:
        """Write one entry for a classification result.

        The result carries family, reason codes, date, and source.
        A capacity family copies dose and windows from that row.
        Every family the classifier returns is stored, and so is the
        support domain, including when capacities.yml has no row.
        A support family from classify_support is stored the same way,
        with the isometric tag when the session was a hold.
        The ontology version on the classification is the version stored.
        Entries already on the ledger are left as they were.
        """
        pace = get_pace_config()
        support_cfg = get_support_config()
        for banned in _BANNED_ENTRY_KEYS:
            if banned in classification:
                raise ValueError(f"{banned} is not a ledger field")
        if classification.get("programme") is True:
            raise ValueError("support_programme_refused")
        family = str(_required(classification, "family")).strip()
        if not family:
            raise ValueError("family is empty")
        support_domain = str(pace.support["domain"]).strip()
        support_families = set(support_cfg.families)
        overlap = support_families & (set(self.capacities) | set(RULE_FAMILIES) | {support_domain})
        if overlap:
            raise ValueError(f"support family collides with a running family: {sorted(overlap)}")
        known = set(self.capacities) | set(RULE_FAMILIES) | {support_domain} | support_families
        if family not in known:
            raise ValueError(f"family {family} is not one the rules return")
        support_family = family in support_families
        isometric = _support_tag(classification, support_family or family == support_domain)
        version = _version(classification)
        if version not in accepted_versions():
            raise ValueError(f"ontology_version {version} is not a ledger version")
        if SUPPORT_REASON not in pace.reason_codes:
            raise ValueError(f"{pace.path} is missing {SUPPORT_REASON}")
        source = str(_required(classification, "source")).strip()
        if not source:
            raise ValueError("source is empty")
        reason_codes = _required(classification, "reason_codes")
        if not isinstance(reason_codes, (list, tuple)):
            raise ValueError("reason_codes must be a list")

        codes = [str(code) for code in reason_codes]
        if version != ONTOLOGY_VERSION:
            _append_code(codes, VERSION_KEPT)
        if family not in self.capacities:
            _append_code(codes, FAMILY_STORED)
        if family == support_domain or support_family:
            _append_code(codes, SUPPORT_REASON)
        if isometric:
            _append_code(codes, ISOMETRIC_REASON)

        if family in self.capacities:
            rules = self.capacities[family]
            entry = {
                "capacity": family,
                "dose": rules["dose"],
                "expression_window_days": rules["expression_window_days"],
                "decay_days": rules["decay_days"],
                "recovery_cost": rules["recovery_cost"],
                "ontology_version": version,
                "source": source,
                "date": _as_date(_required(classification, "date")).isoformat(),
                "reason_codes": codes,
            }
        else:
            entry = {
                "capacity": family,
                "dose": None,
                "expression_window_days": None,
                "decay_days": None,
                "recovery_cost": None,
                "ontology_version": version,
                "source": source,
                "date": _as_date(_required(classification, "date")).isoformat(),
                "reason_codes": codes,
            }
            if family == support_domain or support_family:
                entry["domain"] = support_domain
                entry["moves_anchor"] = pace.support["moves_anchor"]
                entry["spends_ceiling"] = pace.support["spends_ceiling"]
                entry["starts_hold"] = pace.support["starts_hold"]
            if support_family:
                entry["isometric"] = isometric
                entry["running_meters"] = support_cfg.running_meters
                entry["hard_sessions"] = support_cfg.hard_sessions
            elif family == support_domain and "isometric" in classification:
                entry["isometric"] = isometric
        self.entries.append(entry)
        return entry

    def record_fixture(self, path: Path, on, athlete: object = None) -> dict:
        """Classify one fixture file and write one entry.

        The session date is `on`. That date is the day the reference 800
        is read. Fixture files do not contain a date. Source is the source
        written on the fixture. With no athlete, the profile mark is
        current_mark on this ledger's goal.
        """
        payload = parse_fixture(Path(path).read_text(encoding="utf-8"))
        who = athlete if athlete is not None else _profile_athlete(self.goal)
        result = classify(payload, who, on)
        result["date"] = on
        result["source"] = payload["source"]
        return self.record(result)

    def record_fixtures(self, on, directory: Path | None = None) -> list[dict]:
        """Classify each fixture in tests/fixtures and write one entry each."""
        folder = FIXTURES_DIR if directory is None else Path(directory)
        paths = sorted(folder.glob("*.yml"))
        if not paths:
            raise ValueError(f"no fixtures in {folder}")
        return [self.record_fixture(path, on) for path in paths]

    def deposits_on(self, day) -> dict[str, list[dict]]:
        """Return which deposits are still emerging and which are decaying.

        Emerging: the day falls inside expression_window_days.
        Decaying: the day falls inside decay_days.
        Both spans are counted from the entry date. The entry date is day 0.
        The spans in capacities.yml are inclusive.
        The support domain and any other non-deposit are left out.
        """
        when = _as_date(day)
        emerging: list[dict] = []
        decaying: list[dict] = []
        for entry in self.entries:
            if not is_capacity_deposit(entry):
                continue
            elapsed = (when - date.fromisoformat(entry["date"])).days
            if elapsed < 0:
                continue
            express_lo, express_hi = _span(str(entry["expression_window_days"]))
            decay_lo, decay_hi = _span(str(entry["decay_days"]))
            if express_lo <= elapsed <= express_hi:
                emerging.append(entry)
            if decay_lo <= elapsed <= decay_hi:
                decaying.append(entry)
        return {"emerging": emerging, "decaying": decaying}


def _profile_athlete(goal: object) -> dict | None:
    """The ledger profile mark, when the goal file has one."""
    if not isinstance(goal, dict):
        return None
    mark = goal.get("current_mark")
    if not isinstance(mark, str):
        return None
    text = mark.strip()
    if not text or text == "unknown":
        return None
    return {"profile_mark": text}


def _support_tag(classification: dict, allowed: bool) -> bool:
    """The isometric tag. It is only stored on a support family."""
    if "isometric" not in classification:
        return False
    tag = classification.get("isometric")
    if not isinstance(tag, bool):
        raise ValueError("isometric tag is not true or false")
    if tag and not allowed:
        raise ValueError("isometric is a support tag")
    if not allowed:
        return False
    return tag


def _version(classification: dict) -> str:
    """The version on the classification, or the paper version when it is omitted."""
    raw = classification.get("ontology_version", ONTOLOGY_VERSION)
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("ontology_version is empty")
    return raw.strip()


def _append_code(codes: list[str], code: str) -> None:
    if code not in codes:
        codes.append(code)


def _required(classification: dict, key: str):
    if key not in classification:
        raise ValueError(f"{key} is missing")
    return classification[key]


def _scalar(value: str):
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1]
    if _INT.fullmatch(text):
        return int(text)
    if _FLOAT.fullmatch(text):
        return float(text)
    return text


def _span(text: str) -> tuple[int, int]:
    """Inclusive day span as written, such as 1-3."""
    match = _SPAN.fullmatch(text.strip())
    if match is None:
        raise ValueError(f"day span is not a paper range: {text!r}")
    start = int(match.group(1))
    end = int(match.group(2))
    if start > end:
        raise ValueError(f"day span is reversed: {text!r}")
    return start, end


def _as_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1]
        if _ISO_DAY.fullmatch(text):
            return date.fromisoformat(text)
        if "T" in text:
            return datetime.fromisoformat(text).date()
    raise ValueError(f"date is not a calendar date: {value!r}")
