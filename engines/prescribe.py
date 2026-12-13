# prescribe.py — next 800m session from ledger labels. Rules only.

"""One to three template ids from the frozen menu.

Reads constraints.yml, the Phase 1 template files, the goal object, and the
ledger. Absolute rules run first. Preferences only rank templates those rules
already allowed. Parameters are copied from the recipe.
"""

from __future__ import annotations

import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.ledger import ONTOLOGY_VERSION, Ledger, accepted_versions, is_capacity_deposit
from engines.pace_config import get_pace_config
from engines.pace_config import print_ontology_version as print_pace_ontology

PAPER = ROOT / "rio" / "v0.1"
CONSTRAINTS_PATH = PAPER / "constraints.yml"
MENU_DIR = ROOT / "rio" / "templates" / "800m"
FIXTURES_DIR = ROOT / "tests" / "fixtures"

# The next one to three days. One template each day.
MAX_DAYS = 3

PARAMETER_KEYS = (
    "id",
    "name",
    "family",
    "primary_stimulus",
    "secondary_stimulus",
    "default_structure",
    "constraints",
)

# Rep marks the frozen menu already uses. A ladder or pyramid may print
# only these. Even splits such as 67, 93, 225, 233, and 317 are not marks.
TRACK_METERS = frozenset({
    40, 60, 80, 100, 120,
    150, 200, 250, 300, 350, 400,
    500, 600, 700, 800,
    1000, 1200, 1600, 2000, 2400,
})
BANNED_METERS = frozenset({67, 93, 225, 233, 317})
BAD_DISTANCE_LIST = "bad_distance_list"

# Meters stored for ladders and pyramids on the default menu. None until
# load_menu has read that folder. A side folder does not replace it.
_EXPLICIT: dict[str, tuple[int, ...]] | None = None

_DISTANCE_LIST = re.compile(r"^\d+(?:\s*,\s*\d+)*$")
_STATED_STEPS = re.compile(r"(?i)\d+\s+steps?:\s*([0-9,\s]+)\s*m")
_NAMED_STEPS = re.compile(r"(\d+(?:-\d+)+)\s*m")
_BANNED_METER = re.compile(r"(?<!\d)(?:67|93|225|233|317)\s*m\b", re.I)

_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
}

_RECOVERY_RANK = {"low": 0, "moderate": 1, "high": 2}
_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SPAN = re.compile(r"^(\d+)-(\d+)$")

# Absolute ids this file knows how to enforce. An unknown id is an error.
_ABSOLUTE_IDS = (
    "no_quality_after_high_recovery",
    "no_second_hard_day",
    "no_back_to_back_speed_endurance",
    "closed_menu_only",
)
_PREFERENCE_IDS = (
    "prefer_gap",
    "prefer_variety",
)

# LF1. The first taper week keeps 58% of the pre-taper week's work (a 42% cut).
# The race week keeps 40% (a 60% cut). Quality meters are not part of the cut.
TAPER_KEEP_FIRST = 58
TAPER_KEEP_RACE = 40
_TAPER_EASY_STAY_M = 5000
_TAPER_FLOOR_M = 4000


def taper_aerobic_meters() -> tuple[int, ...]:
    """Distances an easy day or a short weekend run may use.

    4 km, then 5–20 km in 500 m steps. Those ids have a target outcome.
    """
    return (_TAPER_FLOOR_M,) + tuple(range(_TAPER_EASY_STAY_M, 20001, 500))


def taper_keep_percent(race_week: bool) -> int:
    """Percent of pre-taper work the taper week keeps."""
    return TAPER_KEEP_RACE if race_week else TAPER_KEEP_FIRST


