# insights.py — season notes. Fill-ins come from the stored plan.

"""Authored paragraphs for a season that already exists.

The model is not called here. A thin week says so in the authored line.
Phase names and the one-line jobs are fixed. Capacity words come from the
season's primary and secondary families.
"""

from __future__ import annotations

from datetime import date

from engines.season import _PRIMARY, _SECONDARY

_FAMILY = {
    "aerobic": "aerobic",
    "threshold": "threshold",
    "aerobic_power": "aerobic power",
    "speed_endurance": "speed endurance",
    "anaerobic_capacity": "anaerobic capacity",
    "race_readiness": "race readiness",
    "max_velocity": "max velocity",
    "speed": "speed",
}
_ORDER = (
    "aerobic",
    "threshold",
    "speed_endurance",
    "aerobic_power",
    "anaerobic_capacity",
    "race_readiness",
    "max_velocity",
    "speed",
)

# Collapsed title, one line, then the expanded rest.
PHASES = (
    (
        1,
        "Base + spark",
        "Mostly easy aerobic, short max-velocity and speed.",
        "Builds the engine. Short fast reps stay short.",
    ),
    (
        2,
        "Base steps up",
        "Still aerobic-first. Short fast reps step up from phase 1.",
        "The base gets a little bigger. The fast reps stay short.",
    ),
    (
        3,
        "Threshold meets power",
        "Threshold and aerobic power, with aerobic and speed beside them.",
        "Controlled hard work shows up. Speed stays in the week.",
    ),
    (
        4,
        "Speed endurance arrives",
        "Speed endurance and aerobic power take the lead.",
        "This is the work that holds race pace when it hurts.",
    ),
    (
        5,
        "Longer specific reps",
        "Same job as phase 4, with longer reps than phase 4.",
        "The specific reps get longer. The aim stays the 800.",
    ),
    (
        6,
        "Anaerobic capacity",
        "Anaerobic capacity, with speed endurance and speed beside it.",
        "This is the kick fuel. Speed stays nearby.",
    ),
    (
        7,
        "Race readiness",
        "Race-like sessions, with speed endurance and speed nearby.",
        "The week starts to look like the race.",
    ),
    (
        8,
        "Taper",
        "Short and fresh. No hard speed-endurance or anaerobic piles.",
        "The race sits on the goal date. You show up fresh.",
    ),
)

BRIDGE = (
    "Base (1–2) → controlled hard + power (3) → 800-specific endurance (4–5) "
    "→ kick fuel (6) → race reps (7) → fresh (8)."
)

THIN = (
    "Log the hard day so next week's note can talk about trending."
)


def thin_line() -> str:
    """The thin-week sentence. A closed guard asks the runner to log the hard day."""
    from api.activity_sources import thin_sentence
    from api.intervals_config import configured as intervals_configured

    return thin_sentence(intervals_configured=intervals_configured())

_BAND = {"on_track": "on_track", "not_hitting": "fell_short", "smashing": "went_better"}
_HARD_DAYS = {"Tuesday", "Thursday"}


def _join(names: set[str]) -> str:
    labels = [_FAMILY[name] for name in _ORDER if name in names]
    if not labels:
        return ""
    if len(labels) == 1:
        return labels[0]
    if len(labels) == 2:
        return f"{labels[0]} and {labels[1]}"
    return ", ".join(labels[:-1]) + f", and {labels[-1]}"


def phase_name(phase: int) -> str:
    if not 1 <= phase <= 8:
        return ""
    return PHASES[phase - 1][1]


def phase_line(phase: int) -> str:
    if not 1 <= phase <= 8:
        return ""
    return PHASES[phase - 1][2]


def phase_facts(phase: int, weeks: int = 0, season_week: int = 0) -> dict[str, str]:
    """One phase line, plus the phase length and the season week as their own strings.

    The phase line does not carry a week count. A 2-week phase stays
    distinct from season week 12.
    """
    name = phase_name(phase) if isinstance(phase, int) and not isinstance(phase, bool) else ""
    line = f"Phase {phase} — {name}" if name else ""
    length = ""
    if isinstance(weeks, int) and not isinstance(weeks, bool) and weeks >= 1:
        noun = "week" if weeks == 1 else "weeks"
        length = f"Phase length {weeks} {noun}"
    week_line = ""
    if isinstance(season_week, int) and not isinstance(season_week, bool) and season_week >= 1:
        week_line = f"Season week {season_week}"
    return {"phase_line": line, "phase_length": length, "season_week": week_line}


