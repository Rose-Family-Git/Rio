# test_strava_numbers.py — F6a. Strava runs stay listed. Their numbers do not count.

"""A total, count, average, trend, zone breakdown, or learned pace comes from
a rio record. Disconnecting Strava changes no number except the run list.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.activity_source import (
    REASON_STRAVA_EXCLUDED,
    counts_toward_number,
    strava_left_out,
)
from engines.heart_rate import zones_for
from engines.pace_learn import ranges_for_activities
from ui.activities import with_matched_distances
from ui.activity_board import build_cards, heart_points, week_summary, weekly_meters
from ui.activity_data import session_rows, weekly_completed_meters

START = date(2026, 4, 19)
GOAL = date(2026, 6, 13)


def _activities() -> list[dict]:
    return [
        {
            "id": "strava-1",
            "source": "strava",
            "date": "2026-04-21",
            "matched": True,
            "name": "Morning Run",
            "template_id": "aer_5000_r0_x1",
            "work_m": 5000,
            "distance": 5000,
            "heart_rate": 150,
            "moving_seconds": 1500,
            "reps": [1500],
        },
        {
            "id": "rio-1",
            "source": "rio",
            "date": "2026-04-22",
            "matched": True,
            "name": "Logged",
            "template_id": "aer_5000_r0_x1",
            "work_m": 800,
            "distance": 800,
            "heart_rate": 142,
            "moving_seconds": 240,
            "reps": [240],
            "reason_codes": ["activity_manual_run"],
        },
    ]


def _sessions() -> list[dict]:
    return [
        {"date": "2026-04-21", "template_id": "aer_5000_r0_x1", "reason_codes": ["phase_1"]},
        {"date": "2026-04-22", "template_id": "aer_5000_r0_x1", "reason_codes": ["phase_1"]},
    ]


def test_a_strava_row_is_listed_and_left_out_of_the_numbers() -> None:
    activities = _activities()
    confirmed = {
        "id": "strava-9",
        "source": "confirmed",
        "confirmed": True,
        "date": "2026-04-23",
        "matched": True,
        "work_m": 1000,
    }
    forwarded = {
        "id": "hub-1",
        "derived_from": "strava",
        "date": "2026-04-23",
        "matched": True,
        "work_m": 9000,
    }
    if not counts_toward_number(activities[1]) or counts_toward_number(activities[0]):
        raise AssertionError("the rio row counts and the strava row does not")
    if not counts_toward_number(confirmed) or counts_toward_number(forwarded):
        raise AssertionError("a confirmed row counts and a forwarded strava value does not")
    distances = with_matched_distances({}, activities + [confirmed, forwarded])
    if distances != {"2026-04-22": 800.0, "2026-04-23": 1000.0}:
        raise AssertionError(distances)
    rows = session_rows(activities, _sessions())
    listed = {row["id"]: row for row in rows}
    if listed["strava-1"]["meters"] != 5000 or listed["strava-1"]["counts"] is not False:
        raise AssertionError(listed["strava-1"])
    if listed["rio-1"]["meters"] != 800 or listed["rio-1"]["counts"] is not True:
        raise AssertionError(listed["rio-1"])
    meters = weekly_completed_meters(rows, start=START, length=8)
    if sum(meters) != 800:
        raise AssertionError(meters)
    cards = build_cards(
        [],
        activities,
        _sessions(),
        current="2:05.0",
        goal="1:55.0",
        start=START,
        goal_day=GOAL,
    )
    if len(cards) != 2:
        raise AssertionError("the strava run left the list")
    summary = week_summary(cards, date(2026, 4, 22), "mi")
    if summary["runs"] != 1:
        raise AssertionError(summary)
    from engines.pace import format_span

    if summary["distance"] != format_span(800, "mi"):
        raise AssertionError(summary["distance"])
    if sum(summary["counts"].values()) != 1:
        raise AssertionError(summary["counts"])
    season_meters = weekly_meters(cards, START, 8)
    if sum(season_meters) != 800:
        raise AssertionError(season_meters)
    points = heart_points(cards)
    if points != [{"date": "2026-04-22", "bpm": 142.0}]:
        raise AssertionError(points)
    if not strava_left_out(activities):
        raise AssertionError("a listed strava run was not marked left out")


def test_a_learned_pace_ignores_a_strava_stream() -> None:
    zones = zones_for(60, 190)["zones"]
    stream = {"time": [0, 600], "hr": [140, 140]}
    strava = {
        "id": "strava-1",
        "source": "strava",
        "distance_m": 5000,
        "moving_seconds": 1500,
    }
    rio = {
        "id": "rio-1",
        "source": "rio",
        "distance_m": 5000,
        "moving_seconds": 1500,
        "reason_codes": ["activity_manual_run"],
    }
    streams = {"strava-1": stream, "rio-1": stream}
    from_strava = ranges_for_activities([strava], streams, zones, "mi")
    from_both = ranges_for_activities([strava, rio], streams, zones, "mi")
    if from_strava[2]["count"] != 0 or from_strava[2]["ready"] is not False:
        raise AssertionError(from_strava)
    if from_both[2]["count"] != 1:
        raise AssertionError(from_both)


def test_a_strava_ride_stays_out_of_the_bike_week() -> None:
    from api.bike_store import week_summary as bike_week

    rows = [
        {
            "date": "2026-04-21",
            "minutes": 50,
            "distance_m": 15000,
            "avg_hr": 128,
            "strava_id": "strava-9",
            "zones": [0, 60, 0, 0, 0],
        },
        {
            "date": "2026-04-22",
            "minutes": 40,
            "distance_m": 8000,
            "avg_hr": 120,
            "strava_id": None,
            "zones": None,
        },
    ]
    body = bike_week(rows, START, START + timedelta(days=6))
    if body["minutes"] != 40 or body["distance_m"] != 8000:
        raise AssertionError(body)
    if body["zone2_seconds"] != 0 or body["zone_seconds"] != 0:
        raise AssertionError(body)
    if body["dates"] != ["2026-04-22"]:
        raise AssertionError(body["dates"])
    if body.get("reason_codes") != [REASON_STRAVA_EXCLUDED]:
        raise AssertionError(body.get("reason_codes"))


def test_the_roadmap_line_is_in_the_architecture_note() -> None:
    text = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    line = (
        "Roadmap, F6a. No total, count, average, trend, zone breakdown, or learned value "
        "comes from a Strava activity or stream."
    )
    if line not in text:
        raise AssertionError("the roadmap line is missing")
    if "Disconnecting Strava changes no number except that list." not in text:
        raise AssertionError("the acceptance line is missing")


def _numbers(client) -> dict:
    activities = client.get("/activities")
    plan = client.get("/plan")
    home = client.get("/home")
    if activities.status_code != 200 or plan.status_code != 200 or home.status_code != 200:
        raise AssertionError((activities.status_code, plan.status_code, home.status_code))
    activity = activities.json()
    plan_body = plan.json()
    home_body = home.json()
    summary = activity.get("summary") if isinstance(activity.get("summary"), dict) else {}
    weeks = []
    for row in plan_body.get("weeks") or []:
        if not isinstance(row, dict):
            continue
        weeks.append(
            {
                "week": row.get("week"),
                "meters": row.get("meters"),
                "volume": row.get("volume"),
                "status": row.get("status"),
                "days_remaining": row.get("days_remaining"),
                "phase": row.get("phase"),
            }
        )
    season = home_body.get("season") if isinstance(home_body.get("season"), dict) else {}
    return {
        "figures": activity.get("figures"),
        "distance": summary.get("distance"),
        "runs": summary.get("runs"),
        "counts": summary.get("counts"),
        "weekly_meters": activity.get("weekly_meters"),
        "heart": activity.get("heart"),
        "weeks": weeks,
        "pace_status": plan_body.get("pace_status"),
        "zone_weeks": plan_body.get("zone_weeks"),
        "home_pace": season.get("pace_status"),
        "actuals": plan_body.get("actuals"),
    }


def test_disconnecting_strava_changes_no_number_except_the_run_list(monkeypatch) -> None:
    from tests.test_api_step2b import _generate, _install_transport, _run, _signed, _strava_env

    _strava_env(monkeypatch)
    _directory, client = _signed("f6a@example.com")
    _generate(client)
    plan = client.get("/plan")
    if plan.status_code != 200:
        raise AssertionError(plan.text)
    sessions = [row for row in plan.json().get("sessions") or [] if isinstance(row, dict)]
    easy = [row for row in sessions if str(row.get("template_id") or "").startswith("aer_")]
    if len(easy) < 2:
        raise AssertionError("the season has no easy days")
    ride_day = str(easy[0]["date"])
    hand_day = str(easy[1]["date"])
    run_day = next(str(row["date"]) for row in sessions if str(row.get("date")) not in {ride_day, hand_day})
    rows = [
        _run(run_day, 11),
        {
            "id": 12,
            "name": "Easy spin",
            "sport_type": "Ride",
            "type": "Ride",
            "start_date_local": f"{ride_day}T07:00:00",
            "distance": 15000,
            "moving_time": 3000,
            "elapsed_time": 3100,
            "average_heartrate": 128,
        },
    ]
    _install_transport(client, rows)
    from tests.test_api_step2b import _callback, _connect

    _callback(client, _connect(client)["url"])
    synced = client.post("/strava/sync", json={"scope": "all"})
    if synced.status_code != 200 or synced.json().get("count") != 1:
        raise AssertionError(synced.text)
    logged = client.post("/bike", json={"date": hand_day, "minutes": 40, "distance_m": 8000, "avg_hr": 120})
    if logged.status_code != 200:
        raise AssertionError(logged.text)
    done = client.post("/seasons/current/watchless", json={"date": hand_day, "outcome": "done", "time": ""})
    if done.status_code != 200:
        raise AssertionError(done.text)
    before_activities = client.get("/activities")
    if before_activities.status_code != 200:
        raise AssertionError(before_activities.text)
    before_body = before_activities.json()
    listed = [card.get("id") for card in before_body.get("cards") or [] if isinstance(card, dict)]
    if "strava-11" not in listed:
        raise AssertionError(listed)
    if sum(before_body.get("weekly_meters") or []) != 0:
        raise AssertionError(before_body.get("weekly_meters"))
    if before_body.get("heart"):
        raise AssertionError(before_body.get("heart"))
    if before_body.get("summary", {}).get("runs") != 0:
        raise AssertionError(before_body.get("summary"))
    if REASON_STRAVA_EXCLUDED not in (before_body.get("reason_codes") or []):
        raise AssertionError(before_body.get("reason_codes"))
    hand = date.fromisoformat(hand_day)
    sunday = hand - timedelta(days=(hand.weekday() + 1) % 7)
    saturday = sunday + timedelta(days=6)
    bike = client.get(f"/bike/week?start={sunday.isoformat()}&end={saturday.isoformat()}")
    if bike.status_code != 200:
        raise AssertionError(bike.text)
    bike_body = bike.json()
    if bike_body.get("minutes") != 40 or bike_body.get("distance_m") != 8000:
        raise AssertionError(bike_body)
    if ride_day in (bike_body.get("dates") or []):
        raise AssertionError(bike_body.get("dates"))
    before = _numbers(client)
    before_bike = {
        "minutes": bike_body.get("minutes"),
        "distance_m": bike_body.get("distance_m"),
        "zone2_seconds": bike_body.get("zone2_seconds"),
        "zone_seconds": bike_body.get("zone_seconds"),
        "dates": bike_body.get("dates"),
    }
    gone = client.post("/strava/disconnect")
    if gone.status_code != 200 or gone.json().get("connected") is not False:
        raise AssertionError(gone.text)
    after_activities = client.get("/activities")
    if after_activities.status_code != 200:
        raise AssertionError(after_activities.text)
    after_body = after_activities.json()
    after_listed = [card.get("id") for card in after_body.get("cards") or [] if isinstance(card, dict)]
    if "strava-11" in after_listed or after_body.get("strava", {}).get("count"):
        raise AssertionError(after_body.get("strava"))
    after = _numbers(client)
    if after != before:
        raise AssertionError((before, after))
    again = client.get(f"/bike/week?start={sunday.isoformat()}&end={saturday.isoformat()}")
    if again.status_code != 200:
        raise AssertionError(again.text)
    after_bike = {
        "minutes": again.json().get("minutes"),
        "distance_m": again.json().get("distance_m"),
        "zone2_seconds": again.json().get("zone2_seconds"),
        "zone_seconds": again.json().get("zone_seconds"),
        "dates": again.json().get("dates"),
    }
    if after_bike != before_bike:
        raise AssertionError((before_bike, after_bike))
