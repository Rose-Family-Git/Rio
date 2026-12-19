# season_service.py — one athlete's season, using the existing services.

"""Generate, read, mark, and delete. sequence and adapt stay in the engines.

The plan is written before a note is stored. complete_insight is not called.
A note that fails the shape check does not undo the plan.
"""

from __future__ import annotations

import logging
from copy import deepcopy
from dataclasses import dataclass
from datetime import date

from api.errors import ApiError
from api.identity import Principal
from api.prefs import account_prefs
from api.state import (
    StateMissing,
    drop_hosted_state,
    drop_local_state,
    encode_notes,
    load_hosted_state,
    load_local_state,
    note_ok,
    resolve_bases,
    save_hosted_state,
    save_local_state,
)
from engines.season import (
    check_season,
    collapse_already_replayed,
    copy_ignored_weeks,
    keep_race_checklist,
    rebuild_main_race,
    repair_stored_race,
    replay_stored_season,
    season_collapsed,
    sequence,
)
from services.season_commit import (
    commit_race_time,
    commit_result,
    commit_watchless_mark,
    quality_day,
)
from services.season_store import (
    LocalSeasonError,
    load_hosted_season,
    load_local_season,
    remove_past_season,
    save_hosted_season,
    save_local_season,
)
from ui.accounts import AccountError
from ui.cloud_session import plan_has_sessions, season_digest
from ui.cloud_store import CloudAuthError, MemoryDirectory
from ui.no_watch import finish_session
from ui.past_seasons import (
    is_past_season,
    season_entries,
    season_summary,
    summary_record,
)
from ui.plan_store import MARKS, inputs_ok, plan_inputs, storage_key
from ui.result import day_targets, goal_seconds
from ui.settings import format_date

_LOG = logging.getLogger("rio.api")
_DROP = ("probability", "readiness", "readiness_score")
# Kept on the stored plan so same-day undo can restore it. They are not
# part of the plan the athlete sees, and they are not a mark.
_UNDO = "session_undo"
_NOTED = "hard_day_noted"
# Race-adjustment undo. Separate from the missed-session snapshot above.
_RACE_UNDO = "race_adjust_undo"
_PRIVATE = (_UNDO, _NOTED, _RACE_UNDO)
_SCORE_KEYS = ("score", "probability", "readiness", "readiness_score")


@dataclass
class OpenSeason:
    inputs: tuple[str, str, str, str]
    plan: dict
    marks: dict
    actuals: dict
    activities: list
    bases: dict
    notes: dict
    base_source: str
    digest: str
    state_stored: bool = True
    display_name: str = ""


def _public_plan(plan: dict) -> dict:
    cleaned = {key: value for key, value in plan.items() if key not in _DROP and key not in _PRIVATE}
    sessions = cleaned.get("sessions")
    if isinstance(sessions, list):
        cleaned["sessions"] = [
            {key: value for key, value in session.items() if key not in _DROP}
            if isinstance(session, dict)
            else session
            for session in sessions
        ]
    return cleaned


def _marks(raw: object) -> dict:
    found = {}
    if not isinstance(raw, dict):
        return found
    for key, value in raw.items():
        if isinstance(key, bool) or value not in MARKS:
            continue
        try:
            week = int(key)
        except (TypeError, ValueError):
            continue
        if week >= 1:
            found[week] = value
    return found


def _inputs_of(row: dict) -> tuple[str, str, str, str] | None:
    inputs = (
        str(row.get("current_time") or ""),
        str(row.get("start_date") or ""),
        str(row.get("goal_time") or ""),
        str(row.get("goal_date") or ""),
    )
    if not inputs_ok(inputs):
        return None
    return inputs


def _digest(season: OpenSeason) -> str:
    return season_digest(season.inputs, season.plan, season.marks, season.actuals)


def _refresh_digest(season: OpenSeason) -> None:
    season.digest = _digest(season)


def parse_inputs(payload: dict) -> tuple[str, str, str, str]:
    """The four Start fields. A present string is named by sequence().

    plan_inputs accepts a usable season. Four strings that are not a usable
    season are still returned, so sequence() can say which field failed.
    A missing field, or one longer than the link limit, stays the short prompt.
    """
    raw = {
        "current_time": payload.get("current_time"),
        "start_date": payload.get("start_date"),
        "goal_time": payload.get("goal_time"),
        "goal_date": payload.get("goal_date"),
    }
    found = plan_inputs(raw)
    if found is not None:
        return found
    parts: list[str] = []
    for name in ("current_time", "start_date", "goal_time", "goal_date"):
        value = raw[name]
        if not isinstance(value, str):
            raise ApiError(400, "Enter a current time, a start date, a goal time, and a goal date.")
        text = value.strip()
        if len(text) > 40:
            raise ApiError(400, "Enter a current time, a start date, a goal time, and a goal date.")
        parts.append(text)
    return (parts[0], parts[1], parts[2], parts[3])


def _session_on(plan: dict, day: str) -> dict | None:
    sessions = plan.get("sessions")
    if not isinstance(sessions, list):
        return None
    for session in sessions:
        if isinstance(session, dict) and str(session.get("date") or "") == day:
            return session
    return None


def _merge_plans(existing: object, incoming: list) -> list:
    """Keep every other season. The one just saved is last, which is current."""
    rows = [row for row in existing if isinstance(row, dict)] if isinstance(existing, list) else []
    for plan in incoming:
        if not isinstance(plan, dict):
            continue
        ident = _inputs_of(plan)
        if ident is None:
            continue
        rows = [row for row in rows if _inputs_of(row) != ident]
        rows.append(plan)
    return rows


class _KeepSeasons:
    """MemoryDirectory replaces the whole plan list. Supabase upserts one row.

    This wrapper merges before the memory save so an older season stays.
    """

    def __init__(self, directory) -> None:
        self._directory = directory

    def __getattr__(self, name: str):
        return getattr(self._directory, name)

    def save_bundle(self, token, bundle):
        if isinstance(bundle, dict) and isinstance(bundle.get("plans"), list):
            current = self._directory.load_bundle(token)
            merged = dict(bundle)
            merged["plans"] = _merge_plans(current.get("plans") if isinstance(current, dict) else [], bundle["plans"])
            bundle = merged
        return self._directory.save_bundle(token, bundle)


def _panel_stats(inputs: tuple, stored: object, date_format: str) -> list[dict]:
    """The confirm panel: season_summary, with the season dates formatted."""
    stats = []
    for label, value in season_summary(inputs, stored):
        shown = value
        if label == "Season" and " – " in value:
            start, end = value.split(" – ", 1)
            shown = f"{format_date(start, date_format)} – {format_date(end, date_format)}"
        stats.append({"label": label, "value": shown})
    return stats


def _apply_notes(season: OpenSeason, raw: object) -> None:
    season.notes = encode_notes(raw)


def _open_hosted_row(principal: Principal, directory, row: dict) -> OpenSeason:
    """One stored hosted season. The plan already on the row is not rebuilt."""
    inputs = _inputs_of(row)
    assert inputs is not None
    marks = _marks(row.get("marks"))
    actuals = row.get("actuals") if isinstance(row.get("actuals"), dict) else {}
    try:
        state = load_hosted_state(directory, principal.token, inputs)
        stored_ok = True
    except StateMissing:
        state = {}
        stored_ok = False
    stored_plan = row.get("plan") if isinstance(row.get("plan"), dict) else {}
    long_start = stored_plan.get("long_run_start_m")
    bases, source = resolve_bases(
        inputs,
        marks,
        state.get("quality_base") if isinstance(state, dict) else {},
        long_start if isinstance(long_start, int) else None,
        stored_plan.get("weekly_km"),
        stored_plan.get("ignored_weeks"),
    )
    season = OpenSeason(
        inputs=inputs,
        plan=deepcopy(row.get("plan")),
        marks=marks,
        actuals=deepcopy(actuals),
        activities=[],
        bases=bases,
        notes={},
        base_source=source,
        digest="",
        state_stored=stored_ok and source != "recomputed",
        display_name=principal.display_name,
    )
    _apply_notes(season, state.get("workout_notes") if isinstance(state, dict) else {})
    _refresh_digest(season)
    return season