def phase_rest(phase: int) -> str:
    if not 1 <= phase <= 8:
        return ""
    return PHASES[phase - 1][3]


def capacities(phase: int) -> tuple[str, str]:
    """Primary and secondary words for this phase. Empty when the phase is unknown."""
    if phase not in _PRIMARY:
        return "", ""
    return _join(_PRIMARY[phase]), _join(_SECONDARY[phase])


def _shown_date(value: object) -> str:
    if isinstance(value, date):
        return f"{value.day} {value.strftime('%B %Y')}"
    text = str(value or "").strip()
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        return text
    return f"{parsed.day} {parsed.strftime('%B %Y')}"


REPAIR_NOTICE_DAYS = 14
FIX_RACE_LABEL = "Fix my race date"


def taper_copy(race_date: str) -> str:
    """The taper sentence. The 800 sits on the goal date."""
    day = _shown_date(race_date)
    if not day:
        return "The last phase is a short taper so you show up fresh."
    return f"The last phase is a short taper so you show up fresh on {day}."


def repaired_date_notice(*, race_date: str, repaired_on: object, today: date) -> str | None:
    """Home sentence for 14 days after a stored race date is repaired.

    The repair day counts. The notice is gone on the 14th day after that.
    """
    if type(today) is not date or not isinstance(repaired_on, str) or not repaired_on.strip():
        return None
    try:
        repaired = date.fromisoformat(repaired_on.strip())
    except ValueError:
        return None
    age = (today - repaired).days
    if age < 0 or age >= REPAIR_NOTICE_DAYS:
        return None
    day = _shown_date(race_date)
    if not day:
        return None
    return f"Your race date is {day}. The 800 sits on that day."


def fix_race_detail() -> str:
    """The line beside Fix my race date. Past weeks are left as stored."""
    return "Your 800 is still on a different day than the race date. Past weeks stay as they are."


def fix_collapse_detail() -> str:
    """The line beside Fix my race date when the old whole-phase shift is still stored."""
    return (
        "An older rule pulled later weeks back a whole phase. "
        "This rebuilds those weeks from your marks."
    )


def fix_race_and_collapse_detail() -> str:
    """The race is off its date, and the stored season still has the old shift."""
    return (
        "Your 800 is still on a different day than the race date. "
        "This also rebuilds weeks an older rule pulled back a whole phase."
    )


def season_thesis(*, current_mark: str, goal: str, race_date: str) -> dict[str, str] | None:
    """The season paragraph. None when the plan has no goal to fill in."""
    mark = str(current_mark or "").strip()
    target = str(goal or "").strip()
    day = _shown_date(race_date)
    if not mark or not target or not day:
        return None
    collapsed = (
        f"Your season is built to get you to {target} by {day}. "
        "Every week has a job. Hard days build the capacities an 800 needs. "
        "Easy days protect that work."
    )
    expanded = (
        "RIO doesn't hand you a random mix of miles. "
        f"It builds toward one race. Your mark is {mark}. "
        f"Your goal is {target} on {day}.\n\n"
        "An 800 asks for several things at once. "
        "You need speed endurance so you can hold race pace when it hurts. "
        "You need aerobic power so the second lap doesn't collapse. "
        "You need some pure speed and a little anaerobic snap for the close. "
        "Easy aerobic running is the base that lets you absorb the hard days.\n\n"
        "The season is eight phases. Early phases lay the base and add short speed. "
        "Middle phases load the work that matters most for the 800. "
        "Late phases sharpen race readiness. "
        f"{taper_copy(race_date)} "
        "From week to week, total weekly distance rises by at most 10%. "
        "Hard distance rises by at most about 20%, or by 400 m from a low week, "
        "and that rise stays inside the 10% total. "
        "That keeps the plan honest when life gets loud.\n\n"
        "When you finish a hard day, RIO marks how it went. "
        "On track leaves later weeks alone. Falling short eases them. "
        "Smashing moves them forward. You always know why this week exists."
    )
    return {"collapsed": collapsed, "expanded": expanded}


