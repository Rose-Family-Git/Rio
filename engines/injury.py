# injury.py — easy, medium, and hard for a rebuilding area.

"""A selected area starts at the stored level. A date does not raise it.
A check-in raises it one step after 14 days. Stepping back stores the
lower level and starts the 14 days again.

No model. The dates are calendar days the caller already resolved.
"""

from __future__ import annotations

from datetime import date

LEVELS = ("easy", "medium", "hard")

# Selectable areas. Exercise text stays in the web app.
AREAS = frozenset(
    {
        "plantar-fascia",
        "ankle-sprain",
        "peroneal",
        "achilles",
        "soleus",
        "shins",
        "bone-stress",
        "patellar",
        "pfps",
        "it-band",
        "glute-med",
        "hip-flexors",
        "adductors",
        "high-hamstring",
        "hamstring-strain",
        "low-back",
    }
)

# Done marks. General prevention and the plyo block are not areas.
# Which days those blocks land on is the rule in web/lib/injury-content.ts.
BLOCKS = AREAS | {"general", "plyo"}

PERIOD_DAYS = 14

# Closed list. A read emits waiting. A check-in emits the rise. A step back emits the drop.
REASON_CHECK_IN = "injury_level_check_in"
REASON_WAITING = "injury_level_waiting"
REASON_STEP_BACK = "injury_step_back"
REASON_ORDER = (REASON_CHECK_IN, REASON_WAITING, REASON_STEP_BACK)


def _stored(stored: object, anchor: object, today: object) -> int:
    if isinstance(stored, bool) or not isinstance(stored, int) or stored not in (0, 1, 2):
        raise ValueError("level is not easy, medium, or hard")
    if not isinstance(anchor, date) or not isinstance(today, date):
        raise ValueError("level dates are calendar days")
    return stored


def level_index(stored: object, anchor: object, today: object) -> int:
    """The stored level. A date does not raise it. A future anchor stays there too."""
    return _stored(stored, anchor, today)


def level_due(stored: object, anchor: object, today: object) -> bool:
    """True when a check-in may raise the level by one step."""
    level = _stored(stored, anchor, today)
    if level >= 2 or anchor > today:
        return False
    return (today - anchor).days >= PERIOD_DAYS


def level_name(stored: object, anchor: object, today: object) -> str:
    return LEVELS[level_index(stored, anchor, today)]


def reason_codes(stored: object, anchor: object, today: object, fired: object = ()) -> list[str]:
    """Waiting when 14 days have passed and the stored level is still the old one.

    `fired` holds a code the route just stored, such as a check-in or a step back.
    """
    present: set[str] = set()
    if isinstance(fired, (list, tuple)) and not isinstance(fired, str):
        for code in fired:
            if code in REASON_ORDER:
                present.add(code)
    if level_due(stored, anchor, today):
        present.add(REASON_WAITING)
    return [code for code in REASON_ORDER if code in present]
