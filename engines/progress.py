# progress.py — plan weeks, today's 800, and the pace in use. Rules only.

"""The progression rules for one 800 m season.

The same inputs always return the same numbers. The pace file is read
once. Nothing here is fetched from the network, learned, or written down.
This is not a classification, and it does not
store a score, a probability, or a readiness value.

Plan weeks
    Week 1 is the Sunday–Saturday week that contains the start date, the
    same week `engines/season.py` numbers as week 1. A date before that
    Sunday is week 0. Phases are the season's phase lengths for that span.

Today's 800
    Week 1 is the start point, the Profile mark, when phase 7 begins on a
    later week. The time then moves in a straight line by plan week and is
    the goal on the Sunday that opens phase 7. It stays on the goal after
    that. It does not follow the straight line that ends on the goal date.
    A season with no phase 7 is already at that hold, so today's 800 is
    the goal from week 1.

Anchor
    The anchor is the fastest rio-owned 800 in the pace file's window: the
    day itself and the days before it. A rio-owned 800 is a time trial rio
    recorded or the runner confirmed. The same time on two days keeps the
    later day.
    When that window has no qualifying 800, the anchor is the Profile mark.
    A Strava-derived time is not proof. A typed rep is not proof. A race
    is not proof while race re-anchoring is off. A committed 800 from
    commit_race_time is proof, and it can make the anchor at most 1%
    faster in each ISO week that has one. A shorter race is not proof.

Pace in use
    The first day of the plan adopts the anchor in full, and the flat hold
    starts that day. Across any seven days the pace may get faster by at
    most the weekly ceiling in the pace file. A faster candidate is cut to
    that product. A slower candidate is not pushed faster, and it does not
    slow the pace. For the flat-hold length after a change the pace stays.
    The hold lasts 21 days: a change on day D still holds on D+20, and
    D+21 may move. The weekly nudge waits out that hold. Once the hold has
    ended, that same number of days with no rio workout skips the next
    nudge. The pace still does not decay. A newly proven rio-owned 800
    (a rio record or a runner-confirmed time trial) is adopted in full on
    its proof date. That step skips the 0.5% ceiling and does not start a
    new hold. A committed race still moves the anchor by at most 1% in an
    ISO week, and the pace in use still takes that race through the weekly
    ceiling.

Support
    A support session does not supply the anchor, does not spend the
    ceiling, and does not start the hold. It does count as a workout, so
    the no-workout gap does not grow through it.

Rep targets still come from `engines/pace.py`. This module does not place
them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from engines.pace import parse_mark
from engines.pace_config import get_pace_config
from engines.season import phase_lengths, season_length_weeks
from engines.time_parse import TimeError, read_clock

# The pace file is the only copy of these numbers.
_PACE = get_pace_config()
ONTOLOGY_VERSION = _PACE.ontology_version
# Eight weeks, counting the day itself. The first of those days still counts.
ANCHOR_WINDOW_DAYS = _PACE.anchor["window_days"]
# The weekly nudge. This share of the pace from seven days earlier.
CEILING_PER_WEEK = _PACE.ceiling_per_week
# Days after a change during which the pace in use stays put.
FLAT_HOLD_DAYS = _PACE.flat_hold_days
# A gap this long, with no rio workout, skips the next nudge.
NO_WORKOUT_DAYS = FLAT_HOLD_DAYS
# Uncommitted races stay out unless the caller passes race_reanchor=True.
# A committed 800 uses the 1% log share as its weekly anchor cap.
RACE_REANCHOR = False
RACE_ANCHOR_CAP = _PACE.weekly_log_cap

_RIO_SOURCES = frozenset({"rio", "runner_confirmed"})
_WORKOUT_KINDS = frozenset({"workout", "time_trial", "race", "typed_rep", "support"})
_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Closed list. A code outside it is a bug in this module.
REASON_ORDER = (
    "progress_before_plan",
    "progress_week_1_start_point",
    "progress_path_to_goal",
    "progress_held_at_goal",
    "pace_anchor_rio_800",
    "pace_anchor_profile_mark",
    "pace_strava_excluded",
    "progress_typed_rep_excluded",
    "progress_race_reanchor_off",
    "race_anchor_1pct",
    "progress_reset_proven_800",
    "pace_ceiling_0_5pct",
    "pace_flat_hold_21d",
    "progress_no_workout_hold",
    "progress_no_decay",
    "pace_support_domain",
)
_REASON_INDEX = {code: index for index, code in enumerate(REASON_ORDER)}

_FORBIDDEN = frozenset({"score", "probability", "readiness", "readiness_score"})


@dataclass(frozen=True)
class Effort:
    """One 800, rep, race, or workout the caller already stored.

    `kind` is time_trial, race, typed_rep, strava, support, or workout.
    `source` is rio, runner_confirmed, or strava. `meters` is 800 for an
    800. A typed rep and a Strava row never count as proof.
    """

    on: date
    seconds: float | Decimal | str
    kind: str
    source: str = "rio"
    meters: int = 800
    committed: bool = False


@dataclass(frozen=True)
class _Row:
    on: date
    seconds: Decimal
    kind: str
    source: str
    meters: int
    committed: bool = False


def plan_week(start, on) -> int:
    """1-based Sunday week of the plan. 0 when `on` is before week 1."""
    start_day = _as_date(start, "start_date")
    day = _as_date(on, "on")
    sunday = _sunday_on_or_before(start_day)
    if day < sunday:
        return 0
    return (day - sunday).days // 7 + 1


def phase_for_week(start, goal_date, week: int) -> int | None:
    """Phase of one plan week, or None when that week is outside the season."""
    if isinstance(week, bool) or not isinstance(week, int):
        raise ValueError("week is not a whole number")
    weeks = season_length_weeks(start, goal_date)
    if week < 1 or week > weeks:
        return None
    cursor = 0
    for phase, count in enumerate(phase_lengths(weeks), start=1):
        cursor += count
        if week <= cursor:
            return phase
    return None


def counted_weeks(start, goal_date, missed=None) -> list[int]:
    """Plan weeks that count toward the path, before phase 7.

    Week 1 through the week before phase 7 count. A week listed in
    `missed` does not. Listing a week does not store a mark. The phase-7
    week and every later week are off this list. A season with no phase 7,
    or with phase 7 in week 1, has no path weeks. A missed quality day
    that moved inside its week is still that week: the caller leaves the
    week out only when the week itself did not count.
    """
    opening = phase_7_week(start, goal_date)
    if opening is None or opening <= 1:
        return []
    skipped: set[int] = set()
    if isinstance(missed, bool) or isinstance(missed, int):
        missed = (missed,)
    for item in missed or []:
        if isinstance(item, bool) or not isinstance(item, int) or item < 1:
            continue
        skipped.add(item)
    return [week for week in range(1, opening) if week not in skipped]


def phase_7_week(start, goal_date) -> int | None:
    """First plan week of phase 7, or None when the season has no phase 7."""
    weeks = season_length_weeks(start, goal_date)
    lengths = phase_lengths(weeks)
    if lengths[6] <= 0:
        return None
    return sum(lengths[:6]) + 1


def today_800(start_mark, goal_mark, start, goal_date, on) -> Decimal:
    """The 800 the plan calls for on this date, before the anchor.

    Week 1 is the start point when phase 7 opens later. The goal is in
    force from the first week of phase 7, and from week 1 when phase 7
    is missing.
    """
    start_seconds = _mark(start_mark, "start_mark")
    goal_seconds = _mark(goal_mark, "goal_mark")
    week = plan_week(start, on)
    opening = phase_7_week(start, goal_date)
    return _path_seconds(start_seconds, goal_seconds, week, opening)


def progress(
    *,
    start_mark,
    goal_mark,
    start,
    goal_date,
    on,
    efforts: list | tuple | None = None,
    race_reanchor: bool = RACE_REANCHOR,
) -> dict:
    """Today's 800, the anchor, and the pace in use for one date.

    `start_mark` is the Profile mark and the week-1 start point. `efforts`
    are the rows the caller already stored. The list is not reordered.
    `race_reanchor` stays false. A committed 800 race still counts, and
    the anchor it feeds can get faster by at most 1% in a week.
    """
    if not isinstance(race_reanchor, bool):
        raise ValueError("race_reanchor is not on or off")
    start_seconds = _mark(start_mark, "start_mark")
    goal_seconds = _mark(goal_mark, "goal_mark")
    start_day = _as_date(start, "start_date")
    goal_day = _as_date(goal_date, "goal_date")
    day = _as_date(on, "on")
    if goal_day < start_day:
        raise ValueError("goal_date is before start_date")
    rows = _rows(efforts)
    week = plan_week(start_day, day)
    opening = phase_7_week(start_day, goal_day)
    phase = phase_for_week(start_day, goal_day, week)
    scheduled = _path_seconds(start_seconds, goal_seconds, week, opening)
    anchor, proof_on, race_capped = _anchor_seconds(rows, day, start_seconds, race_reanchor)
    if day < start_day:
        pace = anchor
        pace_codes: list[str] = []
    else:
        pace, pace_codes = _pace_in_use(
            rows,
            start_day,
            day,
            start_seconds,
            race_reanchor,
        )
    codes = [_path_code(week, opening), *_anchor_code(proof_on)]
    codes.extend(_excluded(rows, day, anchor, race_reanchor))
    if race_capped:
        codes.append("race_anchor_1pct")
    codes.extend(pace_codes)
    result = {
        "ontology_version": ONTOLOGY_VERSION,
        "plan_week": week,
        "phase": phase,
        "phase_7_week": opening,
        "today_800_seconds": scheduled,
        "anchor_seconds": anchor,
        "pace_in_use_seconds": pace,
        "anchor_on": proof_on,
        "held_at_goal": _held(week, opening),
        "reason_codes": _ordered(codes),
    }
    _reject(result)
    return result


def _path_seconds(
    start_seconds: Decimal,
    goal_seconds: Decimal,
    week: int,
    opening: int | None,
) -> Decimal:
    if _held(week, opening):
        return goal_seconds
    if week <= 1:
        return start_seconds
    span = Decimal(opening - 1)
    return start_seconds + (goal_seconds - start_seconds) * Decimal(week - 1) / span


def _held(week: int, opening: int | None) -> bool:
    """True from the first week of phase 7, or from week 1 when it never opens."""
    if week < 1:
        return False
    return opening is None or week >= opening


def _path_code(week: int, opening: int | None) -> str:
    if week < 1:
        return "progress_before_plan"
    if _held(week, opening):
        return "progress_held_at_goal"
    if week == 1:
        return "progress_week_1_start_point"
    return "progress_path_to_goal"


def _anchor_code(proof_on: date | None) -> list[str]:
    if proof_on is None:
        return ["pace_anchor_profile_mark"]
    return ["pace_anchor_rio_800"]


def _pace_in_use(
    rows: list[_Row],
    start: date,
    on: date,
    profile: Decimal,
    race_reanchor: bool,
) -> tuple[Decimal, list[str]]:
    """Walk the start date through `on`. Return that day's pace and why."""
    paces: dict[date, Decimal] = {}
    changed: date | None = None
    reset_for: date | None = None
    query: list[str] = []
    day = start
    one = timedelta(days=1)
    while day <= on:
        anchor, proof_on, _race_capped = _anchor_seconds(rows, day, profile, race_reanchor)
        codes: list[str] = []
        if changed is None:
            paces[day] = anchor
            changed = day
            if proof_on is not None:
                codes.append("progress_reset_proven_800")
                reset_for = proof_on
        else:
            previous = paces[day - one]
            if anchor > previous:
                codes.append("progress_no_decay")
                paces[day] = previous
            elif anchor == previous:
                paces[day] = previous
            else:
                since = (day - changed).days
                if _new_time_trial(rows, day, proof_on, anchor):
                    paces[day] = anchor
                    if proof_on != reset_for:
                        codes.append("progress_reset_proven_800")
                        reset_for = proof_on
                elif 1 <= since < FLAT_HOLD_DAYS:
                    codes.append("pace_flat_hold_21d")
                    paces[day] = previous
                elif _inactive(rows, day):
                    codes.append("progress_no_workout_hold")
                    paces[day] = previous
                else:
                    earlier = paces.get(day - timedelta(days=7), previous)
                    limit = earlier * (Decimal(1) - CEILING_PER_WEEK)
                    stepped = limit if anchor < limit else anchor
                    if anchor < limit:
                        codes.append("pace_ceiling_0_5pct")
                    if proof_on is not None and proof_on != reset_for:
                        codes.append("progress_reset_proven_800")
                        reset_for = proof_on
                    paces[day] = stepped
                    changed = day
        if day == on:
            query = codes
        day += one
    return paces[on], query


