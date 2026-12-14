# test_recap.py — weekly recap from a plan, stored results, and stored adapt codes.

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.screens import plan_view
from engines.season import adapt, sequence
from ui.progress import week_sunday
from ui.recap import recap_view
from ui.week_review import week_review

START = date(2026, 4, 19)
GOAL_DAY = date(2027, 3, 19)
WEEK = 27


def _no_score(view: dict) -> None:
    if "probability" in view or "readiness" in view or "readiness_score" in view:
        raise AssertionError("a score was added")
    for value in view.values():
        text = str(value).lower()
        if "probability" in text or "readiness_score" in text:
            raise AssertionError("a score was named")


def _plan():
    return sequence("2:02.9", START, "1:55.0", GOAL_DAY)


def _rows(plan: dict, week: int) -> list[dict]:
    return [session for session in plan["sessions"] if session["week_number"] == week]


def _codes(plan: dict, week: int) -> set[str]:
    found = set()
    for session in _rows(plan, week):
        found.update(session["reason_codes"])
    return found


def test_an_unmarked_week_is_a_blank_recap() -> None:
    """No results and no mark. Volume is this week beside the week before."""
    plan = _plan()
    view = recap_view(
        week=WEEK,
        sessions=plan["sessions"],
        actuals={},
        marks={},
    )
    _no_score(view)
    if view["completed"] != "0 of 6":
        raise AssertionError(f"completed was {view['completed']}")
    if view["marks"] != "—":
        raise AssertionError(f"marks were {view['marks']}")
    expected = "0 m · 0 m the week before"
    if view["volume"] != expected:
        raise AssertionError(f"volume was {view['volume']}")
    if view["next"] != "Next week stays as written.":
        raise AssertionError(f"next was {view['next']}")
    if "explain(" in Path(ROOT / "ui" / "recap.py").read_text(encoding="utf-8"):
        raise AssertionError("the recap calls the model")


def test_results_and_a_week_mark() -> None:
    """A stored result counts. A week mark with no results counts as marked."""
    plan = _plan()
    days = {session["day_of_week"]: session for session in _rows(plan, WEEK)}
    tuesday = days["Tuesday"]
    thursday = days["Thursday"]
    actuals = {
        tuesday["date"]: {
            "template_id": tuesday["template_id"],
            "numbers": [90.0],
            "mark": "on_track",
        },
        thursday["date"]: {
            "template_id": "other",
            "numbers": [99.0],
            "mark": "smashing",
        },
    }
    view = recap_view(week=WEEK, sessions=plan["sessions"], actuals=actuals, marks={})
    _no_score(view)
    if view["completed"] != "1 of 6":
        raise AssertionError(f"a mismatched template counted: {view['completed']}")
    if view["marks"] != "Tuesday on_track":
        raise AssertionError(f"marks were {view['marks']}")

    actuals[thursday["date"]]["template_id"] = thursday["template_id"]
    view = recap_view(
        week=WEEK,
        sessions=plan["sessions"],
        actuals=actuals,
        marks={WEEK: "smashing"},
    )
    if view["completed"] != "2 of 6":
        raise AssertionError(f"completed was {view['completed']}")
    if view["marks"] != "Tuesday on_track · Thursday smashing":
        raise AssertionError(f"marks were {view['marks']}")
    both = recap_view(
        week=WEEK,
        sessions=plan["sessions"],
        actuals=actuals,
        marks={WEEK: "not_hitting"},
    )
    if both["marks"] != "Tuesday on_track · Thursday smashing · not_hitting":
        raise AssertionError(f"the week mark was dropped: {both['marks']}")

    marked = recap_view(week=WEEK, sessions=plan["sessions"], actuals={}, marks={WEEK: "smashing"})
    if marked["completed"] != "Marked" or marked["marks"] != "smashing":
        raise AssertionError(f"a week mark was {marked['completed']} / {marked['marks']}")