def this_week_copy(
    *,
    phase: int,
    days_to_goal: int,
    goal: str,
    race_date: str,
    thin: bool,
) -> dict[str, str] | None:
    """The this-week card. None when the phase or the goal is missing."""
    name = phase_name(phase)
    primary, secondary = capacities(phase)
    target = str(goal or "").strip()
    day = _shown_date(race_date)
    if not name or not primary or not target or not day:
        return None
    if isinstance(days_to_goal, bool) or not isinstance(days_to_goal, int) or days_to_goal < 0:
        return None
    collapsed = (
        f"You're in Phase {phase} — {name}. "
        f"This week's hard days train {primary}. "
        f"Easy days protect that work. "
        f"{days_to_goal} days to {target} on {day}."
    )
    beside = f" Hard days aim at {primary}"
    if secondary:
        beside += f" with {secondary} beside them."
    else:
        beside += "."
    expanded = (
        f"This week sits in phase {phase} because your season still needs {primary} before race day. "
        "Tuesday and Thursday are hard unless they are marked easy. "
        "Saturday is the long run. Easy days absorb the hard work."
        f"{beside} {phase_line(phase)} "
        "Hard-day marks can ease or advance later weeks. "
        "They do not rewrite this week after the fact."
    )
    if thin:
        expanded = f"{expanded} {thin_line()}"
    return {"collapsed": collapsed, "expanded": expanded, "title": "This week"}


def no_plan_copy() -> str:
    """Shown when there is no season to fill in."""
    return "Generate a season on Start. Then this note can name the phase and the goal."


def phase_outline() -> list[dict[str, str]]:
    """All eight phases. Collapsed is the title and one line."""
    rows = []
    for phase, name, line, rest in PHASES:
        primary, secondary = capacities(phase)
        rows.append(
            {
                "phase": str(phase),
                "title": f"Phase {phase} — {name}",
                "collapsed": line,
                "expanded": rest,
                "primary": primary,
                "secondary": secondary,
            }
        )
    return rows


def current_phase_note(phase: int) -> dict[str, str] | None:
    """One phase, not the whole list."""
    if not 1 <= phase <= 8:
        return None
    row = phase_outline()[phase - 1]
    return {
        "collapsed": f"{row['title']}. {row['collapsed']}",
        "expanded": f"{row['expanded']} {BRIDGE}",
    }


# What the phase before this one did. Display only. Present lines stay on PHASES.
_DID = {
    1: "built the engine and kept the fast reps short",
    2: "grew the base and stepped the short fast reps up",
    3: "brought in threshold and aerobic power, and kept speed in the week",
    4: "started the work that holds race pace when it hurts",
    5: "lengthened the specific reps and kept the aim on the 800",
    6: "built the kick and kept speed nearby",
    7: "made the week look like the race",
    8: "stayed short and fresh",
}
_DAY_ORDER = (
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
)


def _day_list(days: list[str]) -> str:
    if len(days) == 1:
        return days[0]
    if len(days) == 2:
        return f"{days[0]} and {days[1]}"
    return ", ".join(days[:-1]) + f", and {days[-1]}"


def _session_role(session: dict) -> str:
    """Hard, easy, long run, race, or off. Read from the stored day."""
    template = str(session.get("template_id") or "").strip()
    codes = session.get("reason_codes") or []
    names = {str(code) for code in codes} if isinstance(codes, list) else set()
    if not template:
        return "off"
    if template == "rr_800_r0_x1":
        return "race"
    if "weekly_aerobic_long_run" in names:
        return "long"
    if template.startswith("aer_") or "extra_easy_day" in names or "extra_easy_week" in names:
        return "easy"
    return "hard"


# Race readiness is "the race, or a short sharpen." Max-velocity rows say the same.
# Speed is not sharpening: adding reps to a race-readiness touch makes it speed.
_SHARPEN_RACE = "rr_800_r0_x1"


def session_purpose(session: object) -> tuple[str, str]:
    """Exactly one purpose, and the reason code that chose it.

    Recover is an off day or an easy day. Build is the long run or other
    capacity work, including speed. Sharpen is the race, another race-readiness
    touch, or max velocity. An extra-easy day recovers even when the template
    is a sharpen. The stored plan is not changed.
    """
    if not isinstance(session, dict):
        return "recover", "purpose_recover_off"
    role = _session_role(session)
    template = str(session.get("template_id") or "").strip()
    if role == "off":
        return "recover", "purpose_recover_off"
    if role == "race" or template == _SHARPEN_RACE:
        return "sharpen", "purpose_sharpen_race"
    if role == "long":
        return "build", "purpose_build_long"
    if role == "easy":
        return "recover", "purpose_recover_easy"
    if template.startswith("mv_"):
        return "sharpen", "purpose_sharpen_velocity"
    if template.startswith("rr_"):
        return "sharpen", "purpose_sharpen_readiness"
    return "build", "purpose_build_quality"