def _hosted_choice(principal: Principal, directory, today: date) -> dict | None:
    """The last stored plan Home and Plan open. A finished goal date is skipped."""
    chosen = None
    for row in _hosted_rows(principal, directory):
        inputs = _inputs_of(row)
        plan = row.get("plan")
        if inputs is None or not isinstance(plan, dict) or not plan_has_sessions(plan):
            continue
        if is_past_season(inputs, today):
            continue
        chosen = row
    return chosen


def _hosted_open(principal: Principal, directory, today: date) -> OpenSeason | None:
    chosen = _hosted_choice(principal, directory, today)
    if chosen is None:
        return None
    return _open_hosted_row(principal, directory, chosen)


def _local_choice(principal: Principal, today: date) -> tuple[str, str, str, str] | None:
    """The local season Home and Plan open. The last saved one wins when it is still open."""
    from ui.accounts import last_key, record_keys
    from ui.past_seasons import KEY_PREFIX, inputs_from_key

    path = principal.accounts_path
    keys = record_keys(path, principal.email, principal.seal, KEY_PREFIX)
    if not isinstance(keys, list):
        raise ApiError(401, "Sign in again.")
    entries = season_entries(keys)
    last = last_key(path, principal.email, principal.seal)
    prefer = inputs_from_key(last) if isinstance(last, str) else None
    chosen = None
    if prefer in entries and not is_past_season(prefer, today):
        chosen = prefer
    else:
        for inputs in entries:
            if not is_past_season(inputs, today):
                chosen = inputs
    return chosen


def _local_open(principal: Principal, today: date) -> OpenSeason | None:
    chosen = _local_choice(principal, today)
    if chosen is None:
        return None
    return _load_local(principal, chosen)


def active_inputs(principal: Principal, directory, today: date) -> tuple[str, str, str, str] | None:
    """The four inputs Home and Plan use now. None when nothing is still open."""
    if principal.kind == "hosted":
        chosen = _hosted_choice(principal, directory, today)
        if chosen is None:
            return None
        return _inputs_of(chosen)
    return _local_choice(principal, today)


def _load_local(principal: Principal, inputs: tuple[str, str, str, str]) -> OpenSeason:
    try:
        marks, actuals, activities = load_local_season(
            principal.accounts_path,
            principal.email,
            principal.seal,
            storage_key(inputs),
        )
    except LocalSeasonError as exc:
        raise ApiError(401, str(exc)) from exc
    state = load_local_state(principal.accounts_path, principal.email, principal.seal, inputs)
    stored_plan = state.get("plan") if isinstance(state, dict) else None
    stored_bases = state.get("quality_base") if isinstance(state, dict) else {}
    if isinstance(state, dict) and state.get("recompute") is True:
        stored_bases = {}
    marks = _marks(marks)
    if not isinstance(actuals, dict):
        actuals = {}
    long_start = stored_plan.get("long_run_start_m") if isinstance(stored_plan, dict) else None
    if isinstance(long_start, bool) or not isinstance(long_start, int):
        long_start = None
    weekly_km = stored_plan.get("weekly_km") if isinstance(stored_plan, dict) else None
    bases, source = resolve_bases(
        inputs,
        marks,
        stored_bases,
        long_start,
        weekly_km,
        stored_plan.get("ignored_weeks") if isinstance(stored_plan, dict) else None,
    )
    if isinstance(stored_plan, dict) and plan_has_sessions(stored_plan):
        plan = stored_plan
    else:
        plan, bases = _replay(inputs, marks, actuals, long_start, weekly_km)
        source = "recomputed" if marks else "empty"
    season = OpenSeason(
        inputs=inputs,
        plan=plan,
        marks=marks,
        actuals=actuals,
        activities=activities if isinstance(activities, list) else [],
        bases=bases,
        notes={},
        base_source=source,
        digest="",
        state_stored=source == "stored",
        display_name=principal.display_name,
    )
    _apply_notes(season, state.get("notes") if isinstance(state, dict) else {})
    _refresh_digest(season)
    return season


def _replay(
    inputs: tuple,
    marks: dict,
    actuals: dict,
    long_start_m: int | None = None,
    weekly_km: object = None,
) -> tuple[dict, dict]:
    """The adapted plan when the local record has marks and no stored plan."""
    from services.season_commit import adapt_from_result, attach_actuals

    plan = sequence(*inputs, long_start_m=long_start_m, weekly_km=weekly_km)
    bases: dict = {}
    scratch: dict = {}
    for week in sorted(marks):
        outcome = marks[week]
        if outcome not in MARKS:
            continue
        plan = adapt_from_result(plan, week, outcome, bases, scratch)
    attach_actuals(plan, deepcopy(actuals))
    return plan, bases


def open_season(principal: Principal, directory, today: date, *, repair: bool = True) -> OpenSeason:
    if principal.kind == "hosted":
        found = _hosted_open(principal, directory, today)
    else:
        found = _local_open(principal, today)
    if found is None:
        raise ApiError(404, "No current season.")
    if repair:
        _repair_on_open(principal, directory, found, today)
        sync_coach_events(principal, directory, found, today)
    return found


def open_named(principal: Principal, directory, today: date, inputs: tuple[str, str, str, str]) -> OpenSeason | None:
    """A season already stored for these four inputs. Nothing new is generated.

    A goal date before today is included and is not repaired. An open season
    with no marks is repaired on this read. None means this account does not
    have that season, so the caller keeps the current one.
    """
    if not inputs_ok(inputs) or type(today) is not date:
        return None
    if principal.kind == "hosted":
        for row in _hosted_rows(principal, directory):
            if _inputs_of(row) != inputs:
                continue
            plan = row.get("plan")
            if not isinstance(plan, dict) or not plan_has_sessions(plan):
                return None
            found = _open_hosted_row(principal, directory, row)
            if not is_past_season(inputs, today):
                _repair_on_open(principal, directory, found, today)
                sync_coach_events(principal, directory, found, today)
            return found
        return None
    from ui.accounts import record_keys
    from ui.past_seasons import KEY_PREFIX

    keys = record_keys(principal.accounts_path, principal.email, principal.seal, KEY_PREFIX)
    if not isinstance(keys, list):
        raise ApiError(500, "This account's seasons could not be read.")
    if inputs not in season_entries(keys):
        return None
    found = _load_local(principal, inputs)
    if not is_past_season(inputs, today):
        _repair_on_open(principal, directory, found, today)
        sync_coach_events(principal, directory, found, today)
    return found


def _needs_collapse_replay(season: OpenSeason) -> bool:
    plan = season.plan if isinstance(season.plan, dict) else {}
    return season_collapsed(plan) and not collapse_already_replayed(plan)


def _plan_has_coach(plan: object) -> bool:
    """True when a coach race or a calendar fact is already on the plan."""
    if not isinstance(plan, dict):
        return False
    facts = plan.get("calendar_facts")
    if isinstance(facts, list) and facts:
        return True
    races = plan.get("races")
    if isinstance(races, list):
        for row in races:
            if isinstance(row, dict) and isinstance(row.get("coach_event_id"), str):
                return True
    return False


def _coach_event_rows(principal: Principal, directory) -> list:
    """Stored coach events for this athlete. An empty bag reads as none."""
    athlete = principal.user_id
    if not isinstance(athlete, str) or not athlete:
        return []
    bag = getattr(directory, "api_teams", None)
    if isinstance(bag, dict) and isinstance(bag.get("events"), list):
        return [
            row
            for row in bag["events"]
            if isinstance(row, dict) and str(row.get("athlete_id") or "") == athlete
        ]
    if isinstance(directory, MemoryDirectory) or principal.kind != "hosted" or not isinstance(principal.token, str):
        return []
    try:
        from api.team_store import _client, _select

        client, _owner = _client(directory, principal.token)
        found = _select(
            client,
            "team_events",
            "id,athlete_id,event_on,kind,name,is_main,status",
            [("athlete_id", athlete)],
        )
    except Exception:
        return []
    return found if isinstance(found, list) else []


