# coach_view.py — roster and athlete detail for a linked coach.

"""The coach sees the plan, typed results, rules marks, hand-logged runs,
and health only when that toggle is on. Strava rows stay off the payload.

Reps are judged with the same 3 percent band as `judge`. The target is
the family clock for that template on that date, from `workout_times`
when the season dates are known, otherwise from `family_fraction`.
The 3 percent line of that target stays on track. Reps outside the
active season stay off the list. An implausible time is shown as a
check and is not graded. Flags are `missed_hard` and `no_runs_7d`.
The roster sorts flagged athletes first, then Not hitting, then name.
The one-line Strava note is the only Strava text on the roster.

The user token is the only key. This module does not call a model.
"""

from __future__ import annotations

from datetime import date, timedelta

from api.errors import ApiError
from api.insight_flow import reject_score
from api.team_store import (
    REASON_MISSING,
    _athlete_id_ok,
    _client,
    _display_name,
    _hosted,
    _require_coach,
    _require_hosted,
    _rpc,
    _select,
    _share_copy,
    _team_id_ok,
    _user_id,
)
from ui.no_watch import quality_day
from ui.result import day_targets, goal_seconds, judge, parse_result, rep_meters

STRAVA_NOTE = "Strava runs stay on the athlete's account."

REASON_ROSTER = "coach_roster"
REASON_ATHLETE = "coach_athlete"
REASON_STRAVA = "activity_strava_excluded"

_MARKS = ("on_track", "not_hitting", "smashing")
_GRADE = {
    "on_track": "grade_on_shown_target",
    "not_hitting": "grade_short_of_shown_target",
    "smashing": "grade_past_shown_target",
}
_BANNED = ("score", "probability", "readiness", "readiness_score")
_STRAVA_ACTUAL_KEYS = (
    "laps",
    "streams",
    "gps",
    "latlng",
    "polyline",
    "summary_polyline",
    "map",
    "sample_hr",
    "sample_time",
    "average_hr",
    "max_hr",
    "heart_rate",
    "distance_m",
    "pace",
    "pace_s_per_km",
    "moving_seconds",
    "elapsed_seconds",
    "sport_type",
    "work_m",
    "matched",
)
_RUN_LEAK_KEYS = (
    "strava_id",
    "polyline",
    "summary_polyline",
    "map",
    "gps",
    "latlng",
    "streams",
    "sample_hr",
    "sample_time",
)
_SCOPES = ("plan", "results", "health")
_HARD_DAYS = 7
_RUN_DAYS = 6
_CAP = 500

ALLOWED_KEYS = frozenset(
    {
        "actual",
        "anchor_on",
        "area_id",
        "athlete_id",
        "athletes",
        "block_id",
        "check_in_on",
        "cleared",
        "date",
        "display_name",
        "distance_m",
        "done_on",
        "elapsed_seconds",
        "event_on",
        "events",
        "exercise_id",
        "exercises",
        "flags",
        "health",
        "heart_rate",
        "high_bpm",
        "high_percent",
        "id",
        "injury_areas",
        "injury_completions",
        "is_main",
        "key",
        "kind",
        "level",
        "locked_on",
        "low_bpm",
        "low_percent",
        "mark",
        "max_hr",
        "missed_hard",
        "name",
        "no_monitor",
        "no_runs_7d",
        "numbers",
        "ontology_version",
        "placed_on",
        "plan",
        "reason_code",
        "reason_codes",
        "region",
        "reps",
        "resting_hr",
        "results",
        "runs",
        "sessions",
        "severity",
        "share",
        "sore_spots",
        "started_on",
        "status",
        "strava_note",
        "target",
        "target_outcome",
        "team_id",
        "template_id",
        "week",
        "week_marks",
        "weekday",
        "workouts",
        "zone",
        "zones",
    }
)


def _clock_context(source: dict | None) -> dict:
    """Season fields the family clock reads. Missing values stay empty."""
    row = source if isinstance(source, dict) else {}
    return {
        "goal_mark": row.get("goal_time"),
        "current": row.get("current_time"),
        "start": row.get("start_date"),
        "goal_date": row.get("goal_date"),
        "actuals": row.get("actuals") if isinstance(row.get("actuals"), dict) else None,
        "activities": row.get("activities") if isinstance(row.get("activities"), list) else None,
    }


def _shown_targets(
    template_id: object,
    goal: float | None,
    *,
    on: object = None,
    clock: dict | None = None,
) -> list[float] | None:
    """Family target seconds for this template on this date.

    `day_targets` calls `workout_times` when the current mark and the
    season dates are present. Otherwise it uses `family_fraction` of
    the goal 800. Judge keeps the 3 percent band.
    """
    if goal is None or goal <= 0:
        return None
    ctx = clock if isinstance(clock, dict) else {}
    shown = day_targets(
        template_id,
        goal,
        goal_mark=ctx.get("goal_mark"),
        on=on,
        current=ctx.get("current"),
        start=ctx.get("start"),
        goal_date=ctx.get("goal_date"),
        actuals=ctx.get("actuals"),
        activities=ctx.get("activities"),
    )
    return shown or None


def verdict(
    template_id: object,
    text: object,
    goal: float | None,
    targets: object = None,
    *,
    on: object = None,
    clock: dict | None = None,
) -> str | None:
    """Rules mark for one result. None when the result is empty or unreadable.

    Within 3 percent of the family target, including the 3.0 percent
    line, is on track. 3.1 percent slow or short is not hitting.
    3.1 percent fast or long is smashing.
    """
    shown = targets if targets is not None else _shown_targets(template_id, goal, on=on, clock=clock)
    judged = judge(template_id, text, goal, shown)
    if not isinstance(judged, dict):
        return None
    mark = judged.get("mark")
    if mark not in _MARKS:
        return None
    return mark