def test_next_sentence_uses_codes_on_the_following_week() -> None:
    """The sentence names an adapt code stored on the next week, or says it stays."""
    plan = _plan()
    stayed = adapt(plan, WEEK, "on_track")
    same = recap_view(week=WEEK, sessions=stayed["sessions"], actuals={}, marks={WEEK: "on_track"})
    _no_score(same)
    if same["completed"] != "Marked" or same["marks"] != "on_track":
        raise AssertionError("on_track was not the week's mark")
    if same["next"] != "Next week stays as written.":
        raise AssertionError(f"on_track changed the next week: {same['next']}")

    spoken = {
        "extra_easy_week": "Next week is an easy week.",
        "harder_template": "Next week uses a harder session.",
        "moved_back_one_week": "Next week moves back one week.",
        "skipped_ahead_one_week": "Next week skips ahead one week.",
        "moved_back_one_phase": "Next week moves back one phase.",
        "advanced_one_phase": "Next week advances one phase.",
    }
    # Week 29 is the last week of phase 3, so not-hitting slides week 30.
    # Week 28 is the week before that boundary, so smashing skips week 29 ahead.
    for outcome, week in (("not_hitting", 29), ("smashing", 28)):
        updated = adapt(plan, week, outcome)
        codes = _codes(updated, week + 1)
        expected = None
        for code, sentence in spoken.items():
            if code in codes:
                expected = sentence
                break
        if expected is None:
            raise AssertionError(f"{outcome} stored no change code: {codes}")
        view = recap_view(
            week=week,
            sessions=updated["sessions"],
            actuals={},
            marks={week: outcome},
        )
        _no_score(view)
        if view["next"] != expected:
            raise AssertionError(f"{outcome} was said as {view['next']}")


def test_a_partial_load_counts_only_loaded_days() -> None:
    """A loaded day contributes that distance. A day with no file contributes 0.

    A week with no file shows 0 m. Template meters are not used.
    """
    plan = _plan()
    rows = _rows(plan, WEEK)
    first = rows[0]["date"]
    second = rows[1]["date"]
    previous = _rows(plan, WEEK - 1)[0]["date"]
    if len(rows) < 3:
        raise AssertionError("the week had no unloaded day")
    view = recap_view(
        week=WEEK,
        sessions=plan["sessions"],
        actuals={},
        marks={},
        distances={first: 5600, second: 4000, "1999-01-01": 99999},
    )
    _no_score(view)
    expected = "9,600 m · 0 m the week before"
    if view["volume"] != expected:
        raise AssertionError(f"loaded volume was {view['volume']}")
    mixed = recap_view(
        week=WEEK,
        sessions=plan["sessions"],
        actuals={},
        marks={},
        distances={first: 5600.6, second: None},
    )
    if mixed["volume"] != "5,601 m · 0 m the week before":
        raise AssertionError(f"a blank file kept template meters: {mixed['volume']}")
    earlier = recap_view(
        week=WEEK,
        sessions=plan["sessions"],
        actuals={},
        marks={},
        distances={previous: 8000},
    )
    if earlier["volume"] != "0 m · 8,000 m the week before":
        raise AssertionError(f"the week before used template meters: {earlier['volume']}")
    blank = recap_view(
        week=WEEK,
        sessions=plan["sessions"],
        actuals={},
        marks={},
        distances={first: None, second: "5600"},
    )
    if blank["volume"] != "0 m · 0 m the week before":
        raise AssertionError(f"unreadable files used template meters: {blank['volume']}")
    if "probability" in view["volume"] or "readiness" in view["volume"]:
        raise AssertionError("volume named a score")