def sync_coach_events(principal: Principal, directory, season: OpenSeason, today: date) -> None:
    """Feed stored coach events into the season the athlete already has.

    An accepted main race uses the same rebuild as a new 800, so taper and
    peak follow it. A smaller race replaces that day. Calendar facts do not
    change a session. A past season is left as stored. Nothing is saved when
    the events are already on the plan.
    """
    if type(today) is not date or not isinstance(season.plan, dict):
        return
    if is_past_season(season.inputs, today):
        return
    events = _coach_event_rows(principal, directory)
    if not events and not _plan_has_coach(season.plan):
        return
    from ui.races import apply_coach_events

    result = apply_coach_events(season.plan, events, today=today, actuals=season.actuals)
    if not result.get("ok") or not result.get("changed") or not isinstance(result.get("plan"), dict):
        return
    try:
        check_season(result["plan"])
    except (ValueError, KeyError, TypeError):
        return
    previous = season.digest
    old_inputs = season.inputs
    kept = result.get("kept_through_week")
    if isinstance(kept, int) and not isinstance(kept, bool):
        _drop_rebuilt_weeks(season, kept)
    season.plan = result["plan"]
    goal_text = result["plan"].get("goal_date")
    if isinstance(goal_text, str) and goal_text and goal_text != old_inputs[3]:
        season.inputs = (old_inputs[0], old_inputs[1], old_inputs[2], goal_text)
    _refresh_digest(season)
    _save(principal, directory, season, previous)
    if season.inputs != old_inputs:
        _forget_replaced(principal, directory, old_inputs, season.inputs)


def _repair_on_open(principal: Principal, directory, season: OpenSeason, today: date) -> None:
    """An unmarked open season is repaired on the first read.

    That read moves an 800 that is off the goal date, and it replays a
    season the old whole-phase shift collapsed. A season with any mark is
    left as stored. The button is what changes that one.
    """
    if season.marks or is_past_season(season.inputs, today):
        return
    if _needs_collapse_replay(season):
        _store_collapse_replay(principal, directory, season, today)
    _store_repair(principal, directory, season, today, explicit=False, refuse_goal_time=False)


def fix_race_date(
    principal: Principal,
    directory,
    season: OpenSeason,
    today: date,
    *,
    goal_time: str | None = None,
) -> bool:
    """Repair when the athlete taps Fix my race date. True when the plan is saved.

    A different goal time is refused: the race stays, and the bound code is stored.
    The same tap replays a collapsed season. That replay does not run when the
    goal time is refused.
    """
    refuse = isinstance(goal_time, str) and bool(goal_time.strip()) and goal_time.strip() != season.inputs[2]
    if refuse:
        return _store_repair(
            principal,
            directory,
            season,
            today,
            explicit=True,
            refuse_goal_time=True,
        )
    replayed = False
    if _needs_collapse_replay(season):
        replayed = _store_collapse_replay(principal, directory, season, today)
    if replayed and not needs_race_fix(season):
        return True
    return _store_repair(
        principal,
        directory,
        season,
        today,
        explicit=True,
        refuse_goal_time=False,
    ) or replayed


def needs_collapse_fix(season: OpenSeason) -> bool:
    """True when a marked season still has the old whole-phase shift."""
    return bool(season.marks) and _needs_collapse_replay(season)


def needs_race_fix(season: OpenSeason) -> bool:
    """True when a marked season still has its one 800 off the goal date."""
    if not season.marks:
        return False
    plan = season.plan if isinstance(season.plan, dict) else {}
    sessions = plan.get("sessions")
    if not isinstance(sessions, list):
        return False
    races = [
        session
        for session in sessions
        if isinstance(session, dict) and session.get("template_id") == "rr_800_r0_x1"
    ]
    if len(races) != 1:
        return False
    return str(races[0].get("date") or "") != season.inputs[3]


def _store_repair(
    principal: Principal,
    directory,
    season: OpenSeason,
    today: date,
    *,
    explicit: bool,
    refuse_goal_time: bool,
) -> bool:
    updated, action = repair_stored_race(
        season.plan,
        season.inputs[3],
        today=today,
        explicit=explicit,
        refuse_goal_time=refuse_goal_time,
    )
    if action == "same":
        return False
    previous = season.digest
    season.plan = updated
    _refresh_digest(season)
    _save(principal, directory, season, previous)
    return True


def _store_collapse_replay(principal: Principal, directory, season: OpenSeason, today: date) -> bool:
    """One rebuild from the stored marks, with the current slide rule."""
    if not _needs_collapse_replay(season):
        return False
    try:
        updated = replay_stored_season(
            season.plan,
            season.inputs,
            season.marks,
            ignored=copy_ignored_weeks(season.plan),
            today=today,
            stamp_collapse=True,
        )
    except (ValueError, KeyError, TypeError):
        return False
    previous = season.digest
    season.plan = updated
    _replace_bases(season)
    _refresh_digest(season)
    _save(principal, directory, season, previous)
    return True