def plan_taper_volume(
    *,
    fixed_meters: int,
    easy_count: int,
    weekend_ceiling: int | None,
    baseline: int,
    race_week: bool,
) -> dict:
    """Cut a week to the taper keep without dropping a session.

    `fixed_meters` is the quality work, including the race. Those templates
    stay, so intensity stays. `easy_count` easy days stay, each at 4 or 5 km.
    When `weekend_ceiling` is set, one weekend run stays and is shorter than
    that ceiling. The same steps work for any easy-day count. The week total
    is the legal total closest to `baseline` times the keep percent.
    """
    if isinstance(fixed_meters, bool) or not isinstance(fixed_meters, int) or fixed_meters < 0:
        raise ValueError("fixed_meters is not a distance")
    if isinstance(easy_count, bool) or not isinstance(easy_count, int) or not 0 <= easy_count <= 7:
        raise ValueError("easy_count is not a session count")
    if isinstance(baseline, bool) or not isinstance(baseline, int) or baseline < 0:
        raise ValueError("baseline is not a distance")
    if weekend_ceiling is not None and (
        isinstance(weekend_ceiling, bool)
        or not isinstance(weekend_ceiling, int)
        or weekend_ceiling <= 0
    ):
        raise ValueError("weekend_ceiling is not a distance")
    legal = taper_aerobic_meters()
    keep = taper_keep_percent(race_week)
    target = baseline * keep // 100
    easy_choices = tuple(meters for meters in legal if meters <= _TAPER_EASY_STAY_M)
    if weekend_ceiling is None:
        weekend_choices: tuple[int | None, ...] = (None,)
    elif weekend_ceiling <= _TAPER_FLOOR_M:
        weekend_choices = (_TAPER_FLOOR_M,)
    else:
        weekend_choices = tuple(meters for meters in legal if meters < weekend_ceiling)
        if not weekend_choices:
            weekend_choices = (_TAPER_FLOOR_M,)
    best: tuple | None = None
    chosen_easy: tuple[int, ...] = ()
    chosen_weekend: int | None = None
    for easy in _easy_assignments(easy_choices, easy_count):
        for weekend in weekend_choices:
            total = fixed_meters + sum(easy) + (0 if weekend is None else weekend)
            error = abs(total - target)
            easy_cut = sum(_TAPER_EASY_STAY_M - meters for meters in easy)
            # A tie keeps the easy days longer, shortens the later easy day
            # first, and then prefers the shorter weekend run.
            rank = (error, easy_cut, tuple(reversed(easy)), 0 if weekend is None else weekend)
            if best is None or rank < best:
                best = rank
                chosen_easy = easy
                chosen_weekend = weekend
    return {
        "easy_meters": list(chosen_easy),
        "weekend_meters": chosen_weekend,
        "target_meters": target,
        "keep_percent": keep,
    }


def _easy_assignments(choices: tuple[int, ...], count: int) -> tuple[tuple[int, ...], ...]:
    """Every way to give `count` easy days a distance from `choices`."""
    if count == 0:
        return ((),)
    built: list[tuple[int, ...]] = [()]
    for _ in range(count):
        built = [(*prefix, meters) for prefix in built for meters in choices]
    return tuple(built)


def load_constraints(path: Path | None = None) -> dict:
    """Absolute rules, then preferences, as written in constraints.yml."""
    paper = CONSTRAINTS_PATH if path is None else Path(path)
    version = None
    section = None
    current: dict | None = None
    grouped: dict[str, list[dict]] = {"absolute": [], "preference": []}

    text = paper.read_text(encoding="utf-8")
    for line_number, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        if "\t" in raw:
            raise ValueError(f"{paper} line {line_number}: tab indent")
        stripped = raw.strip()
        if stripped.startswith("- "):
            if section not in grouped:
                raise ValueError(f"{paper} line {line_number}: list outside a section")
            current = {}
            grouped[section].append(current)
            _store_field(current, stripped[2:].strip(), paper, line_number)
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        key, value = _split_field(stripped, paper, line_number)
        if indent == 0:
            if key == "ontology_version":
                version = value
                current = None
            elif value == "" and key in grouped:
                section = key
                current = None
            else:
                raise ValueError(f"{paper} line {line_number}: unexpected {key}")
        else:
            if current is None:
                raise ValueError(f"{paper} line {line_number}: value without a rule")
            current[key] = value

    if not version:
        raise ValueError(f"{paper} is missing ontology_version")
    if version != ONTOLOGY_VERSION:
        raise ValueError(
            f"ontology_version {version} does not match {ONTOLOGY_VERSION}"
        )
    _expect_ids(grouped["absolute"], _ABSOLUTE_IDS, paper)
    _expect_ids(grouped["preference"], _PREFERENCE_IDS, paper)
    parsed = {
        "ontology_version": version,
        "absolute": [_prepare_absolute(rule) for rule in grouped["absolute"]],
        "preference": [_prepare_preference(rule) for rule in grouped["preference"]],
    }
    return parsed