def _inactive(rows: list[_Row], day: date) -> bool:
    """True when the latest rio workout is 21 or more days ago, or missing."""
    last: date | None = None
    for row in rows:
        if row.on > day or not _is_workout(row):
            continue
        if last is None or row.on > last:
            last = row.on
    if last is None:
        return True
    return (day - last).days >= NO_WORKOUT_DAYS


def cap_race_anchor(
    baseline: Decimal,
    races: list[tuple[date, Decimal]],
) -> tuple[Decimal, date | None, bool]:
    """Move `baseline` at most 1% faster in each ISO week that has a race.

    `races` are (day, seconds) for committed 800s. A slower race does not
    slow the anchor. The same week keeps the fastest race, and a tie keeps
    the later day. One week spends the cap once.
    """
    if not isinstance(baseline, Decimal) or not baseline.is_finite() or baseline <= 0:
        raise ValueError("anchor baseline is not a time")
    by_week: dict[tuple[int, int], tuple[date, Decimal]] = {}
    for day, seconds in races:
        if type(day) is not date or not isinstance(seconds, Decimal):
            continue
        if not seconds.is_finite() or seconds <= 0:
            continue
        week = day.isocalendar()[:2]
        current = by_week.get(week)
        if current is None or seconds < current[1] or (seconds == current[1] and day > current[0]):
            by_week[week] = (day, seconds)
    anchor = baseline
    proof_on: date | None = None
    capped = False
    for week in sorted(by_week):
        day, seconds = by_week[week]
        if seconds >= anchor:
            continue
        limit = anchor * (Decimal(1) - RACE_ANCHOR_CAP)
        if seconds < limit:
            anchor = limit
            capped = True
        else:
            anchor = seconds
        proof_on = day
    return anchor, proof_on, capped