def ignore_mark(
    principal: Principal,
    directory,
    season: OpenSeason,
    today: date,
    week: int,
) -> bool:
    """Replay the season without one stored mark. True when the plan is saved.

    The mark stays on the season. `ignored_weeks` is what the replay skips.
    A week that is not a mark is refused and nothing is saved.
    """
    if isinstance(week, bool) or not isinstance(week, int) or week < 1:
        raise ApiError(400, "Name the week to ignore.")
    if week not in season.marks:
        raise ApiError(400, "That week has no mark.")
    ignored = copy_ignored_weeks(season.plan)
    if week in ignored:
        return False
    ignored.append(week)
    try:
        updated = replay_stored_season(
            season.plan,
            season.inputs,
            season.marks,
            ignored=ignored,
            today=today,
            stamp_collapse=_needs_collapse_replay(season),
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise ApiError(400, "That mark could not be ignored.") from exc
    previous = season.digest
    season.plan = updated
    _replace_bases(season)
    _refresh_digest(season)
    _save(principal, directory, season, previous)
    return True


def _replace_bases(season: OpenSeason) -> None:
    """Bases for the marks the replay still uses."""
    from api.state import recompute_quality_bases

    plan = season.plan if isinstance(season.plan, dict) else {}
    ignored = copy_ignored_weeks(plan)
    skip = set(ignored)
    active = {week: mark for week, mark in season.marks.items() if week not in skip}
    long_start = plan.get("long_run_start_m")
    if isinstance(long_start, bool) or not isinstance(long_start, int):
        long_start = None
    season.bases = recompute_quality_bases(
        season.inputs,
        active,
        long_start,
        plan.get("weekly_km"),
        ignored,
    )
    season.base_source = "recomputed" if active else "empty"


def _graded_now(season: OpenSeason, session: dict) -> bool:
    day = str(session.get("date") or "") if isinstance(session, dict) else ""
    row = season.actuals.get(day) if isinstance(season.actuals, dict) else None
    return isinstance(row, dict) and row.get("unconfirmed") is not True and row.get("mark") in MARKS


def _release_week(season: OpenSeason, session: dict) -> None:
    week = session.get("week_number") if isinstance(session, dict) else None
    if isinstance(week, bool) or not isinstance(week, int) or not isinstance(season.plan, dict):
        return
    _release_ignored(season.plan, week)


def _release_ignored(plan: dict, week: int) -> None:
    """A new result in an ignored week counts. The ignore stamp comes off that week."""
    ignored = copy_ignored_weeks(plan)
    if week not in ignored:
        return
    kept = [item for item in ignored if item != week]
    if kept:
        plan["ignored_weeks"] = kept
    else:
        plan.pop("ignored_weeks", None)
    sessions = plan.get("sessions")
    if not isinstance(sessions, list):
        return
    for session in sessions:
        if not isinstance(session, dict) or session.get("week_number") != week:
            continue
        codes = session.get("reason_codes")
        if isinstance(codes, list) and "mark_ignored" in codes:
            session["reason_codes"] = [code for code in codes if code != "mark_ignored"]


def _save(principal: Principal, directory, season: OpenSeason, previous: str | None) -> None:
    """Write the plan first. Notes and bases follow, and do not block that write."""
    if principal.kind == "hosted":
        target = _KeepSeasons(directory) if isinstance(directory, MemoryDirectory) else directory
        try:
            save_hosted_season(
                target,
                principal.token,
                inputs=season.inputs,
                plan=season.plan,
                marks=season.marks,
                actuals=season.actuals,
                display_name=season.display_name or principal.display_name,
                saved_hash=previous,
            )
        except CloudAuthError as exc:
            raise ApiError(401, str(exc)) from exc
        try:
            save_hosted_state(directory, principal.token, season.inputs, season.bases, season.notes)
        except StateMissing as exc:
            _LOG.warning("season state was not stored: %s", type(exc).__name__)
            season.state_stored = False
            if season.base_source == "stored":
                season.base_source = "recomputed"
            return
        season.state_stored = True
        if season.bases:
            season.base_source = "stored"
        return
    try:
        save_local_state(
            principal.accounts_path,
            principal.email,
            principal.seal,
            season.inputs,
            season.plan,
            season.bases,
            season.notes,
        )
        save_local_season(
            principal.accounts_path,
            principal.email,
            principal.seal,
            storage_key(season.inputs),
            season.marks,
            season.actuals,
            season.activities,
        )
    except (CloudAuthError, AccountError) as exc:
        raise ApiError(400, str(exc)) from exc
    season.state_stored = True
    if season.bases:
        season.base_source = "stored"


def _store_note(
    principal: Principal,
    directory,
    season: OpenSeason,
    day: str,
    note: object,
    viewed: bool,
    input_digest: str | None = None,
) -> bool:
    """Save one note after the plan. A bad note is left out."""
    if not note_ok(note):
        return False
    entry: dict = {"note": deepcopy(note), "viewed": viewed is True}
    if isinstance(input_digest, str) and input_digest:
        entry["input_digest"] = input_digest
    season.notes[day] = entry
    season.notes = encode_notes(season.notes)
    try:
        if principal.kind == "hosted":
            save_hosted_state(directory, principal.token, season.inputs, season.bases, season.notes)
        else:
            save_local_state(
                principal.accounts_path,
                principal.email,
                principal.seal,
                season.inputs,
                season.plan,
                season.bases,
                season.notes,
            )
            # Keep the plan key last so the Streamlit account file still opens it.
            save_local_season(
                principal.accounts_path,
                principal.email,
                principal.seal,
                storage_key(season.inputs),
                season.marks,
                season.actuals,
                season.activities,
            )
    except (StateMissing, CloudAuthError, AccountError):
        return False
    return True


def remember_note(principal: Principal, directory, today: date, day: str, note: object, viewed: bool) -> OpenSeason:
    season = open_season(principal, directory, today)
    if _session_on(season.plan, day) is None:
        raise ApiError(400, "That day is not in this season.")
    if not _store_note(principal, directory, season, day, note, viewed):
        raise ApiError(400, "That note could not be saved.")
    return season


def tick_race_checklist(principal: Principal, directory, today: date, payload: dict) -> dict:
    """Tick one goal-race item, or store the start time. The plan key is race_checklist."""
    from ui.race_week import apply_race_checklist

    season = open_season(principal, directory, today)
    result = apply_race_checklist(season.plan, season.inputs[3], today, payload)
    if not result["ok"]:
        raise ApiError(400, result["detail"], reason_code=result["reason_code"])
    if result["changed"]:
        previous = season.digest
        season.plan = result["plan"]
        _refresh_digest(season)
        _save(principal, directory, season, previous)
    view = result["view"]
    if isinstance(view, dict):
        view = dict(view)
        view["reason_code"] = result["reason_code"]
    return view


def apply_smaller_race(
    principal: Principal,
    directory,
    season: OpenSeason,
    action: str,
    payload: dict,
    race_id: str | None = None,
) -> dict:
    """Add, move, or delete one smaller race. The stored plan changes only when the rule does."""
    from ui.races import add_race, delete_race, move_race, public_race

    if action == "add":
        result = add_race(season.plan, payload)
    elif action == "move":
        result = move_race(season.plan, race_id, payload)
    else:
        result = delete_race(season.plan, race_id)
    if not result["ok"]:
        raise ApiError(400, result["detail"], reason_code=result["reason_code"])
    if result["changed"]:
        previous = season.digest
        season.plan = result["plan"]
        _refresh_digest(season)
        _save(principal, directory, season, previous)
    return {
        "reason_code": result["reason_code"],
        "changed": result["changed"],
        "race": public_race(result.get("race")),
        "season": season,
    }


def apply_main_race(principal: Principal, directory, season: OpenSeason, today: date, goal_date: object) -> dict:
    """Move the taper and the 800. Past weeks stay. Inside 15 days is refused."""
    result = rebuild_main_race(season.plan, goal_date, today=today)
    if not result["ok"]:
        raise ApiError(400, result["detail"], reason_code=result["reason_code"])
    if result["changed"]:
        previous = season.digest
        old_inputs = season.inputs
        kept = result.get("kept_through_week")
        if isinstance(kept, int) and not isinstance(kept, bool):
            _drop_rebuilt_weeks(season, kept)
        season.plan = result["plan"]
        goal_text = result["plan"].get("goal_date")
        if isinstance(goal_text, str) and goal_text:
            season.inputs = (old_inputs[0], old_inputs[1], old_inputs[2], goal_text)
        _refresh_digest(season)
        _save(principal, directory, season, previous)
        _forget_replaced(principal, directory, old_inputs, season.inputs)
    return {
        "reason_code": result["reason_code"],
        "changed": result["changed"],
        "detail": result["detail"],
        "season": season,
    }


def commit_stored_race_time(
    principal: Principal,
    directory,
    season: OpenSeason,
    day: str,
    text: object,
) -> dict:
    """Save an 800 race time. It does not mark the week. A shorter race is refused."""
    session = _session_on(season.plan, day)
    if session is None:
        raise ApiError(400, "That day is not the 800.", reason_code="race_time_refused")
    efforts = _committed_efforts(season.actuals)
    outcome = commit_race_time(session, text, efforts)
    if not outcome.ok or not isinstance(outcome.row, dict):
        raise ApiError(400, outcome.detail, reason_code=outcome.reason_code)
    previous = season.digest
    season.actuals[day] = outcome.row
    _refresh_digest(season)
    _save(principal, directory, season, previous)
    reason_codes = list(outcome.reason_codes or [])
    pace_codes = _race_pace_codes(season, day, outcome.effort)
    for code in pace_codes:
        if code not in reason_codes and code in ("race_anchor_1pct", "pace_anchor_rio_800", "pace_ceiling_0_5pct"):
            reason_codes.append(code)
    return {
        "reason_code": outcome.reason_code,
        "reason_codes": reason_codes,
        "changed": True,
        "pb": outcome.pb is True,
        "season": season,
    }


def _race_undo_record(plan: object) -> dict | None:
    if not isinstance(plan, dict):
        return None
    raw = plan.get(_RACE_UNDO)
    if not isinstance(raw, dict):
        return None
    if not isinstance(raw.get("on"), str) or not isinstance(raw.get("plan"), dict):
        return None
    if not isinstance(raw.get("race_date"), str):
        return None
    return raw


def race_adjust_ready(plan: object, today: object) -> bool:
    """True when Keep my plan can restore today's race adjustment."""
    if type(today) is not date:
        return False
    record = _race_undo_record(plan)
    return record is not None and record.get("on") == today.isoformat()


def _race_snapshot(plan: dict) -> dict:
    """The plan to restore. The race-adjustment snapshot is not nested."""
    copied = deepcopy(plan)
    copied.pop(_RACE_UNDO, None)
    return copied


def _is_goal_race(session: dict | None) -> bool:
    return isinstance(session, dict) and session.get("template_id") == "rr_800_r0_x1"


def _is_race_day(plan: dict, session: dict | None, day: str) -> bool:
    if not isinstance(session, dict):
        return False
    from engines.season import SMALLER_RACE, smaller_race_meters

    template_id = session.get("template_id")
    codes = session.get("reason_codes")
    if template_id == "rr_800_r0_x1" or smaller_race_meters(template_id) is not None:
        return True
    if isinstance(codes, list) and SMALLER_RACE in codes:
        return True
    races = plan.get("races")
    if isinstance(races, list):
        for item in races:
            if isinstance(item, dict) and item.get("date") == day:
                return True
    coach = plan.get("coach_race_dates")
    if isinstance(coach, (list, tuple, set)) and day in coach:
        return True
    return False


def apply_race_adjustment(
    principal: Principal,
    directory,
    season: OpenSeason,
    today: date,
    day: str,
    time: object,
    splits: object,
) -> dict:
    """After a race, swap at most two non-taper weeks, or re-anchor the 800.

    No splits stores the 800 through commit_race_time and leaves templates
    alone. Keep my plan is a separate snapshot from the missed-session undo.
    This does not write a mark or a coach note.
    """
    from ui.race_adjust import BOUND, KEEP, TIME_ONLY, apply_race_adjustment as adjust

    if type(today) is not date:
        raise ApiError(400, "That day is not a race.", reason_code="race_adjust_refused")
    if not isinstance(season.plan, dict):
        raise ApiError(400, "That day is not a race.", reason_code="race_adjust_refused")
    if _tree_scored(season.plan) or _tree_scored(season.actuals) or _tree_scored(splits):
        raise ApiError(400, "A plan with a score is rejected.", reason_code="race_adjust_refused")
    session = _session_on(season.plan, day)
    if not _is_race_day(season.plan, session, day):
        raise ApiError(400, "That day is not a race.", reason_code="race_adjust_refused")
    record = _race_undo_record(season.plan)
    if record is not None and record.get("on") == today.isoformat() and record.get("race_date") == day:
        return {
            "reason_code": BOUND,
            "reason_codes": [BOUND],
            "changed": False,
            "keep": KEEP,
            "season": season,
        }
    text = time.strip() if isinstance(time, str) else ""
    goal = season.inputs[2]
    preview = adjust(season.plan, day, goal, splits, season.actuals, today)
    store_time = _is_goal_race(session) and (preview["reason_code"] == TIME_ONLY or bool(text))
    time_codes: list[str] = []
    actuals_changed = False
    if store_time:
        efforts = _committed_efforts(season.actuals)
        outcome = commit_race_time(session, text, efforts)
        if not outcome.ok or not isinstance(outcome.row, dict):
            raise ApiError(400, outcome.detail, reason_code=outcome.reason_code)
        previous_row = season.actuals.get(day) if isinstance(season.actuals, dict) else None
        actuals_changed = previous_row != outcome.row
        season.actuals[day] = outcome.row
        time_codes = list(outcome.reason_codes or [])
        for code in _race_pace_codes(season, day, outcome.effort):
            if code not in time_codes and code in ("race_anchor_1pct", "pace_anchor_rio_800", "pace_ceiling_0_5pct"):
                time_codes.append(code)
    prior = _race_snapshot(season.plan)
    result = preview
    plan_changed = bool(result.get("changed") and isinstance(result.get("plan"), dict))
    if plan_changed:
        season.plan = result["plan"]
        if _tree_scored(season.plan):
            season.plan = prior
            raise ApiError(400, "A plan with a score is rejected.", reason_code="race_adjust_refused")
        season.plan[_RACE_UNDO] = {
            "on": today.isoformat(),
            "race_date": day,
            "plan": prior,
        }
    reason = result.get("reason_code") or BOUND
    if reason == TIME_ONLY and not _is_goal_race(session):
        reason = BOUND
    reason_codes = [reason]
    for code in time_codes:
        if code not in reason_codes:
            reason_codes.append(code)
    if plan_changed or actuals_changed:
        previous = season.digest
        _refresh_digest(season)
        _save(principal, directory, season, previous)
    return {
        "reason_code": reason,
        "reason_codes": reason_codes,
        "changed": plan_changed or actuals_changed,
        "keep": KEEP if race_adjust_ready(season.plan, today) else None,
        "season": season,
    }


def apply_race_adjust_keep(principal: Principal, directory, season: OpenSeason, today: date) -> dict:
    """Keep my plan. The same day restores the plan from before the swaps.

    A later day is refused. The committed 800 stays. This does not write a
    mark or a coach note, and it does not touch the missed-session undo.
    """
    if type(today) is not date:
        raise ApiError(
            400,
            "Keep my plan is only available the same day.",
            reason_code="race_adjust_undo_refused",
        )
    record = _race_undo_record(season.plan)
    if record is None or record.get("on") != today.isoformat():
        raise ApiError(
            400,
            "Keep my plan is only available the same day.",
            reason_code="race_adjust_undo_refused",
        )
    restored = deepcopy(record["plan"])
    restored.pop(_RACE_UNDO, None)
    if _tree_scored(restored):
        raise ApiError(400, "A plan with a score is rejected.", reason_code="race_adjust_undo_refused")
    season.plan = restored
    previous = season.digest
    _refresh_digest(season)
    _save(principal, directory, season, previous)
    return {
        "reason_code": "race_adjust_kept",
        "reason_codes": ["race_adjust_kept"],
        "changed": True,
        "keep": None,
        "season": season,
    }


def _drop_rebuilt_weeks(season: OpenSeason, kept_through_week: int) -> None:
    """Marks and actuals on weeks that were rebuilt do not carry over."""
    by_date = {}
    sessions = season.plan.get("sessions") if isinstance(season.plan, dict) else []
    if isinstance(sessions, list):
        for session in sessions:
            if isinstance(session, dict) and isinstance(session.get("date"), str):
                by_date[session["date"]] = session
    kept_actuals = {}
    for day, row in season.actuals.items():
        session = by_date.get(day)
        if session is None or not isinstance(row, dict):
            continue
        week = session.get("week_number")
        if isinstance(week, int) and not isinstance(week, bool) and week > kept_through_week:
            continue
        if row.get("template_id") != session.get("template_id"):
            continue
        kept_actuals[day] = row
    season.actuals = kept_actuals
    season.marks = {
        week: mark
        for week, mark in season.marks.items()
        if isinstance(week, int) and not isinstance(week, bool) and week <= kept_through_week
    }
    season.bases = {
        week: base
        for week, base in season.bases.items()
        if isinstance(week, int) and not isinstance(week, bool) and week <= kept_through_week
    }


def _forget_replaced(principal: Principal, directory, old_inputs: tuple, new_inputs: tuple) -> None:
    """The previous goal date is not a second current season."""
    if old_inputs == new_inputs:
        return
    if principal.kind == "hosted":
        if isinstance(directory, MemoryDirectory):
            try:
                user_id = directory.user_id(principal.token)
            except CloudAuthError:
                return
            rows = directory.plans.get(user_id)
            if isinstance(rows, list):
                directory.plans[user_id] = [row for row in rows if _inputs_of(row) != old_inputs]
        try:
            drop_hosted_state(directory, principal.token, old_inputs)
        except (CloudAuthError, StateMissing):
            return
        return
    from ui.accounts import delete_exact
    from api.state import state_key
    from ui.plan_store import storage_key

    try:
        delete_exact(
            principal.accounts_path,
            principal.email,
            principal.seal,
            [state_key(old_inputs), storage_key(old_inputs)],
        )
    except AccountError:
        return


def _committed_efforts(actuals: object) -> list[dict]:
    """800s already stored. A shorter race and an unconfirmed fill stay out."""
    if not isinstance(actuals, dict):
        return []
    found = []
    for day, row in actuals.items():
        if not isinstance(day, str) or not isinstance(row, dict) or row.get("unconfirmed") is True:
            continue
        if row.get("meters") != 800 and row.get("template_id") != "rr_800_r0_x1":
            continue
        numbers = row.get("numbers")
        if not isinstance(numbers, list) or not numbers:
            continue
        seconds = numbers[0]
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or float(seconds) <= 0:
            continue
        kind = row.get("kind") if isinstance(row.get("kind"), str) else "race"
        found.append(
            {
                "on": day,
                "seconds": seconds,
                "kind": kind,
                "source": "rio",
                "meters": 800,
                "committed": row.get("committed") is True or kind == "race",
            }
        )
    return found


def _race_pace_codes(season: OpenSeason, day: str, effort: object) -> list[str]:
    """Reason codes for this race against the season's current 800."""
    if effort is None:
        return []
    try:
        from engines.progress import progress

        found = progress(
            start_mark=season.inputs[0],
            goal_mark=season.inputs[2],
            start=season.inputs[1],
            goal_date=season.inputs[3],
            on=day,
            efforts=[effort],
        )
    except (ValueError, TypeError):
        return []
    codes = found.get("reason_codes") if isinstance(found, dict) else None
    if not isinstance(codes, list):
        return []
    return [code for code in codes if isinstance(code, str)]


def generate(principal: Principal, directory, today: date, payload: dict) -> OpenSeason:
    inputs = parse_inputs(payload)
    from api.screens import usual_for_generate

    usual = usual_for_generate(principal, directory, payload)
    weekly_km = payload.get("weekly_km") if "weekly_km" in payload else None
    try:
        plan = sequence(*inputs, long_start_m=usual, weekly_km=weekly_km)
    except ValueError as exc:
        raise ApiError(400, str(exc)) from exc
    season = OpenSeason(
        inputs=inputs,
        plan=plan,
        marks={},
        actuals={},
        activities=[],
        bases={},
        notes={},
        base_source="empty",
        digest="",
        display_name=principal.display_name,
    )
    _refresh_digest(season)
    _save(principal, directory, season, None)
    return season


def clear_current(principal: Principal, directory, today: date, confirm: bool) -> OpenSeason:
    """Rebuild the season from the four inputs. Marks, actuals, and bases go.

    Notes stay. Strava rows stay in their table and come back on the next read.
    """
    if confirm is not True:
        raise ApiError(400, "Confirm before clearing marks and actuals.")
    season = open_season(principal, directory, today)
    previous_plan = season.plan if isinstance(season.plan, dict) else {}
    try:
        plan = sequence(
            *season.inputs,
            long_start_m=season.plan.get("long_run_start_m"),
            weekly_km=season.plan.get("weekly_km"),
        )
    except ValueError as exc:
        raise ApiError(400, str(exc)) from exc
    keep_race_checklist(previous_plan, plan)
    previous = season.digest
    season.plan = plan
    season.marks = {}
    season.actuals = {}
    season.activities = []
    season.bases = {}
    season.base_source = "empty"
    _refresh_digest(season)
    _save(principal, directory, season, previous)
    return season


def _commit_fields(season: OpenSeason, outcome) -> bool:
    if outcome.error:
        raise ApiError(400, outcome.error)
    if not outcome.committed or outcome.plan is None or outcome.marks is None:
        return False
    season.plan = outcome.plan
    season.marks = _marks(outcome.marks)
    if season.bases:
        season.base_source = "stored"
    return True


def commit_text(
    principal: Principal,
    directory,
    today: date,
    day: str,
    text: str,
    slots: list | None,
    intervals: str | None,
    note: object,
    auto_laps_undo: bool | None = None,
) -> tuple[OpenSeason, bool, bool | None]:
    season = open_season(principal, directory, today)
    session = _session_on(season.plan, day)
    if session is None:
        raise ApiError(400, "That day is not in this season.")
    previous = season.digest
    from api.screens import _pace_logs

    prefs = account_prefs(principal, directory)
    targets = day_targets(
        session.get("template_id"),
        goal_seconds(season.inputs[2]),
        goal_mark=season.inputs[2],
        on=session.get("date"),
        current=season.inputs[0],
        start=season.inputs[1],
        goal_date=season.inputs[3],
        logs=_pace_logs(season),
        easy_pace=prefs.get("easy_pace") or "",
        easy_unit=prefs.get("easy_pace_unit") or "mi",
        actuals=season.actuals,
        activities=season.activities,
    )
    outcome = commit_result(
        season.plan,
        session,
        text,
        slots,
        intervals,
        season.actuals,
        season.marks,
        season.bases,
        goal_seconds(season.inputs[2]),
        targets,
    )
    changed = _commit_fields(season, outcome)
    note_saved = None
    if changed:
        if auto_laps_undo is not None:
            saved = season.actuals.get(day) if isinstance(season.actuals, dict) else None
            if isinstance(saved, dict):
                saved["auto_laps_undo"] = auto_laps_undo is True
        if _graded_now(season, session):
            _release_week(season, session)
        _refresh_digest(season)
        _save(principal, directory, season, previous)
        if note is not None:
            note_saved = _store_note(principal, directory, season, day, note, False)
    return season, changed, note_saved


def _tree_scored(value: object) -> bool:
    if isinstance(value, dict):
        if any(key in value for key in _SCORE_KEYS):
            return True
        return any(_tree_scored(item) for item in value.values())
    if isinstance(value, list):
        return any(_tree_scored(item) for item in value)
    return False


def _copy_plan(plan: object) -> dict:
    """The plan without the undo snapshot. The caller's plan is not edited."""
    copied = deepcopy(plan) if isinstance(plan, dict) else {}
    copied.pop(_UNDO, None)
    return copied


def _noted_days(plan: object) -> list[str]:
    if not isinstance(plan, dict):
        return []
    raw = plan.get(_NOTED)
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, str)]