def load_menu(directory: Path | None = None) -> list[dict]:
    """Phase 1 recipes. The id in the file is the id the prescriber may return.

    A ladder or pyramid must carry distances. A bad list raises
    bad_distance_list. The returned dict stays the seven recipe fields.
    """
    global _EXPLICIT
    folder = MENU_DIR if directory is None else Path(directory)
    paths = sorted(folder.glob("*.yml"))
    if not paths:
        raise ValueError(f"no templates in {folder}")
    menu: list[dict] = []
    seen: set[str] = set()
    found: dict[str, tuple[int, ...]] = {}
    for path in paths:
        raw = _load_template(path)
        listed = _check_distance_list(raw, path)
        template = {key: raw[key] for key in PARAMETER_KEYS}
        if template["id"] in seen:
            raise ValueError(f"duplicate template id {template['id']}")
        if template["id"] != path.stem:
            raise ValueError(f"{path.name} id is {template['id']}")
        seen.add(template["id"])
        if listed is not None:
            found[template["id"]] = listed
        menu.append(template)
    menu.sort(key=lambda template: template["id"])
    if directory is None:
        _EXPLICIT = found
    return menu


def explicit_distances(template_id: object) -> tuple[int, ...] | None:
    """Meters stored on a ladder or pyramid. None for a flat or unknown id."""
    if _EXPLICIT is None:
        load_menu()
    if not isinstance(template_id, str) or _EXPLICIT is None:
        return None
    return _EXPLICIT.get(template_id.strip())


def print_ontology_version() -> None:
    """The pace contract version. The classifier and the ledger print this line."""
    print_pace_ontology()


def allowed_workouts(on, candidates, ledger: Ledger | None = None) -> dict:
    """Template ids from `candidates` that prescribe() would allow on `on`.

    The absolute rules are the same ones prescribe() runs. Preferences are
    not applied: this is the allowed list, not the one id prescribe picks.
    The caller's ledger is not changed. An id that is not in the frozen
    menu is left out. The reason code is `workout_allowed`. Absolute rules
    that removed a candidate are included after it, in paper order.
    """
    get_pace_config()
    rules = load_constraints()
    menu = load_menu()
    menu_ids = {template["id"] for template in menu}
    by_id = {template["id"]: template for template in menu}
    pool = []
    seen: set[str] = set()
    for template_id in candidates or ():
        if not isinstance(template_id, str) or template_id in seen:
            continue
        seen.add(template_id)
        template = by_id.get(template_id)
        if template is not None:
            pool.append(template)
    book = ledger if isinstance(ledger, Ledger) else Ledger()
    start = _as_date(on)
    legal, fired = _legal_templates(
        pool,
        rules,
        start,
        book.entries,
        book.capacities,
        book.goal,
        [],
        menu_ids,
    )
    return {
        "ontology_version": rules["ontology_version"],
        "template_ids": [template["id"] for template in legal],
        "reason_code": "workout_allowed",
        "reason_codes": ["workout_allowed", *_in_paper_order(fired, rules)],
    }