def test_weekly_page_reads_loaded_files() -> None:
    source = (ROOT / "ui" / "streamlit_app.py").read_text(encoding="utf-8")
    start = source.index("def page_weekly(")
    end = source.index("\ndef page_season(")
    page = source[start:end]
    if "loaded_distances(" not in page or "distances=" not in page:
        raise AssertionError("weekly recap ignores loaded Intervals files")
    if "urlopen" in page or "fetch_activity" in page or "explain(" in page:
        raise AssertionError("weekly recap calls the network or the model")
    recap_source = (ROOT / "ui" / "recap.py").read_text(encoding="utf-8")
    if "work_meters" in recap_source or "from engines" in recap_source:
        raise AssertionError("the recap uses template meters")


def test_the_last_week_has_nothing_after_it() -> None:
    plan = _plan()
    last = plan["season_length_weeks"]
    view = recap_view(week=last, sessions=plan["sessions"], actuals={}, marks={})
    _no_score(view)
    if view["next"] != "This is the last week.":
        raise AssertionError(f"last week said {view['next']}")
    if "the week before" not in view["volume"]:
        raise AssertionError("the last week dropped the week before")
    first = recap_view(week=1, sessions=plan["sessions"], actuals={}, marks={})
    if "the week before" in first["volume"]:
        raise AssertionError("week 1 invented a previous week")
    if first["volume"] != "0 m":
        raise AssertionError(f"week 1 volume was {first['volume']}")


def _sunday() -> date:
    return week_sunday(START, 1)


def _session(day: date, name: str, template: str = "se_400_r90_x6") -> dict:
    return {
        "date": day.isoformat(),
        "week_number": 1,
        "day_of_week": name,
        "template_id": template,
    }


def _lines(view: dict) -> tuple:
    return (view["went_well"], view["to_watch"], view["unknown"], view["shown"])


def _banned(view: dict) -> None:
    for key in ("score", "grade", "probability", "readiness", "readiness_score"):
        if key in view:
            raise AssertionError(f"a {key} key was added")
    for value in view.values():
        if isinstance(value, str) and ("probability" in value.lower() or "readiness" in value.lower()):
            raise AssertionError(value)


def test_a_review_stays_closed_until_after_thursday() -> None:
    """Finished weeks are open. The current week opens on Friday."""
    sunday = _sunday()
    tuesday = sunday + timedelta(days=2)
    thursday = sunday + timedelta(days=4)
    friday = sunday + timedelta(days=5)
    sessions = [_session(tuesday, "Tuesday")]
    early = week_review(week=1, sessions=sessions, today=thursday, start=START)
    _banned(early)
    if early["shown"] is not False or early["went_well"] or early["to_watch"]:
        raise AssertionError(early)
    if early["reason_codes"] != ["week_review_closed"]:
        raise AssertionError(early["reason_codes"])
    opened = week_review(week=1, sessions=sessions, today=friday, start=START)
    if opened["shown"] is not True or opened["went_well"] != ["Unknown"]:
        raise AssertionError(opened)
    finished = week_review(
        week=1,
        sessions=sessions,
        today=sunday + timedelta(days=7),
        start=START,
    )
    if finished["shown"] is not True or finished["unknown"] is not True:
        raise AssertionError(finished)