def _undo_record(plan: object) -> dict | None:
    if not isinstance(plan, dict):
        return None
    raw = plan.get(_UNDO)
    if not isinstance(raw, dict):
        return None
    if not isinstance(raw.get("on"), str) or not isinstance(raw.get("plan"), dict):
        return None
    if not isinstance(raw.get("actuals"), dict):
        return None
    return raw


def undo_ready(plan: object, today: object) -> bool:
    """True when a same-day undo is stored for this calendar day."""
    if type(today) is not date:
        return False
    record = _undo_record(plan)
    return record is not None and record.get("on") == today.isoformat()


def _note_hard_once(principal: Principal, directory, plan: dict, prior: dict, day: str, hard: bool) -> None:
    """One coach note for this hard day. Undo and a repeat tap do not write another."""
    noted = _noted_days(plan) or _noted_days(prior)
    noted = list(noted)
    if hard and day not in noted:
        from api.team_store import remember_notice

        remember_notice(principal, directory, "coach_hard_day_missed")
        noted.append(day)
    if noted:
        plan[_NOTED] = list(noted)
        prior[_NOTED] = list(noted)


def _stamp_undo(plan: dict, prior: dict, actuals: dict, today: date) -> None:
    plan[_UNDO] = {
        "on": today.isoformat(),
        "plan": prior,
        "actuals": deepcopy(actuals),
    }


