# pace_config.py — the one pace table, checked when it loads.

"""rio/v0.3/pace.yml is the only copy of the pace numbers.

The loader caches the checked file. A bad file raises before a caller
can read a number. The bands meet, so every pace ratio sits in one band.
The prescriber, the classifier, and the ledger print the ontology
version from this file.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "rio" / "v0.3" / "pace.yml"
ONTOLOGY_VERSION = "rio/v0.3"

# Constant bands, fast to slow. Aerobic power and threshold are lines.
_FAMILY_ORDER = ("mv", "spd", "rr", "se", "an", "aer")
_LINE_NAMES = ("aerobic_power", "threshold")
_LINE_KEYS = ("intercept", "per_second")
_BAND_FOR = {
    "mv": "max_velocity",
    "spd": "speed",
    "rr": "race",
    "se": "speed_endurance",
    "an": "anaerobic",
    "aer": "easy",
}
_BAND_ORDER = (
    "max_velocity",
    "speed",
    "race",
    "speed_endurance",
    "anaerobic",
    "aerobic_power",
    "threshold",
    "steady",
    "easy",
)
_LINE_BANDS = {"aerobic_power": "ap", "threshold": "thr"}
_TOP_KEYS = (
    "ontology_version",
    "anchor",
    "multipliers",
    "shares",
    "easy_cutoff",
    "race_rep_floor",
    "lines",
    "short_reps",
    "bands",
    "support",
    "plausible_800_s",
    "classification",
    "reason_codes",
)
_ANCHOR_KEYS = (
    "fastest",
    "window_weeks",
    "window_days",
    "else",
    "counts",
    "excluded",
)
_SHARE_KEYS = (
    "ceiling_per_week",
    "flat_hold_days",
    "tolerance_share",
    "classification_tolerance_share",
    "tolerance_floor_s",
    "weekly_log_cap",
)
_CLASSIFICATION_KEYS = (
    "long_run_min_s",
    "long_run_min_m",
    "tempo_min_s",
    "rep_share",
    "rest",
)
_REST_KEYS = (
    "max_velocity_min_s",
    "speed_min_s",
    "speed_endurance_min_s",
    "speed_endurance_max_s",
    "anaerobic_min_s",
    "anaerobic_max_s",
    "broken_piece_max_s",
    "set_break_min_s",
    "threshold_min_s",
    "threshold_max_s",
)
_STEADY_KEYS = ("item", "slower_than", "faster_than")
_SHORT_KEYS = ("families", "pace")
_REQUIRED_REASONS = (
    "pace_line_aerobic_power",
    "pace_line_threshold",
    "pace_easy_cutoff_1_55",
    "pace_race_rep_floor_0_90",
    "pace_short_rep_goal",
    "pace_race_goal_early",
    "pace_progress_today_800",
    "pace_broken_800_race",
)
_SUPPORT_KEYS = (
    "item",
    "domain",
    "moves_anchor",
    "spends_ceiling",
    "starts_hold",
)
_PLAUSIBLE_KEYS = ("min", "max")
_BANNED_KEYS = {"score", "probability", "readiness", "readiness_score"}
_REASON = re.compile(r"^pace_[a-z0-9_]+$")
_INT = re.compile(r"^-?\d+$")
_DECIMAL = re.compile(r"^-?\d+\.\d+$")

_cached_path: str | None = None
_cached: PaceConfig | None = None


class PaceConfigError(ValueError):
    """The pace file is missing, unreadable, or does not check out."""


@dataclass(frozen=True)
class PaceSpan:
    """One band on the pace line.

    `low` and `high` are ratios. None is unbounded. A boundary belongs to
    the span whose inclusive flag is set, so neighboring spans meet and
    do not overlap.
    """

    band: str
    low: Decimal | None
    low_inclusive: bool
    high: Decimal | None
    high_inclusive: bool


@dataclass(frozen=True)
class PaceConfig:
    """The checked pace table. Numbers are Decimal or int, as written."""

    path: Path
    ontology_version: str
    anchor: dict
    multipliers: dict[str, Decimal]
    ceiling_per_week: Decimal
    flat_hold_days: int
    tolerance_share: Decimal
    classification_tolerance_share: Decimal
    tolerance_floor_s: Decimal
    weekly_log_cap: Decimal
    easy_cutoff: Decimal
    race_rep_floor: Decimal
    lines: dict[str, dict[str, Decimal]]
    short_rep_families: tuple[str, ...]
    short_rep_pace: str
    bands: dict
    support: dict
    plausible_min: int
    plausible_max: int
    reason_codes: tuple[str, ...]
    classification: dict
    raw: dict

    def plausible(self, seconds: Decimal | int | float) -> bool:
        """True when an 800 time sits inside the file's range, inclusive."""
        number = seconds if isinstance(seconds, Decimal) else Decimal(str(seconds))
        return self.plausible_min <= number <= self.plausible_max

    def on_target(self, ratio: Decimal | int | float, target: Decimal) -> bool:
        """True when a pace ratio sits on a band or a line.

        The window is the rep tolerance share times that target, inclusive.
        The judge and prescription keep this share. Classification uses
        `on_classification_target`.
        """
        return self._within_share(ratio, target, self.tolerance_share)

    def on_classification_target(self, ratio: Decimal | int | float, target: Decimal) -> bool:
        """True when a pace ratio sits inside the classification window."""
        return self._within_share(ratio, target, self.classification_tolerance_share)

    def _within_share(
        self,
        ratio: Decimal | int | float,
        target: Decimal,
        share: Decimal,
    ) -> bool:
        if isinstance(ratio, bool) or not isinstance(ratio, (int, float, Decimal)):
            return False
        if not isinstance(target, Decimal):
            return False
        number = ratio if isinstance(ratio, Decimal) else Decimal(str(ratio))
        if not number.is_finite():
            return False
        return abs(number - target) <= target * share

    def pace_intervals(self, seconds: Decimal | int) -> tuple[PaceSpan, ...]:
        """The bands at this 800, fast to slow. They cover every ratio.

        Everything faster than the speed fraction is max velocity. Each
        later point band runs from its own fraction up to the next one.
        The threshold band is the classification window around that line.
        Aerobic power stops where that window starts. Steady is the open
        span after the window, up to the easy cutoff. Easy is the cutoff
        and every slower ratio.
        """
        clock = _seconds_decimal(seconds)
        speed = self.multipliers["spd"]
        race = self.multipliers["rr"]
        endurance = self.multipliers["se"]
        anaerobic = self.multipliers["an"]
        aerobic = _line_at(self.lines["aerobic_power"], clock)
        threshold = _line_at(self.lines["threshold"], clock)
        share = self.classification_tolerance_share
        threshold_low = threshold * (Decimal(1) - share)
        threshold_high = threshold * (Decimal(1) + share)
        easy = self.easy_cutoff
        return (
            PaceSpan("max_velocity", None, False, speed, False),
            PaceSpan("speed", speed, True, race, False),
            PaceSpan("race", race, True, endurance, False),
            PaceSpan("speed_endurance", endurance, True, anaerobic, False),
            PaceSpan("anaerobic", anaerobic, True, aerobic, False),
            PaceSpan("aerobic_power", aerobic, True, threshold_low, False),
            PaceSpan("threshold", threshold_low, True, threshold_high, True),
            PaceSpan("steady", threshold_high, False, easy, False),
            PaceSpan("easy", easy, True, None, False),
        )

    def band_for_ratio(self, ratio: Decimal | int | float, seconds: Decimal | int) -> str:
        """The one band that contains this pace ratio at this 800."""
        number = _ratio_decimal(ratio)
        found = [span.band for span in self.pace_intervals(seconds) if _contains(span, number)]
        if len(found) != 1:
            raise PaceConfigError("bands do not cover this pace")
        return found[0]

    def as_export(self) -> dict:
        """JSON-safe copy. Decimals stay the spellings from the file."""
        return _export(self.raw)


