# export_pace_config.py — print the checked pace table.

"""Load rio/v0.3/pace.yml, refuse a bad file, and print the table as JSON.

Decimals keep the spellings from the file. The script does not write a
second copy into the tree unless the caller passes -o.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.pace_config import PaceConfigError, get_pace_config


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        payload = get_pace_config().as_export()
    except PaceConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    text = json.dumps(payload, indent=2) + "\n"
    if not args:
        sys.stdout.write(text)
        return 0
    if len(args) == 2 and args[0] == "-o":
        Path(args[1]).write_text(text, encoding="utf-8")
        return 0
    print("usage: export_pace_config.py [-o path]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