def _commit_adjust(
    principal: Principal,
    directory,
    season: OpenSeason,
    prior: dict,
    prior_actuals: dict,
    today: date,
    day: str,
    hard: bool,
) -> None:
    if not isinstance(season.plan, dict):
        raise ApiError(400, "That day is not in this season.")
    if _tree_scored(season.plan) or _tree_scored(season.actuals):
        raise ApiError(400, "A plan with a score is rejected.")
    _note_hard_once(principal, directory, season.plan, prior, day, hard)
    _stamp_undo(season.plan, prior, prior_actuals, today)
    previous = season.digest
    _refresh_digest(season)
    _save(principal, directory, season, previous)


def _miss_row(session: dict) -> dict:
    from ui.no_watch import missed_session

    row = missed_session(session)
    if not isinstance(row, dict):
        raise ApiError(400, "That workout is not in this plan.")
    if "mark" in row:
        row = {key: value for key, value in row.items() if key != "mark"}
    return row


def commit_missed(principal: Principal, directory, today: date, day: str) -> tuple[OpenSeason, bool, bool | None]:
    """Couldn't finish. No time, no mark, and later weeks stay put.

    A quality day moves once inside its week. The miss is not a mark.
    A repeat tap does not write a second coach note.
    """
    from services.missed import hard_day, move_missed

    season = open_season(principal, directory, today)
    session = _session_on(season.plan, day)
    if session is None:
        raise ApiError(400, "That day is not in this season.")
    row = _miss_row(session)
    # The move rules stay in services.missed. This only asks whether the day is hard.
    missed_hard = hard_day(season.plan, day)
    prior = _copy_plan(season.plan)
    prior_actuals = deepcopy(season.actuals) if isinstance(season.actuals, dict) else {}
    moved = move_missed(_copy_plan(season.plan), day)
    day_key = str(session.get("date") or day)
    existing = season.actuals.get(day_key) if isinstance(season.actuals, dict) else None
    plan_changed = bool(moved.get("changed") and isinstance(moved.get("plan"), dict))
    actual_changed = existing != row
    if not plan_changed and not actual_changed:
        return season, True, None
    if plan_changed:
        season.plan = moved["plan"]
    if actual_changed:
        season.actuals[day_key] = row
    if type(today) is date:
        _commit_adjust(principal, directory, season, prior, prior_actuals, today, day_key, missed_hard)
    else:
        previous = season.digest
        _refresh_digest(season)
        _save(principal, directory, season, previous)
    return season, True, None