def test_split_thresholds_are_two_and_five_percent() -> None:
    """Within 2% went well. More than 5% is to watch. The 5% line is neither."""
    sunday = _sunday()
    tuesday = sunday + timedelta(days=2)
    thursday = sunday + timedelta(days=4)
    today = sunday + timedelta(days=7)
    sessions = [_session(tuesday, "Tuesday"), _session(thursday, "Thursday")]
    held = week_review(
        week=1,
        sessions=sessions,
        actuals={
            tuesday.isoformat(): {"template_id": "se_400_r90_x6", "numbers": [102], "mark": "on_track"},
            thursday.isoformat(): {"template_id": "se_400_r90_x6", "numbers": [100], "mark": "on_track"},
        },
        targets={tuesday.isoformat(): [100], thursday.isoformat(): [100]},
        today=today,
        start=START,
    )
    _banned(held)
    if held["went_well"] != ["Tuesday splits were within 2%.", "Thursday splits were within 2%."]:
        raise AssertionError(held)
    if held["to_watch"] or held["unknown"] is not False:
        raise AssertionError(held)
    off = week_review(
        week=1,
        sessions=sessions,
        actuals={
            tuesday.isoformat(): {"template_id": "se_400_r90_x6", "numbers": [106], "mark": "not_hitting"},
            thursday.isoformat(): {"template_id": "se_400_r90_x6", "numbers": [94], "mark": "smashing"},
        },
        targets={tuesday.isoformat(): [100], thursday.isoformat(): [100]},
        today=today,
        start=START,
    )
    if off["to_watch"] != [
        "Tuesday splits were more than 5% off.",
        "Thursday splits were more than 5% off.",
    ]:
        raise AssertionError(off)
    if off["went_well"]:
        raise AssertionError(off)
    edge = week_review(
        week=1,
        sessions=[_session(tuesday, "Tuesday")],
        actuals={tuesday.isoformat(): {"template_id": "se_400_r90_x6", "numbers": [105], "mark": "not_hitting"}},
        targets={tuesday.isoformat(): [100]},
        today=today,
        start=START,
    )
    if edge["went_well"] or edge["to_watch"] or edge["unknown"] is not False:
        raise AssertionError(edge)
    if "week_review_between" not in edge["reason_codes"]:
        raise AssertionError(edge["reason_codes"])
    again = week_review(
        week=1,
        sessions=sessions,
        actuals={
            tuesday.isoformat(): {"template_id": "se_400_r90_x6", "numbers": [102], "mark": "on_track"},
            thursday.isoformat(): {"template_id": "se_400_r90_x6", "numbers": [100], "mark": "on_track"},
        },
        targets={tuesday.isoformat(): [100], thursday.isoformat(): [100]},
        today=today,
        start=START,
    )
    if again != held:
        raise AssertionError("the same inputs changed the lines")


def test_strava_rows_and_an_unconfirmed_fill_do_not_change_a_line() -> None:
    """Strict Q3. A matched Strava run and an unconfirmed fill add nothing."""
    sunday = _sunday()
    tuesday = sunday + timedelta(days=2)
    thursday = sunday + timedelta(days=4)
    today = sunday + timedelta(days=7)
    sessions = [_session(tuesday, "Tuesday"), _session(thursday, "Thursday", "aer_5000_r0_x1")]
    actuals = {
        tuesday.isoformat(): {"template_id": "se_400_r90_x6", "numbers": [100], "mark": "on_track"},
    }
    targets = {tuesday.isoformat(): [100]}
    clean = week_review(
        week=1,
        sessions=sessions,
        actuals=actuals,
        activities=[],
        bikes=[],
        targets=targets,
        today=today,
        start=START,
    )
    strava_run = {
        "id": "strava-1",
        "source": "strava",
        "date": thursday.isoformat(),
        "matched": True,
        "reps": [1],
        "work_m": 99999,
    }
    strava_bike = {"date": thursday.isoformat(), "minutes": 50, "strava_id": "strava-bike"}
    with_strava = week_review(
        week=1,
        sessions=sessions,
        actuals=actuals,
        activities=[strava_run],
        bikes=[strava_bike],
        targets=targets,
        today=today,
        start=START,
    )
    if _lines(clean) != _lines(with_strava):
        raise AssertionError((clean, with_strava))
    filled = dict(actuals)
    filled[thursday.isoformat()] = {
        "template_id": "aer_5000_r0_x1",
        "numbers": [1],
        "mark": "smashing",
        "unconfirmed": True,
    }
    waiting = week_review(
        week=1,
        sessions=sessions,
        actuals=filled,
        activities=[strava_run],
        bikes=[strava_bike],
        targets={**targets, thursday.isoformat(): [100]},
        today=today,
        start=START,
    )
    if _lines(waiting) != _lines(clean):
        raise AssertionError(waiting)
    confirmed = dict(filled)
    confirmed[thursday.isoformat()] = {
        "template_id": "aer_5000_r0_x1",
        "numbers": [106],
        "mark": "not_hitting",
        "source": "strava",
        "confirmed": True,
    }
    kept = week_review(
        week=1,
        sessions=sessions,
        actuals=confirmed,
        targets={**targets, thursday.isoformat(): [100]},
        today=today,
        start=START,
    )
    if "Thursday splits were more than 5% off." not in kept["to_watch"]:
        raise AssertionError(kept)