def config_path() -> Path:
    """RIO_PACE_CONFIG when it is set, otherwise rio/v0.3/pace.yml."""
    override = os.environ.get("RIO_PACE_CONFIG")
    if isinstance(override, str) and override.strip():
        return Path(override.strip())
    return DEFAULT_PATH


def load_pace_config(path: Path | None = None) -> PaceConfig:
    """Read one file and refuse it when the table does not check out."""
    paper = DEFAULT_PATH if path is None else Path(path)
    if not paper.is_file():
        raise PaceConfigError(f"pace config is missing: {paper}")
    try:
        text = paper.read_text(encoding="utf-8")
    except OSError as exc:
        raise PaceConfigError(f"pace config could not be read: {paper}") from exc
    parsed = _parse(text, paper)
    return _validate(parsed, paper)


def get_pace_config() -> PaceConfig:
    """The cached table for this process. The first call checks the file."""
    global _cached, _cached_path
    path = config_path().resolve()
    key = str(path)
    if _cached is not None and _cached_path == key:
        return _cached
    loaded = load_pace_config(path)
    _cached = loaded
    _cached_path = key
    return loaded


def clear_pace_config_cache() -> None:
    """Drop the cache. Tests use this. The app checks the file at startup."""
    global _cached, _cached_path
    _cached = None
    _cached_path = None


