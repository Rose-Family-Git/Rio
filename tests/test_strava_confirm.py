# test_strava_confirm.py — NF-07. A Strava lap fill waits until Confirm.

"""The fill is stored. It sets no mark, completion, count, recap line,
chart point, or pace target. Confirm stores it the way a typed result is stored.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.screens import _pace_logs, session_view
from api.season_service import OpenSeason
from engines.season import sequence
from services.season_commit import apply_activity_marks, commit_result
from ui.activities import with_matched_distances
from ui.activity_board import build_cards, heart_points, weekly_meters
from ui.activity_data import file_heart_rates
from ui.last_session import loaded_distances
from ui.no_watch import session_completed, timed_mark
from ui.past_seasons import _workout_counts
from ui.plan_store import dump_record, load_record
from ui.recap import recap_view
from ui.result import goal_seconds

INPUTS = ("2:02.9", "2026-04-19", "1:55.0", "2027-03-19")
GOAL = goal_seconds("1:55.0")
FILE = "synthetic-se-400-with-recovery"


def _plan() -> dict:
    return sequence(*INPUTS)


def _on(plan: dict, weekday: str) -> dict:
    for session in plan["sessions"]:
        if session["week_number"] == 1 and session["day_of_week"] == weekday:
            return session
    raise AssertionError(f"week 1 has no {weekday}")


def _strava(session: dict) -> dict:
    return {
        "id": "strava-1",
        "source": "strava",
        "date": session["date"],
        "matched": True,
        "name": "Run",
        "reps": [20],
        "template_id": session["template_id"],
        "work_m": 5000,
        "distance": 5000,
        "heart_rate": 150,
    }


def _manual(session: dict, ident: str = "rio-1", seconds: int = 20) -> dict:
    return {
        "id": ident,
        "source": "rio",
        "reason_code": "activity_manual_run",
        "date": session["date"],
        "matched": False,
        "name": "Run",
        "laps": [{"elapsed_seconds": seconds}],
    }


def _bad(value: object) -> bool:
    if isinstance(value, dict):
        if any(key in value for key in ("score", "probability", "readiness", "readiness_score")):
            return True
        return any(_bad(item) for item in value.values())
    if isinstance(value, list):
        return any(_bad(item) for item in value)
    return False


def test_an_unconfirmed_fill_is_stored_and_counts_only_after_confirm() -> None:
    plan = _plan()
    tuesday = _on(plan, "Tuesday")
    activity = _strava(tuesday)
    skipped = apply_activity_marks(plan, [activity], {}, GOAL, {}, {})
    if skipped.applied or skipped.marks or skipped.reason_codes != ["activity_strava_excluded"]:
        raise AssertionError(skipped)
    if skipped.plan is not None:
        raise AssertionError("an unconfirmed fill adapted the season")
    saved = (skipped.actuals or {}).get(tuesday["date"])
    if not isinstance(saved, dict) or saved.get("unconfirmed") is not True:
        raise AssertionError(saved)
    if saved.get("numbers") != [20] or _bad(saved):
        raise AssertionError(saved)
    if timed_mark(saved) is not None or session_completed(tuesday, skipped.actuals):
        raise AssertionError("the fill completed the day")
    logged, completed, _saw = _workout_counts(skipped.actuals or {})
    if logged or completed:
        raise AssertionError((logged, completed))
    view = recap_view(
        week=1,
        sessions=plan["sessions"],
        actuals=skipped.actuals or {},
        marks={},
        distances={},
    )
    if view["marks"] != "—" or not str(view["completed"]).startswith("0 of"):
        raise AssertionError(view)
    if "smashing" in view["marks"] or "Tuesday" in view["marks"]:
        raise AssertionError(view)
    chart_row = dict(saved)
    chart_row["intervals"] = FILE
    chart = {tuesday["date"]: chart_row}
    if loaded_distances(plan["sessions"], chart) or file_heart_rates(plan["sessions"], chart):
        raise AssertionError("an unconfirmed fill drew a chart point")
    if with_matched_distances({}, [activity]):
        raise AssertionError("strava meters reached the volume chart")
    cards = build_cards(
        [],
        [activity],
        plan["sessions"],
        current=INPUTS[0],
        goal=INPUTS[2],
        start=date.fromisoformat(INPUTS[1]),
        goal_day=date.fromisoformat(INPUTS[3]),
    )
    if heart_points(cards) or sum(weekly_meters(cards, date.fromisoformat(INPUTS[1]), 8)):
        raise AssertionError("a strava run drew a chart point")
    logs = _pace_logs(_season(plan, skipped.actuals or {}, [activity]))
    if logs:
        raise AssertionError(logs)
    raw = dump_record({}, skipped.actuals)
    _marks, loaded, _activities = load_record(raw)
    kept = loaded.get(tuesday["date"])
    if not isinstance(kept, dict) or kept.get("unconfirmed") is not True or kept.get("numbers") != [20]:
        raise AssertionError(kept)
    page = session_view(
        _season(plan, skipped.actuals or {}, [activity]),
        tuesday["date"],
        {"prefs": {}, "today": date.fromisoformat(tuesday["date"])},
    )
    if not isinstance(page, dict) or page.get("seed_from_strava") is not True or page.get("summary") or page.get("actual"):
        raise AssertionError(page)
    if not page.get("seed") or page["seed"][0] in (None, ""):
        raise AssertionError(page.get("seed"))

    actuals = dict(skipped.actuals or {})
    confirmed = commit_result(
        plan,
        tuesday,
        str(saved.get("text") or ""),
        saved.get("slots") if isinstance(saved.get("slots"), list) else None,
        FILE,
        actuals,
        {},
        {},
        GOAL,
    )
    if not confirmed.committed or confirmed.marks != {1: "smashing"} or confirmed.plan is None:
        raise AssertionError(confirmed)
    entered = actuals[tuesday["date"]]
    if entered.get("unconfirmed") is True or entered.get("mark") != "smashing" or _bad(entered):
        raise AssertionError(entered)
    if timed_mark(entered) != "smashing" or not session_completed(tuesday, actuals):
        raise AssertionError(entered)
    after = recap_view(week=1, sessions=plan["sessions"], actuals=actuals, marks=confirmed.marks, distances={})
    if "Tuesday" not in after["marks"] or "smashing" not in after["marks"]:
        raise AssertionError(after)
    if str(after["completed"]).startswith("0 of"):
        raise AssertionError(after)
    if not _pace_logs(_season(plan, actuals)):
        raise AssertionError("a confirmed row did not become a pace log")
    typed_chart = {tuesday["date"]: entered}
    if tuesday["date"] not in loaded_distances(plan["sessions"], typed_chart):
        raise AssertionError("a confirmed row did not chart like a typed file")
    if tuesday["date"] not in file_heart_rates(plan["sessions"], typed_chart):
        raise AssertionError("a confirmed row did not chart heart rate like a typed file")
    from api.coach_view import _actuals as coach_actuals

    if coach_actuals({tuesday["date"]: saved}, set()):
        raise AssertionError("an unconfirmed fill reached a coach")
    if tuesday["date"] not in coach_actuals({tuesday["date"]: entered}, set()):
        raise AssertionError("a confirmed row did not read like a typed result")
    again_logged, again_completed, _again = _workout_counts(actuals)
    if again_logged != 1:
        raise AssertionError((again_logged, again_completed))


def test_a_manual_run_still_marks_when_a_strava_fill_is_waiting() -> None:
    """TB-37. The rio run marks the week. The unconfirmed Tuesday fill does not."""
    plan = _plan()
    tuesday = _on(plan, "Tuesday")
    thursday = _on(plan, "Thursday")
    marked = apply_activity_marks(
        plan, [_strava(tuesday), _manual(thursday, "rio-9", 6)], {}, GOAL, {}, {}
    )
    if not marked.applied or marked.marks != {1: "smashing"} or marked.actuals is None:
        raise AssertionError((marked.applied, marked.marks, marked.notice))
    waiting = marked.actuals[tuesday["date"]]
    entered = marked.actuals[thursday["date"]]
    if waiting.get("unconfirmed") is not True or entered.get("unconfirmed") is True:
        raise AssertionError((waiting, entered))
    if timed_mark(waiting) is not None or timed_mark(entered) != "smashing":
        raise AssertionError((waiting, entered))
    view = recap_view(week=1, sessions=plan["sessions"], actuals=marked.actuals, marks=marked.marks, distances={})
    if "Tuesday" in view["marks"] or "Thursday" not in view["marks"]:
        raise AssertionError(view)
    same_day = apply_activity_marks(plan, [_strava(tuesday), _manual(tuesday)], {}, GOAL, {}, {})
    if not same_day.applied or same_day.marks != {1: "smashing"} or same_day.actuals is None:
        raise AssertionError(same_day)
    replaced = same_day.actuals[tuesday["date"]]
    if replaced.get("unconfirmed") is True or replaced.get("mark") != "smashing":
        raise AssertionError(replaced)


def _season(plan: dict, actuals: dict, activities: list | None = None) -> OpenSeason:
    return OpenSeason(
        inputs=INPUTS,
        plan=plan,
        marks={},
        actuals=actuals,
        activities=list(activities or []),
        bases={},
        notes={},
        base_source="stored",
        digest="nf-07",
    )
