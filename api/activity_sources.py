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


PLAN_STRAVA_NOTE = "Connect Strava in Settings to see your runs here."
PLAN_INTERVALS_NOTE = "Connect Intervals.icu in Settings to see your runs here."
FILLED_CHECK_STRAVA = "Filled from Strava. Check it before you save."
FILLED_CHECK_INTERVALS = "Filled from Intervals.icu. Check it before you save."
FILLED_CONFIRM_STRAVA = "Filled from Strava. Confirm these reps before they set a mark."
FILLED_CONFIRM_INTERVALS = "Filled from Intervals.icu. Confirm these reps before they set a mark."
THIN_STRAVA = "Connect Strava, or log the hard day, so next week's note can talk about trending."
THIN_INTERVALS = "Connect Intervals.icu, or log the hard day, so next week's note can talk about trending."
ACTIVITY_PAGE_STRAVA = "Activity is the runs Strava brought in for this season. Opening the page syncs newer ones."
ACTIVITY_PAGE_INTERVALS = "Activity is the runs Intervals.icu brought in for this season. Opening the page syncs newer ones."
ACTIVITY_BULLET_STRAVA = "Activity shows Strava runs, distance, and heart rate. Opening the page syncs newer runs."
ACTIVITY_BULLET_INTERVALS = "Activity shows Intervals.icu runs, distance, and heart rate. Opening the page syncs newer runs."
SETTINGS_MEANING_STRAVA = "Settings holds your name, pace units, heart rate, and Strava. The danger zone clears the plan or the account."
SETTINGS_MEANING_INTERVALS = "Settings holds your name, pace units, heart rate, and Intervals.icu. The danger zone clears the plan or the account."
SETTINGS_BULLET_STRAVA = "Settings holds your name, time zone, pace units, and Strava. The danger zone clears marks, the plan, or the account."
SETTINGS_BULLET_INTERVALS = "Settings holds your name, time zone, pace units, and Intervals.icu. The danger zone clears marks, the plan, or the account."
INTRO_MEANING_STRAVA = "The intro points you to Start, Strava, and Plan. Done and Skip both save that you have seen it."
INTRO_MEANING_INTERVALS = "The intro points you to Start, Intervals.icu, and Plan. Done and Skip both save that you have seen it."
GUIDE_CONNECT_INTERVALS = "Connect Intervals.icu on Home or in Settings. Intervals.icu brings the runs in, and those runs are only visible to you."
MARK_LAPS_INTERVALS = "Unconfirmed Intervals.icu laps do not."


def thin_sentence(*, intervals_configured: bool) -> str:
    """The thin-week note. A closed guard keeps Connect Strava."""
    if activity_sources(intervals_configured=intervals_configured)["show_intervals"]:
        return THIN_INTERVALS
    return THIN_STRAVA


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