def _phase_weeks(sessions: list, phase: int) -> list[int]:
    grouped: dict[int, list] = {}
    for session in sessions or []:
        if not isinstance(session, dict):
            continue
        week = session.get("week_number")
        if isinstance(week, bool) or not isinstance(week, int):
            continue
        grouped.setdefault(week, []).append(session)
    found = []
    for week in sorted(grouped):
        if _phase_in(grouped[week]) == phase:
            found.append(week)
    return found


def _week_roles(rows: list[dict]) -> dict[str, str]:
    """Each stored day in this week, plus Friday off when the week implies it."""
    present: dict[str, str] = {}
    for session in rows:
        day = str(session.get("day_of_week") or "").strip()
        if day not in _DAY_ORDER:
            continue
        present[day] = _session_role(session)
    if not present:
        return {}
    if (
        "Friday" not in present
        and "Saturday" in present
        and any(day in present for day in _DAY_ORDER[:5])
    ):
        present["Friday"] = "off"
    return present


def _role_sentences(rows: list[dict]) -> list[str]:
    """Hard and easy days from this week's stored sessions."""
    present = _week_roles(rows)
    if not present:
        return []
    groups = {"hard": [], "easy": [], "long": [], "race": [], "off": []}
    for day in _DAY_ORDER:
        role = present.get(day)
        if role is None:
            continue
        groups[role].append(day)
    sentences = []
    if groups["hard"]:
        verb = "is" if len(groups["hard"]) == 1 else "are"
        sentences.append(f"{_day_list(groups['hard'])} {verb} hard.")
    if groups["easy"]:
        verb = "is" if len(groups["easy"]) == 1 else "are"
        sentences.append(f"{_day_list(groups['easy'])} {verb} easy.")
    if groups["long"]:
        verb = "is" if len(groups["long"]) == 1 else "are"
        sentences.append(f"{_day_list(groups['long'])} {verb} the long run.")
    if groups["race"]:
        verb = "is" if len(groups["race"]) == 1 else "are"
        noun = "the race" if len(groups["race"]) == 1 else "races"
        sentences.append(f"{_day_list(groups['race'])} {verb} {noun}.")
    if groups["off"]:
        verb = "is" if len(groups["off"]) == 1 else "are"
        sentences.append(f"{_day_list(groups['off'])} {verb} off.")
    return sentences


def phase_story(
    *,
    phase: int,
    week: int,
    sessions: list,
    thin: bool = False,
) -> dict | None:
    """Where this week sits, what the phase does, then the phase on either side.

    The collapsed line is the one phase line. Phase length and the season
    week are separate fields. Times stay off this card. None when the phase
    is not one of the eight.
    """
    name = phase_name(phase)
    primary, _secondary = capacities(phase)
    if not name or not primary:
        return None
    if isinstance(week, bool) or not isinstance(week, int):
        week = -1
    span = _phase_weeks(sessions, phase)
    facts = phase_facts(phase, len(span), week if week >= 1 else 0)
    collapsed = facts["phase_line"]
    sentences = [f"This phase is here because the season still needs {primary}."]
    doing = phase_line(phase)
    aim = phase_rest(phase)
    if doing:
        sentences.append(doing if doing.endswith(".") else f"{doing}.")
    if aim and aim != doing:
        sentences.append(aim if aim.endswith(".") else f"{aim}.")
    sentences.extend(_role_sentences(_week_rows(sessions, week)))
    sentences.append("Hard-day marks can ease or advance later weeks.")
    sentences.append("They do not rewrite this week after the fact.")
    if phase > 1:
        previous = phase - 1
        sentences.append(f"The phase before was phase {previous}, {phase_name(previous)}.")
        sentences.append(f"It {_DID[previous]}.")
    if phase < 8:
        nxt = phase + 1
        sentences.append(f"The next phase is phase {nxt}, {phase_name(nxt)}.")
        following = phase_line(nxt)
        if following:
            sentences.append(following if following.endswith(".") else f"{following}.")
    if thin:
        sentences.append(thin_line())
    focus_parts = []
    if doing:
        focus_parts.append(doing if doing.endswith(".") else f"{doing}.")
    if aim and aim != doing:
        focus_parts.append(aim if aim.endswith(".") else f"{aim}.")
    roles = _week_roles(_week_rows(sessions, week))
    days = []
    for day_name in _DAY_ORDER:
        role = roles.get(day_name)
        if not role:
            continue
        days.append({"day": day_name, "short": day_name[:3], "role": role})
    steps = []
    if phase > 1:
        steps.append(
            {"label": "Previous", "text": f"Phase {phase - 1}, {phase_name(phase - 1)}"}
        )
    steps.append({"label": "This", "text": f"Phase {phase}, {name}"})
    if phase < 8:
        steps.append({"label": "Next", "text": f"Phase {phase + 1}, {phase_name(phase + 1)}"})
    panel = {
        "headline": facts["phase_line"],
        "phase_length": facts["phase_length"],
        "season_week": facts["season_week"],
        "focus": " ".join(focus_parts),
        "days": days,
        "steps": steps,
        "marks": (
            "Hard-day marks can ease or advance later weeks. "
            "They do not rewrite this week after the fact."
        ),
        "note": thin_line() if thin else "",
    }
    return {
        "collapsed": collapsed,
        "phase_line": facts["phase_line"],
        "phase_length": facts["phase_length"],
        "season_week": facts["season_week"],
        "sentences": sentences,
        "panel": panel,
    }


