# test_activity_sources.py — the connect decision, closed and open.

"""No network. A closed guard shows no hub. An open guard leads with Intervals.

The web file must carry the same empty-state sentences.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.activity_sources import (
    ACTIVITY_BULLET_INTERVALS,
    ACTIVITY_PAGE_INTERVALS,
    FILLED_CHECK_INTERVALS,
    FILLED_CONFIRM_INTERVALS,
    GUIDE_CONNECT_INTERVALS,
    INTERVALS_CONNECT,
    INTERVALS_CONNECTED,
    INTERVALS_EMPTY_LABEL,
    INTERVALS_EMPTY_LINK,
    INTERVALS_EMPTY_REST,
    INTRO_INTERVALS_BODY,
    INTRO_MEANING_INTERVALS,
    MARK_LAPS_INTERVALS,
    PLAN_INTERVALS_NOTE,
    PLAN_LOG_NOTE,
    SETTINGS_BULLET_INTERVALS,
    SETTINGS_MEANING_INTERVALS,
    THIN_INTERVALS,
    THIN_LOG,
    activity_sources,
    strava_offer_for,
    thin_sentence,
)
from api.intervals_config import CREDENTIAL_NAMES, ENV_FLAG
from api.screens import connection_notice
from ui.activities import NOT_CONNECTED_NOTICE
from ui.intro import guide_html


def _clear(monkeypatch) -> None:
    monkeypatch.delenv(ENV_FLAG, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)


def _open(monkeypatch) -> None:
    _clear(monkeypatch)
    monkeypatch.setenv(ENV_FLAG, "on")
    for name in CREDENTIAL_NAMES:
        monkeypatch.setenv(name, "x")


def test_closed_guard_keeps_strava_and_names_no_connection() -> None:
    body = activity_sources(intervals_configured=False, intervals_connected=True, strava_connected=False)
    if body != {
        "primary": "none",
        "show_intervals": False,
        "offer_strava": False,
        "strava_connected": False,
    }:
        raise AssertionError(body)
    if "intervals_connected" in body:
        raise AssertionError(body)
    folded = str(body).casefold()
    for banned in ("access_token", "refresh_token", "score", "probability", "readiness"):
        if banned in folded:
            raise AssertionError(banned)


def test_open_guard_demotes_strava() -> None:
    body = activity_sources(intervals_configured=True, intervals_connected=True, strava_connected=True)
    if body["primary"] != "intervals" or body["offer_strava"] is not False or body["show_intervals"] is not True:
        raise AssertionError(body)
    if body["intervals_connected"] is not True or body["strava_connected"] is not False:
        raise AssertionError(body)
    fresh = activity_sources(intervals_configured=True, intervals_connected=False, strava_connected=False)
    if fresh["offer_strava"] is not False:
        raise AssertionError(fresh)


def test_home_card_follows_the_guard() -> None:
    if strava_offer_for(
        just_generated=True,
        connected=False,
        dismissed=False,
        intervals_configured=False,
    ) is not False:
        raise AssertionError("a closed guard still offered Strava")
    if strava_offer_for(
        just_generated=False,
        connected=False,
        dismissed=False,
        intervals_configured=False,
    ) is not False:
        raise AssertionError("the card showed before a plan was generated")
    if strava_offer_for(
        just_generated=True,
        connected=False,
        dismissed=False,
        intervals_configured=True,
    ) is not False:
        raise AssertionError("a new runner was still offered Strava")


def test_notice_stays_while_the_guard_is_closed(monkeypatch) -> None:
    _clear(monkeypatch)
    monkeypatch.setenv(ENV_FLAG, "on")
    monkeypatch.setenv(CREDENTIAL_NAMES[0], "")
    rows, notice = connection_notice(False, [{"date": "2026-01-01"}])
    if notice is not None or rows != [{"date": "2026-01-01"}]:
        raise AssertionError((notice, rows))
    kept, quiet = connection_notice(True, [{"date": "2026-01-02"}])
    if quiet is not None or kept != [{"date": "2026-01-02"}]:
        raise AssertionError((quiet, kept))


def test_notice_is_omitted_when_the_hub_is_on(monkeypatch) -> None:
    _open(monkeypatch)
    rows, notice = connection_notice(False, [])
    if notice is not None or rows != []:
        raise AssertionError((notice, rows))


def test_intro_swaps_only_when_the_hub_is_on(monkeypatch) -> None:
    _clear(monkeypatch)
    closed = guide_html()
    if "Log your runs" not in closed or INTRO_INTERVALS_BODY in closed or "Connect Strava" in closed:
        raise AssertionError(closed)
    _open(monkeypatch)
    opened = guide_html()
    if INTRO_INTERVALS_BODY not in opened or "Connect Strava" in opened:
        raise AssertionError(opened)
    if "Set your goal" not in opened or "Check your plan" not in opened:
        raise AssertionError(opened)


def test_thin_week_names_the_open_source(monkeypatch) -> None:
    from ui.insights import THIN, phase_story

    if THIN != THIN_LOG:
        raise AssertionError(THIN)
    _clear(monkeypatch)
    closed = phase_story(phase=4, week=1, sessions=[], thin=True)
    closed_note = "" if closed is None else str((closed.get("panel") or {}).get("note") or "")
    if closed is None or closed_note != THIN_LOG or "Intervals" in closed_note:
        raise AssertionError(closed)
    _open(monkeypatch)
    opened = phase_story(phase=4, week=1, sessions=[], thin=True)
    opened_note = "" if opened is None else str((opened.get("panel") or {}).get("note") or "")
    if opened is None or opened_note != THIN_INTERVALS or "Connect Strava" in opened_note:
        raise AssertionError(opened)
    if thin_sentence(intervals_configured=False) != THIN_LOG:
        raise AssertionError(thin_sentence(intervals_configured=False))


def test_web_copy_matches() -> None:
    web = (ROOT / "web" / "lib" / "activity-source.ts").read_text(encoding="utf-8")
    for sentence in (
        INTERVALS_CONNECT,
        INTERVALS_CONNECTED,
        INTERVALS_EMPTY_LABEL,
        INTERVALS_EMPTY_REST,
        INTERVALS_EMPTY_LINK,
        INTRO_INTERVALS_BODY,
        PLAN_LOG_NOTE,
        PLAN_INTERVALS_NOTE,
        FILLED_CHECK_INTERVALS,
        FILLED_CONFIRM_INTERVALS,
        THIN_LOG,
        THIN_INTERVALS,
        ACTIVITY_PAGE_INTERVALS,
        ACTIVITY_BULLET_INTERVALS,
        SETTINGS_MEANING_INTERVALS,
        SETTINGS_BULLET_INTERVALS,
        INTRO_MEANING_INTERVALS,
        GUIDE_CONNECT_INTERVALS,
        MARK_LAPS_INTERVALS,
    ):
        if sentence not in web:
            raise AssertionError(sentence)
    panel = (ROOT / "web" / "components" / "IntervalsPanel.tsx").read_text(encoding="utf-8")
    settings = (ROOT / "web" / "components" / "SettingsView.tsx").read_text(encoding="utf-8")
    if "access_token" in panel or "refresh_token" in panel:
        raise AssertionError("the panel names a token")
    if "Connect Intervals" in settings:
        raise AssertionError("the connect control belongs on the panel")
    if "INTERVALS_PERMISSION" not in settings:
        raise AssertionError("Settings lost the permission sentence")