def prescribe(ledger: Ledger, on=None) -> dict:
    """Return one to three prescription rows starting on `on`.

    Each row has a menu template_id, the parameters stored on that recipe,
    ontology_version, the day, and the reason codes that fired that day.
    The caller's ledger is left unchanged. An entry may keep v0.1 or the
    pace-file version. These rows still store the constraints version.
    """
    get_pace_config()
    rules = load_constraints()
    menu = load_menu()
    menu_ids = {template["id"] for template in menu}
    version = rules["ontology_version"]
    start = date.today() if on is None else _as_date(on)
    goal = ledger.goal
    capacities = ledger.capacities

    scratch = _copy_ledger(ledger)
    allowed = accepted_versions() | {version}
    for entry in scratch.entries:
        stored = entry["ontology_version"]
        if stored not in allowed:
            raise ValueError(f"ledger ontology_version {stored} is not a ledger version")

    rows: list[dict] = []
    planned: list[tuple[date, str]] = []
    for offset in range(MAX_DAYS):
        day = start + timedelta(days=offset)
        legal, fired = _legal_templates(
            menu, rules, day, scratch.entries, capacities, goal, planned, menu_ids
        )
        if not legal:
            break
        chosen, preference_codes = _prefer(
            legal, rules, day, scratch, goal, capacities
        )
        if chosen["id"] not in menu_ids:
            raise ValueError(f"template {chosen['id']} is not in the frozen menu")
        reason_codes = _in_paper_order(fired + preference_codes, rules)
        row = {
            "template_id": chosen["id"],
            "parameters": {key: chosen[key] for key in PARAMETER_KEYS},
            "ontology_version": version,
            "prescribed_on": day.isoformat(),
            "reason_codes": reason_codes,
        }
        still_blocked, _ = _legal_templates(
            [chosen], rules, day, scratch.entries, capacities, goal, planned, menu_ids
        )
        if not still_blocked:
            raise ValueError(f"{chosen['id']} broke an absolute constraint")
        rows.append(row)
        scratch.record(
            {
                "family": chosen["family"],
                "reason_codes": list(reason_codes),
                "date": day,
                "source": "prescription",
                "ontology_version": version,
            }
        )
        planned.append((day, chosen["id"]))

    if not rows:
        raise ValueError("no legal template in the frozen menu")
    if len(rows) > MAX_DAYS:
        raise ValueError("prescription is longer than three days")

    union: list[str] = []
    for row in rows:
        for code in row["reason_codes"]:
            if code not in union:
                union.append(code)
    return {
        "ontology_version": version,
        "reason_codes": _in_paper_order(union, rules),
        "rows": rows,
    }


def _legal_templates(
    menu: list[dict],
    rules: dict,
    day: date,
    entries: list[dict],
    capacities: dict,
    goal: dict,
    planned: list[tuple[date, str]],
    menu_ids: set[str],
) -> tuple[list[dict], list[str]]:
    """Templates that pass every absolute rule and their own recipe ban."""
    fired: list[str] = []
    legal: list[dict] = []
    for template in menu:
        blocked = _absolute_blocks(
            template, rules, day, entries, capacities, menu_ids
        )
        for code in blocked:
            if code not in fired:
                fired.append(code)
        if blocked:
            continue
        legal.append(template)
    return legal, fired


def _absolute_blocks(
    template: dict,
    rules: dict,
    day: date,
    entries: list[dict],
    capacities: dict,
    menu_ids: set[str],
) -> list[str]:
    blocked: list[str] = []
    for rule in rules["absolute"]:
        if _absolute_hit(rule, rules, template, day, entries, capacities, menu_ids):
            blocked.append(rule["id"])
    return blocked


def _absolute_hit(
    rule: dict,
    rules: dict,
    template: dict,
    day: date,
    entries: list[dict],
    capacities: dict,
    menu_ids: set[str],
) -> bool:
    rule_id = rule["id"]
    if rule_id == "closed_menu_only":
        return template["id"] not in menu_ids
    if rule_id == "no_quality_after_high_recovery":
        if _yesterday_recovery(entries, day) != "high":
            return False
        return _dose_kind(template, capacities, rules) != "easy"
    if rule_id == "no_second_hard_day":
        recovery = _yesterday_recovery(entries, day)
        if recovery not in ("moderate", "high"):
            return False
        return _dose_kind(template, capacities, rules) == "hard"
    if rule_id == "no_back_to_back_speed_endurance":
        if not _is_speed_endurance(template):
            return False
        last = _last_before(entries, day)
        if last is None or last["capacity"] != "speed_endurance":
            return False
        elapsed = (day - date.fromisoformat(last["date"])).days
        return elapsed < rule["gap_days"]
    raise ValueError(f"absolute rule {rule_id} has no check")