def test_done_manual_and_bike_count_and_missing_data_is_unknown() -> None:
    """A Done tap, a rio manual run, and a bike swap can each supply a line."""
    sunday = _sunday()
    monday = sunday + timedelta(days=1)
    tuesday = sunday + timedelta(days=2)
    thursday = sunday + timedelta(days=4)
    today = sunday + timedelta(days=7)
    sessions = [
        _session(monday, "Monday", "aer_5000_r0_x1"),
        _session(tuesday, "Tuesday"),
        _session(thursday, "Thursday"),
    ]
    done = week_review(
        week=1,
        sessions=sessions,
        actuals={tuesday.isoformat(): {"template_id": "se_400_r90_x6", "completed": True, "numbers": []}},
        today=today,
        start=START,
    )
    if done["went_well"] != ["Tuesday was done."] or done["to_watch"] != ["0 of 1 easy days done."] or done["unknown"] is not False:
        raise AssertionError(done)
    manual = week_review(
        week=1,
        sessions=sessions,
        activities=[
            {
                "id": "rio-1",
                "source": "rio",
                "date": tuesday.isoformat(),
                "reason_code": "activity_manual_run",
                "reps": [100],
            }
        ],
        targets={tuesday.isoformat(): [100]},
        today=today,
        start=START,
    )
    if manual["went_well"] != ["Tuesday splits were within 2%."] or manual["to_watch"] != ["0 of 1 easy days done."]:
        raise AssertionError(manual)
    logged = week_review(
        week=1,
        sessions=sessions,
        activities=[{"id": "rio-2", "source": "rio", "date": tuesday.isoformat(), "reps": []}],
        today=today,
        start=START,
    )
    if logged["went_well"] != ["Tuesday was logged."] or logged["to_watch"] != ["0 of 1 easy days done."]:
        raise AssertionError(logged)
    bike = week_review(
        week=1,
        sessions=sessions,
        bikes=[{"date": monday.isoformat(), "minutes": 40, "strava_id": None}],
        today=today,
        start=START,
    )
    if bike["went_well"] != ["Monday was a bike.", "Easy days done (1 of 1)."]:
        raise AssertionError(bike)
    if bike["to_watch"] or "week_review_easy_days" not in bike["reason_codes"]:
        raise AssertionError(bike)
    missing = week_review(week=1, sessions=sessions, today=today, start=START)
    if missing["went_well"] != ["Unknown"] or missing["to_watch"] != ["Unknown"] or missing["unknown"] is not True:
        raise AssertionError(missing)
    no_target = week_review(
        week=1,
        sessions=sessions,
        actuals={tuesday.isoformat(): {"template_id": "se_400_r90_x6", "numbers": [90], "mark": "on_track"}},
        today=today,
        start=START,
    )
    if no_target["unknown"] is not True or "Unknown" not in no_target["went_well"]:
        raise AssertionError(no_target)
    if week_review(week=1, sessions=sessions, today=None, start=START)["unknown"] is not True:
        raise AssertionError("a missing date invented a line")


