# race_adjust.py — two weeks after a race. Rules only.

"""At most one template swap in each of the next two non-taper weeks.

The swap uses a template `templates_for_phase_day` already lists. Work
meters do not rise. A race day, a coach lock, a taper week, and a done
session stay as written. Typed splits come from `race_gaps`. No typed
splits leaves the templates alone so the caller can re-anchor from the
800 time. No score, and no mark.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal

from engines.season import (
    ADAPT_LOCKED_DAY,
    LOCK_REASON,
    SMALLER_RACE,
    _HARDER,
    _family_of,
    _ordered,
    check_season,
    copy_session,
    day_is_done,
    smaller_race_meters,
    target_outcome,
    templates_for_phase_day,
    work_meters,
)
from ui.ease import fixed_step
from ui.race_gap import RACE_GAP_AHEAD, RACE_GAP_BEHIND, RACE_GAP_ON_TRACK, race_gaps

# The next two training weeks. A taper week is not one of them.
WEEKS = 2
SWAPPED = "race_adjust_swapped"
TIME_ONLY = "race_adjust_time_only"
HELD = "race_adjust_held"
BOUND = "race_adjust_bound"
REFUSED = "race_adjust_refused"
KEEP = "Keep my plan"
_QUALITY = ("Tuesday", "Thursday")
_RACE = "rr_800_r0_x1"
_SCORE = ("score", "probability", "readiness", "readiness_score", "mark")
_BEHIND = "not_hitting"
_LOCKS = (LOCK_REASON, ADAPT_LOCKED_DAY)


def apply_race_adjustment(
    plan: object,
    race_date: object,
    goal: object,
    splits: object = None,
    actuals: object = None,
    today: object = None,
) -> dict:
    """Swap at most one session in each of the next two non-taper weeks.

    The caller's plan is not edited. The same inputs return the same plan.
    A second call sees `race_adjust_swapped` and does not swap again.
    """
    if not isinstance(plan, dict) or not isinstance(plan.get("sessions"), list):
        return _done(False, REFUSED, plan if isinstance(plan, dict) else {}, [], [])
    if _scored(plan) or _scored(actuals) or _scored(splits):
        return _done(False, REFUSED, plan, [], [])
    day = _iso(race_date)
    if day is None or _on(plan, day) is None:
        return _done(False, REFUSED, plan, [], [])
    kind, family = _split_kind(goal, splits)
    if kind == "refused":
        return _done(False, REFUSED, plan, [], [])
    if kind != "behind":
        code = TIME_ONLY if kind == "time_only" else HELD
        return _done(False, code, plan, [], [])
    race_week = _week_number(_on(plan, day))
    if race_week is None:
        return _done(False, REFUSED, plan, [], [])
    window = _window(plan, race_week)
    if _already(plan, window):
        return _done(False, BOUND, plan, [], window)
    as_of = _iso(today)
    updated = deepcopy(plan)
    updated.pop("race_adjust_undo", None)
    swaps: list[dict] = []
    for week in window:
        for swap in _candidates(updated, week, family, day, as_of, actuals, goal):
            trial = _place(updated, swap, goal)
            if trial is None:
                continue
            try:
                check_season(trial)
            except (ValueError, KeyError, TypeError):
                continue
            updated = trial
            swaps.append(swap)
            break
    if not swaps:
        return _done(False, BOUND, plan, [], window)
    return _done(True, SWAPPED, updated, swaps, window)


def _candidates(plan, week, family, race_day, as_of, actuals, goal) -> list[dict]:
    """Swap options in this week, easiest rung and smallest meter drop first."""
    rows = _week_rows(plan, week)
    if not rows or _taper(rows):
        return []
    ids = [row.get("template_id") for row in rows]
    blocked = _blocked_dates(plan)
    ranked = []
    for session in rows:
        if session.get("day_of_week") not in _QUALITY:
            continue
        if not _open(session, race_day, as_of, actuals, blocked):
            continue
        phase = _phase(session)
        if phase is None or phase == 8:
            continue
        current = session.get("template_id")
        if not isinstance(current, str):
            continue
        try:
            current_m = work_meters(current)
        except ValueError:
            continue
        easier = fixed_step(current)
        menu = templates_for_phase_day(phase, session["day_of_week"])
        for template_id in menu:
            if template_id == current or template_id in ids:
                continue
            # The harder rung stays off. A slow race does not add that step.
            if _HARDER.get(current) == template_id:
                continue
            try:
                meters = work_meters(template_id)
                target_outcome(template_id, goal if isinstance(goal, str) else "")
            except (ValueError, KeyError, TypeError):
                continue
            if meters > current_m:
                continue
            kind = 0 if template_id == easier else 1
            family_rank = 0 if family and _family_of(template_id) == family else 1
            ranked.append(
                (
                    kind,
                    current_m - meters,
                    family_rank,
                    str(session.get("date")),
                    template_id,
                    session,
                    current,
                )
            )
    ranked.sort()
    swaps = []
    for _kind, _drop, _family_rank, day, template_id, _session, current in ranked:
        swaps.append(
            {
                "date": day,
                "week": week,
                "from_template": current,
                "template_id": template_id,
            }
        )
    return swaps


def _place(plan: dict, swap: dict, goal: object) -> dict | None:
    """A new plan with that one session replaced. None when the row will not copy."""
    goal_text = goal if isinstance(goal, str) else ""
    try:
        outcome = target_outcome(swap["template_id"], goal_text)
    except (ValueError, KeyError, TypeError):
        return None
    updated = deepcopy(plan)
    sessions = []
    hit = False
    for item in updated["sessions"]:
        if not isinstance(item, dict) or item.get("date") != swap["date"]:
            sessions.append(item)
            continue
        try:
            row = copy_session(item)
        except (ValueError, KeyError, TypeError):
            return None
        row["template_id"] = swap["template_id"]
        row["target_outcome"] = outcome
        row["reason_codes"] = _ordered(list(row["reason_codes"]) + [SWAPPED])
        sessions.append(row)
        hit = True
    if not hit:
        return None
    updated["sessions"] = sessions
    if _scored(updated):
        return None
    return updated


def _window(plan: dict, race_week: int) -> list[int]:
    """The next non-taper weeks, at most two. The race week stays out."""
    found = []
    seen = []
    for session in _sessions(plan):
        number = session.get("week_number")
        if isinstance(number, bool) or not isinstance(number, int):
            continue
        if number <= race_week or number in seen:
            continue
        seen.append(number)
    for number in seen:
        rows = _week_rows(plan, number)
        if _taper(rows):
            continue
        found.append(number)
        if len(found) == WEEKS:
            break
    return found


def _already(plan: dict, weeks: list[int]) -> bool:
    """True when this window was already swapped once."""
    for week in weeks:
        for session in _week_rows(plan, week):
            codes = session.get("reason_codes")
            if isinstance(codes, list) and SWAPPED in codes:
                return True
    return False


def _open(session, race_day, as_of, actuals, blocked) -> bool:
    """A later quality day that is not locked, raced, or done."""
    day = session.get("date")
    if not isinstance(day, str) or day <= race_day:
        return False
    if as_of is not None and day < as_of:
        return False
    if day in blocked:
        return False
    codes = session.get("reason_codes")
    if isinstance(codes, list) and any(code in codes for code in _LOCKS):
        return False
    if isinstance(codes, list) and (SMALLER_RACE in codes or "taper_volume" in codes):
        return False
    template_id = session.get("template_id")
    if template_id == _RACE or smaller_race_meters(template_id) is not None:
        return False
    row = actuals.get(day) if isinstance(actuals, dict) else None
    if day_is_done(row, template_id):
        return False
    return True


def _blocked_dates(plan: dict) -> set[str]:
    found = set()
    for session in _sessions(plan):
        day = session.get("date")
        template_id = session.get("template_id")
        codes = session.get("reason_codes")
        raced = template_id == _RACE or smaller_race_meters(template_id) is not None
        if isinstance(codes, list) and SMALLER_RACE in codes:
            raced = True
        if raced and isinstance(day, str):
            found.add(day)
    raw = plan.get("races")
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and isinstance(item.get("date"), str):
                found.add(item["date"])
    coach = plan.get("coach_race_dates")
    if isinstance(coach, (list, tuple, set)):
        for item in coach:
            if isinstance(item, str):
                found.add(item)
    return found


def _split_kind(goal: object, splits: object) -> tuple[str, str | None]:
    """time_only, held, behind, or refused. Behind also returns the model family."""
    if not isinstance(goal, str) or not goal.strip():
        return "refused", None
    if splits is None or splits == "" or splits == []:
        return "time_only", None
    try:
        found = race_gaps(goal, splits)
    except (ValueError, TypeError, ArithmeticError):
        return "refused", None
    codes = found.get("reason_codes") if isinstance(found, dict) else None
    if not isinstance(codes, list):
        return "time_only", None
    if "race_gap_typed" not in codes:
        return "time_only", None
    gaps = found.get("gaps")
    if not isinstance(gaps, list) or not gaps:
        return "time_only", None
    behind = []
    for gap in gaps:
        if not isinstance(gap, dict):
            continue
        mark = gap.get("mark")
        gap_codes = gap.get("reason_codes")
        slow = mark == _BEHIND or (isinstance(gap_codes, list) and RACE_GAP_BEHIND in gap_codes)
        if slow:
            behind.append(gap)
        elif mark not in ("on_track", "smashing") and not (
            isinstance(gap_codes, list)
            and (RACE_GAP_ON_TRACK in gap_codes or RACE_GAP_AHEAD in gap_codes)
        ):
            return "refused", None
    if not behind:
        return "held", None
    worst = max(behind, key=_ratio)
    family = worst.get("model_family")
    if not isinstance(family, str):
        family = None
    return "behind", family


def _ratio(gap: dict) -> tuple:
    model = gap.get("model_seconds")
    typed = gap.get("typed_seconds")
    meters = gap.get("meters")
    if not isinstance(meters, int) or isinstance(meters, bool):
        meters = 0
    try:
        ratio = Decimal(typed) / Decimal(model)
    except (ArithmeticError, TypeError, ValueError):
        ratio = Decimal(0)
    return (ratio, meters)


def _taper(rows: list[dict]) -> bool:
    for session in rows:
        if _phase(session) == 8:
            return True
        codes = session.get("reason_codes")
        if isinstance(codes, list) and "taper_volume" in codes:
            return True
    return False


def _phase(session: dict) -> int | None:
    codes = session.get("reason_codes")
    if not isinstance(codes, list):
        return None
    for code in codes:
        if not isinstance(code, str) or not code.startswith("phase_"):
            continue
        rest = code[6:]
        if rest.isdigit():
            phase = int(rest)
            if 1 <= phase <= 8:
                return phase
    return None


def _week_number(session: dict | None) -> int | None:
    if not isinstance(session, dict):
        return None
    number = session.get("week_number")
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        return None
    return number


def _week_rows(plan: dict, week: int) -> list[dict]:
    return [session for session in _sessions(plan) if session.get("week_number") == week]


def _sessions(plan: dict) -> list[dict]:
    raw = plan.get("sessions")
    if not isinstance(raw, list):
        return []
    return [session for session in raw if isinstance(session, dict)]


def _on(plan: dict, day: str) -> dict | None:
    for session in _sessions(plan):
        if session.get("date") == day:
            return session
    return None


def _iso(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        text = value.strip()
        if len(text) >= 10:
            try:
                return date.fromisoformat(text[:10]).isoformat()
            except ValueError:
                return None
    return None


def _scored(value: object) -> bool:
    if isinstance(value, dict):
        if any(key in value for key in _SCORE):
            return True
        return any(_scored(item) for item in value.values())
    if isinstance(value, list):
        return any(_scored(item) for item in value)
    return False


def _done(changed: bool, reason: str, plan: dict, swaps: list[dict], weeks: list[int]) -> dict:
    codes = [reason]
    if changed and SWAPPED not in codes:
        codes.append(SWAPPED)
    return {
        "ok": reason != REFUSED,
        "changed": changed,
        "reason_code": reason,
        "reason_codes": codes,
        "plan": plan,
        "swaps": swaps,
        "weeks": list(weeks),
    }
