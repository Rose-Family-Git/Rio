# pace.py — 800m split targets from the goal and the logs. Rules only.

"""Exact rep times for a prescribed workout.

The formulas are fixed. The same inputs always return the same times.
Nothing here is random, learned, or fetched. This is not a classification,
and it does not store a score.

Today's 800
    When the caller omits pace_in_use_seconds, targets use today's 800
    from engines/progress.py. Week 1 is the start point when phase 7
    opens later. The time then moves by plan week and is the goal on
    the Sunday that opens phase 7. It stays on the goal after that. A
    season with no phase 7, or with phase 7 in week 1, is the goal from
    week 1. A date before that Sunday stays on the start point. If the
    goal date is on or before the start date, today's 800 is the goal
    on every date.

    When the caller passes pace_in_use_seconds, quality families scale
    from that proven 800. Speed and max velocity still use the goal.
    The race-rep floor still multiplies anchor_seconds.

    scheduled_seconds is the older calendar line. Targets do not use it.

Rep basis
    A rep is scaled from rep_basis. Race-pace reps use PROGRESSION:
    the share is the rep length over 800, so a shorter rep is on the
    goal before phase 7. Anaerobic 600 is PROGRESSION_HOLD. It stays
    on today's 800. Speed and max velocity stay on the short-rep goal
    table. That table is not this one.

Pace fractions
    family_fraction(family, s) is seconds relative to an 800 of s seconds.
    A smaller fraction is faster. Threshold and aerobic power are the two
    lines in rio/v0.3/pace.yml: intercept minus per_second times s. Easy
    is the one cutoff, the easy_cutoff, at every s. The other families
    are the constant multipliers. The family is the first piece of the
    frozen template id.

        seconds = meters * (base_800 / 800) * family_fraction(family, base_800)

    Short-rep families use the goal 800 as that base on every date, including
    the first. That is the short-rep goal-pace table. A short race-pace rep
    uses the goal once PROGRESSION says the path has closed. Other reps use
    today's 800. A race rep is never written faster than the race-rep floor
    times the anchor. When the caller does not pass an anchor, the anchor is
    today's 800.

Distances
    A flat id repeats one distance.
    An up, dn, or py id prints the distances list stored on that
    template. The list is the track marks named on the recipe. The
    printer does not fill the gap with an even split. An id that is
    not on the menu still steps evenly from the first meter to the last.

Broken 800s
    an_400_r45_x4 and an_400_r45_x6 stay those ids. Each prints sets of
    (400 + 400), with the 45 s piece rest from the id and a 3 min set
    rest that is not in the id. Each piece uses the race family. The
    block includes the set rests. The reason code is pace_broken_800_race.

Rounding
    Each rep is rounded to a tenth of a second, half up, after the raw
    seconds are rounded to six decimals. The block time uses those tenths,
    plus the rest between reps. A broken 800 also adds the set rest
    between sets. Rest after the last piece is not included.

Tolerance
    Each rep has a window of the tolerance share of its time, and at
    least the tolerance floor from rio/v0.3/pace.yml.

Logged results
    A log is a race or a workout result: the day, the seconds that were
    run, and either an explicit target or the template that was prescribed.
    Quality families do not read those logs. Their times use the progress
    basis only: pace_in_use_seconds when the caller passes it, else today's
    800. The quality factor stays 1.
    project_800 and a continuous aer clock still read the logs.
    A log changes dates after it. It does not change its own day.
    The error is (actual - target) / target. Faster than the target is a
    negative error and tightens later targets. Slower eases them.
    Each ISO week can move the factor by at most the weekly log share
    in rio/v0.3/pace.yml.
    A larger error is cut to the room left in that week, so one result
    cannot jump the times. The factor starts at 1. Later targets use

        effective_800 = today_800 * factor

    With no logs the factor stays 1, which is on track.
    A factor below 1 is ahead. A factor above 1 is behind.
After the goal date the schedule stays on the goal, and logs still
correct the projected 800 under the same weekly cap.

Pace display
    A continuous easy, aerobic, or long run is shown as pace, never as a
    total clock time. One mile is 1609.344 meters. The same distance and
    time always format the same way. Rep workouts keep the per-rep target.

Athlete easy pace
    When an easy pace is supplied, a continuous aer run uses that pace
    for its target. The line is the pace they entered, such as
    7:25 per mile, not a finish time and not the aerobic fraction.
    Quality families ignore it and keep their fractions. A call that
    does not supply an easy pace still uses the aer fraction. That
    fraction is not the athlete's pace.

Reference 800
    reference_800(athlete, on) is the 800 the shared bands multiply.
    It is the fastest rio-owned time trial in the anchor window, else
    the Profile mark. A Strava-derived time, a typed rep, and an
    uncommitted race are not proof. A committed 800 can move the anchor
    by at most 1% in a week. The goal time is not a mark. A support
    session does not supply the anchor.

Race splits
    RACE_SPLIT_SHARE is 0.229, 0.483, and 0.742. Those are the
    cumulative shares of the race time at 200 m, 400 m, and 600 m.
    The finish is the whole time. race_splits rounds each share to a
    tenth, half up. A goal is that 800. A smaller race with no goal
    uses today's 800. The call is the 400 and the second 400.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from engines.pace_config import get_pace_config
from engines.time_parse import require_800

_PACE = get_pace_config()
_FAMILY_ORDER = ("mv", "spd", "rr", "se", "an", "ap", "thr", "aer")

# One week of logs may shift targets by at most the weekly log share.
WEEKLY_CAP = _PACE.weekly_log_cap
# The tolerance window, and never tighter than the floor on a short rep.
TOLERANCE_SHARE = _PACE.tolerance_share
TOLERANCE_FLOOR = _PACE.tolerance_floor_s
PACE_ONTOLOGY_VERSION = _PACE.ontology_version

# Statute mile. Pace conversion uses this exact length.
METERS_PER_MILE = Decimal("1609.344")
METERS_PER_KM = Decimal(1000)
PACE_MILE = "mi"
PACE_KM = "km"
# Easy, aerobic, and long runs are one effort. Other families are reps.
CONTINUOUS_FAMILIES = frozenset({"aer"})
SPEED_FAMILIES = frozenset({"spd", "mv"})

# Closed list for the pace decision on one workout. A code outside it is a bug.
_PACE_REASONS = (
    "pace_short_rep_goal",
    "pace_race_goal_early",
    "pace_progress_today_800",
    "pace_line_aerobic_power",
    "pace_line_threshold",
    "pace_easy_cutoff_1_55",
    "pace_race_rep_floor_0_90",
    "pace_broken_800_race",
)
# Race-day splits. A code outside this list is a bug.
RACE_SPLIT_GOAL = "pace_race_split_goal"
RACE_SPLIT_TODAY = "pace_race_split_today_800"
_RACE_SPLIT_REASONS = (RACE_SPLIT_GOAL, RACE_SPLIT_TODAY)
_RACE_SPLIT_MARKS = (200, 400, 600, 800)
# Cumulative shares of the race time at 200 m, 400 m, and 600 m.
# The finish is the whole time. 0.229 / 0.483 / 0.742.
RACE_SPLIT_SHARE = (
    Decimal("0.229"),
    Decimal("0.483"),
    Decimal("0.742"),
)
_RACE_BANNED = frozenset({"score", "probability", "readiness", "readiness_score"})
# Broken 800s. The id keeps the piece and the short rest. The set rest
# is three minutes and is not part of the id.
BROKEN_800_IDS = frozenset({"an_400_r45_x4", "an_400_r45_x6"})
BROKEN_800_SET_REST = 180
BROKEN_800_REASON = "pace_broken_800_race"
_LINE_FAMILY = {"ap": "aerobic_power", "thr": "threshold"}

STATUS_ON_TRACK = "on track"
STATUS_AHEAD = "ahead"
STATUS_BEHIND = "behind"

_EASY = re.compile(r"^(\d{1,2}):([0-5]\d)$")
_EASY_TRAIL = re.compile(r"^\d{1,2}:[0-5]\d\.0+$")
_ID = re.compile(
    r"^(?P<family>[a-z]+)_(?:(?P<shape>py|up|dn)_)?(?P<start>\d+)"
    r"(?:to(?P<end>\d+))?_r(?P<rest>\d+)_x(?P<reps>\d+)$"
)
_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SIX = Decimal("0.000001")
_TENTH = Decimal("0.1")
_METERS = Decimal(800)

# Race-pace reps. The share of the path from week 1 to phase 7 at which
# the rep is on the goal. The share is the length over 800, so a shorter
# rep reaches the goal sooner. 800 follows today's 800 until phase 7.
PROGRESSION = (
    (150, Decimal(150) / _METERS),
    (200, Decimal(200) / _METERS),
    (300, Decimal(300) / _METERS),
    (400, Decimal(400) / _METERS),
    (800, Decimal(800) / _METERS),
)
# Decided. Anaerobic 600 stays on today's 800. It does not use 600/800.
PROGRESSION_HOLD = frozenset({("an", 600)})
_PROGRESSION_SHARE = {meters: share for meters, share in PROGRESSION}


@dataclass(frozen=True)
class PaceLog:
    """One logged race or workout. Dates after this log use the correction.

    actual_seconds is the time that was run. For a single race it is the
    race time. For a rep workout it is the average rep time.
    target_seconds, when set, is the target those seconds are compared with.
    Otherwise template_id is prescribed and the target is computed.
    """

    on: date
    actual_seconds: float
    template_id: str = ""
    target_seconds: float | Decimal | None = None


def family_fraction(family: str, s: Decimal | int | float) -> Decimal:
    """Fraction of an 800 of `s` seconds. A smaller fraction is faster.

    Threshold and aerobic power follow the two lines. Easy is the one
    cutoff at every `s`. The other families are the constant multipliers.
    """
    if not isinstance(family, str) or not family:
        raise ValueError("pace family is not in the table")
    pace = get_pace_config()
    seconds = s if isinstance(s, Decimal) else Decimal(str(s))
    if family == "aer":
        return pace.easy_cutoff
    line = _LINE_FAMILY.get(family)
    if line is not None:
        formula = pace.lines[line]
        fraction = formula["intercept"] - formula["per_second"] * seconds
        if fraction <= 0:
            raise ValueError("pace fraction is not positive")
        return fraction
    if family not in pace.multipliers:
        raise ValueError("pace family is not in the table")
    return pace.multipliers[family]


def _family_table() -> dict[str, Decimal]:
    """One fraction per family, for an order check. Lines use the fast edge."""
    pace = get_pace_config()
    sample = Decimal(pace.plausible_min)
    return {key: family_fraction(key, sample) for key in _FAMILY_ORDER}


# Samples at the fast edge of the plausible range. Prescription uses family_fraction.
FAMILY_FRACTION = _family_table()


def parse_mark(mark: object) -> Decimal:
    """Seconds in an 800 time such as 1:55.0 or 2:02.9.

    The shared parser reads the text. `1:75` is not a mark. An 800 outside
    the pace file's range raises the plain range sentence.
    """
    return require_800(mark, invalid_message="800 time is not a mark").total


# Same proof rule as engines/progress.py. A time trial counts. An
# uncommitted race does not. A committed 800 can move the anchor by at
# most the 1% weekly log share. A typed rep does not. A Strava row does not.
_RIO_SOURCES = frozenset({"rio", "runner_confirmed"})
_STRAVA_SOURCES = frozenset({"strava", "strava_derived"})
_ANCHOR_RIO = "pace_anchor_rio_800"
_ANCHOR_PROFILE = "pace_anchor_profile_mark"
_STRAVA_EXCLUDED = "pace_strava_excluded"
_TYPED_EXCLUDED = "progress_typed_rep_excluded"
_RACE_EXCLUDED = "progress_race_reanchor_off"


def reference_800(athlete: object, on: object) -> dict:
    """The 800 the shared bands multiply on this date.

    The fastest rio-owned time trial in the anchor window, else the Profile
    mark. The window is that day and the days before it in rio/v0.3/pace.yml.
    A Strava-derived time, a typed rep, and an uncommitted race are not
    proof. A committed 800 can make that anchor at most 1% faster in each
    ISO week that has one. A longer run is not an 800. A support session
    does not supply an anchor. The goal time is not read.

    The same athlete and date always return the same seconds. The result
    carries the reason codes for the choice. It does not carry a score.
    """
    config = get_pace_config()
    day = _as_date(on)
    window = config.anchor["window_days"]
    if isinstance(window, bool) or not isinstance(window, int) or window < 1:
        raise ValueError("anchor window is empty")
    first = day.fromordinal(day.toordinal() - (window - 1))
    qualifying: list[tuple[Decimal, date]] = []
    strava: list[Decimal] = []
    typed: list[Decimal] = []
    races: list[Decimal] = []
    committed: list[tuple[date, Decimal]] = []
    for effort in _reference_efforts(athlete):
        if effort["on"] < first or effort["on"] > day:
            continue
        if effort["support"] or not _is_reference_800(effort["distance_m"]):
            continue
        if effort["proof"]:
            qualifying.append((effort["seconds"], effort["on"]))
        elif effort["committed"]:
            committed.append((effort["on"], effort["seconds"]))
        elif effort["strava"]:
            strava.append(effort["seconds"])
        elif effort["typed_rep"]:
            typed.append(effort["seconds"])
        elif effort["race"]:
            races.append(effort["seconds"])
    if qualifying:
        seconds, effort_on = min(
            qualifying, key=lambda item: (item[0], -item[1].toordinal())
        )
        codes = [_ANCHOR_RIO]
    else:
        seconds = _profile_mark_seconds(athlete)
        effort_on = None
        codes = [_ANCHOR_PROFILE]
    if committed:
        from engines.progress import cap_race_anchor

        capped, proof_on, was_capped = cap_race_anchor(seconds, committed)
        if proof_on is not None and capped < seconds:
            seconds = capped
            effort_on = proof_on
            codes = [_ANCHOR_RIO]
        if was_capped:
            codes.append("race_anchor_1pct")
    if any(faster < seconds for faster in strava):
        codes.append(_STRAVA_EXCLUDED)
    if any(faster < seconds for faster in typed):
        codes.append(_TYPED_EXCLUDED)
    if any(faster < seconds for faster in races):
        codes.append(_RACE_EXCLUDED)
    return {
        "seconds": seconds,
        "effort_on": effort_on,
        "reason_codes": codes,
        "ontology_version": config.ontology_version,
    }


def _reference_efforts(athlete: object) -> list[dict]:
    raw = _athlete_field(athlete, "efforts", "marks")
    if raw is None:
        return []
    if isinstance(raw, (str, bytes)) or not isinstance(raw, (list, tuple)):
        raise ValueError("efforts are not a list")
    rows: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("effort is not a record")
        when = _effort_day(item)
        seconds = _effort_seconds(item)
        if when is None or seconds is None:
            continue
        kind, source = _effort_kind_source(item)
        rows.append(
            {
                "on": when,
                "seconds": seconds,
                "distance_m": _effort_distance(item),
                "proof": _effort_is_proof(kind, source),
                "strava": _effort_is_strava(kind, source),
                "typed_rep": kind == "typed_rep" and source in _RIO_SOURCES,
                "race": kind == "race" and source in _RIO_SOURCES,
                "committed": item.get("committed") is True and kind == "race" and source in _RIO_SOURCES,
                "support": _effort_is_support(item, kind),
            }
        )
    return rows


def _profile_mark_seconds(athlete: object) -> Decimal:
    """The Profile mark. The goal time is not this number."""
    raw = _athlete_field(athlete, "profile_mark", "current_mark", "current_800")
    if isinstance(raw, str):
        return parse_mark(raw)
    number = _decimal(raw)
    if number is None or number <= 0 or not get_pace_config().plausible(number):
        raise ValueError("reference 800 is missing")
    return number


def _athlete_field(athlete: object, *names: str):
    if athlete is None or isinstance(athlete, (str, bytes, int, float, Decimal, list, tuple)):
        raise ValueError("reference 800 is missing")
    for name in names:
        if isinstance(athlete, dict):
            if name in athlete:
                return athlete[name]
            continue
        if hasattr(athlete, name):
            return getattr(athlete, name)
    return None


def _effort_day(item: dict) -> date | None:
    for key in ("on", "date"):
        if key not in item:
            continue
        try:
            return _as_date(item[key])
        except ValueError:
            return None
    return None


def _effort_seconds(item: dict) -> Decimal | None:
    for key in ("seconds", "mark", "time"):
        if key not in item:
            continue
        raw = item[key]
        if isinstance(raw, str):
            try:
                return parse_mark(raw.strip())
            except ValueError:
                return None
        number = _decimal(raw)
        if number is None or number <= 0 or not get_pace_config().plausible(number):
            return None
        return number
    return None


def _effort_distance(item: dict) -> Decimal | None:
    for key in ("distance_m", "distance", "meters"):
        if key not in item:
            continue
        return _decimal(item[key])
    return Decimal(800)


def _is_reference_800(distance: Decimal | None) -> bool:
    if distance is None:
        return False
    return abs(distance - Decimal(800)) <= Decimal(1) / Decimal(100)


def _token(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip().lower().replace("-", "_").replace(" ", "_")


def _effort_kind_source(item: dict) -> tuple[str, str]:
    """kind and source, with a confirmed Strava row read as a rio time trial."""
    kind = _token(item.get("kind"))
    source = _token(item.get("source"))
    if source in {"rio_record", "manual", "activity_manual_run"}:
        source = "rio"
    if source in {"confirmed"}:
        source = "runner_confirmed"
    if item.get("confirmed") is True and source in _STRAVA_SOURCES | {""}:
        source = "runner_confirmed"
        if kind in _STRAVA_SOURCES | {""}:
            kind = "time_trial"
    return kind, source


def _effort_is_proof(kind: str, source: str) -> bool:
    return kind == "time_trial" and source in _RIO_SOURCES


def _effort_is_strava(kind: str, source: str) -> bool:
    if _effort_is_proof(kind, source):
        return False
    return source in _STRAVA_SOURCES or kind in _STRAVA_SOURCES


def _effort_is_support(item: dict, kind: str) -> bool:
    if item.get("support") is True or kind == "support":
        return True
    domain = item.get("domain")
    return isinstance(domain, str) and domain.strip().lower() == "support"


def scheduled_seconds(
    current: Decimal,
    goal: Decimal,
    start: date,
    goal_day: date,
    on: date,
) -> Decimal:
    """The 800 the calendar calls for on this date, before any log.

    Targets use today_800. This line stays so a check can see the difference.
    """
    span = (goal_day - start).days
    if span <= 0 or on >= goal_day:
        return goal
    if on <= start:
        return current
    elapsed = Decimal((on - start).days)
    return current + (goal - current) * (elapsed / Decimal(span))


def today_800(current_mark, goal_mark, start, goal_date, on) -> Decimal:
    """The 800 targets use on this date, before a log correction.

    Week 1 is the start point when phase 7 opens later. The goal is in
    force from the first week of phase 7. A goal on or before the start
    is the goal on every date.
    """
    current = current_mark if isinstance(current_mark, Decimal) else parse_mark(current_mark)
    goal = goal_mark if isinstance(goal_mark, Decimal) else parse_mark(goal_mark)
    start_day = _as_date(start)
    goal_day = _as_date(goal_date)
    day = _as_date(on)
    if goal_day <= start_day:
        return goal
    from engines.progress import today_800 as path_800

    return path_800(current, goal, start_day, goal_day, day)


def rep_basis(
    family: str,
    meters: int,
    *,
    start_seconds: Decimal,
    goal_seconds: Decimal,
    today_seconds: Decimal,
) -> Decimal:
    """The 800 this rep is scaled from.

    Race-pace reps follow PROGRESSION. A shorter rep is on the goal
    before phase 7. Anaerobic 600, and every family that is not race
    pace, stay on today's 800. Speed and max velocity do not call this.
    """
    share = _progression_share(family, meters)
    if share is None or share >= 1:
        return today_seconds
    if share <= 0:
        return goal_seconds
    span = start_seconds - goal_seconds
    if span == 0:
        return goal_seconds
    along = (start_seconds - today_seconds) / span
    if along >= share:
        return goal_seconds
    return start_seconds + (goal_seconds - start_seconds) * (along / share)


def correction_factor(
    current: Decimal,
    goal: Decimal,
    start: date,
    goal_day: date,
    on: date,
    logs: list[PaceLog] | tuple[PaceLog, ...] | None,
    easy_pace: object = None,
    easy_unit: object = None,
) -> Decimal:
    """Share applied to the projected 800. 1 means the logs have not moved it.

    Quality workout times do not use this share. Only logs dated before
    `on` count. Each ISO week spends at most WEEKLY_CAP.
    A saved easy pace is the target for a continuous aer log. Other families
    stay on their fractions.
    """
    factor = Decimal(1)
    spent: dict[tuple[int, int], Decimal] = {}
    ordered = _ordered_logs(logs)
    for entry in ordered:
        if entry.on >= on:
            continue
        target = _log_target(
            entry,
            current,
            goal,
            start,
            goal_day,
            factor,
            easy_pace=easy_pace,
            easy_unit=easy_unit,
        )
        if target is None or target <= 0:
            continue
        actual = _decimal(entry.actual_seconds)
        if actual is None or actual <= 0:
            continue
        error = (actual - target) / target
        week = entry.on.isocalendar()[:2]
        used = spent.get(week, Decimal(0))
        room = WEEKLY_CAP - used
        if room < 0:
            room = Decimal(0)
        applied = error
        if applied > room:
            applied = room
        if applied < -room:
            applied = -room
        factor = factor * (Decimal(1) + applied)
        spent[week] = used + abs(applied)
    return factor


def status_for(factor: Decimal) -> str:
    """ahead when logs have tightened the 800, behind when they have eased it."""
    if factor < 1:
        return STATUS_AHEAD
    if factor > 1:
        return STATUS_BEHIND
    return STATUS_ON_TRACK


def workout_times(
    template_id: object,
    *,
    current_mark: object,
    goal_mark: object,
    start: date,
    goal_date: date,
    on: date,
    logs: list[PaceLog] | tuple[PaceLog, ...] | None = None,
    easy_pace: object = None,
    easy_unit: object = None,
    anchor_seconds: object = None,
    ease: object = None,
    pace_in_use_seconds: object = None,
) -> dict | None:
    """The line, the tolerance, and the block for one prescribed workout.

    None when the id is not a frozen rep recipe. The dict is plain numbers
    and strings so a page can print it without another rule.

    easy_pace, when it is a pace such as 7:25, replaces the aer fraction
    for a continuous easy or long run. The line is that pace. Quality
    families keep their fractions. An empty pace marks that continuous
    run unset so the aer fraction is not presented as the athlete's pace.

    pace_in_use_seconds, when passed, is the 800 quality families scale
    from. Omitted, that basis stays today's 800 so fixtures keep the
    calendar path. Speed and max velocity still use the goal 800.
    Quality families ignore logs. Their factor stays 1. A continuous
    aer clock still reads the logs when no easy pace is saved.

    anchor_seconds is the anchor the race-rep floor multiplies. Omitted,
    that anchor is the 800 the rep is scaled from.

    ease, when true, clocks the fixed easier step of this template.
    A reason list that already names that step clocks this template and
    keeps the step, so a stored ease is not applied twice.
    """
    clock_id = template_id
    ease_read = False
    if ease not in (None, False):
        from ui.ease import read_ease

        clock_id, ease_read = read_ease(template_id, ease)
    parsed = _parse_id(clock_id)
    if parsed is None:
        return None
    current = parse_mark(current_mark)
    goal = parse_mark(goal_mark)
    start_day = _as_date(start)
    goal_day = _as_date(goal_date)
    day = _as_date(on)
    family, shape, first, last, rest, reps = parsed
    token = clock_id.strip()
    # Quality paces stay on the progress basis. Logs do not move them.
    if family in CONTINUOUS_FAMILIES:
        factor = correction_factor(
            current,
            goal,
            start_day,
            goal_day,
            day,
            logs,
            easy_pace=easy_pace,
            easy_unit=easy_unit,
        )
    else:
        factor = Decimal(1)
    scheduled = today_800(current, goal, start_day, goal_day, day)
    basis = scheduled if pace_in_use_seconds is None else _as_pace_in_use(pace_in_use_seconds)
    if pace_in_use_seconds is not None:
        scheduled = basis
    effective = basis * factor
    anchor = None if anchor_seconds is None else _as_anchor(anchor_seconds, basis)
    grouped = broken_800(token)
    pace_family = grouped["pace_family"] if grouped else family
    distances = _distances(shape, first, last, reps, token)
    rate = _easy_rate(family, shape, reps, easy_pace, easy_unit)
    unset = (
        easy_pace is not None
        and family in CONTINUOUS_FAMILIES
        and shape == ""
        and reps == 1
        and rate is None
    )
    span = _easy_span(easy_unit)
    rows, pace_codes, fraction_base = _target_rows(
        family=pace_family,
        distances=distances,
        start_seconds=current,
        goal_seconds=goal,
        today_seconds=basis,
        factor=factor,
        anchor=anchor,
        rate=rate,
        span=span,
    )
    if grouped:
        pace_codes = _broken_codes(pace_codes)
        block = _broken_block(rows, rest, grouped["set_rest"])
        line = _broken_line(rows, grouped["sets"], rest, grouped["set_rest"])
    else:
        block = _block(rows, rest)
        line = _line(rows, rest)
    result = {
        "line": line,
        "tolerance": _tolerance_text(rows),
        "block": _clock(block),
        "block_seconds": block,
        "rest_seconds": rest,
        "reps": rows,
        "scheduled_seconds": scheduled,
        "effective_seconds": effective,
        "factor": factor,
        "status": status_for(factor),
        "reason_codes": list(pace_codes),
        "ontology_version": PACE_ONTOLOGY_VERSION,
    }
    if grouped:
        result["set_rest_seconds"] = grouped["set_rest"]
    if rate is None and fraction_base is not None:
        result["fraction"] = family_fraction(pace_family, fraction_base)
    if rate is not None:
        phrase = easy_pace_phrase(easy_pace, easy_unit)
        result["easy_pace"] = phrase
        result["line"] = phrase
    elif unset:
        result["easy_unset"] = True
        result["line"] = ""
    if ease_read:
        result["reason_codes"] = list(result["reason_codes"]) + ["eased_one_step"]
    return result


def project_800(
    *,
    current_mark: object,
    goal_mark: object,
    start: date,
    goal_date: date,
    on: date,
    logs: list[PaceLog] | tuple[PaceLog, ...] | None = None,
    easy_pace: object = None,
    easy_unit: object = None,
) -> dict:
    """Today's 800, the log-corrected 800, and on track / ahead / behind."""
    current = parse_mark(current_mark)
    goal = parse_mark(goal_mark)
    start_day = _as_date(start)
    goal_day = _as_date(goal_date)
    day = _as_date(on)
    factor = correction_factor(
        current,
        goal,
        start_day,
        goal_day,
        day,
        logs,
        easy_pace=easy_pace,
        easy_unit=easy_unit,
    )
    scheduled = today_800(current, goal, start_day, goal_day, day)
    return {
        "scheduled_seconds": scheduled,
        "effective_seconds": scheduled * factor,
        "factor": factor,
        "status": status_for(factor),
    }