def _prefer(
    legal: list[dict],
    rules: dict,
    day: date,
    scratch: Ledger,
    goal: dict,
    capacities: dict,
) -> tuple[dict, list[str]]:
    """Rank the legal list. Returns one template and the preference codes that cut."""
    pool = list(legal)
    fired: list[str] = []
    gaps = _gap_capacities(scratch, goal, capacities, day)
    if gaps:
        # Primary stimulus is the clearer gap. Secondary counts only when
        # no legal template trains the gap directly.
        direct = [
            template
            for template in pool
            if template["primary_stimulus"] in gaps or template["family"] in gaps
        ]
        addressing = direct or [
            template for template in pool if _trains_any(template, gaps)
        ]
        if addressing and len(addressing) < len(pool):
            pool = addressing
            fired.append("prefer_gap")

    variety = _rule_by_id(rules["preference"], "prefer_variety")
    fresh = [
        template
        for template in pool
        if not _deposited_recently(
            template["family"], scratch.entries, day, variety["recent_days"]
        )
    ]
    if fresh and len(fresh) < len(pool):
        pool = fresh
        fired.append("prefer_variety")

    return _choose(pool, day, scratch.entries, list(capacities)), fired


def _choose(
    pool: list[dict],
    day: date,
    entries: list[dict],
    capacity_order: list[str],
) -> dict:
    """One template from a tied pool.

    A recipe that names itself as the day-after-hard row wins on that day.
    Otherwise the first still-legal capacity in the ledger's capacity list
    is used, then that family's default or reference recipe if it has one.
    The lowest template id breaks a remaining tie. This is menu order, not a score.
    """
    recovery = _yesterday_recovery(entries, day)
    if recovery in ("moderate", "high"):
        named = [template for template in pool if _is_recovery_row(template)]
        if len(named) == 1:
            return named[0]
    ordered = [
        name
        for name in capacity_order
        if any(template["family"] == name for template in pool)
    ]
    if ordered:
        pool = [template for template in pool if template["family"] == ordered[0]]
    marked = [
        template
        for template in pool
        if _is_named_default(template) or _is_reference(template)
    ]
    if len(marked) == 1:
        return marked[0]
    return min(pool, key=lambda template: template["id"])


def _gap_capacities(
    scratch: Ledger, goal: dict, capacities: dict, day: date
) -> set[str]:
    """Limiting capacities the ledger currently shows as low or decaying."""
    limiting = _limiting(goal, capacities)
    if not limiting:
        return set()
    decaying = {
        entry["capacity"] for entry in scratch.deposits_on(day)["decaying"]
    }
    gaps: set[str] = set()
    for capacity in limiting:
        if capacity in decaying or _is_low(capacity, scratch.entries, day):
            gaps.add(capacity)
    return gaps


def _prepare_absolute(rule: dict) -> dict:
    prepared = {"id": rule["id"], "rule": rule["rule"]}
    if rule["id"] == "no_second_hard_day":
        supporting = re.search(r"supporting \(([0-9.]+)\)", rule["rule"], re.I)
        hard = re.search(r"\bhard \(([0-9.]+)\)", rule["rule"], re.I)
        if supporting is None or hard is None:
            raise ValueError("no_second_hard_day does not name supporting and hard doses")
        prepared["supporting_dose"] = float(supporting.group(1))
        prepared["hard_dose"] = float(hard.group(1))
    if rule["id"] == "no_back_to_back_speed_endurance":
        match = re.search(r"at least ([a-z]+) day", rule["rule"], re.I)
        if match is None or match.group(1).lower() not in _WORDS:
            raise ValueError("no_back_to_back_speed_endurance does not say how many days")
        # "At least one day must pass" means the next calendar day is too soon.
        prepared["gap_days"] = _WORDS[match.group(1).lower()] + 1
    return prepared


def _prepare_preference(rule: dict) -> dict:
    prepared = {"id": rule["id"], "rule": rule["rule"]}
    if rule["id"] == "prefer_variety":
        match = re.search(r"last ([a-z]+) days", rule["rule"], re.I)
        if match is None or match.group(1).lower() not in _WORDS:
            raise ValueError("prefer_variety does not say how many days")
        prepared["recent_days"] = _WORDS[match.group(1).lower()]
    return prepared