def project_roster(team_id: str, athletes: list, *, today: date) -> dict:
    """Flagged first, then Not hitting, then display name."""
    rows = []
    excluded = False
    for source in athletes:
        if not isinstance(source, dict):
            continue
        detail = project_athlete(source, team_id=team_id, today=today)
        if REASON_STRAVA in detail.get("reason_codes", []):
            excluded = True
        rows.append(_roster_row(detail))
    rows.sort(key=_roster_sort_key)
    payload = {
        "team_id": team_id,
        "strava_note": STRAVA_NOTE,
        "reason_code": REASON_ROSTER,
        "reason_codes": _reason_codes(REASON_ROSTER, excluded),
        "athletes": rows,
    }
    return _finish(payload)


def project_athlete(source: dict, *, team_id: str, today: date) -> dict:
    """One linked athlete. Share gates the sections. Strava stays out."""
    if not isinstance(source, dict):
        source = {}
    share = _share(source.get("share"))
    strava_ids = _strava_ids(_json_strava_rows(source))
    excluded = _strava_present(source, strava_ids)
    sessions, internals = _sessions(source.get("sessions"), source.get("ontology_version"), share["plan"])
    actuals = _actuals(source.get("actuals"), strava_ids) if share["results"] else {}
    if share["results"]:
        excluded = excluded or _dropped_actual(source.get("actuals"), actuals, strava_ids)
    goal = goal_seconds(source.get("goal_time")) if share["plan"] else None
    clock = _clock_context(source) if share["plan"] else {}
    if clock:
        clock["actuals"] = actuals
        if share["results"] and isinstance(source.get("activities"), list):
            clock["activities"] = source.get("activities")
    window = _season_window(source, internals) if share["plan"] or share["results"] else None
    reps = _reps(actuals, internals, goal, clock=clock, window=window) if share["results"] else []
    raw_actuals = source.get("actuals") if share["results"] else {}
    weeks = _week_marks(source.get("marks"), internals, raw_actuals, strava_ids) if share["results"] else []
    runs = _runs(source.get("manual_activities"), strava_ids) if share["results"] else []
    if share["results"] and _dropped_run(source.get("manual_activities")):
        excluded = True
    flags = _flags(internals, actuals, runs, today) if share["plan"] and share["results"] else {
        "missed_hard": False,
        "no_runs_7d": False,
    }
    if share["results"] and not share["plan"]:
        flags = {
            "missed_hard": False,
            "no_runs_7d": _no_runs(actuals, runs, today),
        }
    payload: dict = {
        "team_id": team_id,
        "athlete_id": _ident(source.get("athlete_id")),
        "display_name": _name(source.get("display_name")),
        "strava_note": STRAVA_NOTE,
        "reason_code": REASON_ATHLETE,
        "reason_codes": _reason_codes(REASON_ATHLETE, excluded),
        "mark": _status_mark(reps, weeks) if share["results"] else None,
        "flags": flags,
        "share": share,
        "exercises": _exercises(source.get("exercises")),
        "events": _events(source.get("events")),
        "workouts": _workouts(source.get("workouts")),
    }
    if share["plan"]:
        version = _version(source.get("ontology_version"))
        if version:
            payload["ontology_version"] = version
        payload["sessions"] = sessions
    if share["results"]:
        payload["reps"] = reps
        payload["week_marks"] = weeks
        payload["runs"] = runs
    if share["health"]:
        payload["health"] = _health(source.get("health"))
    return _finish(payload)


def roster(principal, directory, team_id: str, *, today: date, strava=None) -> dict:
    """Active members of this coach's team, in roster order."""
    coach_id, ident = _coach_team(principal, directory, team_id)
    if _hosted(directory):
        sources = _hosted_sources(directory, principal.token, ident, strava, athlete_id=None)
    else:
        sources = _memory_sources(directory, coach_id, ident, strava, athlete_id=None)
    return project_roster(ident, sources, today=today)


def athlete_detail(principal, directory, team_id: str, athlete_id: str, *, today: date, strava=None) -> dict:
    """One active member. A missing link is a missing path."""
    coach_id, ident = _coach_team(principal, directory, team_id)
    athlete = _athlete_id_ok(athlete_id)
    if not athlete:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    if _hosted(directory):
        sources = _hosted_sources(directory, principal.token, ident, strava, athlete_id=athlete)
    else:
        sources = _memory_sources(directory, coach_id, ident, strava, athlete_id=athlete)
    if not sources:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    return project_athlete(sources[0], team_id=ident, today=today)


def _finish(payload: dict) -> dict:
    reject_score(payload)
    if _banned(payload):
        raise ApiError(400, "A plan with a score is rejected.")
    return payload


def _reason_codes(primary: str, excluded: bool) -> list[str]:
    codes = [primary]
    if excluded:
        codes.append(REASON_STRAVA)
    return codes


def _roster_row(detail: dict) -> dict:
    return {
        "athlete_id": detail.get("athlete_id") or "",
        "display_name": detail.get("display_name") or "",
        "mark": detail.get("mark"),
        "flags": detail.get("flags") or {"missed_hard": False, "no_runs_7d": False},
        "share": detail.get("share") or {key: False for key in _SCOPES},
    }