def race_splits(
    goal_mark: object = None,
    *,
    meters: int = 800,
    today_seconds: object = None,
    current_mark: object = None,
    season_goal: object = None,
    start: object = None,
    goal_date: object = None,
    on: object = None,
) -> dict:
    """Cumulative 200 / 400 / 600 / finish, and the go-out call.

    A goal is the 800 the shares multiply. A smaller race, under 800 m,
    with no goal uses today's 800. The same inputs always return the
    same clocks. This does not store a score.
    """
    distance = _race_meters(meters)
    if _goal_given(goal_mark):
        base = parse_mark(goal_mark)
        reason = RACE_SPLIT_GOAL
    elif distance < 800:
        base = _today_basis(
            today_seconds,
            current_mark=current_mark,
            season_goal=season_goal,
            start=start,
            goal_date=goal_date,
            on=on,
        )
        reason = RACE_SPLIT_TODAY
    else:
        raise ValueError("race goal is missing")
    if reason not in _RACE_SPLIT_REASONS:
        raise ValueError("race split reason is not in the list")
    seconds = _race_split_seconds(base)
    clocks = [_race_clock(item) for item in seconds]
    go_out = seconds[1]
    close = seconds[-1] - go_out
    result = {
        "split_meters": list(_RACE_SPLIT_MARKS),
        "seconds": list(seconds),
        "clocks": clocks,
        "line": " / ".join(clocks),
        "go_out_seconds": go_out,
        "close_seconds": close,
        "call": f"Go out in {_seconds_text(go_out)}, close in {_seconds_text(close)}.",
        "basis_seconds": base,
        "race_meters": distance,
        "reason_codes": [reason],
        "ontology_version": PACE_ONTOLOGY_VERSION,
    }
    _reject_race(result)
    return result