def _phase_in(sessions: list) -> int | None:
    found: list[int] = []
    for session in sessions or []:
        if not isinstance(session, dict):
            continue
        codes = session.get("reason_codes") or []
        if not isinstance(codes, list):
            continue
        for code in codes:
            text = str(code)
            if len(text) == 7 and text.startswith("phase_") and text[6] in "12345678":
                number = int(text[6])
                if number not in found:
                    found.append(number)
    if len(found) == 1:
        return found[0]
    return None


def _week_rows(sessions: list, week: int) -> list[dict]:
    rows = []
    for session in sessions or []:
        if isinstance(session, dict) and session.get("week_number") == week:
            rows.append(session)
    return rows


def _family(template_id: object) -> str:
    text = str(template_id or "")
    prefixes = (
        ("se_", "speed_endurance"),
        ("ap_", "aerobic_power"),
        ("an_", "anaerobic_capacity"),
        ("thr_", "threshold"),
        ("rr_", "race_readiness"),
        ("mv_", "max_velocity"),
        ("spd_", "speed"),
        ("aer_", "aerobic"),
    )
    for prefix, family in prefixes:
        if text.startswith(prefix):
            return family
    return ""


def _hard(session: dict) -> bool:
    if str(session.get("day_of_week") or "") not in _HARD_DAYS:
        return False
    return _family(session.get("template_id")) not in ("", "aerobic")


def later_effect(mark: str, phase: int) -> str:
    """What this mark does to later weeks. This week stays as written."""
    if mark == "on_track":
        return "unchanged"
    if mark == "not_hitting":
        return "next_week_easy" if phase <= 1 else "eased"
    if mark == "smashing":
        return "advanced" if phase < 7 else "unknown"
    return "unknown"


def result_band(mark: str) -> str:
    return _BAND.get(mark, "")


def workout_inputs(
    *,
    session: dict,
    plan_sessions: list,
    goal: str,
    race_date: str,
    days_to_goal: int,
    mark: str,
    result_detail: str,
    first_name: str = "",
) -> dict | None:
    """Reduced fields for one hard day. None when the day is not hard or the plan is thin."""
    if not isinstance(session, dict) or not _hard(session):
        return None
    week = session.get("week_number")
    if isinstance(week, bool) or not isinstance(week, int):
        return None
    phase = _phase_in(_week_rows(plan_sessions, week))
    if phase is None:
        return None
    band = result_band(mark)
    if not band:
        return None
    counts = {"planned": 0, "logged": 0, "on_track": 0, "fell_short": 0, "went_better": 0}
    for row in _week_rows(plan_sessions, week):
        if not _hard(row):
            continue
        counts["planned"] += 1
    counts["logged"] = 1
    counts[{"on_track": "on_track", "fell_short": "fell_short", "went_better": "went_better"}[band]] = 1
    family = _family(session.get("template_id"))
    payload = {
        "goal_800": str(goal or "").strip(),
        "race_date": _shown_date(race_date),
        "days_to_goal": days_to_goal,
        "phase": phase,
        "phase_name": phase_name(phase),
        "week_number": week,
        "session_date": str(session.get("date") or ""),
        "session_family": _FAMILY.get(family, family),
        "session_label": str(session.get("day_of_week") or ""),
        "planned_summary": str(session.get("target_outcome") or "").strip(),
        "result_band": band,
        "result_detail": str(result_detail or "").strip(),
        "pace_factor_before": None,
        "pace_factor_after": None,
        "pace_factor_delta": None,
        "hard_days_this_week": counts,
        "later_weeks_effect": later_effect(mark, phase),
        "easy_hr_note": None,
        "tone": "plain",
        "max_sentences": 4,
    }
    name = str(first_name or "").strip()
    if name:
        payload["athlete_first_name"] = name.split()[0]
    if not payload["goal_800"] or not payload["session_date"] or not payload["planned_summary"]:
        return None
    return payload


