# intervals_permission.py — the Intervals.icu permission, in one place.

"""D-IC5. RIO asks Intervals.icu for ACTIVITY:READ and nothing else.

The privacy page, the terms, and Settings use these sentences. The same
words are in web/lib/intervals-permission.ts. A test reads that file and
fails if the two copies drift.
"""

from __future__ import annotations

INTERVALS_SCOPE = "ACTIVITY:READ"

INTERVALS_PERMISSION = (
    "When you connect Intervals.icu, RIO asks only for ACTIVITY:READ. "
    "That permission is read access to your completed activities. "
    "RIO does not ask to write activities, and it does not ask for wellness, "
    "calendar, chats, the workout library, or settings."
)

INTERVALS_DISCONNECT = (
    "When Intervals.icu is connected, Disconnect in Settings, under Intervals.icu, "
    "deletes the stored token and the activities RIO kept from that read. "
    "Delete my account removes them with the account when those records are present. "
    "You can also revoke RIO on the Intervals.icu settings page, under Apps."
)

INTERVALS_NOT_OFFERED = (
    "Connect Intervals.icu is shown in Settings only when that connection is turned on. "
    "Until then, Settings does not offer Connect."
)