def apply_too_hard(principal: Principal, directory, season: OpenSeason, today: date, day: str) -> dict:
    """One tap. The next same-family session steps once, or the plan stays.

    The step is ui.ease. This does not write a mark or a coach note.
    """
    from engines.season import typed_result_dates
    from ui.ease import ease_next

    if type(today) is not date:
        raise ApiError(400, "That day is not in this season.", reason_code="ease_bound")
    if _session_on(season.plan, day) is None:
        raise ApiError(400, "That day is not in this season.", reason_code="ease_bound")
    prior = _copy_plan(season.plan)
    prior_actuals = deepcopy(season.actuals) if isinstance(season.actuals, dict) else {}
    result = ease_next(_copy_plan(season.plan), day, typed_dates=typed_result_dates(season.actuals))
    changed = bool(result.get("changed") and isinstance(result.get("plan"), dict))
    if changed:
        season.plan = result["plan"]
        _commit_adjust(principal, directory, season, prior, prior_actuals, today, day, False)
    return {
        "reason_code": result.get("reason_code") or "ease_bound",
        "changed": changed,
        "season": season,
    }


def apply_move(principal: Principal, directory, season: OpenSeason, today: date, day: str) -> dict:
    """Move a missed quality day once, inside its week. The miss is not a mark."""
    from services.missed import hard_day, move_missed

    if type(today) is not date:
        raise ApiError(400, "That day is not in this season.", reason_code="missed_bound")
    session = _session_on(season.plan, day)
    if session is None:
        raise ApiError(400, "That day is not in this season.", reason_code="missed_bound")
    missed_hard = hard_day(season.plan, day)
    prior = _copy_plan(season.plan)
    prior_actuals = deepcopy(season.actuals) if isinstance(season.actuals, dict) else {}
    moved = move_missed(_copy_plan(season.plan), day)
    changed = bool(moved.get("changed") and isinstance(moved.get("plan"), dict))
    if changed:
        season.plan = moved["plan"]
        row = moved.get("row") if isinstance(moved.get("row"), dict) else _miss_row(session)
        if "mark" in row:
            row = {key: value for key, value in row.items() if key != "mark"}
        season.actuals[str(session.get("date") or day)] = row
        _commit_adjust(principal, directory, season, prior, prior_actuals, today, day, missed_hard)
    return {
        "reason_code": moved.get("reason_code") or "missed_bound",
        "changed": changed,
        "season": season,
    }


def apply_skip(principal: Principal, directory, season: OpenSeason, today: date, day: str) -> dict:
    """Skip this day. No mark is written, and the session stays on its date."""
    from services.missed import hard_day

    if type(today) is not date:
        raise ApiError(400, "That day is not in this season.", reason_code="skip_bound")
    session = _session_on(season.plan, day)
    if session is None:
        raise ApiError(400, "That day is not in this season.", reason_code="skip_bound")
    template = session.get("template_id")
    if not isinstance(template, str) or not template.strip():
        raise ApiError(400, "That workout is not in this plan.", reason_code="skip_bound")
    row = {
        "template_id": template.strip(),
        "missed": True,
        "skipped": True,
        "numbers": [],
        "text": "",
    }
    existing = season.actuals.get(day) if isinstance(season.actuals, dict) else None
    if isinstance(existing, dict) and existing.get("skipped") is True and "mark" not in existing:
        return {"reason_code": "skip_bound", "changed": False, "season": season}
    missed_hard = hard_day(season.plan, day)
    prior = _copy_plan(season.plan)
    prior_actuals = deepcopy(season.actuals) if isinstance(season.actuals, dict) else {}
    season.actuals[day] = row
    _commit_adjust(principal, directory, season, prior, prior_actuals, today, day, missed_hard)
    return {"reason_code": "session_skipped", "changed": True, "season": season}


def apply_undo(principal: Principal, directory, season: OpenSeason, today: date) -> dict:
    """Put the plan and the results back. A later day is refused.

    This does not write a mark or a coach note.
    """
    if type(today) is not date:
        raise ApiError(400, "Undo is only available the same day.", reason_code="undo_refused")
    record = _undo_record(season.plan)
    if record is None or record.get("on") != today.isoformat():
        raise ApiError(400, "Undo is only available the same day.", reason_code="undo_refused")
    restored = record["plan"]
    actuals = record["actuals"]
    if _tree_scored(restored) or _tree_scored(actuals):
        raise ApiError(400, "A plan with a score is rejected.", reason_code="undo_refused")
    season.plan = restored
    season.actuals = deepcopy(actuals)
    previous = season.digest
    _refresh_digest(season)
    _save(principal, directory, season, previous)
    return {"reason_code": "undo_restored", "changed": True, "season": season}


def apply_ease(principal: Principal, directory, season: OpenSeason, day: str) -> dict:
    """One tap. The next same-family session steps once, or the plan stays."""
    from engines.season import typed_result_dates
    from ui.ease import ease_next

    if _session_on(season.plan, day) is None:
        raise ApiError(400, "That day is not in this season.", reason_code="ease_bound")
    result = ease_next(season.plan, day, typed_dates=typed_result_dates(season.actuals))
    if result.get("changed") and isinstance(result.get("plan"), dict):
        previous = season.digest
        season.plan = result["plan"]
        _refresh_digest(season)
        _save(principal, directory, season, previous)
    return {
        "reason_code": result.get("reason_code") or "ease_bound",
        "changed": result.get("changed") is True,
        "season": season,
    }