def _goal_given(goal_mark: object) -> bool:
    if goal_mark is None:
        return False
    if isinstance(goal_mark, str) and not goal_mark.strip():
        return False
    return True


def _race_meters(meters: object) -> int:
    if isinstance(meters, bool) or not isinstance(meters, int):
        raise ValueError("race distance is not a length")
    if meters <= 0 or meters > 800:
        raise ValueError("race distance is not a length")
    return meters


def _today_basis(
    today_seconds: object,
    *,
    current_mark: object,
    season_goal: object,
    start: object,
    goal_date: object,
    on: object,
) -> Decimal:
    """Today's 800. A passed time has to match the season when both are set."""
    supplied = (current_mark, season_goal, start, goal_date, on)
    computed = None
    if any(item is not None for item in supplied):
        if any(item is None for item in supplied):
            raise ValueError("today's 800 needs the season")
        computed = today_800(current_mark, season_goal, start, goal_date, on)
    direct = None if today_seconds is None else _as_800_seconds(today_seconds)
    if computed is not None and direct is not None and computed != direct:
        raise ValueError("today's 800 does not match")
    if computed is not None:
        return computed
    if direct is not None:
        return direct
    raise ValueError("today's 800 is missing")


def _as_800_seconds(value: object) -> Decimal:
    if isinstance(value, str):
        return parse_mark(value)
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError("today's 800 is not a mark")
    number = Decimal(str(value))
    if not number.is_finite() or not get_pace_config().plausible(number):
        raise ValueError("today's 800 is not a mark")
    return number