# One why sentence per family. This is not the purpose tag (build, recover,
# sharpen). A session gets the one line for its family. The fill-ins are the
# phase, the phase name, and the season's own goal, mark, and race date.
WHY_FAMILY = {
    "aerobic": "This easy day protects the {primary} work in phase {phase}, {phase_name}.",
    "long": "This long run is the aerobic day in phase {phase}, {phase_name}.",
    "threshold": "Today is threshold because phase {phase}, {phase_name}, trains {primary}.",
    "aerobic_power": "Today is aerobic power because phase {phase}, {phase_name}, trains {primary}.",
    "speed_endurance": "Today is speed endurance because phase {phase}, {phase_name}, trains {primary}.",
    "anaerobic_capacity": "Today is anaerobic capacity because phase {phase}, {phase_name}, trains {primary}.",
    "race_readiness": "Today is race readiness because phase {phase}, {phase_name}, trains {primary}.",
    "max_velocity": "Today is max velocity beside the {primary} work in phase {phase}, {phase_name}.",
    "speed": "Today is speed beside the {primary} work in phase {phase}, {phase_name}.",
    "race": "Race day is {race_date}, from {mark} toward {goal}.",
    "off": "This day is off so the hard work can land.",
    "session": "This session is in phase {phase}, {phase_name}, because the season still needs {primary}.",
}
_WHY_BARE = {
    "aerobic": "This easy day protects the work this phase is building.",
    "long": "This long run is the aerobic day for this phase.",
    "threshold": "Today is threshold because this phase trains that work.",
    "aerobic_power": "Today is aerobic power because this phase trains that work.",
    "speed_endurance": "Today is speed endurance because this phase trains that work.",
    "anaerobic_capacity": "Today is anaerobic capacity because this phase trains that work.",
    "race_readiness": "Today is race readiness because this phase trains that work.",
    "max_velocity": "Today is max velocity beside the work this phase is building.",
    "speed": "Today is speed beside the work this phase is building.",
    "race": "This is the race day for the season.",
    "off": "This day is off so the hard work can land.",
    "session": "This session is on the plan for this season.",
}
WHY_REASONS = tuple(f"why_family_{key}" for key in WHY_FAMILY)

# The pace line names one rule and the input that rule read. Easy pace, an
# unset easy pace, an off day, and a day with no pace rule are display
# codes. The other codes are the pace rules already on the workout.
_PACE_RULE_NAME = {
    "pace_short_rep_goal": "the goal-pace table",
    "pace_race_goal_early": "race pace on the goal",
    "pace_race_rep_floor_0_90": "the race-rep floor",
    "pace_line_aerobic_power": "the aerobic-power line",
    "pace_line_threshold": "the threshold line",
    "pace_easy_cutoff_1_55": "the easy cutoff",
    "pace_progress_today_800": "today's race time",
    "pace_progress_proven_800": "your proven 800",
    "pace_broken_800_race": "broken race pace",
    "pace_race_split_goal": "the race splits",
    "pace_race_split_today_800": "the race splits",
    "pace_why_easy": "your easy pace",
    "pace_why_easy_unset": "your easy pace",
    "pace_why_off": "none",
    "pace_why_none": "none",
}
_PACE_PICK = (
    "pace_race_rep_floor_0_90",
    "pace_short_rep_goal",
    "pace_race_goal_early",
    "pace_broken_800_race",
    "pace_line_aerobic_power",
    "pace_line_threshold",
    "pace_easy_cutoff_1_55",
    "pace_progress_today_800",
    "pace_race_split_goal",
    "pace_race_split_today_800",
)
PACE_WHY_REASONS = tuple(_PACE_RULE_NAME)
_BANNED_NOTE_KEYS = ("score", "probability", "readiness", "readiness_score")


def _why_key(session: dict) -> str:
    """The one family this session's why line uses."""
    template = str(session.get("template_id") or "").strip()
    codes = session.get("reason_codes") or []
    names = {str(code) for code in codes} if isinstance(codes, list) else set()
    if template == _SHARPEN_RACE:
        return "race"
    if "weekly_aerobic_long_run" in names:
        return "long"
    if not template:
        return "off"
    if "extra_easy_day" in names or "extra_easy_week" in names:
        return "aerobic"
    family = _family(template)
    if family in WHY_FAMILY:
        return family
    return "session"


