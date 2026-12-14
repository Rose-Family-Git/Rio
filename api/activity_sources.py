# activity_sources.py — which connect option Settings and empty states lead with.

"""Intervals.icu is the hub only when the INT-01 guard is open.

A closed guard (flag off, or any of the four env values empty) keeps Strava
as the primary connect option. The page then shows nothing about Intervals.
An open guard demotes Strava: a connected account still works, and a new
runner is not offered a Strava connect. No token is a field here.

GET /intervals/status is already 404 when the guard is closed, so this
module does not add a route.
"""

from __future__ import annotations

INTERVALS_CONNECT = "Connect Intervals.icu"
INTERVALS_CONNECTED = "Connected."
INTERVALS_EMPTY_LABEL = "Intervals.icu isn't connected"
INTERVALS_EMPTY_LEAD = "No runs yet."
INTERVALS_EMPTY_REST = (
    "Connect Intervals.icu and your runs will show up here, matched to your plan."
)
INTERVALS_EMPTY_LINK = "Connect Intervals.icu in Settings"
INTRO_INTERVALS_TITLE = INTERVALS_CONNECT
INTRO_INTERVALS_BODY = "In Settings, connect Intervals.icu so your runs show up."


def activity_sources(
    *,
    intervals_configured: bool,
    intervals_connected: bool = False,
    strava_connected: bool = False,
) -> dict:
    """The connect decision. A closed guard does not carry an Intervals connection."""
    connected = bool(strava_connected)
    if not intervals_configured:
        return {
            "primary": "strava",
            "show_intervals": False,
            "offer_strava": True,
            "strava_connected": connected,
        }
    return {
        "primary": "intervals",
        "show_intervals": True,
        "offer_strava": False,
        "intervals_connected": bool(intervals_connected),
        "strava_connected": connected,
    }


def strava_offer_for(
    *,
    just_generated: bool,
    connected: bool,
    dismissed: bool,
    intervals_configured: bool,
) -> bool:
    """The Home card. The hub suppresses it. A closed guard keeps the old rule."""
    if not activity_sources(intervals_configured=intervals_configured)["offer_strava"]:
        return False
    from ui.plan_strava import should_offer_strava

    return should_offer_strava(
        just_generated=just_generated,
        connected=connected,
        dismissed=dismissed,
    )
