# test_ontology_v03.py — rio/v0.3 is a version-string copy of rio/v0.1.

"""PA1a. The v0.3 paper matches v0.1 except the version string.

pace.yml is the PA1b pace table. support.yml is the PA8b support table.
Neither is a copy of a v0.1 file. The live ledger still reads rio/v0.1
for capacities and the goal. A fixture classification stores rio/v0.3.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OLD = ROOT / "rio" / "v0.1"
NEW = ROOT / "rio" / "v0.3"

# The only edits a v0.3 file may carry. Order does not matter; each
# replacement runs on the v0.1 text and must land on the v0.3 text.
_VERSION_EDITS = (
    ("# 800 constraints v0.1", "# 800 constraints rio/v0.3"),
    ('ontology_version: "v0.1"', 'ontology_version: "rio/v0.3"'),
)


def _files(folder: Path) -> list[str]:
    return sorted(
        path.relative_to(folder).as_posix()
        for path in folder.rglob("*")
        if path.is_file()
    )


def test_v03_diff_is_only_the_version_string() -> None:
    old_names = _files(OLD)
    new_names = _files(NEW)
    extra = [name for name in new_names if name not in old_names]
    missing = [name for name in old_names if name not in new_names]
    if missing or extra != ["pace.yml", "support.yml"]:
        raise AssertionError((missing, extra))
    if not (NEW / "pace.yml").is_file() or not (NEW / "support.yml").is_file():
        raise AssertionError("pace.yml or support.yml is missing")
    if "constraints.yml" not in old_names:
        raise AssertionError("constraints.yml is missing")
    changed = []
    for name in old_names:
        old_text = (OLD / name).read_text(encoding="utf-8")
        new_text = (NEW / name).read_text(encoding="utf-8")
        expected = old_text
        for before, after in _VERSION_EDITS:
            expected = expected.replace(before, after)
        if new_text != expected:
            raise AssertionError(f"{name} differs by more than the version string")
        if new_text != old_text:
            changed.append(name)
        if "v0.1" in new_text:
            raise AssertionError(f"{name} still says v0.1")
    if changed != ["constraints.yml"]:
        raise AssertionError(changed)
    constraints = (NEW / "constraints.yml").read_text(encoding="utf-8")
    if 'ontology_version: "rio/v0.3"' not in constraints:
        raise AssertionError("v0.3 constraints are missing the version string")
    if constraints.count("rio/v0.3") != 2:
        raise AssertionError("version string appears somewhere other than the two version lines")


def test_ledger_entries_keep_v01() -> None:
    from engines.classify import ONTOLOGY_VERSION as classify_version
    from engines.ledger import ONTOLOGY_VERSION, PAPER, Ledger
    from engines.prescribe import CONSTRAINTS_PATH, PAPER as prescribe_paper
    from engines.season import _WEIGHTS_PATH

    if PAPER != OLD or prescribe_paper != OLD:
        raise AssertionError((PAPER, prescribe_paper))
    if CONSTRAINTS_PATH != OLD / "constraints.yml":
        raise AssertionError(CONSTRAINTS_PATH)
    if _WEIGHTS_PATH != OLD / "event_weights.yml":
        raise AssertionError(_WEIGHTS_PATH)
    if ONTOLOGY_VERSION != "v0.1" or classify_version != "rio/v0.3":
        raise AssertionError((ONTOLOGY_VERSION, classify_version))

    ledger = Ledger()
    entry = ledger.record_fixture(ROOT / "tests" / "fixtures" / "easy.yml", date(2026, 10, 16))
    if entry["ontology_version"] != "rio/v0.3":
        raise AssertionError(entry["ontology_version"])
    if any(item["ontology_version"] != "rio/v0.3" for item in ledger.entries):
        raise AssertionError(ledger.entries)

    planned = (ROOT / "tests" / "fixtures" / "planned" / "aer_4000_r0_x1.yml").read_text(
        encoding="utf-8"
    )
    if 'ontology_version: "v0.1"' not in planned:
        raise AssertionError("the stored planned row no longer says v0.1")
    if "rio/v0.3" in planned:
        raise AssertionError("the stored planned row was rewritten to v0.3")