def _session_phase(session: dict) -> int | None:
    codes = session.get("reason_codes") or []
    if not isinstance(codes, list):
        return None
    found: list[int] = []
    for code in codes:
        text = str(code)
        if len(text) == 7 and text.startswith("phase_") and text[6] in "12345678":
            number = int(text[6])
            if number not in found:
                found.append(number)
    if len(found) == 1:
        return found[0]
    return None


def _one_line(text: str) -> str:
    line = " ".join(text.split())
    if not line:
        raise ValueError("why line is empty")
    if not line.endswith("."):
        line = f"{line}."
    return line


def why_today(
    session: object,
    *,
    goal: str = "",
    race_date: str = "",
    current_mark: str = "",
) -> dict[str, str]:
    """Exactly one why line for this session, and the reason that chose it.

    The stored plan is not changed. The line does not carry a score.
    """
    row = session if isinstance(session, dict) else {}
    key = _why_key(row)
    phase = _session_phase(row)
    primary = ""
    name = ""
    if isinstance(phase, int):
        primary, _secondary = capacities(phase)
        name = phase_name(phase)
    shown = _shown_date(race_date) if str(race_date or "").strip() else ""
    target = str(goal or "").strip()
    mark = str(current_mark or "").strip()
    if key == "race" and shown and target and mark:
        line = WHY_FAMILY["race"].format(race_date=shown, mark=mark, goal=target)
    elif key == "race" and shown and target:
        line = f"Race day is {shown}, and the goal is {target}."
    elif key != "race" and isinstance(phase, int) and name and primary:
        line = WHY_FAMILY[key].format(phase=phase, phase_name=name, primary=primary)
    else:
        line = _WHY_BARE[key]
    reason = f"why_family_{key}"
    if reason not in WHY_REASONS:
        raise ValueError("why reason is not in the list")
    payload = {"line": _one_line(line), "reason_code": reason, "family": key}
    _reject_note(payload)
    return payload


def _continuous(template_id: str) -> bool:
    from engines.pace import workout_recipe

    recipe = workout_recipe(template_id)
    return bool(recipe and recipe.get("continuous"))


def _pick_pace_code(
    template_id: str,
    codes: list[str],
    easy_phrase: str,
    easy_unset: bool,
    off: bool,
) -> str:
    if off or not template_id:
        return "pace_why_off"
    if _continuous(template_id):
        if easy_unset or not easy_phrase:
            return "pace_why_easy_unset"
        return "pace_why_easy"
    for code in _PACE_PICK:
        if code in codes:
            return code
    return "pace_why_none"


def pace_why(
    *,
    template_id: str = "",
    reason_codes: object = None,
    goal: str = "",
    today_clock: str = "",
    easy_phrase: str = "",
    easy_unset: bool = False,
    off: bool = False,
) -> dict[str, str]:
    """One pace line. It names the rule and the input. No other number.

    The input is the goal, today's race time, the proven 800, or the easy
    pace this athlete saved. An unset easy pace and an off day name no
    pace number.
    """
    codes: list[str] = []
    if isinstance(reason_codes, (list, tuple)) and not isinstance(reason_codes, (str, bytes)):
        codes = [str(code) for code in reason_codes]
    template = str(template_id or "").strip()
    code = _pick_pace_code(template, codes, str(easy_phrase or "").strip(), easy_unset is True, off is True)
    if code not in _PACE_RULE_NAME:
        raise ValueError("pace why reason is not in the list")
    rule = _PACE_RULE_NAME[code]
    if code == "pace_progress_today_800" and "pace_progress_proven_800" in codes:
        code = "pace_progress_proven_800"
        rule = _PACE_RULE_NAME[code]
    target = str(goal or "").strip()
    clock = str(today_clock or "").strip()
    phrase = str(easy_phrase or "").strip()
    if code == "pace_why_easy":
        value = phrase or "not set"
        if not phrase:
            code = "pace_why_easy_unset"
            rule = _PACE_RULE_NAME[code]
    elif code == "pace_why_easy_unset":
        value = "not set"
    elif code in ("pace_why_off", "pace_why_none"):
        value = "none"
    elif code == "pace_race_rep_floor_0_90":
        if "pace_race_goal_early" in codes or "pace_short_rep_goal" in codes:
            value = target or clock or "not set"
        else:
            value = clock or target or "not set"
    elif code in ("pace_short_rep_goal", "pace_race_goal_early", "pace_race_split_goal"):
        value = target or "not set"
    else:
        value = clock or target or "not set"
    if code in ("pace_why_off", "pace_why_none"):
        line = "No pace target for this session."
    else:
        line = f"The pace rule is {rule}, and the input is {value}"
    payload = {
        "line": _one_line(line),
        "reason_code": code,
        "rule": rule,
        "input": value,
    }
    _reject_note(payload)
    return payload