def _race_split_seconds(base: Decimal) -> tuple[Decimal, ...]:
    if len(RACE_SPLIT_SHARE) != 3:
        raise ValueError("race split shares are not the three marks")
    seconds = [_tenths(base * share) for share in RACE_SPLIT_SHARE]
    seconds.append(_tenths(base))
    previous = Decimal(0)
    for item in seconds:
        if item <= previous:
            raise ValueError("race splits are not in order")
        previous = item
    return tuple(seconds)


def _race_clock(seconds: Decimal) -> str:
    """A tenth under a minute. A clock from a minute up, still to a tenth."""
    if seconds < 60:
        return _seconds_text(seconds)
    return _clock(seconds)


def _reject_race(result: dict) -> None:
    for key in result:
        if key in _RACE_BANNED:
            raise ValueError(f"{key} is not a race split field")


def pace_unit(value: object) -> str:
    """mi or km. Anything else is per mile."""
    if isinstance(value, str):
        text = value.strip().lower().replace("_", " ")
        if text in ("km", "per km", "kilometer", "kilometre", "/km", "per kilometer"):
            return PACE_KM
    return PACE_MILE


def parse_easy_pace(value: object) -> Decimal | None:
    """Seconds in an easy pace such as 7:25. None when it is not one.

    Minutes and seconds. A trailing .0 is ignored. Faster than 1:00 or
    slower than 30:00 is not a pace this screen stores.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if _EASY_TRAIL.fullmatch(text):
        text = text.split(".", 1)[0]
    found = _EASY.fullmatch(text)
    if found is None:
        return None
    minutes = int(found.group(1))
    seconds = int(found.group(2))
    total = minutes * 60 + seconds
    if total < 60 or total > 30 * 60:
        return None
    return Decimal(total)


def canonical_easy_pace(value: object) -> str | None:
    """7:25, or None when parse_easy_pace would refuse it."""
    seconds = parse_easy_pace(value)
    if seconds is None:
        return None
    total = int(seconds)
    return f"{total // 60}:{total % 60:02d}"


def easy_pace_phrase(pace: object, unit: object = PACE_MILE) -> str:
    """7:25 per mile, or 4:36 per kilometer. Blank when the pace is not saved."""
    text = canonical_easy_pace(pace)
    if text is None:
        return ""
    label = "per mile" if pace_unit(unit) == PACE_MILE else "per kilometer"
    return f"{text} {label}"


def workout_recipe(template_id: object) -> dict | None:
    """Distances, rest, and whether this id is one continuous run.

    None when the id is not a frozen rep recipe. The same id always
    returns the same recipe.
    """
    parsed = _parse_id(template_id)
    if parsed is None:
        return None
    family, shape, first, last, rest, reps = parsed
    token = template_id.strip() if isinstance(template_id, str) else ""
    distances = _distances(shape, first, last, reps, token)
    continuous = family in CONTINUOUS_FAMILIES and shape == "" and reps == 1
    return {
        "family": family,
        "shape": shape,
        "rest_seconds": rest,
        "reps": reps,
        "distances": distances,
        "continuous": continuous,
        "speed": family in SPEED_FAMILIES,
        "template_id": template_id.strip() if isinstance(template_id, str) else "",
    }


def pace_seconds(meters: object, seconds: object, unit: object = PACE_MILE) -> Decimal | None:
    """Seconds per mile or per kilometer. None when the effort is unusable.

    Per mile multiplies by 1609.344 / meters. The division is exact Decimal.
    """
    distance = _decimal(meters)
    elapsed = _decimal(seconds)
    if distance is None or elapsed is None or distance <= 0 or elapsed <= 0:
        return None
    span = METERS_PER_MILE if pace_unit(unit) == PACE_MILE else METERS_PER_KM
    return elapsed * span / distance


def format_pace(meters: object, seconds: object, unit: object = PACE_MILE) -> str:
    """A pace such as 6:34 /mi. Blank when the effort is unusable.

    Rounded to the nearest second, half up.
    """
    found = pace_seconds(meters, seconds, unit)
    if found is None:
        return ""
    return _pace_clock(found, pace_unit(unit))


def effort_pace(run: object, unit: object = PACE_MILE) -> str:
    """Pace for one logged run. Blank when the run has no distance and time."""
    if not isinstance(run, dict):
        return ""
    meters, seconds = _effort(run)
    if meters is None or seconds is None:
        return ""
    return format_pace(meters, seconds, unit)


def format_span(meters: object, unit: object = PACE_MILE) -> str:
    """A distance in the pace unit, to one tenth. 0 stays 0.0."""
    amount = _decimal(meters)
    chosen = pace_unit(unit)
    if amount is None or amount < 0:
        amount = Decimal(0)
    span = METERS_PER_MILE if chosen == PACE_MILE else METERS_PER_KM
    shown = (amount / span).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{shown} {chosen}"


def rep_time_text(seconds: object) -> str:
    """A rep time to a tenth of a second, or a clock when it is a minute or more."""
    number = _decimal(seconds)
    if number is None or number <= 0:
        return ""
    return _rep_time_text(_tenths(number))


def display_workout(bundle: dict | None, run: object, unit: object = PACE_MILE) -> dict:
    """Planned and actual lines for one run.

    A continuous run is pace in the chosen unit. A rep workout keeps the
    per-rep target and the rest. Actual rep times come from the laps when
    those laps are the prescribed reps. The same inputs always match.
    """
    chosen = pace_unit(unit)
    template = ""
    if isinstance(run, dict):
        template = str(run.get("template_id") or "")
    recipe = workout_recipe(template)
    continuous = bool(recipe and recipe["continuous"])
    speed = bool(recipe and recipe["speed"])
    if isinstance(bundle, dict) and bundle.get("reps") and continuous:
        return _continuous_display(bundle, run if isinstance(run, dict) else {}, chosen)
    if isinstance(bundle, dict) and bundle.get("reps"):
        return _rep_display(bundle, run if isinstance(run, dict) else {}, speed)
    actual = format_pace(*_effort(run if isinstance(run, dict) else {}), chosen)
    detail = f"Actual {actual}" if actual else "Actual —"
    return {
        "planned": "—",
        "actual": actual or "—",
        "detail": detail,
        "laps": [],
        "continuous": False,
        "speed": False,
    }


def _continuous_display(bundle: dict, run: dict, unit: str) -> dict:
    meters, seconds = _effort(run)
    actual = format_pace(meters, seconds, unit) if meters is not None else ""
    if bundle.get("easy_unset") is True:
        detail = "Set your easy pace before this run."
        if actual:
            detail = f"{detail} Actual {actual}"
        return {
            "planned": "Set your easy pace",
            "actual": actual or "—",
            "detail": detail,
            "laps": [],
            "continuous": True,
            "speed": False,
        }
    phrase = bundle.get("easy_pace")
    if isinstance(phrase, str) and phrase.strip():
        detail = f"Run at {phrase}"
        if actual:
            detail = f"{detail} · Actual {actual}"
        return {
            "planned": phrase,
            "actual": actual or "—",
            "detail": detail,
            "laps": [],
            "continuous": True,
            "speed": False,
        }
    row = bundle["reps"][0]
    target = format_pace(row["meters"], row["seconds"], unit)
    if not target:
        target = "—"
    detail = f"Target {target} · Actual {actual or '—'}"
    return {
        "planned": target,
        "actual": actual or "—",
        "detail": detail,
        "laps": [],
        "continuous": True,
        "speed": False,
    }


def _rep_display(bundle: dict, run: dict, speed: bool) -> dict:
    reps = bundle["reps"]
    rest = int(bundle.get("rest_seconds") or 0)
    distances = [int(row["meters"]) for row in reps]
    times = _lap_seconds(run, distances)
    same = len({row["seconds"] for row in reps}) == 1 and len(set(distances)) == 1
    if bundle.get("set_rest_seconds"):
        planned = str(bundle.get("line") or "—")
    elif same:
        planned = f"Target {rep_time_text(reps[0]['seconds'])}"
        if rest > 0:
            planned = f"{planned} · {rest} s rest"
    else:
        planned = str(bundle.get("line") or "—")
    actuals = [rep_time_text(item) for item in times]
    actuals = [item for item in actuals if item]
    actual = ", ".join(actuals) if actuals else "—"
    detail = planned if not actuals else f"{planned} · Actual {actual}"
    laps = []
    if speed and actuals:
        laps = _speed_laps(reps, times, rest)
    return {
        "planned": planned,
        "actual": actual,
        "detail": detail,
        "laps": laps,
        "continuous": False,
        "speed": speed,
    }


def _speed_laps(reps: list, times: list, rest: int) -> list[dict]:
    rows = []
    count = max(len(reps), len(times))
    for index in range(count):
        target = rep_time_text(reps[index]["seconds"]) if index < len(reps) else "—"
        actual = rep_time_text(times[index]) if index < len(times) else "—"
        between = index < count - 1 and rest > 0
        rows.append(
            {
                "rep": index + 1,
                "target": target or "—",
                "actual": actual or "—",
                "rest": f"{rest} s" if between else "—",
            }
        )
    return rows


def _effort(run: dict) -> tuple[Decimal | None, Decimal | None]:
    """Total meters and seconds. Laps win. A stored pace fills a missing time."""
    laps = run.get("laps") if isinstance(run.get("laps"), list) else []
    meters = Decimal(0)
    seconds = Decimal(0)
    used = False
    for lap in laps:
        if not isinstance(lap, dict):
            continue
        distance = _lap_meters(lap)
        elapsed = _lap_elapsed(lap)
        if distance is None or elapsed is None or distance <= 0 or elapsed <= 0:
            continue
        meters += distance
        seconds += elapsed
        used = True
    if used:
        return meters, seconds
    distance = _decimal(run.get("distance_m"))
    if distance is None:
        distance = _decimal(run.get("distance"))
    elapsed = _decimal(run.get("elapsed_seconds"))
    if elapsed is None or elapsed <= 0:
        elapsed = _decimal(run.get("moving_seconds"))
    pace = _decimal(run.get("pace_s_per_km"))
    if pace is not None and pace > 0 and distance is not None and distance > 0:
        elapsed = pace * distance / METERS_PER_KM
    if distance is None or elapsed is None or distance <= 0 or elapsed <= 0:
        return None, None
    return distance, elapsed


def _lap_seconds(run: dict, distances: list[int]) -> list[Decimal]:
    """One time per prescribed rep. A warm-up lap is left out when it does not match."""
    laps = run.get("laps") if isinstance(run.get("laps"), list) else []
    parsed: list[tuple[Decimal | None, Decimal]] = []
    for lap in laps:
        if not isinstance(lap, dict):
            continue
        elapsed = _lap_elapsed(lap)
        if elapsed is None or elapsed <= 0:
            continue
        parsed.append((_lap_meters(lap), elapsed))
    if not parsed:
        reps = run.get("reps")
        if isinstance(reps, list):
            for item in reps:
                number = _decimal(item)
                if number is not None and number > 0:
                    parsed.append((None, number))
    if not parsed:
        return []
    if len(parsed) == len(distances):
        return [elapsed for _meters, elapsed in parsed]
    if len(distances) == 1 and len(parsed) == 1:
        return [parsed[0][1]]
    chosen: list[Decimal] = []
    cursor = 0
    for target in distances:
        goal = Decimal(target)
        matched = None
        while cursor < len(parsed):
            distance, elapsed = parsed[cursor]
            cursor += 1
            if distance is None or goal <= 0:
                matched = elapsed
                break
            gap = abs(distance - goal) / goal
            if gap <= Decimal(1) / Decimal(5):
                matched = elapsed
                break
        if matched is None:
            break
        chosen.append(matched)
    if len(chosen) == len(distances):
        return chosen
    if not distances:
        return [elapsed for _meters, elapsed in parsed]
    return []


def _lap_meters(lap: dict) -> Decimal | None:
    for key in ("distance_m", "distance"):
        number = _decimal(lap.get(key))
        if number is not None:
            return number
    return None


def _lap_elapsed(lap: dict) -> Decimal | None:
    for key in ("moving_seconds", "moving_time", "elapsed_seconds", "elapsed_time"):
        number = _decimal(lap.get(key))
        if number is not None and number > 0:
            return number
    return None


def _pace_clock(seconds: Decimal, unit: str) -> str:
    whole = seconds.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    total = int(whole)
    if total < 0:
        total = 0
    return f"{total // 60}:{total % 60:02d} /{unit}"


def _easy_rate(
    family: str,
    shape: str,
    reps: int,
    easy_pace: object,
    easy_unit: object,
) -> Decimal | None:
    """Seconds per mile or per kilometer for a continuous aer run.

    None for every quality family, and when the athlete has not saved a pace.
    """
    if family not in CONTINUOUS_FAMILIES or shape != "" or reps != 1:
        return None
    return parse_easy_pace(easy_pace)


def _easy_span(unit: object) -> Decimal:
    return METERS_PER_MILE if pace_unit(unit) == PACE_MILE else METERS_PER_KM


def _log_target(
    entry: PaceLog,
    current: Decimal,
    goal: Decimal,
    start: date,
    goal_day: date,
    factor: Decimal,
    easy_pace: object = None,
    easy_unit: object = None,
) -> Decimal | None:
    """The target this log is judged against, before the log is applied.

    A stored target is the time that was shown. Otherwise the average is
    the same tenths workout_times prints.
    """
    if entry.target_seconds is not None:
        return _decimal(entry.target_seconds)
    parsed = _parse_id(entry.template_id)
    if parsed is None:
        return None
    family, shape, first, last, _rest, reps = parsed
    scheduled = today_800(current, goal, start, goal_day, entry.on)
    logged = entry.template_id.strip() if isinstance(entry.template_id, str) else ""
    grouped = broken_800(logged)
    pace_family = grouped["pace_family"] if grouped else family
    distances = _distances(shape, first, last, reps, logged)
    rate = _easy_rate(family, shape, reps, easy_pace, easy_unit)
    rows, _codes, _base = _target_rows(
        family=pace_family,
        distances=distances,
        start_seconds=current,
        goal_seconds=goal,
        today_seconds=scheduled,
        factor=factor,
        anchor=None,
        rate=rate,
        span=_easy_span(easy_unit),
    )
    return shown_rep_target({"reps": rows})


def _ordered_logs(
    logs: list[PaceLog] | tuple[PaceLog, ...] | None,
) -> list[PaceLog]:
    if not logs:
        return []
    paired = []
    for index, entry in enumerate(logs):
        if not isinstance(entry, PaceLog):
            continue
        paired.append((entry.on, index, entry))
    paired.sort(key=lambda item: (item[0], item[1]))
    return [entry for _day, _index, entry in paired]


def _parse_id(template_id: object) -> tuple[str, str, int, int, int, int] | None:
    if not isinstance(template_id, str):
        return None
    found = _ID.fullmatch(template_id.strip())
    if found is None:
        return None
    family = found.group("family")
    if family not in FAMILY_FRACTION:
        return None
    first = int(found.group("start"))
    end = found.group("end")
    last = first if end is None else int(end)
    rest = int(found.group("rest"))
    reps = int(found.group("reps"))
    shape = found.group("shape") or ""
    if first <= 0 or rest < 0 or reps <= 0:
        return None
    if shape and end is None:
        return None
    if shape == "dn":
        if last >= first:
            return None
    elif last < first:
        return None
    return family, shape, first, last, rest, reps


def broken_800(template_id: object) -> dict | None:
    """Sets of (400 + 400) for a frozen broken 800. None for every other id.

    The id keeps the piece and the short rest. The 3 min set rest is not
    in the id. The pieces are timed at race pace. The id itself stays.
    """
    if not isinstance(template_id, str):
        return None
    token = template_id.strip()
    if token not in BROKEN_800_IDS:
        return None
    parsed = _parse_id(token)
    if parsed is None:
        return None
    family, shape, first, _last, rest, reps = parsed
    if family != "an" or shape or first != 400 or rest <= 0 or reps < 2 or reps % 2:
        return None
    return {
        "template_id": token,
        "sets": reps // 2,
        "piece_meters": first,
        "piece_rest": rest,
        "set_rest": BROKEN_800_SET_REST,
        "pieces": reps,
        "pace_family": "rr",
    }


def _broken_codes(codes: tuple[str, ...]) -> tuple[str, ...]:
    """The broken-800 code, and the race-rep floor when that rule held the piece."""
    found = [BROKEN_800_REASON]
    if "pace_race_rep_floor_0_90" in codes:
        found.append("pace_race_rep_floor_0_90")
    return tuple(found)


def _broken_block(rows: list[dict], piece_rest: int, set_rest: int) -> Decimal:
    """Work, the rest inside each set, and the rest between sets.

    The rest after the last piece is left out.
    """
    pieces = len(rows)
    if pieces < 2 or pieces % 2:
        return _block(rows, piece_rest)
    sets = pieces // 2
    total = sum((row["seconds"] for row in rows), Decimal(0))
    total += Decimal(piece_rest) * Decimal(sets)
    if sets > 1 and set_rest > 0:
        total += Decimal(set_rest) * Decimal(sets - 1)
    return total


def _broken_line(rows: list[dict], sets: int, piece_rest: int, set_rest: int) -> str:
    row = rows[0]
    return (
        f"{sets} × ({row['meters']} + {row['meters']}) @ {_rep_time_text(row['seconds'])}, "
        f"{piece_rest} s and {_rest_label(set_rest)}"
    )


def _rest_label(seconds: int) -> str:
    if seconds >= 60 and seconds % 60 == 0:
        return f"{seconds // 60} min"
    return f"{seconds} s"


def _distances(
    shape: str,
    first: int,
    last: int,
    reps: int,
    template_id: str | None = None,
) -> list[int]:
    if shape and template_id:
        from engines.prescribe import explicit_distances

        listed = explicit_distances(template_id)
        if listed is not None:
            return list(listed)
    if shape in ("up", "dn"):
        return _ladder(first, last, reps)
    if shape == "py":
        return _pyramid(first, last, reps)
    return [first] * reps


def _ladder(first: int, last: int, reps: int) -> list[int]:
    """Even steps for an id that is not on the menu."""
    if reps <= 1:
        return [first]
    span = Decimal(last - first)
    steps = Decimal(reps - 1)
    return [int(_whole(Decimal(first) + span * Decimal(index) / steps)) for index in range(reps)]


def _pyramid(first: int, last: int, reps: int) -> list[int]:
    peak = reps // 2
    if peak <= 0:
        return [first]
    step = Decimal(last - first) / Decimal(peak)
    rows = []
    for index in range(reps):
        rise = peak - abs(index - peak)
        rows.append(int(_whole(Decimal(first) + step * Decimal(rise))))
    return rows


def _line(rows: list[dict], rest: int) -> str:
    same = len({row["meters"] for row in rows}) == 1 and len({row["seconds"] for row in rows}) == 1
    if same:
        row = rows[0]
        body = f"{len(rows)} × {row['meters']} m @ {_rep_time_text(row['seconds'])}"
    else:
        parts = [
            f"{row['meters']} m @ {_rep_time_text(row['seconds'])}" for row in rows
        ]
        body = ", ".join(parts)
    if rest <= 0:
        return body
    return f"{body}, {rest} s rest"


def _rep_time_text(seconds: Decimal) -> str:
    """A short rep stays in seconds. A long rep is a clock time."""
    if seconds >= 60:
        return _clock(seconds)
    return f"{_seconds_text(seconds)} s"


def shown_rep_target(result: dict | None) -> Decimal | None:
    """The average of the rep times a page shows.

    Grading uses this number. An unset easy pace has no shown target.
    """
    if not isinstance(result, dict) or result.get("easy_unset") is True:
        return None
    reps = result.get("reps")
    if not isinstance(reps, list) or not reps:
        return None
    total = Decimal(0)
    count = 0
    for row in reps:
        if not isinstance(row, dict):
            continue
        seconds = row.get("seconds")
        number = seconds if isinstance(seconds, Decimal) else _decimal(seconds)
        if number is None or number <= 0:
            continue
        total += number
        count += 1
    if count == 0:
        return None
    return total / Decimal(count)


def average_rep_text(reps: object) -> str:
    """The mean of the prescribed rep times. Blank when there are none.

    The seconds come from workout_times. This does not pick a new fraction.
    """
    if not isinstance(reps, list) or not reps:
        return ""
    total = Decimal(0)
    count = 0
    for row in reps:
        if not isinstance(row, dict):
            continue
        seconds = row.get("seconds")
        number = seconds if isinstance(seconds, Decimal) else _decimal(seconds)
        if number is None or number <= 0:
            continue
        total += number
        count += 1
    if count == 0:
        return ""
    return _rep_time_text(_tenths(total / Decimal(count)))


def _tolerance_text(rows: list[dict]) -> str:
    same = len({(row["low"], row["high"]) for row in rows}) == 1
    if same:
        row = rows[0]
        return f"{_seconds_text(row['low'])}-{_seconds_text(row['high'])} s"
    parts = []
    seen: set[int] = set()
    for row in rows:
        meters = row["meters"]
        if meters in seen:
            continue
        seen.add(meters)
        parts.append(
            f"{meters} m {_seconds_text(row['low'])}-{_seconds_text(row['high'])} s"
        )
    return "; ".join(parts)


def _block(rows: list[dict], rest: int) -> Decimal:
    total = sum((row["seconds"] for row in rows), Decimal(0))
    if len(rows) > 1 and rest > 0:
        total += Decimal(rest) * Decimal(len(rows) - 1)
    return total


def short_rep_goal_pace(template_id: object, goal_mark: object) -> str:
    """The short-rep goal-pace time, or blank when the id is not a short rep.

    The time is the goal 800 times the family multiplier. It does not wait
    for the scheduled 800 to reach the goal.
    """
    recipe = workout_recipe(template_id)
    if recipe is None:
        return ""
    family = str(recipe.get("family") or "")
    pace = get_pace_config()
    if family not in pace.short_rep_families or pace.short_rep_pace != "goal":
        return ""
    goal = parse_mark(goal_mark)
    distances = recipe.get("distances") or []
    if not distances:
        return ""
    times = []
    for meters in distances:
        raw, _codes = _work_seconds(int(meters), goal, goal, family, ("pace_short_rep_goal",))
        times.append(_tenths(raw))
    if len(set(times)) == 1:
        return _rep_time_text(times[0])
    return ", ".join(_rep_time_text(item) for item in times)


def _as_pace_in_use(value: object) -> Decimal:
    """The proven 800 quality reps scale from."""
    if isinstance(value, Decimal):
        if not value.is_finite() or value <= 0:
            raise ValueError("pace in use is not an 800")
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError("pace in use is not an 800")
    if isinstance(value, str):
        return parse_mark(value)
    number = Decimal(str(value))
    if not number.is_finite() or number <= 0:
        raise ValueError("pace in use is not an 800")
    return number


def _as_anchor(anchor_seconds: object, scheduled: Decimal) -> Decimal:
    """The anchor the race-rep floor multiplies. The scheduled 800 is the default."""
    if anchor_seconds is None:
        return scheduled
    if isinstance(anchor_seconds, Decimal):
        if anchor_seconds <= 0:
            raise ValueError("anchor is not an 800")
        return anchor_seconds
    if isinstance(anchor_seconds, bool) or not isinstance(anchor_seconds, (int, float, str)):
        raise ValueError("anchor is not an 800")
    if isinstance(anchor_seconds, str):
        return parse_mark(anchor_seconds)
    number = Decimal(str(anchor_seconds))
    if number <= 0:
        raise ValueError("anchor is not an 800")
    return number


def _progression_share(family: str, meters: int) -> Decimal | None:
    """The PROGRESSION share, or None when the rep stays on today's 800."""
    if (family, meters) in PROGRESSION_HOLD or family != "rr":
        return None
    listed = _PROGRESSION_SHARE.get(meters)
    if listed is not None:
        return listed
    if meters <= 0:
        return Decimal(1)
    share = Decimal(meters) / _METERS
    if share > 1:
        return Decimal(1)
    return share