def test_plan_view_review_ignores_strava_and_keeps_reject_score() -> None:
    """The plan payload carries the same lines, and reject_score stays."""
    plan = _plan()
    season = SimpleNamespace(
        inputs=("2:02.9", START.isoformat(), "1:55.0", GOAL_DAY.isoformat()),
        plan=plan,
        marks={},
        actuals={},
        activities=[],
        notes={},
        digest="digest",
    )
    sunday = _sunday()
    friday = sunday + timedelta(days=5)
    monday = sunday + timedelta(days=1)
    clean = plan_view(season, friday, {}, None)
    season.activities = [
        {
            "id": "strava-9",
            "source": "strava",
            "date": monday.isoformat(),
            "matched": True,
            "reps": [1],
            "work_m": 50000,
        }
    ]
    season.actuals = {
        monday.isoformat(): {
            "template_id": "aer_5000_r0_x1",
            "numbers": [1],
            "mark": "smashing",
            "unconfirmed": True,
        }
    }
    dirty = plan_view(
        season,
        friday,
        {},
        None,
        bikes=[{"date": monday.isoformat(), "minutes": 40, "strava_id": "strava-9"}],
    )
    if clean["week_reviews"] != dirty["week_reviews"]:
        raise AssertionError("a Strava row changed a review line")
    review = clean["week_reviews"]["1"]
    _banned(review)
    if review["shown"] is not True or review["went_well"] != ["Unknown"]:
        raise AssertionError(review)
    for session in clean["sessions"]:
        if "_rep_seconds" in session:
            raise AssertionError("rep seconds leaked onto the session")
    source = (ROOT / "api" / "insight_flow.py").read_text(encoding="utf-8")
    if "def reject_score(" not in source:
        raise AssertionError("reject_score was removed")
    thursday = plan_view(season, sunday + timedelta(days=4), {}, None)
    if thursday["week_reviews"]["1"]["shown"] is not False:
        raise AssertionError(thursday["week_reviews"]["1"])
    ridden = plan_view(
        season,
        sunday + timedelta(days=7),
        {},
        None,
        bikes=[{"date": monday.isoformat(), "minutes": 40, "strava_id": None}],
    )
    if "Monday was a bike." not in ridden["week_reviews"]["1"]["went_well"]:
        raise AssertionError(ridden["week_reviews"]["1"])
    if "1 of 3 easy days done." not in ridden["week_reviews"]["1"]["to_watch"]:
        raise AssertionError(ridden["week_reviews"]["1"])