def personal_bests(efforts: list | tuple | None) -> list[dict]:
    """Rio-owned 800s, fastest first. A shorter race is not a PB.

    A time trial counts. A race counts when it was committed. A Strava
    row and a typed rep do not. The list has no score.
    """
    found = []
    for row in _rows(efforts):
        if row.meters != 800 or row.source not in _RIO_SOURCES or row.seconds <= 0:
            continue
        if row.kind == "time_trial" or (row.kind == "race" and row.committed):
            found.append(row)
    found.sort(key=lambda row: (row.seconds, row.on.toordinal()))
    return [
        {"on": row.on.isoformat(), "seconds": row.seconds, "kind": row.kind}
        for row in found
    ]


def _anchor_seconds(
    rows: list[_Row],
    day: date,
    profile: Decimal,
    race_reanchor: bool,
) -> tuple[Decimal, date | None, bool]:
    """Fastest qualifying 800 in the window, else the Profile mark.

    The later day wins a tie. A committed 800 race can improve that anchor
    by at most 1% in each ISO week that has one, unless race re-anchoring
    is on and the race is already full proof.
    """
    best_seconds: Decimal | None = None
    best_on: date | None = None
    for row in rows:
        if not _in_window(row, day) or not _is_proof(row, race_reanchor):
            continue
        if (
            best_seconds is None
            or row.seconds < best_seconds
            or (row.seconds == best_seconds and row.on > best_on)
        ):
            best_seconds = row.seconds
            best_on = row.on
    baseline = profile if best_seconds is None else best_seconds
    if race_reanchor:
        if best_seconds is None:
            return profile, None, False
        return best_seconds, best_on, False
    races = [
        (row.on, row.seconds)
        for row in rows
        if _in_window(row, day) and _committed_race(row)
    ]
    capped_anchor, race_on, capped = cap_race_anchor(baseline, races)
    if race_on is not None and capped_anchor < baseline:
        return capped_anchor, race_on, capped
    if best_seconds is None:
        return profile, None, False
    return best_seconds, best_on, False


