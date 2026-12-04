# time_parse.py — one clock reader for an 800 and a rep prefix. Rules only.

"""The string that was written, read once.

A clock is minutes, seconds from 00 through 59, and an optional fraction.
`1:75` is not a time: the seconds are not turned into another minute.
An 800 outside the pace file's range is refused with one plain sentence.
A leading `3 × 800` is reps and meters. It is never a time.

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


def _bound_label(total: int) -> str:
    return f"{total // 60}:{total % 60:02d}"
