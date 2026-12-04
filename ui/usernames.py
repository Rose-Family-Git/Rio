# usernames.py — shape, fold, and block rules for a public handle.

"""One public handle per account. Rules only. No model call.

The save order is the one in docs/architecture.md: username_invalid,
username_reserved, username_refused, abuse_refused, username_taken,
username_set. A blocked, reserved, or impersonating handle returns the
same message. The reason code still names which list matched.

This module does not write a row and does not keep a previous handle.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path
from typing import NamedTuple

USERNAME_INVALID = "username_invalid"
USERNAME_RESERVED = "username_reserved"
USERNAME_REFUSED = "username_refused"
ABUSE_REFUSED = "abuse_refused"
USERNAME_TAKEN = "username_taken"
USERNAME_SET = "username_set"

USERNAME_REASONS = (
    USERNAME_INVALID,
    USERNAME_RESERVED,
    USERNAME_REFUSED,
    ABUSE_REFUSED,
    USERNAME_TAKEN,
    USERNAME_SET,
)

# One sentence for every list hit, so the reply does not name the list.
REFUSED_MESSAGE = "That username is not available."

_MIN = 1
_MAX = 40
_DATA = Path(__file__).resolve().parent.parent / "data"
# A shorter entry matches the whole handle only.
_ATHLETE_CONTAINS = 6
_WORD_CONTAINS = 10
_BLOCK_CONTAINS = 4

_Lists = tuple[
    tuple[tuple[str, bool], ...],
    tuple[tuple[str, bool], ...],
    tuple[tuple[str, bool], ...],
    tuple[tuple[str, bool], ...],
]
_CACHE: _Lists | None = None


class UsernameBlock(NamedTuple):
    """A list hit. message is REFUSED_MESSAGE for every reason_code here."""

    reason_code: str
    message: str


def fold(value: object) -> str:
    """The unique key. NFKC, casefold, then ASCII letters and digits only."""
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFKC", value).casefold()
    return "".join(char for char in text if char.isascii() and char.isalnum())


def check_shape(value: object) -> str | None:
    """The stored handle, or None when the shape rule fails.

    Trim, then 1 to 40 ASCII letters and digits, including one letter.
    The stored handle is lowercase. A failure is username_invalid.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not _MIN <= len(text) <= _MAX:
        return None
    if not text.isascii() or not text.isalnum():
        return None
    if not any(char.isalpha() for char in text):
        return None
    stored = text.lower()
    if fold(stored) != stored:
        return None
    return stored


def check_blocked(value: object) -> UsernameBlock | None:
    """The list hit, or None when no list matches.

    Order is username_reserved, then username_refused, then abuse_refused.
    The message is REFUSED_MESSAGE for each of those codes. Shape is a
    separate rule. An empty fold matches nothing.
    """
    key = fold(value)
    if not key:
        return None
    athletes, words, blocked, abuse = _lists()
    if _hits(key, athletes, _ATHLETE_CONTAINS):
        return UsernameBlock(USERNAME_RESERVED, REFUSED_MESSAGE)
    if _hits(key, words, _WORD_CONTAINS) or _hits(key, blocked, _BLOCK_CONTAINS):
        return UsernameBlock(USERNAME_REFUSED, REFUSED_MESSAGE)
    if _hits(key, abuse, _BLOCK_CONTAINS):
        return UsernameBlock(ABUSE_REFUSED, REFUSED_MESSAGE)
    return None


def check_duplicate(candidate: object, held: object) -> str | None:
    """username_taken when the folded keys match. None when they do not.

    Letter case does not make a second handle. held is one handle or a list
    of handles. An empty fold matches nothing. This does not know which
    account holds the key, so the caller leaves out the account's own row.
    """
    key = fold(candidate)
    if not key:
        return None
    for item in _held_items(held):
        if fold(item) == key:
            return USERNAME_TAKEN
    return None


def reason_for(candidate: object, held: object = ()) -> str:
    """The first username save rule that matches. This does not write a row."""
    stored = check_shape(candidate)
    if stored is None:
        return USERNAME_INVALID
    blocked = check_blocked(stored)
    if blocked is not None:
        return blocked.reason_code
    if check_duplicate(stored, held) is not None:
        return USERNAME_TAKEN
    return USERNAME_SET


def _held_items(held: object) -> tuple[object, ...]:
    if isinstance(held, str):
        return (held,)
    if isinstance(held, (list, tuple)):
        return tuple(held)
    return ()


def _hits(key: str, entries: tuple[tuple[str, bool], ...], contains_at: int) -> bool:
    for folded, exact in entries:
        if not folded:
            continue
        if key == folded:
            return True
        if exact or len(folded) < contains_at:
            continue
        if folded in key:
            return True
    return False


def _lists() -> _Lists:
    global _CACHE
    if _CACHE is None:
        blocked, abuse = _load_blocklist(_DATA / "username_blocklist.txt")
        _CACHE = (
            _load_plain(_DATA / "reserved_athletes.txt"),
            _load_plain(_DATA / "reserved_words.txt"),
            blocked,
            abuse,
        )
    return _CACHE


def _load_plain(path: Path) -> tuple[tuple[str, bool], ...]:
    rows: list[tuple[str, bool]] = []
    for line in _lines(path):
        rows.append(_entry(line))
    return tuple(row for row in rows if row[0])


def _load_blocklist(path: Path) -> tuple[tuple[tuple[str, bool], ...], tuple[tuple[str, bool], ...]]:
    blocked: list[tuple[str, bool]] = []
    abuse: list[tuple[str, bool]] = []
    bucket = blocked
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            marker = line[1:].strip().casefold()
            if marker in ("category: abuse", "category:abuse"):
                bucket = abuse
            elif marker in ("category: blocked", "category:blocked"):
                bucket = blocked
            continue
        key, exact = _entry(line)
        if key:
            bucket.append((key, exact))
    return tuple(blocked), tuple(abuse)


def _lines(path: Path) -> list[str]:
    rows = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        rows.append(line)
    return rows


def _entry(line: str) -> tuple[str, bool]:
    exact = line.startswith("=")
    text = line[1:].strip() if exact else line
    return fold(text), exact