def _excluded(
    rows: list[_Row],
    day: date,
    anchor: Decimal,
    race_reanchor: bool,
) -> list[str]:
    """Reason codes for rows in the window that were not allowed to anchor."""
    faster_strava = False
    faster_rep = False
    faster_race = False
    support = False
    for row in rows:
        if not _in_window(row, day):
            continue
        if row.kind == "support" and row.source in _RIO_SOURCES:
            support = True
        if row.meters != 800 or row.seconds >= anchor:
            continue
        strava = row.source == "strava" or row.kind == "strava"
        if strava:
            faster_strava = True
        elif row.kind == "typed_rep" and row.source in _RIO_SOURCES:
            faster_rep = True
        elif _committed_race(row):
            continue
        elif row.kind == "race" and row.source in _RIO_SOURCES and not race_reanchor:
            faster_race = True
    codes = []
    if faster_strava:
        codes.append("pace_strava_excluded")
    if faster_rep:
        codes.append("progress_typed_rep_excluded")
    if faster_race:
        codes.append("progress_race_reanchor_off")
    if support:
        codes.append("pace_support_domain")
    return codes


def _is_proof(row: _Row, race_reanchor: bool) -> bool:
    if row.source not in _RIO_SOURCES or row.meters != 800 or row.seconds <= 0:
        return False
    if row.kind == "time_trial":
        return True
    return row.kind == "race" and race_reanchor


