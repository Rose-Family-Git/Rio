# test_no_pace_copies.py — pace numbers live in one file.

"""rio/v0.3/pace.yml is the only copy the engines can read.

Docs explain the contract. Recorded fixtures are outputs. CSS lengths,
SVG paths, and display checks that the aerobic fraction is absent are
not a second table.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.pace_config import get_pace_config, number_text

_SKIP_PREFIXES = (
    "docs/",
    "tests/fixtures/",
    "web/e2e/",
    "web/components/body-map/",
)
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".next", ".venv"}
_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".mjs", ".yml", ".yaml"}
_LINE_SKIP = re.compile(r"rem\b|rgba|vw\b|px\b|em\b|ms\b|--rio-|letter-spacing|animation-duration")


def _tokens() -> list[str]:
    cfg = get_pace_config()
    found: list[str] = []

    def add(value: object) -> None:
        if not hasattr(value, "as_tuple"):
            return
        text = number_text(value)  # type: ignore[arg-type]
        # 0.01 is also a meter epsilon and a CSS duration. 0.2 is the lap-match gap.
        if text in {"0.01", "0.2"} or text in found:
            return
        found.append(text)

    for value in cfg.multipliers.values():
        add(value)
    add(cfg.easy_cutoff)
    add(cfg.race_rep_floor)
    add(cfg.ceiling_per_week)
    add(cfg.tolerance_share)
    for formula in cfg.lines.values():
        for value in formula.values():
            add(value)
    add(cfg.bands["steady"]["slower_than"])
    add(cfg.bands["steady"]["faster_than"])
    return found


def _source_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in _SKIP_DIRS for part in path.parts):
            continue
        if path.suffix not in _SUFFIXES:
            continue
        relative = path.relative_to(ROOT).as_posix()
        if relative == "rio/v0.3/pace.yml":
            continue
        if relative.startswith(_SKIP_PREFIXES):
            continue
        files.append(path)
    return files


def test_no_other_file_copies_a_pace_number() -> None:
    """A pace decimal from the file does not appear in another source file."""
    tokens = _tokens()
    if len(tokens) < 8:
        raise AssertionError(tokens)
    pattern = re.compile(
        "|".join(rf"(?<![\d.]){re.escape(token)}(?![\d.])" for token in tokens)
    )
    copies: list[str] = []
    for path in _source_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        for line_number, line in enumerate(text.splitlines(), start=1):
            if _LINE_SKIP.search(line):
                continue
            if pattern.search(line):
                copies.append(f"{path.relative_to(ROOT).as_posix()}:{line_number}")
    if copies:
        raise AssertionError(copies)


def test_pace_py_does_not_keep_its_own_shares() -> None:
    """The weekly log share and the tolerance floor are read, not retyped."""
    cfg = get_pace_config()
    source = (ROOT / "engines" / "pace.py").read_text(encoding="utf-8")
    for value in (cfg.weekly_log_cap, cfg.tolerance_floor_s, cfg.tolerance_share, cfg.ceiling_per_week):
        banned = 'Decimal("' + number_text(value) + '")'
        if banned in source:
            raise AssertionError(banned)