def ontology_line() -> str:
    """The line the prescriber, the classifier, and the ledger print."""
    return f"ontology_version: {get_pace_config().ontology_version}"


def print_ontology_version() -> None:
    """Print that line. The three engines call this."""
    print(ontology_line())


def number_text(value: Decimal | int) -> str:
    """The spelling of a pace number, for a check that must not copy it."""
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def _parse(text: str, path: Path) -> dict:
    lines = text.splitlines()
    root: dict = {}
    # indent, container, key that owns a pending child
    stack: list[tuple[int, dict | list]] = [(-1, root)]

    index = 0
    while index < len(lines):
        raw = lines[index]
        line_number = index + 1
        if "\t" in raw:
            raise PaceConfigError(f"{path} line {line_number}: tab indent")
        stripped = _strip_comment(raw).rstrip()
        if not stripped.strip():
            index += 1
            continue
        indent = len(stripped) - len(stripped.lstrip(" "))
        content = stripped.strip()
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if content.startswith("- "):
            items = _as_list(parent, path, line_number)
            item = content[2:].strip()
            if not item:
                raise PaceConfigError(f"{path} line {line_number}: empty list item")
            if item.startswith("- ") or ":" in item:
                raise PaceConfigError(f"{path} line {line_number}: nested list")
            items.append(_scalar(item))
            index += 1
            continue
        if not isinstance(parent, dict):
            raise PaceConfigError(f"{path} line {line_number}: key inside a list")
        if ":" not in content:
            raise PaceConfigError(f"{path} line {line_number}: expected key: value")
        key, value = content.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not key or " " in key:
            raise PaceConfigError(f"{path} line {line_number}: bad key")
        if key in parent:
            raise PaceConfigError(f"{path} line {line_number}: duplicate {key}")
        if value == "":
            child = _peek_child(lines, index + 1)
            parent[key] = child
            stack.append((indent, child))
        else:
            parent[key] = _scalar(value)
        index += 1
    if not root:
        raise PaceConfigError(f"{path} is empty")
    return root


def _peek_child(lines: list[str], start: int) -> dict | list:
    for raw in lines[start:]:
        if "\t" in raw:
            return {}
        stripped = _strip_comment(raw).strip()
        if not stripped:
            continue
        if stripped.startswith("- "):
            return []
        return {}
    return {}


def _as_list(parent: dict | list, path: Path, line_number: int) -> list:
    if isinstance(parent, list):
        return parent
    if not isinstance(parent, dict) or not parent:
        raise PaceConfigError(f"{path} line {line_number}: list without a key")
    key = next(reversed(parent))
    current = parent[key]
    if isinstance(current, list):
        return current
    if current == {}:
        items: list = []
        parent[key] = items
        return items
    raise PaceConfigError(f"{path} line {line_number}: list under {key}")


def _strip_comment(raw: str) -> str:
    quote: str | None = None
    for index, char in enumerate(raw):
        if char in "\"'" and quote is None:
            quote = char
            continue
        if quote is not None:
            if char == quote:
                quote = None
            continue
        if char == "#" and (index == 0 or raw[index - 1].isspace()):
            return raw[:index]
    return raw


def _scalar(text: str):
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    if text == "true":
        return True
    if text == "false":
        return False
    if _INT.fullmatch(text):
        return int(text)
    if _DECIMAL.fullmatch(text):
        return Decimal(text)
    return text