def _roster_sort_key(row: dict) -> tuple:
    flags = row.get("flags") if isinstance(row.get("flags"), dict) else {}
    flagged = bool(flags.get("missed_hard") or flags.get("no_runs_7d"))
    not_hitting = row.get("mark") == "not_hitting"
    name = str(row.get("display_name") or "").strip().casefold()
    return (not flagged, not not_hitting, name, str(row.get("athlete_id") or ""))


def _share(raw: object) -> dict:
    share = _share_copy(raw)
    return {key: share.get(key) is True for key in _SCOPES}


def _banned(value: object) -> bool:
    if isinstance(value, dict):
        if any(key in value for key in _BANNED):
            return True
        return any(_banned(item) for item in value.values())
    if isinstance(value, list):
        return any(_banned(item) for item in value)
    return False


def _ident(value: object) -> str:
    text = value.strip() if isinstance(value, str) else ""
    if not text or len(text) > 128:
        return ""
    return text


def _name(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split())
    if len(text) > 80:
        return text[:80]
    return text


def _version(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text or len(text) > 40 or text != value.strip():
        return ""
    return text


def _iso(value: object) -> str:
    if not isinstance(value, str) or len(value) < 10:
        return ""
    text = value[:10]
    try:
        date.fromisoformat(text)
    except ValueError:
        return ""
    return text


def _day(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _short(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text or len(text) > limit:
        return ""
    return text


def _number(value: object) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and value != value:
        return None
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _bpm(value: object) -> int | None:
    number = _number(value)
    if isinstance(number, bool) or not isinstance(number, int):
        return None
    if number < 30 or number > 230:
        return None
    return number


def _strava_token(value: object) -> str:
    if isinstance(value, bool) or value is None:
        return ""
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return value.strip()
    return ""


def _strava_ids(rows: object) -> set[str]:
    found: set[str] = set()
    if not isinstance(rows, list):
        return found
    for row in rows[:_CAP]:
        if not isinstance(row, dict):
            continue
        ident = row.get("id")
        looks_strava = (
            str(row.get("source") or "") == "strava"
            or bool(_strava_token(row.get("strava_id")))
            or (isinstance(ident, str) and ident.startswith("strava-"))
        )
        if not looks_strava:
            continue
        for key in ("id", "strava_id", "activity_id"):
            token = _strava_token(row.get(key))
            if not token:
                continue
            found.add(token)
            if token.startswith("strava-"):
                found.add(token[len("strava-") :])
            else:
                found.add("strava-" + token)
    return found


def _is_strava_actual(row: object, strava_ids: set[str]) -> bool:
    if not isinstance(row, dict):
        return False
    if row.get("unconfirmed") is True:
        return True
    if str(row.get("source") or "") == "strava":
        return True
    if _strava_token(row.get("strava_id")):
        return True
    if any(key in row for key in _STRAVA_ACTUAL_KEYS):
        return True
    for key in ("intervals", "activity_id", "id"):
        token = _strava_token(row.get(key))
        if token and token in strava_ids:
            return True
    return False


def _json_strava_rows(source: dict) -> list:
    """JSON rows that still look like a Strava import. Tables are not read."""
    found = []
    actuals = source.get("actuals")
    if isinstance(actuals, dict):
        found.extend(row for row in actuals.values() if isinstance(row, dict))
    manuals = source.get("manual_activities")
    if isinstance(manuals, list):
        found.extend(row for row in manuals if isinstance(row, dict))
    return found


def _strava_present(source: dict, strava_ids: set[str]) -> bool:
    if any(_is_strava_actual(row, strava_ids) for row in _json_strava_rows(source)):
        return True
    bikes = source.get("bike_sessions")
    if isinstance(bikes, list) and any(isinstance(row, dict) for row in bikes):
        return True
    return bool(strava_ids)


def _dropped_actual(raw: object, kept: dict, strava_ids: set[str]) -> bool:
    if not isinstance(raw, dict):
        return False
    for key, row in list(raw.items())[:_CAP]:
        if _is_strava_actual(row, strava_ids) and _iso(key) not in kept:
            return True
    return False


def _dropped_run(raw: object) -> bool:
    if not isinstance(raw, list):
        return False
    return any(isinstance(row, dict) and _run_blocked(row) for row in raw[:_CAP])


def _run_blocked(row: dict) -> bool:
    if str(row.get("source") or "") == "strava":
        return True
    if _strava_token(row.get("strava_id")):
        return True
    if any(key in row for key in _RUN_LEAK_KEYS):
        return True
    return str(row.get("source") or "rio") != "rio"


def _sessions(raw: object, ontology: object, enabled: bool) -> tuple[list, list]:
    if not enabled or not isinstance(raw, list):
        return [], []
    version = _version(ontology)
    public = []
    internal = []
    for row in raw[:_CAP]:
        if not isinstance(row, dict):
            continue
        day = _iso(row.get("date"))
        template = _short(row.get("template_id"), 80)
        if not day or not template:
            continue
        weekday = _short(row.get("weekday") or row.get("day_of_week"), 20)
        codes = []
        found = row.get("reason_codes")
        if isinstance(found, list):
            for code in found[:32]:
                text = _short(code, 80)
                if text:
                    codes.append(text)
        outcome = row.get("target_outcome")
        outcome_text = outcome if isinstance(outcome, str) and len(outcome) <= 400 else None
        shown = {
            "date": day,
            "weekday": weekday or None,
            "template_id": template,
            "reason_codes": codes,
            "target_outcome": outcome_text,
        }
        if version:
            shown["ontology_version"] = version
        public.append(shown)
        internal.append(
            {
                "date": day,
                "day_of_week": weekday or "",
                "template_id": template,
                "week_number": row.get("week_number"),
            }
        )
    return public, internal


def _actuals(raw: object, strava_ids: set[str]) -> dict:
    if not isinstance(raw, dict):
        return {}
    kept = {}
    for key, row in list(raw.items())[:_CAP]:
        day = _iso(key)
        if not day or not isinstance(row, dict):
            continue
        if _is_strava_actual(row, strava_ids):
            continue
        kept[day] = row
    return kept


def _result_text(row: dict) -> str:
    text = row.get("text")
    if isinstance(text, str) and text.strip():
        return text.strip()
    numbers = row.get("numbers")
    if not isinstance(numbers, list) or not numbers:
        return ""
    parts = []
    for item in numbers[:32]:
        number = _number(item)
        if number is None:
            return ""
        parts.append(str(number))
    return ", ".join(parts)


def _mean_target(shown: list[float] | None) -> float | None:
    if not shown:
        return None
    total = sum(float(item) for item in shown)
    if total <= 0:
        return None
    return total / len(shown)


def _implausible_time(seconds: object, meters: object, target: float | None) -> bool:
    """True when a logged time cannot be a real rep of that length."""
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        return False
    if isinstance(meters, bool) or not isinstance(meters, (int, float)) or meters <= 0:
        return False
    time = float(seconds)
    if time <= 0:
        return False
    pace = time / float(meters)
    if pace > 2.0 or pace < 0.08:
        return True
    if target is not None and target > 0 and (time > target * 4 or time < target * 0.4):
        return True
    return False


def _flagged_rep(
    day: str,
    template: str,
    numbers: list,
    target: float | None,
    actual: float | None,
) -> dict:
    body = {
        "date": day,
        "template_id": template,
        "numbers": numbers,
        "kind": "check",
        "reason_code": "check_this_time",
    }
    if target is not None:
        body["target"] = target
    if actual is not None:
        body["actual"] = actual
    return body


def _comparison(
    template_id: str,
    text: str,
    goal: float | None,
    *,
    day: str | None = None,
    clock: dict | None = None,
) -> dict | None:
    shown = _shown_targets(template_id, goal, on=day, clock=clock)
    parsed = parse_result(text)
    meters = rep_meters(template_id)
    if not isinstance(parsed, dict) or meters is None:
        return None
    target = _mean_target(shown)
    times = parsed.get("times") or []
    if parsed.get("kind") != "distance" and times:
        distance = meters if parsed.get("distance") is None else float(parsed["distance"])
        scaled = target
        if scaled is not None and distance > 0 and meters > 0 and distance != float(meters):
            scaled = scaled * distance / float(meters)
        if any(_implausible_time(item, distance if distance > 0 else meters, scaled) for item in times):
            actual = sum(float(item) for item in times) / len(times)
            return _flagged_rep(day or "", template_id, list(parsed["numbers"]), scaled, actual)
    judged = judge(template_id, text, goal, shown)
    if not isinstance(judged, dict) or judged.get("mark") not in _MARKS:
        return None
    mark = judged["mark"]
    body = {
        "template_id": template_id,
        "numbers": list(judged["numbers"]),
        "mark": mark,
        "reason_code": _GRADE[mark],
    }
    if parsed.get("kind") == "distance":
        body["kind"] = "distance"
        body["target"] = float(meters)
        body["actual"] = float(parsed["distance"])
        return body
    if goal is None or goal <= 0:
        return None
    distance = meters if parsed.get("distance") is None else float(parsed["distance"])
    if distance <= 0 or not times:
        return None
    shown_target = target
    if shown_target is None:
        return None
    if distance != float(meters):
        shown_target = shown_target * distance / float(meters)
    body["kind"] = "pace"
    body["target"] = shown_target
    body["actual"] = sum(float(item) for item in times) / len(times)
    return body


def _stored_rep(day: str, row: dict, goal: float | None, clock: dict | None) -> dict | None:
    mark = row.get("mark")
    numbers = row.get("numbers")
    template = _short(row.get("template_id"), 80)
    if mark not in _MARKS or not isinstance(numbers, list) or not numbers or not template:
        return None
    cleaned = []
    for item in numbers[:32]:
        number = _number(item)
        if number is None:
            return None
        cleaned.append(number)
    if not cleaned:
        return None
    shown = _shown_targets(template, goal, on=day, clock=clock)
    target = _mean_target(shown)
    meters = rep_meters(template)
    if meters is not None and any(_implausible_time(item, meters, target) for item in cleaned):
        actual = sum(float(item) for item in cleaned) / len(cleaned)
        return _flagged_rep(day, template, cleaned, target, actual)
    body = {
        "date": day,
        "template_id": template,
        "numbers": cleaned,
        "kind": "stored",
        "mark": mark,
        "reason_code": _GRADE[mark],
    }
    if target is not None:
        body["target"] = target
        body["actual"] = sum(float(item) for item in cleaned) / len(cleaned)
    return body


def _in_season(day: str, window: tuple[str, str] | None) -> bool:
    if window is None:
        return True
    start, end = window
    return start <= day <= end


def _season_window(source: dict, sessions: list) -> tuple[str, str] | None:
    """Active season: start date through goal date, else the session span."""
    start = _iso(source.get("start_date"))
    end = _iso(source.get("goal_date"))
    if start and end and start <= end:
        return start, end
    marks = source.get("marks")
    latest = None
    if isinstance(marks, list):
        for row in marks[:_CAP]:
            if not isinstance(row, dict):
                continue
            mark_start = _iso(row.get("start_date"))
            mark_end = _iso(row.get("goal_date"))
            if mark_start and (latest is None or mark_start > latest[0]):
                latest = (mark_start, mark_end or mark_start)
    if latest and latest[0] <= latest[1]:
        return latest
    dates = [row["date"] for row in sessions if isinstance(row, dict) and _iso(row.get("date"))]
    if dates:
        return min(dates), max(dates)
    return None


def _reps(
    actuals: dict,
    sessions: list,
    goal: float | None,
    *,
    clock: dict | None = None,
    window: tuple[str, str] | None = None,
) -> list:
    templates = {row["date"]: row["template_id"] for row in sessions}
    found = []
    for day in sorted(actuals):
        if not _in_season(day, window):
            continue
        row = actuals[day]
        if not isinstance(row, dict) or row.get("missed") is True:
            continue
        template = _short(row.get("template_id"), 80) or templates.get(day, "")
        if template.startswith("aer_"):
            continue
        text = _result_text(row)
        compared = _comparison(template, text, goal, day=day, clock=clock) if template and text else None
        if compared is None:
            stored = _stored_rep(day, row, goal, clock)
            if stored is not None:
                found.append(stored)
            continue
        compared["date"] = day
        if not compared.get("template_id"):
            compared["template_id"] = template
        found.append(compared)
    return found


def _week_marks(raw: object, sessions: list, actuals: dict, strava_ids: set[str]) -> list:
    pairs = _mark_pairs(raw)
    found = []
    for week, mark in pairs:
        if _week_poisoned(week, sessions, actuals, strava_ids):
            continue
        found.append({"week": week, "mark": mark})
    return found


def _mark_pairs(raw: object) -> list[tuple[str, str]]:
    pairs = []
    if isinstance(raw, dict):
        items = raw.items()
    elif isinstance(raw, list):
        items = []
        for row in raw[:_CAP]:
            if isinstance(row, dict):
                items.append((row.get("week"), row.get("mark")))
    else:
        return []
    for key, mark in list(items)[:_CAP]:
        if isinstance(key, bool) or mark not in _MARKS:
            continue
        if isinstance(key, int):
            week = str(key)
        elif isinstance(key, str) and key.strip().isdigit():
            week = str(int(key.strip()))
        else:
            continue
        if week == "0":
            continue
        pairs.append((week, mark))
    pairs.sort(key=lambda item: int(item[0]))
    return pairs


def _week_poisoned(week: str, sessions: list, actuals: dict, strava_ids: set[str]) -> bool:
    dates = []
    for row in sessions:
        number = row.get("week_number")
        if isinstance(number, bool):
            continue
        if str(number) == week or (isinstance(number, int) and str(number) == week):
            dates.append(row.get("date"))
    if not dates:
        return False
    return any(_is_strava_actual(actuals.get(day), strava_ids) for day in dates if isinstance(day, str))


def _runs(raw: object, strava_ids: set[str]) -> list:
    if not isinstance(raw, list):
        return []
    found = []
    for row in raw[:_CAP]:
        if not isinstance(row, dict) or _run_blocked(row):
            continue
        token = _strava_token(row.get("id") or row.get("activity_id"))
        if token and token in strava_ids:
            continue
        if str(row.get("reason_code") or "activity_manual_run") != "activity_manual_run":
            continue
        day = _iso(row.get("date") or row.get("start_local"))
        distance = row.get("distance_m")
        elapsed = row.get("elapsed_seconds")
        if not day or isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            continue
        if isinstance(elapsed, bool) or not isinstance(elapsed, int) or elapsed <= 0:
            continue
        version = _version(row.get("ontology_version")) or "rio/v0.3"
        found.append(
            {
                "date": day,
                "distance_m": float(distance) if not float(distance).is_integer() else int(distance),
                "elapsed_seconds": elapsed,
                "reason_code": "activity_manual_run",
                "ontology_version": version,
            }
        )
    found.sort(key=lambda item: item["date"])
    return found


def _flags(sessions: list, actuals: dict, runs: list, today: date) -> dict:
    return {
        "missed_hard": _missed_hard(sessions, actuals, today),
        "no_runs_7d": _no_runs(actuals, runs, today),
    }


def _missed_hard(sessions: list, actuals: dict, today: date) -> bool:
    start = today - timedelta(days=_HARD_DAYS)
    for row in sessions:
        if not quality_day(row):
            continue
        day = _day(str(row.get("date") or ""))
        if day is None or day < start or day >= today:
            continue
        saved = actuals.get(day.isoformat())
        if _typed(saved):
            continue
        return True
    return False


def _typed(row: object) -> bool:
    if not isinstance(row, dict) or row.get("missed") is True:
        return False
    if row.get("mark") not in _MARKS:
        return False
    numbers = row.get("numbers")
    return isinstance(numbers, list) and bool(numbers)


def _no_runs(actuals: dict, runs: list, today: date) -> bool:
    start = today - timedelta(days=_RUN_DAYS)
    for row in runs:
        day = _day(str(row.get("date") or ""))
        if day is not None and start <= day <= today:
            return False
    for key, row in actuals.items():
        day = _day(key)
        if day is None or day < start or day > today:
            continue
        if _typed(row):
            return False
    return True


def _status_mark(reps: list, weeks: list) -> str | None:
    graded = [row for row in reps if isinstance(row, dict) and row.get("mark") in _MARKS]
    if graded:
        latest = max(row["date"] for row in graded)
        marks = [row["mark"] for row in graded if row["date"] == latest]
        if "not_hitting" in marks:
            return "not_hitting"
        if "smashing" in marks:
            return "smashing"
        return "on_track"
    if weeks:
        return weeks[-1]["mark"]
    return None


def _health(raw: object) -> dict:
    body = raw if isinstance(raw, dict) else {}
    return {
        "heart_rate": _heart(body.get("heart_rate")),
        "injury_areas": _areas(body.get("injury_areas")),
        "injury_completions": _completions(body.get("injury_completions")),
        "sore_spots": _spots(body.get("sore_spots")),
    }


def _heart(raw: object) -> dict | None:
    if not isinstance(raw, dict):
        return None
    zones = raw.get("zones")
    cleaned = None
    if isinstance(zones, list):
        cleaned = []
        for row in zones[:8]:
            if not isinstance(row, dict):
                continue
            zone = row.get("zone")
            cleaned.append(
                {
                    "zone": zone if isinstance(zone, int) and not isinstance(zone, bool) else None,
                    "key": _short(row.get("key"), 40),
                    "name": _short(row.get("name"), 40),
                    "low_percent": row.get("low_percent") if isinstance(row.get("low_percent"), int) else None,
                    "high_percent": row.get("high_percent") if isinstance(row.get("high_percent"), int) else None,
                    "low_bpm": _bpm(row.get("low_bpm")),
                    "high_bpm": _bpm(row.get("high_bpm")),
                }
            )
    return {
        "resting_hr": _bpm(raw.get("resting_hr")),
        "max_hr": _bpm(raw.get("max_hr")),
        "no_monitor": raw.get("no_monitor") is True,
        "zones": cleaned,
    }


def _areas(raw: object) -> list:
    if not isinstance(raw, list):
        return []
    found = []
    for row in raw[:_CAP]:
        if not isinstance(row, dict):
            continue
        area = _short(row.get("area_id"), 80)
        anchor = _iso(row.get("anchor_on"))
        level = row.get("level")
        if not area or not anchor or isinstance(level, bool) or not isinstance(level, int):
            continue
        found.append({"area_id": area, "anchor_on": anchor, "level": level})
    found.sort(key=lambda item: item["area_id"])
    return found


def _completions(raw: object) -> list:
    if not isinstance(raw, list):
        return []
    found = []
    for row in raw[:_CAP]:
        if not isinstance(row, dict):
            continue
        done = _iso(row.get("done_on") or row.get("date"))
        block = _short(row.get("block_id"), 80)
        if done and block:
            found.append({"done_on": done, "block_id": block})
    found.sort(key=lambda item: (item["done_on"], item["block_id"]))
    return found


def _spots(raw: object) -> list:
    if not isinstance(raw, list):
        return []
    found = []
    for row in raw[:_CAP]:
        if not isinstance(row, dict):
            continue
        region = _short(row.get("region"), 80)
        severity = _short(row.get("severity"), 40)
        started = _iso(row.get("started_on"))
        check = _iso(row.get("check_in_on"))
        if not region or not severity or not started or not check:
            continue
        found.append(
            {
                "region": region,
                "severity": severity,
                "started_on": started,
                "check_in_on": check,
                "cleared": row.get("cleared") is True,
            }
        )
    found.sort(key=lambda item: item["region"])
    return found


def _exercises(raw: object) -> list:
    return _rows(raw, _exercise)


def _events(raw: object) -> list:
    return _rows(raw, _event)


def _workouts(raw: object) -> list:
    return _rows(raw, _workout)


def _rows(raw: object, clean) -> list:
    if not isinstance(raw, list):
        return []
    found = []
    for row in raw[:_CAP]:
        if not isinstance(row, dict):
            continue
        cleaned = clean(row)
        if cleaned is not None:
            found.append(cleaned)
    return found


def _with_id(row: dict, body: dict) -> dict:
    ident = _short(row.get("id"), 80)
    if ident:
        body["id"] = ident
    return body


def _exercise(row: dict) -> dict | None:
    placed = _iso(row.get("placed_on"))
    exercise_id = _short(row.get("exercise_id"), 80)
    reason = _short(row.get("reason_code"), 80)
    version = _version(row.get("ontology_version"))
    if not placed or not exercise_id or not reason or not version:
        return None
    return _with_id(
        row,
        {
            "placed_on": placed,
            "exercise_id": exercise_id,
            "reason_code": reason,
            "ontology_version": version,
        },
    )


def _event(row: dict) -> dict | None:
    event_on = _iso(row.get("event_on"))
    kind = row.get("kind")
    status = row.get("status")
    name = _short(row.get("name"), 80)
    reason = _short(row.get("reason_code"), 80)
    version = _version(row.get("ontology_version"))
    if kind not in ("race", "event") or not event_on or not name or not reason or not version:
        return None
    if status not in ("pending", "accepted", "placed"):
        return None
    return _with_id(
        row,
        {
            "event_on": event_on,
            "kind": kind,
            "name": name,
            "is_main": row.get("is_main") is True,
            "status": status,
            "reason_code": reason,
            "ontology_version": version,
        },
    )


def _workout(row: dict) -> dict | None:
    locked = _iso(row.get("locked_on"))
    template = _short(row.get("template_id"), 80)
    reason = _short(row.get("reason_code"), 80)
    version = _version(row.get("ontology_version"))
    if not locked or not template or not reason or not version:
        return None
    return _with_id(
        row,
        {
            "locked_on": locked,
            "template_id": template,
            "reason_code": reason,
            "ontology_version": version,
        },
    )


def _coach_team(principal, directory, team_id: str) -> tuple[str, str]:
    _require_coach(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(team_id)
    if not ident:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    return user_id, ident


def _memory_sources(directory, coach_id: str, team_id: str, strava, *, athlete_id: str | None) -> list:
    bag = getattr(directory, "api_teams", None)
    if not isinstance(bag, dict):
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    owned = [
        row
        for row in bag.get("teams") or []
        if isinstance(row, dict) and row.get("id") == team_id and row.get("coach_id") == coach_id
    ]
    if not owned:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    sources = []
    for row in bag.get("members") or []:
        if not isinstance(row, dict):
            continue
        if row.get("team_id") != team_id or row.get("status") != "active":
            continue
        member = str(row.get("athlete_id") or "")
        if athlete_id is not None and member != athlete_id:
            continue
        sources.append(_memory_source(directory, row, strava))
    if athlete_id is None:
        return sources
    return sources


def _memory_source(directory, row: dict, strava) -> dict:
    athlete_id = str(row.get("athlete_id") or "")
    share = _share(row.get("share"))
    source = {
        "athlete_id": athlete_id,
        "display_name": _display_name(directory, athlete_id),
        "share": share,
        "exercises": _memory_writes(directory, athlete_id, "exercises"),
        "events": _memory_writes(directory, athlete_id, "events"),
        "workouts": _memory_writes(directory, athlete_id, "workouts"),
    }
    plan_row = _latest_plan(directory, athlete_id)
    plan = plan_row.get("plan") if isinstance(plan_row.get("plan"), dict) else {}
    if share["plan"]:
        source["goal_time"] = plan_row.get("goal_time")
        source["current_time"] = plan_row.get("current_time")
        source["start_date"] = plan_row.get("start_date") or plan.get("start_date")
        source["goal_date"] = plan_row.get("goal_date") or plan.get("goal_date")
        source["ontology_version"] = plan.get("ontology_version")
        source["sessions"] = plan.get("sessions") if isinstance(plan.get("sessions"), list) else []
    if share["results"]:
        actuals = plan_row.get("actuals") if isinstance(plan_row.get("actuals"), dict) else {}
        source["actuals"] = _merge_results(directory, athlete_id, actuals)
        source["marks"] = plan_row.get("marks") if isinstance(plan_row.get("marks"), dict) else {}
        source["manual_activities"] = _memory_manual(directory, athlete_id)
        source["activities"] = _memory_activities(directory, athlete_id)
    if share["health"]:
        source["health"] = _memory_health(directory, athlete_id)
    return source


def _latest_plan(directory, athlete_id: str) -> dict:
    plans = getattr(directory, "plans", None)
    rows = plans.get(athlete_id) if isinstance(plans, dict) else None
    if not isinstance(rows, list) or not rows:
        return {}
    row = rows[-1]
    return row if isinstance(row, dict) else {}


def _merge_results(directory, athlete_id: str, actuals: dict) -> dict:
    merged = dict(actuals)
    results = getattr(directory, "results", None)
    rows = results.get(athlete_id) if isinstance(results, dict) else None
    if not isinstance(rows, list):
        return merged
    for row in rows[:_CAP]:
        if not isinstance(row, dict):
            continue
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else row
        day = _iso(row.get("logged_on") or row.get("date") or "")
        if not day or day in merged or not isinstance(payload, dict):
            continue
        if payload.get("mark") not in _MARKS:
            continue
        merged[day] = payload
    return merged


def _memory_activities(directory, athlete_id: str) -> list:
    """Uploaded or synced runs stored with the local season. Missing rows stay empty."""
    plan_row = _latest_plan(directory, athlete_id)
    found = plan_row.get("activities")
    if isinstance(found, list):
        return [row for row in found if isinstance(row, dict)]
    bag = getattr(directory, "api_activities", None)
    if isinstance(bag, dict):
        rows = bag.get(athlete_id)
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
        if isinstance(rows, dict) and isinstance(rows.get("activities"), list):
            return [row for row in rows["activities"] if isinstance(row, dict)]
    return []


def _hosted_activities(directory, athlete_id: str) -> list:
    """Service-role intervals rows. A store failure leaves targets as they are today.

    Store rows carry `start_local` and no `date`. The coach clock reads
    `date`, `distance_m`, and seconds the same way the athlete list does,
    so each row is normalized through `_hub_row` first.
    """
    if directory is None:
        return []
    try:
        from api.activity_dedupe import _hub_row
        from api.intervals_flow import store_for
        from ui.intervals_store import list_activities

        class _Shim:
            state = type(
                "state",
                (),
                {
                    "intervals_client": getattr(directory, "intervals_client", None),
                    "directory": directory,
                },
            )()

        rows = list_activities(store_for(_Shim()), athlete_id)
    except Exception:
        return []
    found = []
    for row in rows:
        shown = _hub_row(row)
        if shown is not None:
            found.append(shown)
    return found


def _memory_manual(directory, athlete_id: str) -> list:
    bag = getattr(directory, "api_manual", None)
    if not isinstance(bag, dict):
        return []
    found = bag.get(athlete_id)
    if isinstance(found, dict) and isinstance(found.get("activities"), list):
        return found["activities"]
    if isinstance(found, list):
        return found
    return []


def _memory_writes(directory, athlete_id: str, key: str) -> list:
    bag = getattr(directory, "api_coach_writes", None)
    if not isinstance(bag, dict):
        return []
    found = bag.get(athlete_id)
    if not isinstance(found, dict):
        return []
    rows = found.get(key)
    return rows if isinstance(rows, list) else []


def _memory_health(directory, athlete_id: str) -> dict:
    heart = getattr(directory, "api_heart_rate", None)
    injury = getattr(directory, "api_injury", None)
    stretch = getattr(directory, "api_stretch", None)
    heart_row = heart.get(athlete_id) if isinstance(heart, dict) else None
    injury_row = injury.get(athlete_id) if isinstance(injury, dict) else None
    stretch_row = stretch.get(athlete_id) if isinstance(stretch, dict) else None
    return {
        "heart_rate": heart_row if isinstance(heart_row, dict) else None,
        "injury_areas": injury_row.get("areas") if isinstance(injury_row, dict) else [],
        "injury_completions": injury_row.get("completions") if isinstance(injury_row, dict) else [],
        "sore_spots": stretch_row.get("spots") if isinstance(stretch_row, dict) else [],
    }


def _hosted_sources(directory, token: str, team_id: str, strava, *, athlete_id: str | None) -> list:
    client, user_id = _client(directory, token)
    owned = _select(client, "teams", "id,coach_id", [("id", team_id), ("coach_id", user_id)])
    if not owned:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    members = _select(
        client,
        "team_members",
        "athlete_id,share,status",
        [("team_id", team_id), ("status", "active")],
    )
    sources = []
    for row in members:
        member = str(row.get("athlete_id") or "")
        if not member or (athlete_id is not None and member != athlete_id):
            continue
        sources.append(_hosted_source(client, team_id, row, strava, directory))
    return sources


def _hosted_source(client, team_id: str, row: dict, strava, directory=None) -> dict:
    athlete_id = str(row.get("athlete_id") or "")
    share = _share(row.get("share"))
    member = _rpc_data(_rpc(client, "coach_read_member", {"p_athlete_id": athlete_id}))
    name = ""
    if isinstance(member, dict) and isinstance(member.get("display_name"), str):
        name = member["display_name"]
    source = {
        "athlete_id": athlete_id,
        "display_name": name,
        "share": share,
        "exercises": _hosted_table(
            client,
            "coach_exercises",
            "id,placed_on,exercise_id,reason_code,ontology_version",
            team_id,
            athlete_id,
        ),
        "events": _hosted_table(
            client,
            "team_events",
            "id,event_on,kind,name,is_main,status,reason_code,ontology_version",
            team_id,
            athlete_id,
        ),
        "workouts": _hosted_table(
            client,
            "coach_session_locks",
            "id,locked_on,template_id,reason_code,ontology_version",
            team_id,
            athlete_id,
        ),
    }
    if share["plan"]:
        blocks = _plan_blocks(_rpc_data(_rpc(client, "coach_read_plan", {"p_athlete_id": athlete_id})))
        sessions = []
        version = ""
        for block in blocks:
            if not version:
                version = _version(block.get("ontology_version"))
            found = block.get("sessions")
            if isinstance(found, list):
                sessions.extend(item for item in found if isinstance(item, dict))
        source["ontology_version"] = version
        source["sessions"] = sessions
        if blocks:
            latest = blocks[-1]
            source["start_date"] = latest.get("start_date")
            source["goal_date"] = latest.get("goal_date")
            if latest.get("goal_time"):
                source["goal_time"] = latest.get("goal_time")
            if latest.get("current_time"):
                source["current_time"] = latest.get("current_time")
    if share["results"]:
        results = _rpc_data(_rpc(client, "coach_read_results", {"p_athlete_id": athlete_id}))
        typed = results.get("typed_results") if isinstance(results, dict) else []
        weeks = results.get("week_marks") if isinstance(results, dict) else []
        if not source.get("start_date") or not source.get("goal_date"):
            window = _season_window({"marks": weeks if isinstance(weeks, list) else []}, [])
            if window:
                source["start_date"] = source.get("start_date") or window[0]
                source["goal_date"] = source.get("goal_date") or window[1]
        actuals = {}
        if isinstance(typed, list):
            for item in typed:
                if isinstance(item, dict) and _iso(item.get("date")):
                    actuals[_iso(item.get("date"))] = item
        source["actuals"] = actuals
        source["marks"] = weeks if isinstance(weeks, list) else []
        source["manual_activities"] = _hosted_runs(client, athlete_id)
        source["activities"] = _hosted_activities(directory, athlete_id)
    if share["health"]:
        health = _rpc_data(_rpc(client, "coach_read_health", {"p_athlete_id": athlete_id}))
        source["health"] = health if isinstance(health, dict) else {}
    return source


def _hosted_runs(client, athlete_id: str) -> list:
    """Rio manual runs from coach_read_runs. A missing function leaves the list empty."""
    try:
        result = _rpc(client, "coach_read_runs", {"p_athlete_id": athlete_id})
    except ApiError:
        return []
    data = getattr(result, "data", None)
    if isinstance(data, list) and len(data) == 1 and isinstance(data[0], list):
        data = data[0]
    if not isinstance(data, list):
        return []
    return [row for row in data if isinstance(row, dict)]


def _hosted_table(client, table: str, columns: str, team_id: str, athlete_id: str) -> list:
    try:
        return _select(
            client,
            table,
            columns,
            [("team_id", team_id), ("athlete_id", athlete_id)],
        )
    except ApiError:
        return []


def _rpc_data(result) -> object:
    data = getattr(result, "data", None)
    if isinstance(data, list) and len(data) == 1 and isinstance(data[0], (dict, list)):
        return data[0]
    return data


def _plan_blocks(data: object) -> list:
    if isinstance(data, dict) and isinstance(data.get("sessions"), list):
        return [data]
    if isinstance(data, list):
        if data and all(isinstance(item, dict) and "sessions" in item for item in data):
            return [item for item in data if isinstance(item, dict)]
        if len(data) == 1:
            return _plan_blocks(data[0])
    return []