def _basis_code(family: str, meters: int, basis: Decimal, today_seconds: Decimal) -> str:
    share = _progression_share(family, meters)
    if share is not None and share < 1 and basis != today_seconds:
        return "pace_race_goal_early"
    return "pace_progress_today_800"


def _scaled_base(
    family: str,
    meters: int,
    start_seconds: Decimal,
    goal_seconds: Decimal,
    today_seconds: Decimal,
    factor: Decimal,
) -> tuple[Decimal, tuple[str, ...]]:
    """The 800 the rep multiplies, and the reason that chose it.

    Speed and max velocity stay on the goal. The log factor does not move them.
    """
    pace = get_pace_config()
    if family in pace.short_rep_families and pace.short_rep_pace == "goal":
        return goal_seconds, ("pace_short_rep_goal",)
    basis = rep_basis(
        family,
        meters,
        start_seconds=start_seconds,
        goal_seconds=goal_seconds,
        today_seconds=today_seconds,
    )
    code = _basis_code(family, meters, basis, today_seconds)
    return basis * factor, (code,)


def _merge_codes(groups: list[tuple[str, ...]]) -> tuple[str, ...]:
    found = [code for code in _PACE_REASONS if any(code in group for group in groups)]
    return tuple(found)


def _target_rows(
    *,
    family: str,
    distances: list[int],
    start_seconds: Decimal,
    goal_seconds: Decimal,
    today_seconds: Decimal,
    factor: Decimal,
    anchor: Decimal | None,
    rate: Decimal | None,
    span: Decimal,
) -> tuple[list[dict], tuple[str, ...], Decimal | None]:
    """The shown reps, the reason codes, and the 800 the fraction was read at.

    The seconds are the tenths a page prints. Grading averages those tenths.
    """
    rows = []
    groups: list[tuple[str, ...]] = []
    fraction_base: Decimal | None = None
    for meters in distances:
        if rate is not None:
            raw = Decimal(meters) * rate / span
            codes: tuple[str, ...] = ()
        else:
            base, basis_codes = _scaled_base(
                family,
                meters,
                start_seconds,
                goal_seconds,
                today_seconds,
                factor,
            )
            if fraction_base is None:
                fraction_base = base
            if anchor is None:
                used_anchor = base / factor if factor != 0 else base
            else:
                used_anchor = anchor
            raw, codes = _work_seconds(meters, base, used_anchor, family, basis_codes)
            groups.append(codes)
        seconds = _tenths(raw)
        half = _tolerance_half(seconds)
        rows.append(
            {
                "meters": meters,
                "seconds": seconds,
                "low": seconds - half,
                "high": seconds + half,
            }
        )
    return rows, _merge_codes(groups), fraction_base