def test_easy_days_done_counts_rio_records_only() -> None:
    """R8. 3 of 3 went well. A skip is to watch. Strava, taper, and future days stay out."""
    sunday = _sunday()
    monday = sunday + timedelta(days=1)
    wednesday = sunday + timedelta(days=3)
    friday = sunday + timedelta(days=5)
    saturday = sunday + timedelta(days=6)
    later = sunday + timedelta(days=7)
    sessions = _easy_week(sunday)
    done = {
        sunday.isoformat(): _tap(sunday),
        monday.isoformat(): _tap(monday),
        wednesday.isoformat(): _tap(wednesday),
    }
    full = week_review(week=1, sessions=sessions, actuals=done, today=friday, start=START)
    _banned(full)
    if "Easy days done (3 of 3)." not in full["went_well"]:
        raise AssertionError(full)
    if "Easy days done (3 of 3)." in full["to_watch"] or full["unknown"] is not False:
        raise AssertionError(full)
    if "week_review_easy_days" not in full["reason_codes"]:
        raise AssertionError(full["reason_codes"])
    again = week_review(week=1, sessions=sessions, actuals=done, today=friday, start=START)
    if again != full:
        raise AssertionError("the same inputs changed the lines")

    skipped = dict(done)
    del skipped[wednesday.isoformat()]
    partial = week_review(week=1, sessions=sessions, actuals=skipped, today=friday, start=START)
    if partial["to_watch"] != ["2 of 3 easy days done."]:
        raise AssertionError(partial)
    if "2 of 3 easy days done." in partial["went_well"] or "Easy days done" in " ".join(partial["went_well"]):
        raise AssertionError(partial)

    strava_run = {
        "id": "strava-easy",
        "source": "strava",
        "date": wednesday.isoformat(),
        "matched": True,
        "reps": [1],
        "work_m": 5000,
    }
    strava_bike = {"date": wednesday.isoformat(), "minutes": 40, "strava_id": "strava-bike"}
    waiting = dict(skipped)
    waiting[wednesday.isoformat()] = {
        "template_id": "aer_5000_r0_x1",
        "numbers": [1],
        "mark": "smashing",
        "source": "strava",
        "unconfirmed": True,
    }
    with_strava = week_review(
        week=1,
        sessions=sessions,
        actuals=waiting,
        activities=[strava_run],
        bikes=[strava_bike],
        today=friday,
        start=START,
    )
    without = week_review(
        week=1,
        sessions=sessions,
        actuals=skipped,
        activities=[],
        bikes=[],
        today=friday,
        start=START,
    )
    if _lines(with_strava) != _lines(without) or _lines(without) != _lines(partial):
        raise AssertionError((with_strava, without, partial))

    confirmed = dict(skipped)
    confirmed[wednesday.isoformat()] = {
        "template_id": "aer_5000_r0_x1",
        "numbers": [1800],
        "mark": "on_track",
        "source": "strava",
        "confirmed": True,
    }
    kept = week_review(
        week=1,
        sessions=sessions,
        actuals=confirmed,
        targets={wednesday.isoformat(): [1800]},
        today=later,
        start=START,
    )
    if "Easy days done (3 of 3)." not in kept["went_well"]:
        raise AssertionError(kept)
    manual = week_review(
        week=1,
        sessions=sessions,
        actuals=skipped,
        activities=[{"id": "rio-easy", "source": "rio", "date": wednesday.isoformat(), "reps": []}],
        today=later,
        start=START,
    )
    if "Easy days done (3 of 3)." not in manual["went_well"]:
        raise AssertionError(manual)
    if "Wednesday was logged." not in manual["went_well"]:
        raise AssertionError(manual)
    bike = week_review(
        week=1,
        sessions=sessions,
        actuals=skipped,
        bikes=[{"date": wednesday.isoformat(), "minutes": 30, "strava_id": None}],
        today=later,
        start=START,
    )
    if "Easy days done (3 of 3)." not in bike["went_well"] or "Wednesday was a bike." not in bike["went_well"]:
        raise AssertionError(bike)
    typed = dict(skipped)
    typed[wednesday.isoformat()] = {"template_id": "aer_5000_r0_x1", "numbers": [1800], "mark": "on_track"}
    entered = week_review(week=1, sessions=sessions, actuals=typed, today=later, start=START)
    if "Easy days done (3 of 3)." not in entered["went_well"]:
        raise AssertionError(entered)

    early = week_review(week=1, sessions=sessions, actuals=done, today=sunday + timedelta(days=4), start=START)
    if early["shown"] is not False or _easy_text(early):
        raise AssertionError(early)

    ahead = _easy_week(sunday) + [_session(saturday, "Saturday", "aer_5000_r0_x1")]
    hidden = week_review(week=1, sessions=ahead, actuals=done, today=friday, start=START)
    if _easy_text(hidden):
        raise AssertionError(hidden)
    opened = week_review(week=1, sessions=ahead, actuals=done, today=later, start=START)
    if "3 of 4 easy days done." not in opened["to_watch"]:
        raise AssertionError(opened)

    plan = _plan()
    week_rows = _rows(plan, 1)
    easy_days = [
        session
        for session in week_rows
        if str(session["template_id"]).startswith("aer_") and "weekly_aerobic_long_run" not in session["reason_codes"]
    ]
    if len(easy_days) != 3:
        raise AssertionError(easy_days)
    actuals = {session["date"]: _tap_for(session) for session in easy_days}
    real = week_review(
        week=1,
        sessions=plan["sessions"],
        actuals=actuals,
        today=later,
        start=START,
    )
    if "Easy days done (3 of 3)." not in real["went_well"]:
        raise AssertionError(real)
    blank = dict(actuals)
    blank[easy_days[2]["date"]] = {"template_id": easy_days[2]["template_id"], "missed": True, "numbers": []}
    missed = week_review(week=1, sessions=plan["sessions"], actuals=blank, today=later, start=START)
    if "2 of 3 easy days done." not in missed["to_watch"] or "Easy days done (3 of 3)." in missed["went_well"]:
        raise AssertionError(missed)

    last = plan["season_length_weeks"]
    taper_rows = _rows(plan, last)
    if not any("taper_volume" in session["reason_codes"] for session in taper_rows):
        raise AssertionError("the last week is not a taper")
    taper_easy = [
        session
        for session in taper_rows
        if str(session["template_id"]).startswith("aer_") and session["template_id"] != "rr_800_r0_x1"
    ]
    taper_actuals = {session["date"]: _tap_for(session) for session in taper_easy}
    taper_day = date.fromisoformat(taper_rows[-1]["date"]) + timedelta(days=1)
    taper = week_review(
        week=last,
        sessions=plan["sessions"],
        actuals=taper_actuals,
        today=taper_day,
        start=START,
    )
    _banned(taper)
    if _easy_text(taper) or "week_review_easy_days" in taper["reason_codes"]:
        raise AssertionError(taper)
    if not any(line.endswith("was done.") for line in taper["went_well"]):
        raise AssertionError(taper)


