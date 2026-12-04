# time_parse.py — one clock reader for an 800 and a rep prefix. Rules only.

"""The string that was written, read once.

A clock is minutes, seconds from 00 through 59, and an optional fraction.
`1:75` is not a time: the seconds are not turned into another minute.
An 800 outside the pace file's range is refused with one plain sentence.
A leading `3 × 800` is reps and meters. It is never a time.
`read_paste` reads a pasted list of splits. Each split keeps the text
that was written. Nothing in that reading is saved.

No model. No score, probability, or readiness. This is not a classification,
so it does not store an ontology version.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from engines.pace_config import get_pace_config

TIME_CLOCK = "time_clock"
TIME_NOT_A_CLOCK = "time_not_a_clock"
TIME_SECONDS_INVALID = "time_seconds_invalid"
TIME_800_OUT_OF_RANGE = "time_800_out_of_range"
TIME_READ_AS_STRUCTURE = "time_read_as_structure"
PASTE_SPLITS = "paste_splits"
PASTE_EMPTY = "paste_empty"
PASTE_NOT_TEXT = "paste_not_text"
PASTE_SPLIT = "paste_split"

# A bare integer after × is meters once it is at least this long.
# "3 × 800" is three reps of 800 m. "6 x 57.5" stays a list of times.
_STRUCTURE_METERS = 100

_CLOCK = re.compile(r"^(\d+):(\d{2})(\.\d+)?$")
_CLOCK_FIND = re.compile(r"(?<![\d:])(\d+:\d{2}(?:\.\d+)?)(?![\d:])")
_STRUCTURE = re.compile(
    r"^(?P<count>[1-9]\d*)\s*(?P<mark>[×x])\s*(?P<meters>\d+)(?![\d.])"
    r"(?:\s*(?P<unit>meters|meter|m)\b)?",
    re.IGNORECASE,
)
_NUMBER = re.compile(r"(?<![\d:.])(\d+(?:\.\d+)?)(?![\d:.])")
_COUNT_MARK = re.compile(r"(?<![\d.])([1-9]\d*)\s*[×x]", re.IGNORECASE)
_LABEL_INDEX = re.compile(
    r"(?:\b(?:lap|laps|rep|reps|split|splits)\s+|#\s*)(\d+)(?![\d.])",
    re.IGNORECASE,
)
_DISTANCE = re.compile(
    r"(?<![\d:.])(\d+(?:\.\d+)?)\s*(?:kilometers|kilometer|km|meters|meter|m)\b",
    re.IGNORECASE,
)
_LAP_GAP = re.compile(r"[\s,;]*")


class TimeError(ValueError):
    """A string this parser will not call a time. `reason` is the rule."""

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


@dataclass(frozen=True)
class ClockReading:
    """One clock, as it was written. `text` is that string, not a rewrite."""

    text: str
    minutes: int
    seconds: int
    fraction: str
    total: Decimal
    reason: str = TIME_CLOCK


@dataclass(frozen=True)
class StructureReading:
    """A leading `3 × 800`. `text` is the prefix that was written."""

    text: str
    count: int
    meters: int
    reason: str = TIME_READ_AS_STRUCTURE


@dataclass(frozen=True)
class LineReading:
    """What one line contained. A structure prefix contributes no clock."""

    text: str
    reason: str
    structure: StructureReading | None
    clocks: tuple[ClockReading, ...]


@dataclass(frozen=True)
class PasteSplit:
    """One split from a paste. `text` is the token that was written."""

    text: str
    seconds: str
    reason: str = PASTE_SPLIT


@dataclass(frozen=True)
class PasteReading:
    """Splits read from a paste. Nothing here is saved."""

    text: str
    reason: str
    splits: tuple[PasteSplit, ...]


def plain_range_message() -> str:
    """The sentence an athlete sees for an 800 outside the pace file's range."""
    cfg = get_pace_config()
    low = _bound_label(cfg.plausible_min)
    high = _bound_label(cfg.plausible_max)
    return f"An 800 is between {low} and {high}."


def read_clock(value: object) -> ClockReading:
    """One clock. `1:75` raises. The text is the string that was read."""
    if not isinstance(value, str):
        raise TimeError("That is not a time.", TIME_NOT_A_CLOCK)
    text = value.strip()
    match = _CLOCK.fullmatch(text)
    if match is None:
        raise TimeError("That is not a time.", TIME_NOT_A_CLOCK)
    seconds = int(match.group(2))
    if seconds >= 60:
        raise TimeError("That is not a time.", TIME_SECONDS_INVALID)
    fraction = match.group(3) or ""
    body = f"{seconds}{fraction}" if fraction else str(seconds)
    total = Decimal(match.group(1)) * 60 + Decimal(body)
    if total <= 0:
        raise TimeError("That is not a time.", TIME_NOT_A_CLOCK)
    return ClockReading(
        text=text,
        minutes=int(match.group(1)),
        seconds=seconds,
        fraction=fraction,
        total=total,
    )


def require_800(value: object, *, invalid_message: str) -> ClockReading:
    """An 800 for Start, a mark, or a goal.

    A clock that is not an 800 uses `invalid_message`. A clock outside
    1:30–4:10 uses the plain range sentence. The returned text is the
    string that was read.
    """
    try:
        reading = read_clock(value)
    except TimeError as exc:
        raise TimeError(invalid_message, exc.reason) from exc
    if not get_pace_config().plausible(reading.total):
        raise TimeError(plain_range_message(), TIME_800_OUT_OF_RANGE)
    return reading