def _work_seconds(
    meters: int,
    base: Decimal,
    anchor: Decimal,
    family: str,
    basis_codes: tuple[str, ...],
) -> tuple[Decimal, tuple[str, ...]]:
    """Rep seconds from a base 800, plus the reason codes for that base.

    Threshold and aerobic power use the line at that 800. Easy uses the
    one cutoff. A race rep is never faster than the race-rep floor times
    the anchor.
    """
    pace = get_pace_config()
    codes = list(basis_codes)
    fraction = family_fraction(family, base)
    raw = (Decimal(meters) * base / _METERS) * fraction
    if family == "ap":
        codes.append("pace_line_aerobic_power")
    elif family == "thr":
        codes.append("pace_line_threshold")
    elif family == "aer":
        codes.append("pace_easy_cutoff_1_55")
    elif family == "rr":
        floor = (Decimal(meters) * anchor / _METERS) * pace.race_rep_floor
        if raw < floor:
            raw = floor
            codes.append("pace_race_rep_floor_0_90")
    if any(code not in _PACE_REASONS for code in codes):
        raise ValueError("pace reason code is not in the list")
    return raw, tuple(codes)


def _tolerance_half(seconds: Decimal) -> Decimal:
    half = seconds * TOLERANCE_SHARE
    if half < TOLERANCE_FLOOR:
        half = TOLERANCE_FLOOR
    return _tenths(half)


def _tenths(value: Decimal) -> Decimal:
    quiet = value.quantize(_SIX, rounding=ROUND_HALF_UP)
    return quiet.quantize(_TENTH, rounding=ROUND_HALF_UP)


def _whole(value: Decimal) -> Decimal:
    return value.quantize(Decimal(1), rounding=ROUND_HALF_UP)


def _seconds_text(value: Decimal) -> str:
    return f"{value:.1f}"


def _clock(seconds: Decimal) -> str:
    if seconds < 60:
        return f"{_seconds_text(seconds)} s"
    whole = int(seconds)
    fraction = seconds - Decimal(whole)
    # The tenths already on the block stay visible when they are not zero.
    minutes = whole // 60
    remain = Decimal(whole % 60) + fraction
    return f"{minutes}:{remain:04.1f}"


def _decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return None
    try:
        number = Decimal(str(value))
    except (ArithmeticError, ValueError):
        return None
    if not number.is_finite():
        return None
    return number


def _as_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if _ISO_DAY.fullmatch(text):
            return date.fromisoformat(text)
    raise ValueError("date is not a calendar date")
