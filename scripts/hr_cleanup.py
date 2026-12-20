#!/usr/bin/env python3
"""Delete run_hr_samples rows older than 90 days.

Correctness does not depend on this job. Reads already hide expired rows,
and each runner's streams are cleaned when they are read or written.
The matching cron stays commented out until someone turns it on.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STREAM_DAYS = 90


def main() -> int:
    url = os.environ.get("RIO_SUPABASE_URL", "").strip()
    key = os.environ.get("RIO_SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url or not key:
        return 0
    try:
        from ui.cloud_store import SupabaseDirectory
        from ui.cloud_config import cloud_settings
    except Exception:
        return 0
    settings = cloud_settings()
    if settings is None:
        return 0
    directory = SupabaseDirectory(settings["url"], settings["anon_key"], settings["service_key"])
    cutoff = (datetime.now(timezone.utc) - timedelta(days=STREAM_DAYS)).isoformat()
    try:
        client = directory._client(directory.service_key)
        client.table("run_hr_samples").delete().lt("started_at", cutoff).execute()
    except Exception:
        # Table 057 may not exist yet.
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
