# warmup.py — warm-up, cool-down, and core notes for one session.

"""Display only. The same session always gets the same notes.

Easy runs get a short jog, leg swings, and a few light stretches.
Workout, quality, and long days keep the full warm-up, including
the active drills, the dynamic drills, and the strides.
A race day is the countdown: 45, 30, 20, 12, and 5 minutes before
the gun, then the cool-down. The reason code is race_warmup_blocks.
Nothing here is stored on the session, the template, or the plan.
"""

from __future__ import annotations

from engines.bike import day_kind

_COOLDOWN = (
    "Seated forward fold",
    "Seated figure-four each side",
    "Seated straddle",
    "Seated hip-flexor each side",
    "Seated calf stretch each side",
    "Seated hamstring each side",
    "Lying spinal twist each side",
)

_CORE = (
    "Plank",
    "Side plank each side",
    "Dead bug each side",
    "Bird-dog each side",
    "Glute bridge",
    "Bicycle crunch each side",
    "Reverse crunch",
    "Split-lunge jumps (low volume)",
)

_FULL_DRILLS = (
    (
        "Active drills (20–30 m each):",
        (
            "Arm swings forward and reverse",
            "Walking quad stretch",
            "Hamstring sweeps",
            "Lateral leg swings",
            "Alternating knee drops",
            "Rocking adductor stretch",
        ),
    ),
    (
        "Dynamic drills (20–30 m each):",
        (
            "A-skips",
            "B-skips",
            "Knee buffs",
            "Straight-leg bounds",
            "Lateral skips",
        ),
    ),
    ("Then:", ("4 × 100 m strides with walk-back",)),
)

_EASY_STRETCHES = (
    "Lateral leg swings",
    "Walking quad stretch",
    "Hamstring sweeps",
    "Easy calf stretch each side",
)

# Minutes before the gun. The copy below has one block for each.
RACE_WARMUP_MINUTES = (45, 30, 20, 12, 5)
RACE_WARMUP_REASON = "race_warmup_blocks"


def _block(title: str, lines: tuple[str, ...] = (), lead: tuple[str, ...] = (), groups: tuple[tuple[str, ...], ...] = ()) -> dict:
    return {
        "title": title,
        "lines": list(lines),
        "lead": list(lead),
        "groups": [list(group) for group in groups],
    }


def _cooldown() -> dict:
    return _block(
        "Cool-down",
        lead=("1 easy lap, then seated stretches for the full lower body:",),
        groups=(_COOLDOWN,),
    )


def _core() -> dict:
    return _block("Core", lead=("3 rounds of:",), groups=(_CORE,))


def _easy_warm() -> dict:
    return _block(
        "Warm-up",
        lines=("3–5 min easy jog",),
        lead=("Then leg swings and a few light stretches:",),
        groups=(_EASY_STRETCHES,),
    )


def _full_warm() -> dict:
    leads = tuple(lead for lead, _items in _FULL_DRILLS)
    groups = tuple(items for _lead, items in _FULL_DRILLS)
    return _block("Warm-up", lead=leads, groups=groups)


def _race_copy() -> dict[int, tuple]:
    active_lead, active_items = _FULL_DRILLS[0]
    dynamic_lead, dynamic_items = _FULL_DRILLS[1]
    return {
        45: (
            "45 min before",
            ("Easy jog, about 10–15 min. Stay relaxed.",),
            (),
            (),
        ),
        30: (
            "30 min before",
            (),
            (active_lead, dynamic_lead),
            (active_items, dynamic_items),
        ),
        20: (
            "20 min before",
            ("4 × 100 m strides with walk-back. Let the last two build.",),
            (),
            (),
        ),
        12: (
            "12 min before",
            ("Spikes on. 2 × 60 m at race feel, then walk back.",),
            (),
            (),
        ),
        5: (
            "5 min before",
            ("Walk to the line. Stay loose. No more strides.",),
            (),
            (),
        ),
    }


def race_warmup_blocks() -> list[dict]:
    """The race-day countdown and the cool-down. Same blocks every race."""
    copy = _race_copy()
    if tuple(copy) != RACE_WARMUP_MINUTES:
        raise ValueError("race warm-up blocks are not 45, 30, 20, 12, and 5")
    blocks = []
    for minutes in RACE_WARMUP_MINUTES:
        title, lines, leads, groups = copy[minutes]
        block = _block(title, lines=lines, lead=leads, groups=groups)
        block["minutes"] = minutes
        block["reason_code"] = RACE_WARMUP_REASON
        blocks.append(block)
    cool = _cooldown()
    cool["reason_code"] = RACE_WARMUP_REASON
    blocks.append(cool)
    return blocks


def prep_blocks(session: object) -> list[dict]:
    """The notes after the workout. Easy days skip drills and strides."""
    kind = day_kind(session)
    if kind == "easy":
        return [_easy_warm(), _cooldown(), _core()]
    if kind == "race":
        return race_warmup_blocks()
    return [
        _block("Pre-warm-up", lines=("1 × 800 m easy",)),
        _full_warm(),
        _cooldown(),
        _core(),
    ]


def prep_text(session: object) -> str:
    """The notes as plain lines, in order. Tests read this."""
    lines: list[str] = []
    for block in prep_blocks(session):
        lines.append(str(block["title"]))
        lines.extend(block["lines"])
        for index, lead in enumerate(block["lead"]):
            lines.append(lead)
            group = block["groups"][index] if index < len(block["groups"]) else []
            lines.extend(group)
    return "\n".join(lines)