def _easy_week(sunday: date) -> list[dict]:
    rows = []
    for offset, name, template, codes in (
        (0, "Sunday", "aer_5000_r0_x1", ["phase_1", "phase_primary"]),
        (1, "Monday", "aer_5000_r0_x1", ["phase_1", "phase_primary"]),
        (2, "Tuesday", "se_400_r90_x6", ["phase_1", "phase_secondary"]),
        (3, "Wednesday", "aer_5000_r0_x1", ["phase_1", "phase_primary"]),
        (4, "Thursday", "mv_60_r120_x10", ["phase_1", "phase_secondary"]),
        (6, "Saturday", "aer_9500_r0_x1", ["phase_1", "phase_primary", "weekly_aerobic_long_run"]),
    ):
        day = sunday + timedelta(days=offset)
        rows.append(
            {
                "date": day.isoformat(),
                "week_number": 1,
                "day_of_week": name,
                "template_id": template,
                "reason_codes": list(codes),
            }
        )
    return rows


def _tap(day: date) -> dict:
    if not isinstance(day, date):
        raise AssertionError(day)
    return {"template_id": "aer_5000_r0_x1", "completed": True, "numbers": []}


def _tap_for(session: dict) -> dict:
    return {"template_id": session["template_id"], "completed": True, "numbers": []}


def _easy_text(view: dict) -> bool:
    lines = list(view["went_well"]) + list(view["to_watch"])
    return any("easy days done" in line.lower() or line.startswith("Easy days done") for line in lines)


def main() -> None:
    test_an_unmarked_week_is_a_blank_recap()
    test_results_and_a_week_mark()
    test_next_sentence_uses_codes_on_the_following_week()
    test_a_partial_load_counts_only_loaded_days()
    test_weekly_page_reads_loaded_files()
    test_the_last_week_has_nothing_after_it()
    test_a_review_stays_closed_until_after_thursday()
    test_split_thresholds_are_two_and_five_percent()
    test_strava_rows_and_an_unconfirmed_fill_do_not_change_a_line()
    test_done_manual_and_bike_count_and_missing_data_is_unknown()
    test_plan_view_review_ignores_strava_and_keeps_reject_score()
    test_easy_days_done_counts_rio_records_only()
    print("recap ok")


if __name__ == "__main__":
    main()
