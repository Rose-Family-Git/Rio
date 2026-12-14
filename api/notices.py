# notices.py — one in-app note per coach-mode trigger. No mail.

"""Fixed sentences on team_notices. The table already stored a race or
event note. This module adds the other coach-mode triggers to that same
table.

A note is one sentence from TEXT. It does not carry a result, a pace, a
name of a body area, or any other health detail. Mail is not sent.
services.missed.hard_day decides a missed hard day. This module only
calls that function.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

ATHLETE_REASONS = (
    "coach_exercise_assigned",
    "coach_exercise_changed",
    "coach_athlete_notified",
    "coach_session_picked",
    "coach_session_unlocked",
    "coach_proposal_opened",
)

COACH_REASONS = (
    "coach_hard_day_missed",
    "coach_note_added",
    "coach_proposal_accepted",
    "coach_proposal_declined",
    "coach_member_left",
)

# The source page is not in the repo. These sentences are the in-app copy.
TEXT = {
    "coach_exercise_assigned": "Your coach assigned an exercise.",
    "coach_exercise_changed": "Your coach changed an exercise.",
    "coach_athlete_notified": "Your coach updated a race or an event.",
    "coach_session_picked": "Your coach picked a workout.",
    "coach_session_unlocked": "Your coach unlocked a day.",
    "coach_proposal_opened": "Your coach proposed a main race.",
    "coach_hard_day_missed": "An athlete missed a hard day.",
    "coach_note_added": "An athlete added a note.",
    "coach_proposal_accepted": "An athlete accepted a main race.",
    "coach_proposal_declined": "An athlete declined a main race.",
    "coach_member_left": "An athlete left the team.",
}

def _stamp() -> str:
    current = datetime.now(timezone.utc).replace(microsecond=0)
    return current.isoformat().replace("+00:00", "Z")


def _hosted(directory) -> bool:
    from ui.cloud_store import MemoryDirectory

    return (
        directory is not None
        and not isinstance(directory, MemoryDirectory)
        and hasattr(directory, "_user_client")
    )


def _missing_function(exc: BaseException) -> bool:
    text = " ".join(
        [
            str(exc),
            str(getattr(exc, "message", "") or ""),
            str(getattr(exc, "details", "") or ""),
        ]
    ).lower()
    return (
        "does not exist" in text
        or "could not find" in text
        or "schema cache" in text
        or "undefined function" in text
    )


def record(bag: dict, *, team_id: str, athlete_id: str, recipient_id: str, reason: str, event_id: str | None = None) -> dict | None:
    """Append one note. A reason outside TEXT writes nothing."""
    body = TEXT.get(reason)
    if not body or not team_id or not athlete_id or not recipient_id:
        return None
    notes = bag.get("notices")
    if not isinstance(notes, list):
        notes = []
        bag["notices"] = notes
    row = {
        "id": str(uuid4()),
        "team_id": team_id,
        "athlete_id": athlete_id,
        "recipient_id": recipient_id,
        "event_id": event_id,
        "reason_code": reason,
        "body": body,
        "created_at": _stamp(),
    }
    notes.append(row)
    return row


def _membership(bag: dict, athlete_id: str, *, status: str) -> tuple[str, str] | None:
    teams: dict[object, str] = {}
    for team in bag.get("teams") or []:
        if isinstance(team, dict):
            teams[team.get("id")] = str(team.get("coach_id") or "")
    found = None
    for row in bag.get("members") or []:
        if not isinstance(row, dict):
            continue
        if row.get("athlete_id") != athlete_id or row.get("status") != status:
            continue
        team_id = row.get("team_id")
        coach_id = teams.get(team_id) or ""
        if team_id and coach_id and coach_id != athlete_id:
            found = (str(team_id), coach_id)
    return found


def send_hosted(directory, token: str, athlete_id: str, reason: str) -> None:
    """One hosted note. A missing function leaves the earlier write in place."""
    if reason not in TEXT or not athlete_id or not token:
        return
    try:
        client = directory._user_client(token)
        client.rpc("team_notice_send", {"p_athlete_id": athlete_id, "p_reason": reason}).execute()
    except Exception as exc:
        if _missing_function(exc):
            return
        raise


def notify_coach(directory, token: str | None, athlete_id: str, reason: str) -> None:
    """Tell the coach. No active team means no note. Leaving uses the left row."""
    if reason not in COACH_REASONS or not athlete_id:
        return
    if _hosted(directory):
        if isinstance(token, str) and token:
            send_hosted(directory, token, athlete_id, reason)
        return
    bag = getattr(directory, "api_teams", None)
    if not isinstance(bag, dict):
        return
    status = "left" if reason == "coach_member_left" else "active"
    link = _membership(bag, athlete_id, status=status)
    if link is None:
        return
    record(bag, team_id=link[0], athlete_id=athlete_id, recipient_id=link[1], reason=reason)


def note_hard_miss(directory, token: str | None, athlete_id: str, plan: object, day: str) -> None:
    """One coach note when missed.py calls this day hard. The plan is not edited."""
    from services.missed import hard_day

    if not hard_day(plan, day):
        return
    notify_coach(directory, token, athlete_id, "coach_hard_day_missed")


def public_notices(rows: object, user_id: str) -> list:
    """Notes for this account only. The sentence is the fixed copy, not a stored free text."""
    if not isinstance(rows, list) or not user_id:
        return []
    found = []
    for row in rows:
        if not isinstance(row, dict) or row.get("recipient_id") != user_id:
            continue
        reason = row.get("reason_code")
        body = TEXT.get(reason) if isinstance(reason, str) else None
        ident = str(row.get("id") or "")
        if not body or not ident:
            continue
        found.append(
            {
                "id": ident,
                "body": body,
                "at": str(row.get("created_at") or ""),
                "reason_code": reason,
            }
        )
    return found
