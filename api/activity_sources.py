# activity_sources.py — which connect option Settings and empty states lead with.

"""Intervals.icu is the hub only when the INT-01 guard is open.

A closed guard (flag off, or any of the four env values empty) shows
nothing about Intervals. Runs still come from a rio manual log or a file
upload. Strava is not a connect option. No token is a field here.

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
INTRO_LOG_TITLE = "Log your runs"
INTRO_LOG_BODY = "On Activity, log a run, or upload a file in Settings."


def activity_sources(
    *,
    intervals_configured: bool,
    intervals_connected: bool = False,
    strava_connected: bool = False,
) -> dict:
    """The connect decision. A closed guard does not carry an Intervals connection."""
    del strava_connected
    if not intervals_configured:
        return {
            "primary": "none",
            "show_intervals": False,
            "offer_strava": False,
            "strava_connected": False,
        }
    return {
        "primary": "intervals",
        "show_intervals": True,
        "offer_strava": False,
        "intervals_connected": bool(intervals_connected),
        "strava_connected": False,
    }


PLAN_INTERVALS_NOTE = "Connect Intervals.icu in Settings to see your runs here."
PLAN_LOG_NOTE = "Log a run on Activity, or upload a file in Settings, to see your runs here."
FILLED_CHECK_INTERVALS = "Filled from Intervals.icu. Check it before you save."
FILLED_CHECK_LOG = "Filled from a stored run. Check it before you save."
FILLED_CONFIRM_INTERVALS = "Filled from Intervals.icu. Confirm these reps before they set a mark."
FILLED_CONFIRM_LOG = "Filled from a stored run. Confirm these reps before they set a mark."
THIN_INTERVALS = "Connect Intervals.icu, or log the hard day, so next week's note can talk about trending."
THIN_LOG = "Log the hard day so next week's note can talk about trending."
ACTIVITY_PAGE_INTERVALS = "Activity is the runs Intervals.icu brought in for this season. Opening the page syncs newer ones."
ACTIVITY_PAGE_LOG = "Activity is the runs you logged, uploaded, or confirmed for this season."
ACTIVITY_BULLET_INTERVALS = "Activity shows Intervals.icu runs, distance, and heart rate. Opening the page syncs newer runs."
ACTIVITY_BULLET_LOG = "Activity shows logged, uploaded, and confirmed runs, distance, and heart rate."
SETTINGS_MEANING_INTERVALS = "Settings holds your name, pace units, heart rate, and Intervals.icu. The danger zone clears the plan or the account."
SETTINGS_MEANING_LOG = "Settings holds your name, pace units, and heart rate. The danger zone clears the plan or the account."
SETTINGS_BULLET_INTERVALS = "Settings holds your name, time zone, pace units, and Intervals.icu. The danger zone clears marks, the plan, or the account."
SETTINGS_BULLET_LOG = "Settings holds your name, time zone, and pace units. The danger zone clears marks, the plan, or the account."
INTRO_MEANING_INTERVALS = "The intro points you to Start, Intervals.icu, and Plan. Done and Skip both save that you have seen it."
INTRO_MEANING_LOG = "The intro points you to Start, logging, and Plan. Done and Skip both save that you have seen it."
GUIDE_CONNECT_INTERVALS = "Connect Intervals.icu on Home or in Settings. Intervals.icu brings the runs in, and those runs are only visible to you."
GUIDE_CONNECT_LOG = "Log a run on Activity, or upload a file in Settings. Those runs are only visible to you."
MARK_LAPS_INTERVALS = "Unconfirmed Intervals.icu laps do not."
MARK_LAPS_LOG = "Unconfirmed imported laps do not."


def thin_sentence(*, intervals_configured: bool) -> str:
    """The thin-week note. A closed guard asks the runner to log the hard day."""
    if activity_sources(intervals_configured=intervals_configured)["show_intervals"]:
        return THIN_INTERVALS
    return THIN_LOG


def strava_offer_for(
    *,
    just_generated: bool,
    connected: bool,
    dismissed: bool,
    intervals_configured: bool,
) -> bool:
    """The Home Strava card is gone. Always false."""
    del just_generated, connected, dismissed, intervals_configured
    return False