def leading_structure(text: str) -> tuple[StructureReading | None, str]:
    """A leading `3 × 800`, and the rest of the line. Otherwise the line."""
    if not isinstance(text, str) or not text:
        return None, text
    match = _STRUCTURE.match(text)
    if match is None:
        return None, text
    meters = int(match.group("meters"))
    unit = match.group("unit")
    if meters < _STRUCTURE_METERS and not unit:
        return None, text
    if meters <= 0:
        return None, text
    prefix = text[: match.end()]
    reading = StructureReading(text=prefix, count=int(match.group("count")), meters=meters)
    return reading, text[match.end() :]


def parse_line(value: object) -> LineReading:
    """A clock, or a structure prefix plus any clocks after it.

    `1:75` raises. `3 × 800` comes back as structure and no clocks.
    The text is what was written, aside from space at the ends.
    """
    if not isinstance(value, str):
        raise TimeError("That is not a time.", TIME_NOT_A_CLOCK)
    text = value.strip()
    if not text:
        raise TimeError("That is not a time.", TIME_NOT_A_CLOCK)
    structure, rest = leading_structure(text)
    if structure is not None:
        return LineReading(
            text=text,
            reason=TIME_READ_AS_STRUCTURE,
            structure=structure,
            clocks=tuple(_clocks_in(rest)),
        )
    clock = read_clock(text)
    return LineReading(text=clock.text, reason=clock.reason, structure=None, clocks=(clock,))


def _clocks_in(rest: str) -> list[ClockReading]:
    return [read_clock(match.group(1)) for match in _CLOCK_FIND.finditer(rest)]


def read_paste(value: object) -> PasteReading:
    """Splits in a pasted list. The text on each split is what was written.

    A clock uses `read_clock`. `1:75` raises. A bare number is seconds.
    `3 × 800` is structure and is not a split. An integer before `x` or
    `×` that is not structure is a rep count and is not a split. A lap,
    rep, or split index, and a `#` index, are not splits. An integer
    with only spaces, commas, or semicolons between it and a later clock
    on the same line is that row's index. A distance with a unit is not
    a split. No split is `paste_empty`. One or more is `paste_splits`.
    """
    if not isinstance(value, str):
        raise TimeError("That is not a list of splits.", PASTE_NOT_TEXT)
    text = value.strip()
    if not text:
        return PasteReading(text="", reason=PASTE_EMPTY, splits=())
    clocks = _paste_clocks(text)
    masked = _paste_masks(text)
    found: list[tuple[int, PasteSplit]] = []
    for start, end, token in _paste_numbers(text):
        if _overlaps(start, end, masked) or _overlaps(start, end, clocks):
            continue
        if not _positive_seconds(token):
            continue
        if _lap_index(text, start, end, token, clocks):
            continue
        found.append((start, PasteSplit(text=token, seconds=_normalize_seconds(token))))
    for start, end, token in clocks:
        if _overlaps(start, end, masked):
            continue
        reading = read_clock(token)
        found.append((start, PasteSplit(text=token, seconds=_clock_seconds(reading))))
    found.sort(key=lambda item: item[0])
    splits = tuple(item[1] for item in found)
    reason = PASTE_SPLITS if splits else PASTE_EMPTY
    return PasteReading(text=text, reason=reason, splits=splits)


def _paste_clocks(text: str) -> list[tuple[int, int, str]]:
    found: list[tuple[int, int, str]] = []
    for match in _CLOCK_FIND.finditer(text):
        token = match.group(1)
        read_clock(token)
        found.append((match.start(1), match.end(1), token))
    return found


def _paste_numbers(text: str) -> list[tuple[int, int, str]]:
    return [(match.start(1), match.end(1), match.group(1)) for match in _NUMBER.finditer(text)]


def _paste_masks(text: str) -> list[tuple[int, int]]:
    spans = _structure_spans(text)
    for match in _COUNT_MARK.finditer(text):
        span = (match.start(), match.end())
        if not _overlaps(span[0], span[1], spans):
            spans.append(span)
    for match in _LABEL_INDEX.finditer(text):
        spans.append((match.start(1), match.end(1)))
    for match in _DISTANCE.finditer(text):
        spans.append((match.start(1), match.end(1)))
    return spans


def _structure_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    index = 0
    length = len(text)
    while index < length:
        if not text[index].isdigit():
            index += 1
            continue
        structure, _rest = leading_structure(text[index:])
        if structure is None:
            index += 1
            continue
        end = index + len(structure.text)
        spans.append((index, end))
        index = end if end > index else index + 1
    return spans


def _lap_index(text: str, start: int, end: int, token: str, clocks: list[tuple[int, int, str]]) -> bool:
    if "." in token:
        return False
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    if line_end < 0:
        line_end = len(text)
    for clock_start, _clock_end, _clock_token in clocks:
        if clock_start < end or clock_start >= line_end or clock_start < line_start:
            continue
        if _LAP_GAP.fullmatch(text[end:clock_start]):
            return True
    return False


def _clock_seconds(reading: ClockReading) -> str:
    return _normalize_seconds(format(reading.total, "f"))


def _positive_seconds(token: str) -> bool:
    return Decimal(_normalize_seconds(token)) > 0


def _normalize_seconds(token: str) -> str:
    if "." not in token:
        return str(int(token))
    whole, frac = token.split(".", 1)
    frac = frac.rstrip("0")
    whole_text = str(int(whole or "0"))
    if not frac:
        return whole_text
    return f"{whole_text}.{frac}"


def _overlaps(start: int, end: int, spans: list[tuple[int, int]] | list[tuple[int, int, str]]) -> bool:
    for span in spans:
        if start < span[1] and span[0] < end:
            return True
    return False


def _bound_label(total: int) -> str:
    return f"{total // 60}:{total % 60:02d}"