def _validate(parsed: dict, path: Path) -> PaceConfig:
    if not isinstance(parsed, dict):
        raise PaceConfigError(f"{path} is not a table")
    _reject_banned(parsed, str(path))
    _exact(parsed, _TOP_KEYS, f"{path}")
    version = parsed["ontology_version"]
    if version != ONTOLOGY_VERSION:
        raise PaceConfigError(
            f"{path} ontology_version {version!r} is not {ONTOLOGY_VERSION}"
        )
    anchor = _mapping(parsed["anchor"], f"{path} anchor")
    _exact(anchor, _ANCHOR_KEYS, f"{path} anchor")
    weeks = _positive_int(anchor["window_weeks"], f"{path} anchor.window_weeks")
    days = _positive_int(anchor["window_days"], f"{path} anchor.window_days")
    if days != weeks * 7:
        raise PaceConfigError(f"{path} anchor.window_days is not window_weeks times 7")
    _word(anchor["fastest"], f"{path} anchor.fastest")
    _word(anchor["else"], f"{path} anchor.else")
    _word(anchor["excluded"], f"{path} anchor.excluded")
    counts = anchor["counts"]
    if not isinstance(counts, list) or not counts:
        raise PaceConfigError(f"{path} anchor.counts is empty")
    for item in counts:
        _word(item, f"{path} anchor.counts")

    multipliers = _decimals(parsed["multipliers"], _FAMILY_ORDER, f"{path} multipliers")
    previous = None
    for key in _FAMILY_ORDER:
        number = multipliers[key]
        if number <= 0:
            raise PaceConfigError(f"{path} multipliers.{key} is not positive")
        if previous is not None and number <= previous:
            raise PaceConfigError(f"{path} multipliers are not fast to slow")
        previous = number

    shares = _mapping(parsed["shares"], f"{path} shares")
    _exact(shares, _SHARE_KEYS, f"{path} shares")
    ceiling = _share(shares["ceiling_per_week"], f"{path} shares.ceiling_per_week")
    hold = _positive_int(shares["flat_hold_days"], f"{path} shares.flat_hold_days")
    tolerance = _share(shares["tolerance_share"], f"{path} shares.tolerance_share")
    classification_tolerance = _share(
        shares["classification_tolerance_share"],
        f"{path} shares.classification_tolerance_share",
    )
    floor = shares["tolerance_floor_s"]
    if not isinstance(floor, Decimal) or floor <= 0:
        raise PaceConfigError(f"{path} shares.tolerance_floor_s is not a positive number")
    weekly = _share(shares["weekly_log_cap"], f"{path} shares.weekly_log_cap")

    easy = _positive_decimal(parsed["easy_cutoff"], f"{path} easy_cutoff")
    race_floor = _positive_decimal(parsed["race_rep_floor"], f"{path} race_rep_floor")
    if race_floor >= multipliers["rr"]:
        raise PaceConfigError(f"{path} race_rep_floor is not faster than race pace")

    line_body = _mapping(parsed["lines"], f"{path} lines")
    _exact(line_body, _LINE_NAMES, f"{path} lines")
    lines = {name: _line_formula(line_body[name], f"{path} lines.{name}") for name in _LINE_NAMES}

    short_body = _mapping(parsed["short_reps"], f"{path} short_reps")
    _exact(short_body, _SHORT_KEYS, f"{path} short_reps")
    short_pace = short_body["pace"]
    if short_pace != "goal":
        raise PaceConfigError(f"{path} short_reps.pace is not goal")
    short_list = short_body["families"]
    if not isinstance(short_list, list) or not short_list:
        raise PaceConfigError(f"{path} short_reps.families is empty")
    short_families: list[str] = []
    for item in short_list:
        if not isinstance(item, str) or item not in multipliers:
            raise PaceConfigError(f"{path} short_reps.families has {item!r}")
        if item in short_families:
            raise PaceConfigError(f"{path} short_reps.families repeats {item}")
        short_families.append(item)

    bands = _mapping(parsed["bands"], f"{path} bands")
    _exact(bands, _BAND_ORDER, f"{path} bands")
    for key, band_key in _BAND_FOR.items():
        if bands[band_key] != multipliers[key]:
            raise PaceConfigError(f"{path} bands.{band_key} does not match multipliers.{key}")
    for band_key in _LINE_BANDS:
        if bands[band_key] != "line":
            raise PaceConfigError(f"{path} bands.{band_key} is not the line")
    if bands["easy"] != easy:
        raise PaceConfigError(f"{path} bands.easy does not match easy_cutoff")
    steady = _mapping(bands["steady"], f"{path} bands.steady")
    _exact(steady, _STEADY_KEYS, f"{path} bands.steady")
    _word(steady["item"], f"{path} bands.steady.item")
    if steady["slower_than"] != "threshold":
        raise PaceConfigError(f"{path} bands.steady.slower_than is not the threshold line")
    if steady["faster_than"] != easy:
        raise PaceConfigError(f"{path} bands.steady.faster_than is not the easy cutoff")

    support = _mapping(parsed["support"], f"{path} support")
    _exact(support, _SUPPORT_KEYS, f"{path} support")
    _word(support["item"], f"{path} support.item")
    _word(support["domain"], f"{path} support.domain")
    for flag in ("moves_anchor", "spends_ceiling", "starts_hold"):
        if not isinstance(support[flag], bool):
            raise PaceConfigError(f"{path} support.{flag} is not true or false")

    classification = _classification(parsed["classification"], f"{path} classification")

    plausible = _mapping(parsed["plausible_800_s"], f"{path} plausible_800_s")
    _exact(plausible, _PLAUSIBLE_KEYS, f"{path} plausible_800_s")
    low = _positive_int(plausible["min"], f"{path} plausible_800_s.min")
    high = _positive_int(plausible["max"], f"{path} plausible_800_s.max")
    if low >= high:
        raise PaceConfigError(f"{path} plausible_800_s is empty")
    _lines_stay_ordered(lines, multipliers, easy, low, high, path)

    codes = parsed["reason_codes"]
    if not isinstance(codes, list) or not codes:
        raise PaceConfigError(f"{path} reason_codes is empty")
    seen: set[str] = set()
    for code in codes:
        if not isinstance(code, str) or _REASON.fullmatch(code) is None:
            raise PaceConfigError(f"{path} reason code {code!r} is not a pace code")
        if code in seen:
            raise PaceConfigError(f"{path} reason code {code} is repeated")
        seen.add(code)
    for code in _REQUIRED_REASONS:
        if code not in seen:
            raise PaceConfigError(f"{path} reason_codes is missing {code}")

    loaded = PaceConfig(
        path=path,
        ontology_version=version,
        anchor=anchor,
        multipliers=multipliers,
        ceiling_per_week=ceiling,
        flat_hold_days=hold,
        tolerance_share=tolerance,
        classification_tolerance_share=classification_tolerance,
        tolerance_floor_s=floor,
        weekly_log_cap=weekly,
        easy_cutoff=easy,
        race_rep_floor=race_floor,
        lines=lines,
        short_rep_families=tuple(short_families),
        short_rep_pace=short_pace,
        bands=bands,
        support=support,
        plausible_min=low,
        plausible_max=high,
        reason_codes=tuple(codes),
        classification=classification,
        raw=parsed,
    )
    _require_band_cover(loaded, path)
    return loaded


