# intervals_notice.py — the Strava-only warning on hub status.

"""A connected athlete whose hub rows include a Strava stub gets one
plain warning. Anyone else gets the prefs unchanged, so a closed flag
and a quiet account keep the same keys.

The stub is a hub activity whose source is Strava: the watch reached
Strava, and Strava reached Intervals. That path gives rio nothing.
"""

from __future__ import annotations

STRAVA_ONLY_WARNING = (
    "Your watch sends runs to Strava, and Strava sends them to Intervals.icu. Rio does not get those runs."
)


def attach_notice(client, user_id: str, prefs: dict) -> dict:
    """Prefs, plus strava_only and warning when a stub is stored."""
    if not isinstance(prefs, dict) or prefs.get("connected") is not True:
        return prefs
    try:
        from ui.intervals_store import IntervalsStoreError, list_activities

        rows = list_activities(client, user_id)
    except IntervalsStoreError:
        return prefs
    except Exception:
        return prefs
    if not any(isinstance(row, dict) and row.get("strava_stub") is True for row in rows):
        return prefs
    noted = dict(prefs)
    noted["strava_only"] = True
    noted["warning"] = STRAVA_ONLY_WARNING
    return noted