def commit_done(
    principal: Principal,
    directory,
    today: date,
    day: str,
    outcome_choice: str,
    time_text: str,
    note: object,
    auto_laps_undo: bool | None = None,
) -> tuple[OpenSeason, bool, bool | None]:
    season = open_season(principal, directory, today)
    session = _session_on(season.plan, day)
    if session is None:
        raise ApiError(400, "That day is not in this season.")
    finished = finish_session(session, outcome_choice, time_text)
    if not finished.get("ok") or not isinstance(finished.get("row"), dict):
        raise ApiError(400, str(finished.get("error") or "Enter one time, like 1:12.4, or leave it blank."))
    row = finished["row"]
    previous = season.digest
    changed = False
    if quality_day(session):
        from api.screens import _pace_logs

        prefs = account_prefs(principal, directory)
        targets = day_targets(
            session.get("template_id"),
            goal_seconds(season.inputs[2]),
            goal_mark=season.inputs[2],
            on=session.get("date"),
            current=season.inputs[0],
            start=season.inputs[1],
            goal_date=season.inputs[3],
            logs=_pace_logs(season),
            easy_pace=prefs.get("easy_pace") or "",
            easy_unit=prefs.get("easy_pace_unit") or "mi",
            actuals=season.actuals,
            activities=season.activities,
        )
        outcome = commit_watchless_mark(
            season.plan,
            session,
            row,
            season.actuals,
            season.marks,
            season.bases,
            goal_seconds(season.inputs[2]),
            targets,
            current=season.inputs[0],
            goal_mark=season.inputs[2],
            logs=_pace_logs(season),
            easy_pace=prefs.get("easy_pace") or "",
            easy_unit=prefs.get("easy_pace_unit") or "mi",
        )
        changed = _commit_fields(season, outcome)
    else:
        season.actuals[str(session.get("date"))] = row
        changed = True
    note_saved = None
    if changed:
        if auto_laps_undo is not None:
            saved = season.actuals.get(str(session.get("date"))) if isinstance(season.actuals, dict) else None
            if isinstance(saved, dict):
                saved["auto_laps_undo"] = auto_laps_undo is True
        if _graded_now(season, session):
            _release_week(season, session)
        _refresh_digest(season)
        _save(principal, directory, season, previous)
        if note is not None:
            note_saved = _store_note(principal, directory, season, day, note, False)
    return season, changed, note_saved


def _hosted_rows(principal: Principal, directory) -> list[dict]:
    bundle = load_hosted_season(directory, principal.token)
    plans = bundle.get("plans") if isinstance(bundle, dict) else []
    if not isinstance(plans, list):
        return []
    return [row for row in plans if isinstance(row, dict)]


def _season_row(inputs: tuple, stored: object, date_format: str) -> dict:
    return {"inputs": _input_payload(inputs), "stats": _panel_stats(inputs, stored, date_format)}


def _sort_rows(rows: list[dict]) -> list[dict]:
    """Start date, then goal date, then goal time, then the current time."""

    def key(row: dict) -> tuple:
        inputs = row.get("inputs") if isinstance(row.get("inputs"), dict) else {}
        return (
            str(inputs.get("start_date") or ""),
            str(inputs.get("goal_date") or ""),
            str(inputs.get("goal_time") or ""),
            str(inputs.get("current_time") or ""),
        )

    return sorted(rows, key=key)


def list_seasons(principal: Principal, directory, today: date, date_format: str) -> tuple[list[dict], list[dict]]:
    """Seasons whose goal date is before today, then the rest.

    Every row can be deleted. current is the season Home and Plan open.
    A missing fact stays out of stats.
    """
    try:
        past, opened = _collect_seasons(principal, directory, today, date_format)
    except AccountError as exc:
        if str(exc) == "Accounts could not be read.":
            raise ApiError(500, "This account's seasons could not be read.") from exc
        raise ApiError(401, str(exc)) from exc
    current = active_inputs(principal, directory, today)
    _flag_current(past, current)
    _flag_current(opened, current)
    return _sort_rows(past), _sort_rows(opened)


def _flag_current(rows: list[dict], current: tuple[str, str, str, str] | None) -> None:
    for row in rows:
        inputs = row.get("inputs") if isinstance(row.get("inputs"), dict) else {}
        key = (
            str(inputs.get("current_time") or ""),
            str(inputs.get("start_date") or ""),
            str(inputs.get("goal_time") or ""),
            str(inputs.get("goal_date") or ""),
        )
        row["current"] = current is not None and key == current


def _collect_seasons(principal: Principal, directory, today: date, date_format: str) -> tuple[list[dict], list[dict]]:
    past: list[dict] = []
    opened: list[dict] = []

    def keep(inputs: tuple, stored: object) -> None:
        row = _season_row(inputs, stored, date_format)
        if is_past_season(inputs, today):
            past.append(row)
        else:
            opened.append(row)

    if principal.kind == "hosted":
        for row in _hosted_rows(principal, directory):
            inputs = _inputs_of(row)
            if inputs is None:
                continue
            keep(inputs, summary_record(row))
        return past, opened
    from ui.accounts import read_record, record_keys
    from ui.past_seasons import KEY_PREFIX

    keys = record_keys(principal.accounts_path, principal.email, principal.seal, KEY_PREFIX)
    if not isinstance(keys, list):
        raise ApiError(500, "This account's seasons could not be read.")
    for inputs in season_entries(keys):
        raw = read_record(principal.accounts_path, principal.email, principal.seal, storage_key(inputs))
        stored = None
        if isinstance(raw, str) and raw.strip():
            import json

            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = None
            stored = summary_record(parsed)
        keep(inputs, stored)
    return past, opened


def list_past(principal: Principal, directory, today: date, date_format: str) -> list[dict]:
    past, _opened = list_seasons(principal, directory, today, date_format)
    return past


def delete_past(principal: Principal, directory, today: date, payload: dict, date_format: str) -> dict:
    """Delete one season this athlete owns, including the one they are training on.

    confirm must be true. Another athlete's season is not found.
    """
    inputs = parse_inputs(payload)
    if payload.get("confirm") is not True:
        raise ApiError(400, "Confirm this season before it is deleted.")
    owned = _find_stored(principal, directory, inputs)
    if owned is None:
        raise ApiError(404, "That season is not on this account.")
    training = active_inputs(principal, directory, today) == inputs
    stats = _panel_stats(inputs, owned, date_format)
    try:
        remove_past_season(
            hosted=principal.kind == "hosted",
            directory=directory,
            token=principal.token,
            path=principal.accounts_path,
            email=principal.email,
            secret=principal.seal,
            inputs=inputs,
            today=today,
        )
    except (CloudAuthError, AccountError) as exc:
        raise ApiError(409, str(exc)) from exc
    if principal.kind == "hosted":
        drop_hosted_state(directory, principal.token, inputs)
    else:
        drop_local_state(principal.accounts_path, principal.email, principal.seal, inputs)
    return {"deleted": True, "current": training, "inputs": _input_payload(inputs), "stats": stats}


def _find_stored(principal: Principal, directory, inputs: tuple) -> dict | None:
    if principal.kind == "hosted":
        for row in _hosted_rows(principal, directory):
            if _inputs_of(row) == inputs:
                return summary_record(row)
        return None
    from ui.accounts import read_record

    raw = read_record(principal.accounts_path, principal.email, principal.seal, storage_key(inputs))
    if not isinstance(raw, str) or not raw.strip():
        return None
    import json

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return summary_record(parsed)


def _input_payload(inputs: tuple[str, str, str, str]) -> dict:
    return {
        "current_time": inputs[0],
        "start_date": inputs[1],
        "goal_time": inputs[2],
        "goal_date": inputs[3],
    }


def season_payload(season: OpenSeason, resolved: dict, *, committed: bool | None = None, note_saved: bool | None = None) -> dict:
    from api.prefs import prefs_payload

    prefs = prefs_payload(resolved)
    source = season.base_source
    stored = bool(season.state_stored)
    if not stored and season.bases:
        source = "recomputed"
    body = {
        "inputs": _input_payload(season.inputs),
        "plan": _public_plan(season.plan),
        "marks": {str(week): mark for week, mark in sorted(season.marks.items())},
        "actuals": season.actuals,
        "digest": season.digest,
        "notes": season.notes,
        "today": prefs.pop("today"),
        "prefs": prefs,
        "logging": prefs["logging"],
        "quality_base_weeks": sorted(int(week) for week in season.bases),
        "quality_base_source": source,
        "quality_base_stored": stored,
        "activities": season.activities if isinstance(season.activities, list) else [],
    }
    if committed is not None:
        body["committed"] = committed
    if note_saved is not None:
        body["note_saved"] = note_saved
    # Race splits sit on the season body only when today is a race day.
    text = body.get("today")
    on = None
    if isinstance(text, str) and text:
        try:
            on = date.fromisoformat(text)
        except ValueError:
            on = None
    if on is not None:
        from api.screens import race_day_fields

        body.update(race_day_fields(season, on))
    return body


def viewer(principal: Principal, directory) -> dict:
    """Prefs for this request. Today follows the saved time zone."""
    return account_prefs(principal, directory)