def _dose_kind(template: dict, capacities: dict, rules: dict) -> str:
    """easy, supporting, or hard.

    Hard and supporting are the doses named in no_second_hard_day.
    Any other ledger dose, including aerobic 0, is easy.
    """
    family = template["family"]
    if family not in capacities:
        raise ValueError(f"no capacity rules for {family}")
    dose = capacities[family]["dose"]
    if isinstance(dose, bool) or not isinstance(dose, (int, float)):
        raise ValueError(f"{family} dose is not a number")
    number = float(dose)
    hard_rule = _rule_by_id(rules["absolute"], "no_second_hard_day")
    if number == hard_rule["hard_dose"]:
        return "hard"
    if number == hard_rule["supporting_dose"]:
        return "supporting"
    return "easy"


def _is_speed_endurance(template: dict) -> bool:
    return (
        template["family"] == "speed_endurance"
        or template["primary_stimulus"] == "speed_endurance"
    )


def _trains_any(template: dict, capacities: set[str]) -> bool:
    trained = {template["primary_stimulus"], template["family"]}
    secondary = str(template.get("secondary_stimulus", "")).strip()
    if secondary:
        trained.add(secondary)
    return bool(trained & capacities)


def _is_recovery_row(template: dict) -> bool:
    text = template["constraints"].lower()
    return "day-after-hard" in text or "day-after-race" in text


def _is_named_default(template: dict) -> bool:
    return "the default " in template["default_structure"].lower()


def _is_reference(template: dict) -> bool:
    return "the reference " in template["default_structure"].lower()


def _limiting(goal: dict, capacities: dict) -> list[str]:
    raw = str(goal.get("limiting_capacities", "")).strip()
    if raw.lower() == "unknown" or not raw:
        return []
    found: list[str] = []
    for part in re.split(r",|\band\b", raw):
        key = part.strip().lower().replace(" ", "_")
        if key in capacities and key not in found:
            found.append(key)
    return found


def _is_low(capacity: str, entries: list[dict], day: date) -> bool:
    """Low: no deposit of this capacity is still inside its stored decay span."""
    for entry in entries:
        if entry["capacity"] != capacity or not is_capacity_deposit(entry):
            continue
        elapsed = (day - date.fromisoformat(entry["date"])).days
        if elapsed < 0:
            continue
        _, decay_hi = _span(str(entry["decay_days"]))
        if elapsed <= decay_hi:
            return False
    return True


def _deposited_recently(
    capacity: str, entries: list[dict], day: date, window: int
) -> bool:
    for entry in entries:
        if entry["capacity"] != capacity:
            continue
        elapsed = (day - date.fromisoformat(entry["date"])).days
        if 0 < elapsed <= window:
            return True
    return False


def _yesterday_entries(entries: list[dict], day: date) -> list[dict]:
    target = (day - timedelta(days=1)).isoformat()
    return [entry for entry in entries if entry["date"] == target]


def _yesterday_recovery(entries: list[dict], day: date) -> str | None:
    yesterday = [
        entry for entry in _yesterday_entries(entries, day) if is_capacity_deposit(entry)
    ]
    if not yesterday:
        return None
    strictest = yesterday[0]["recovery_cost"]
    for entry in yesterday[1:]:
        cost = entry["recovery_cost"]
        if cost not in _RECOVERY_RANK or strictest not in _RECOVERY_RANK:
            raise ValueError(f"recovery cost is not low, moderate, or high: {cost}")
        if _RECOVERY_RANK[cost] > _RECOVERY_RANK[strictest]:
            strictest = cost
    if strictest not in _RECOVERY_RANK:
        raise ValueError(f"recovery cost is not low, moderate, or high: {strictest}")
    return strictest


def _last_before(entries: list[dict], day: date) -> dict | None:
    prior = [entry for entry in entries if entry["date"] < day.isoformat()]
    if not prior:
        return None
    return max(prior, key=lambda entry: entry["date"])


def _race_within(entries: list[dict], day: date, days: int) -> bool:
    return _capacity_within(entries, "race_readiness", day, days)


def _capacity_within(entries: list[dict], capacity: str, day: date, days: int) -> bool:
    for entry in entries:
        if entry["capacity"] != capacity:
            continue
        elapsed = (day - date.fromisoformat(entry["date"])).days
        if 0 <= elapsed <= days:
            return True
    return False