def _line_formula(value: object, where: str) -> dict[str, Decimal]:
    body = _mapping(value, where)
    _exact(body, _LINE_KEYS, where)
    return {
        "intercept": _positive_decimal(body["intercept"], f"{where}.intercept"),
        "per_second": _positive_decimal(body["per_second"], f"{where}.per_second"),
    }


def _line_at(formula: dict[str, Decimal], seconds: Decimal | int) -> Decimal:
    number = seconds if isinstance(seconds, Decimal) else Decimal(seconds)
    return formula["intercept"] - formula["per_second"] * number


def _seconds_decimal(seconds: object) -> Decimal:
    if isinstance(seconds, bool) or not isinstance(seconds, (int, Decimal)):
        raise PaceConfigError("pace seconds are not a time")
    number = seconds if isinstance(seconds, Decimal) else Decimal(seconds)
    if not number.is_finite():
        raise PaceConfigError("pace seconds are not a time")
    return number


def _ratio_decimal(ratio: object) -> Decimal:
    if isinstance(ratio, bool) or not isinstance(ratio, (int, float, Decimal)):
        raise PaceConfigError("pace ratio is not a number")
    try:
        number = ratio if isinstance(ratio, Decimal) else Decimal(str(ratio))
    except (InvalidOperation, ValueError) as exc:
        raise PaceConfigError("pace ratio is not a number") from exc
    if not number.is_finite():
        raise PaceConfigError("pace ratio is not a number")
    return number