def notes_for_session(
    session: object,
    *,
    current_mark: str = "",
    goal: str = "",
    start: object = "",
    race_date: str = "",
    on: date | None = None,
    easy_pace: str = "",
    easy_unit: str = "mi",
    times: dict | None = None,
    pace_in_use_seconds: object = None,
    anchor_seconds: object = None,
    progress_basis: bool = False,
) -> dict[str, dict[str, str]]:
    """The why line and the pace line for one stored session.

    `times` is the workout_times result when the caller already has it.
    The stored session is not changed.
    """
    row = session if isinstance(session, dict) else {}
    why = why_today(row, goal=goal, race_date=race_date, current_mark=current_mark)
    template = str(row.get("template_id") or "").strip()
    bundle = times if isinstance(times, dict) else None
    if bundle is None and template and isinstance(on, date):
        bundle = _workout_times(
            template,
            current_mark=current_mark,
            goal=goal,
            start=start,
            race_date=race_date,
            on=on,
            easy_pace=easy_pace,
            easy_unit=easy_unit,
            pace_in_use_seconds=pace_in_use_seconds,
            anchor_seconds=anchor_seconds,
        )
    pace = _pace_note(
        template,
        bundle,
        goal=goal,
        easy_pace=easy_pace,
        easy_unit=easy_unit,
        progress_basis=progress_basis is True or pace_in_use_seconds is not None,
    )
    return {"why_today": why, "pace_why": pace}


def _workout_times(
    template: str,
    *,
    current_mark: str,
    goal: str,
    start: object,
    race_date: str,
    on: date,
    easy_pace: str,
    easy_unit: str,
    pace_in_use_seconds: object = None,
    anchor_seconds: object = None,
) -> dict | None:
    from engines.pace import workout_times

    extra = {}
    if pace_in_use_seconds is not None:
        extra["pace_in_use_seconds"] = pace_in_use_seconds
    if anchor_seconds is not None:
        extra["anchor_seconds"] = anchor_seconds
    try:
        found = workout_times(
            template,
            current_mark=current_mark,
            goal_mark=goal,
            start=start,
            goal_date=race_date,
            on=on,
            easy_pace=easy_pace,
            easy_unit=easy_unit,
            **extra,
        )
    except (TypeError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def _pace_note(
    template: str,
    bundle: dict | None,
    *,
    goal: str,
    easy_pace: str,
    easy_unit: str,
    progress_basis: bool = False,
) -> dict[str, str]:
    from engines.pace import easy_pace_phrase, rep_time_text

    easy_phrase = ""
    easy_unset = False
    codes: object = None
    clock = ""
    if isinstance(bundle, dict):
        easy_unset = bundle.get("easy_unset") is True
        phrase = bundle.get("easy_pace")
        if isinstance(phrase, str) and phrase.strip():
            easy_phrase = phrase.strip()
        codes = bundle.get("reason_codes")
        clock = rep_time_text(bundle.get("scheduled_seconds"))
        if progress_basis:
            codes = list(codes) if isinstance(codes, (list, tuple)) else []
            if "pace_progress_proven_800" not in codes:
                codes.append("pace_progress_proven_800")
    elif template and _continuous(template):
        easy_phrase = easy_pace_phrase(easy_pace, easy_unit) if str(easy_pace or "").strip() else ""
        easy_unset = not easy_phrase
    return pace_why(
        template_id=template,
        reason_codes=codes,
        goal=goal,
        today_clock=clock,
        easy_phrase=easy_phrase,
        easy_unset=easy_unset,
        off=not template,
    )


def _reject_note(payload: dict) -> None:
    for key in _BANNED_NOTE_KEYS:
        if key in payload:
            raise ValueError("a why note stored a score")
    line = payload.get("line")
    if not isinstance(line, str) or "\n" in line or not line.strip():
        raise ValueError("a why note is not one line")