def _new_time_trial(rows: list[_Row], day: date, proof_on: date | None, anchor: Decimal) -> bool:
    """True when today's rio-owned 800 time trial is the faster anchor."""
    if proof_on != day:
        return False
    for row in rows:
        if (
            row.on == day
            and row.kind == "time_trial"
            and row.source in _RIO_SOURCES
            and row.meters == 800
            and row.seconds == anchor
        ):
            return True
    return False


def _committed_race(row: _Row) -> bool:
    return (
        row.committed
        and row.kind == "race"
        and row.source in _RIO_SOURCES
        and row.meters == 800
        and row.seconds > 0
    )


def _is_workout(row: _Row) -> bool:
    return row.source in _RIO_SOURCES and row.kind in _WORKOUT_KINDS and row.seconds > 0


def _in_window(row: _Row, day: date) -> bool:
    opening = day - timedelta(days=ANCHOR_WINDOW_DAYS - 1)
    return opening <= row.on <= day


def _rows(efforts: list | tuple | None) -> list[_Row]:
    if efforts is None:
        return []
    if isinstance(efforts, (str, bytes)) or not isinstance(efforts, (list, tuple)):
        raise ValueError("efforts is not a list")
    rows = []
    for item in efforts:
        row = _row(item)
        if row is not None:
            rows.append(row)
    return rows


def _row(item: object) -> _Row | None:
    committed = False
    if isinstance(item, Effort):
        raw_on, raw_seconds, kind, source, meters = (
            item.on,
            item.seconds,
            item.kind,
            item.source,
            item.meters,
        )
        committed = item.committed is True
    elif isinstance(item, dict):
        raw_on = item.get("on")
        raw_seconds = item.get("seconds")
        kind = item.get("kind")
        source = item.get("source", "rio")
        meters = item.get("meters", 800)
        committed = item.get("committed") is True
    else:
        return None
    if not isinstance(kind, str) or not isinstance(source, str):
        return None
    if isinstance(meters, bool) or not isinstance(meters, int) or meters <= 0:
        return None
    seconds = _seconds(raw_seconds)
    if seconds is None:
        return None
    try:
        day = _as_date(raw_on, "on")
    except ValueError:
        return None
    return _Row(
        on=day,
        seconds=seconds,
        kind=kind.strip().lower(),
        source=source.strip().lower(),
        meters=meters,
        committed=committed,
    )


def _seconds(value: object) -> Decimal | None:
    """Workout and effort durations. Any positive clock, including 25:00."""
    if isinstance(value, str):
        try:
            return read_clock(value).total
        except (TimeError, ValueError):
            return None
    return _decimal(value)


def _ordered(codes: list[str]) -> list[str]:
    found = []
    for code in codes:
        if code not in _REASON_INDEX:
            raise ValueError(f"reason code {code} is not in the progress list")
        if code not in found:
            found.append(code)
    found.sort(key=lambda code: _REASON_INDEX[code])
    return found


def _reject(result: dict) -> None:
    for key in result:
        if key in _FORBIDDEN:
            raise ValueError(f"{key} is not a progress field")


def _sunday_on_or_before(day: date) -> date:
    return day - timedelta(days=(day.weekday() + 1) % 7)


def _mark(value: object, name: str) -> Decimal:
    if isinstance(value, str):
        try:
            return parse_mark(value)
        except ValueError as exc:
            raise ValueError(f"{name} is not an 800 time") from exc
    number = _decimal(value)
    if number is None or number <= 0:
        raise ValueError(f"{name} is not an 800 time")
    return number


def _decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return None
    try:
        number = Decimal(str(value))
    except (ArithmeticError, ValueError):
        return None
    if not number.is_finite() or number <= 0:
        return None
    return number


def _as_date(value: object, name: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if _ISO_DAY.fullmatch(text):
            return date.fromisoformat(text)
    raise ValueError(f"{name} is not a calendar date")