def _contains(span: PaceSpan, ratio: Decimal) -> bool:
    if span.low is not None:
        if span.low_inclusive:
            if ratio < span.low:
                return False
        elif ratio <= span.low:
            return False
    if span.high is not None:
        if span.high_inclusive:
            if ratio > span.high:
                return False
        elif ratio >= span.high:
            return False
    return True


def _span_open(span: PaceSpan) -> bool:
    if span.low is None or span.high is None:
        return True
    if span.low < span.high:
        return True
    return span.low == span.high and span.low_inclusive and span.high_inclusive


def _spans_meet(left: PaceSpan, right: PaceSpan) -> bool:
    if left.high is None or left.high != right.low:
        return False
    return left.high_inclusive != right.low_inclusive


def _span_probe(span: PaceSpan) -> Decimal:
    if span.low is not None and span.high is not None and span.low == span.high:
        return span.low
    if span.low is None and span.high is not None:
        return span.high - Decimal(1)
    if span.high is None and span.low is not None:
        return span.low + Decimal(1)
    if span.low is None or span.high is None:
        return Decimal(0)
    return (span.low + span.high) / 2


def _require_band_cover(config: PaceConfig, path: Path) -> None:
    """Every whole second in range: the bands meet and cover every ratio."""
    for seconds in range(config.plausible_min, config.plausible_max + 1):
        spans = config.pace_intervals(seconds)
        if tuple(span.band for span in spans) != _BAND_ORDER:
            raise PaceConfigError(f"{path} bands are out of order at {seconds} seconds")
        if spans[0].low is not None or spans[-1].high is not None:
            raise PaceConfigError(f"{path} bands leave a gap at {seconds} seconds")
        for span in spans:
            if not _span_open(span):
                raise PaceConfigError(f"{path} bands leave a gap at {seconds} seconds")
        for left, right in zip(spans, spans[1:]):
            if not _spans_meet(left, right):
                raise PaceConfigError(f"{path} bands leave a gap at {seconds} seconds")
        edges: list[Decimal] = []
        for span in spans:
            if span.low is not None:
                edges.append(span.low)
            if span.high is not None:
                edges.append(span.high)
        for edge in edges:
            owners = [span.band for span in spans if _contains(span, edge)]
            if len(owners) != 1:
                raise PaceConfigError(f"{path} bands leave a gap at {seconds} seconds")
        for span in spans:
            if config.band_for_ratio(_span_probe(span), seconds) != span.band:
                raise PaceConfigError(f"{path} bands leave a gap at {seconds} seconds")
        aerobic = _line_at(config.lines["aerobic_power"], Decimal(seconds))
        threshold = _line_at(config.lines["threshold"], Decimal(seconds))
        share = config.classification_tolerance_share
        if threshold * (Decimal(1) - share) <= aerobic:
            raise PaceConfigError(f"{path} threshold window overlaps aerobic power at {seconds} seconds")
        if threshold * (Decimal(1) + share) >= config.easy_cutoff:
            raise PaceConfigError(f"{path} threshold window reaches easy at {seconds} seconds")
        _require_named_targets(config, seconds, path)


def _require_named_targets(config: PaceConfig, seconds: int, path: Path) -> None:
    """Each named fraction sits in its own band. Steady holds the span between."""
    clock = Decimal(seconds)
    named = {
        "max_velocity": config.multipliers["mv"],
        "speed": config.multipliers["spd"],
        "race": config.multipliers["rr"],
        "speed_endurance": config.multipliers["se"],
        "anaerobic": config.multipliers["an"],
        "aerobic_power": _line_at(config.lines["aerobic_power"], clock),
        "threshold": _line_at(config.lines["threshold"], clock),
        "easy": config.easy_cutoff,
    }
    for band, ratio in named.items():
        if config.band_for_ratio(ratio, seconds) != band:
            raise PaceConfigError(f"{path} bands leave a gap at {seconds} seconds")
    threshold = named["threshold"]
    easy = named["easy"]
    if config.band_for_ratio((threshold + easy) / 2, seconds) != "steady":
        raise PaceConfigError(f"{path} bands leave a gap at {seconds} seconds")