def _on_target_date(goal: dict, day: date) -> bool:
    value = goal.get("target_date")
    if value is None:
        return False
    text = str(value).strip()
    if text.lower() == "unknown" or not _ISO_DAY.fullmatch(text):
        return False
    return date.fromisoformat(text) == day


def _planned_recently(
    planned: list[tuple[date, str]], template_id: str, day: date, days: int
) -> bool:
    for planned_day, planned_id in planned:
        if planned_id != template_id:
            continue
        elapsed = (day - planned_day).days
        if 0 < elapsed <= days:
            return True
    return False


def _planned_same_week(
    planned: list[tuple[date, str]], template_id: str, day: date
) -> bool:
    week = day.isocalendar()[:2]
    for planned_day, planned_id in planned:
        if planned_id == template_id and planned_day.isocalendar()[:2] == week:
            return True
    return False


def _copy_ledger(ledger: Ledger) -> Ledger:
    scratch = Ledger()
    for entry in ledger.entries:
        scratch.record(
            {
                "family": entry["capacity"],
                "reason_codes": list(entry["reason_codes"]),
                "date": entry["date"],
                "source": entry["source"],
                "ontology_version": entry["ontology_version"],
            }
        )
    return scratch


def _rule_by_id(rules: list[dict], rule_id: str) -> dict:
    for rule in rules:
        if rule["id"] == rule_id:
            return rule
    raise ValueError(f"missing rule {rule_id}")


def _in_paper_order(codes: list[str], rules: dict) -> list[str]:
    order = [rule["id"] for rule in rules["absolute"]]
    order.extend(rule["id"] for rule in rules["preference"])
    present = set(codes)
    return [code for code in order if code in present]


def _expect_ids(rules: list[dict], expected: tuple[str, ...], paper: Path) -> None:
    found = [rule.get("id") for rule in rules]
    if tuple(found) != expected:
        raise ValueError(f"{paper} rules are {found}, expected {list(expected)}")
    for rule in rules:
        if "rule" not in rule or not str(rule["rule"]).strip():
            raise ValueError(f"{paper} rule {rule.get('id')} has no text")


def _store_field(current: dict, text: str, paper: Path, line_number: int) -> None:
    key, value = _split_field(text, paper, line_number)
    current[key] = value


def _split_field(text: str, paper: Path, line_number: int) -> tuple[str, str]:
    if ":" not in text:
        raise ValueError(f"{paper} line {line_number}: expected key: value")
    key, value = text.split(":", 1)
    key = key.strip()
    if not key:
        raise ValueError(f"{paper} line {line_number}: missing key")
    return key, _unquote(value.strip())


def _load_template(path: Path) -> dict:
    template: dict[str, str] = {}
    text = path.read_text(encoding="utf-8")
    for line_number, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        key, value = _split_field(raw.strip(), path, line_number)
        if key in template:
            raise ValueError(f"{path} line {line_number}: duplicate {key}")
        template[key] = value
    missing = [key for key in PARAMETER_KEYS if key not in template]
    if missing:
        raise ValueError(f"{path} is missing {', '.join(missing)}")
    return template


def _check_distance_list(raw: dict, path: Path) -> tuple[int, ...] | None:
    """The stored meters, or None for a flat template.

    A shaped template with a bad list raises bad_distance_list. So does
    a flat template that carries a list, and any recipe whose text
    prints a banned meter.
    """
    from engines.pace import _parse_id

    for key in ("name", "default_structure", "constraints"):
        banned = _BANNED_METER.search(str(raw.get(key, "")))
        if banned is not None:
            _refuse_distance_list(path, f"{banned.group(0)} is not a track distance")
    parsed = _parse_id(raw.get("id"))
    shape = parsed[1] if parsed is not None else ""
    listed = raw.get("distances")
    if not shape:
        if listed is not None:
            _refuse_distance_list(path, "a flat template carries a distance list")
        return None
    if not isinstance(listed, str) or not listed.strip():
        _refuse_distance_list(path, "a ladder or pyramid has no distances")
    meters = _parse_meters(listed)
    if meters is None:
        _refuse_distance_list(path, "distances is not a list of meters")
    banned_meter = next((meter for meter in meters if meter in BANNED_METERS), None)
    if banned_meter is not None:
        _refuse_distance_list(path, f"{banned_meter} m is not a track distance")
    off = next((meter for meter in meters if meter not in TRACK_METERS), None)
    if off is not None:
        _refuse_distance_list(path, f"{off} m is not a track distance")
    _family, shape, first, last, _rest, reps = parsed
    reason = _shape_holds(shape, first, last, reps, meters)
    if reason is not None:
        _refuse_distance_list(path, reason)
    if _stated_steps(str(raw.get("default_structure", ""))) != meters:
        _refuse_distance_list(path, "the structure steps do not match distances")
    if _named_steps(str(raw.get("name", ""))) != meters:
        _refuse_distance_list(path, "the name does not match distances")
    return tuple(meters)


