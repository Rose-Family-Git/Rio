# season_reminder.py — one season reminder after a confirm click.

"""RIO_SEASON_REMINDER unset means this job sends nothing.

The sending key is RIO_SEASON_REMINDER_KEY. While that key is empty the
message waits. Only a confirmed row is sent. The row is deleted after
the send. A second run sends nothing. Unconfirmed rows stay. An email
address is never printed.

Rules only. No model call.
"""

from __future__ import annotations

import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.reminders import (  # noqa: E402
    OFF,
    UNCONFIGURED,
    UNSENT,
    UNREADY,
    ReminderError,
    ServiceReminders,
    deliver_due,
    reminder_enabled,
    reminder_key,
)


def main(argv: list[str] | None = None) -> int:
    """Run one pass. Prints the reason code. Exit 1 when the send failed."""
    del argv
    if not reminder_enabled():
        print(OFF)
        return 0
    try:
        code = _run()
    except ReminderError as exc:
        print(exc.reason_code)
        return 1 if exc.reason_code == UNSENT else 0
    except Exception:
        print(UNREADY)
        return 1
    print(code)
    return 0 if code != UNSENT else 1


def _run() -> str:
    url = os.environ.get("RIO_SUPABASE_URL", "").strip()
    service = os.environ.get("RIO_SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url or not service:
        return UNCONFIGURED
    key = reminder_key()
    if not key:
        return UNCONFIGURED
    from ui.cloud_store import supabase_client

    client = supabase_client(url, service)
    origin = os.environ.get("RIO_FRONTEND_ORIGIN", "")
    return deliver_due(
        ServiceReminders(client),
        key=key,
        origin=origin if isinstance(origin, str) else "",
        opener=urllib.request.urlopen,
    )


if __name__ == "__main__":
    raise SystemExit(main())