def _lines_stay_ordered(
    lines: dict[str, dict[str, Decimal]],
    multipliers: dict[str, Decimal],
    easy: Decimal,
    low: int,
    high: int,
    path: Path,
) -> None:
    """Aerobic power stays faster than threshold on every whole second in range.

    Faster means a smaller fraction. Both lines stay slower than anaerobic
    and faster than the one easy cutoff.
    """
    anaerobic = multipliers["an"]
    for seconds in range(low, high + 1):
        aerobic = _line_at(lines["aerobic_power"], seconds)
        threshold = _line_at(lines["threshold"], seconds)
        if aerobic <= anaerobic or threshold <= aerobic or threshold >= easy:
            raise PaceConfigError(
                f"{path} lines are out of order at {seconds} seconds"
            )


def _classification(value: object, where: str) -> dict:
    body = _mapping(value, where)
    _exact(body, _CLASSIFICATION_KEYS, where)
    long_s = _positive_int(body["long_run_min_s"], f"{where}.long_run_min_s")
    long_m = _positive_int(body["long_run_min_m"], f"{where}.long_run_min_m")
    tempo_s = _positive_int(body["tempo_min_s"], f"{where}.tempo_min_s")
    if tempo_s >= long_s:
        raise PaceConfigError(f"{where}.tempo_min_s is not shorter than the long run")
    rep_share = _share(body["rep_share"], f"{where}.rep_share")
    rest_body = _mapping(body["rest"], f"{where}.rest")
    _exact(rest_body, _REST_KEYS, f"{where}.rest")
    rest = {key: _positive_int(rest_body[key], f"{where}.rest.{key}") for key in _REST_KEYS}
    if rest["speed_endurance_min_s"] > rest["speed_endurance_max_s"]:
        raise PaceConfigError(f"{where}.rest speed endurance window is empty")
    if rest["anaerobic_min_s"] > rest["anaerobic_max_s"]:
        raise PaceConfigError(f"{where}.rest anaerobic window is empty")
    if rest["threshold_min_s"] > rest["threshold_max_s"]:
        raise PaceConfigError(f"{where}.rest threshold window is empty")
    if rest["broken_piece_max_s"] >= rest["set_break_min_s"]:
        raise PaceConfigError(f"{where}.rest set break is not longer than a piece rest")
    return {
        "long_run_min_s": long_s,
        "long_run_min_m": long_m,
        "tempo_min_s": tempo_s,
        "rep_share": rep_share,
        "rest": rest,
    }


def _reject_banned(node: object, where: str) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in _BANNED_KEYS:
                raise PaceConfigError(f"{where}: {key} is not a pace field")
            _reject_banned(value, f"{where}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            _reject_banned(value, f"{where}[{index}]")


def _exact(body: dict, expected: tuple[str, ...], where: str) -> None:
    if tuple(body) != expected and set(body) != set(expected):
        raise PaceConfigError(f"{where} keys are {sorted(body)}")
    if set(body) != set(expected):
        raise PaceConfigError(f"{where} keys are {sorted(body)}")


def _mapping(value: object, where: str) -> dict:
    if not isinstance(value, dict) or not value:
        raise PaceConfigError(f"{where} is not a table")
    return value


def _word(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PaceConfigError(f"{where} is empty")
    return value


def _positive_int(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise PaceConfigError(f"{where} is not a positive integer")
    return value


def _positive_decimal(value: object, where: str) -> Decimal:
    if not isinstance(value, Decimal) or value <= 0:
        raise PaceConfigError(f"{where} is not a positive number")
    return value


def _share(value: object, where: str) -> Decimal:
    number = _positive_decimal(value, where)
    if number >= 1:
        raise PaceConfigError(f"{where} is not a share below 1")
    return number


def _decimals(value: object, keys: tuple[str, ...], where: str) -> dict[str, Decimal]:
    body = _mapping(value, where)
    _exact(body, keys, where)
    found: dict[str, Decimal] = {}
    for key in keys:
        found[key] = _positive_decimal(body[key], f"{where}.{key}")
    return found


def _export(value: object) -> object:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {key: _export(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_export(item) for item in value]
    return value


# Checking the shipped file at import is what makes a bad config fail at startup.
get_pace_config()