def _refuse_distance_list(path: Path, detail: str) -> None:
    raise ValueError(f"{path.name}: {BAD_DISTANCE_LIST}: {detail}")


def _parse_meters(value: str) -> list[int] | None:
    text = value.strip()
    if not _DISTANCE_LIST.fullmatch(text):
        return None
    return [int(part.strip()) for part in text.split(",")]


def _stated_steps(structure: str) -> list[int] | None:
    found = _STATED_STEPS.search(structure)
    if found is None:
        return None
    parts = [part.strip() for part in found.group(1).split(",") if part.strip()]
    if not parts or any(not part.isdigit() for part in parts):
        return None
    return [int(part) for part in parts]


def _named_steps(name: str) -> list[int] | None:
    found = _NAMED_STEPS.search(name)
    if found is None:
        return None
    return [int(part) for part in found.group(1).split("-")]


def _shape_holds(shape: str, first: int, last: int, reps: int, meters: list[int]) -> str | None:
    """None when the list is the shape the id names."""
    if len(meters) != reps:
        return f"{len(meters)} meters for {reps} reps"
    if shape == "py":
        peak = reps // 2
        if meters[0] != first or meters[-1] != first:
            return "a pyramid does not start and end on the first meter"
        if peak < 1 or meters[peak] != last:
            return "a pyramid does not peak on the last meter"
        if meters != list(reversed(meters)):
            return "a pyramid is not symmetric"
        for index in range(peak):
            if meters[index] >= meters[index + 1]:
                return "a pyramid does not climb to the peak"
        return None
    if shape == "up":
        if meters[0] != first or meters[-1] != last:
            return "a ladder does not run from the first meter to the last"
        if any(meters[index] >= meters[index + 1] for index in range(len(meters) - 1)):
            return "a ladder does not climb"
        return None
    if shape == "dn":
        if meters[0] != first or meters[-1] != last:
            return "a descending ladder does not run from the first meter to the last"
        if any(meters[index] <= meters[index + 1] for index in range(len(meters) - 1)):
            return "a descending ladder does not descend"
        return None
    return "not a shaped template"


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _span(text: str) -> tuple[int, int]:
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


def show_fixture_prescriptions(on: date | None = None) -> None:
    """Print template ids and reason codes for the four fixture ledgers.

    Each fixture is its own ledger, recorded the day before `on`.
    """
    start = date.today() if on is None else _as_date(on)
    recorded = start - timedelta(days=1)
    names = ("easy.yml", "race_800.yml", "se_400.yml", "vo2_800.yml")
    print(
        f"as of {start.isoformat()}, fixture recorded {recorded.isoformat()}"
    )
    for name in names:
        ledger = Ledger()
        before = len(ledger.entries)
        ledger.record_fixture(FIXTURES_DIR / name, recorded)
        result = prescribe(ledger, start)
        if len(ledger.entries) != before + 1:
            raise ValueError("prescribe changed the fixture ledger")
        ids = [row["template_id"] for row in result["rows"]]
        print(f"{Path(name).stem}: {ids} {result['reason_codes']}")
        for row in result["rows"]:
            print(
                f"  {row['prescribed_on']} {row['template_id']} {row['reason_codes']}"
            )


if __name__ == "__main__":
    show_fixture_prescriptions()
