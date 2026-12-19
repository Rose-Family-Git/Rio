# weekly_digest.py — one weekly message for athletes who opted in.

"""Facts from the week review, plus coach picks and race days.

RIO_WEEKLY_DIGEST unset means this job sends nothing. The send day is
RIO_WEEKLY_DIGEST_DAY, and an unset day is Sunday (UTC). The sending key
is RIO_WEEKLY_DIGEST_KEY. While that key is empty the message waits.

Only profiles.weekly_email true is included. Each message uses that
account's own plan. A second run in the same week sends nothing after
the ledger row is stored.

Rules only. No model call.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from types import SimpleNamespace
from typing import Mapping
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

WEEKLY_OFF = "weekly_digest_off"
WEEKLY_WRONG_DAY = "weekly_digest_wrong_day"
WEEKLY_QUIET = "weekly_digest_quiet"
WEEKLY_UNCONFIGURED = "weekly_digest_unconfigured"
WEEKLY_SENT = "weekly_digest_sent"
WEEKLY_UNSENT = "weekly_digest_unsent"
WEEKLY_UNREADY = "weekly_digest_unready"

ENV_FLAG = "RIO_WEEKLY_DIGEST"
ENV_DAY = "RIO_WEEKLY_DIGEST_DAY"
ENV_KEY = "RIO_WEEKLY_DIGEST_KEY"
DEFAULT_SEND_DAY = "Sunday"

_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_ON = frozenset({"1", "true", "on"})
PAGE = 1000
SEND_URL = "https://api.resend.com/emails"
SENDER = "RIO <no-reply@riorunning.com>"
TEMPLATE = ROOT / "docs" / "email" / "weekly.html"

_BANNED = ("score", "probability", "readiness", "grade")


class DigestError(Exception):
    """A digest step failed. The message is the reason code and nothing else."""

    def __init__(self, reason_code: str) -> None:
        self.reason_code = reason_code
        super().__init__(reason_code)


def digest_enabled(environ: Mapping[str, str] | None = None) -> bool:
    """True only when the flag is 1, true, or on. Unset is off."""
    source = os.environ if environ is None else environ
    raw = source.get(ENV_FLAG, "")
    if not isinstance(raw, str):
        return False
    return raw.strip().lower() in _ON


def digest_send_day(environ: Mapping[str, str] | None = None) -> str:
    """The UTC weekday name. Unset or unknown uses Sunday."""
    source = os.environ if environ is None else environ
    raw = source.get(ENV_DAY, "")
    if not isinstance(raw, str):
        return DEFAULT_SEND_DAY
    wanted = raw.strip().lower()
    if not wanted:
        return DEFAULT_SEND_DAY
    for name in _WEEKDAYS:
        if name.lower() == wanted:
            return name
    return DEFAULT_SEND_DAY


def plan_weekly(
    bundles: list[dict],
    *,
    today: date,
    enabled: bool,
    send_day: str,
    origin: str,
    mail_ready: bool,
) -> dict:
    """Decide the messages for this UTC day.

    mail is omitted when the flag is off or today is not the send day.
    An opted-out account is left out. The same bundles and the same day
    return the same message text.
    """
    if not enabled:
        return _result(WEEKLY_OFF)
    if not isinstance(today, date) or today.weekday() != _weekday_index(send_day):
        return _result(WEEKLY_WRONG_DAY)
    mails: list[dict] = []
    for bundle in bundles or []:
        mail = _mail_for(bundle, today, origin)
        if mail is not None:
            mails.append(mail)
    mails.sort(key=lambda item: (str(item.get("user_id") or ""), str(item.get("week_key") or "")))
    if not mails:
        return _result(WEEKLY_QUIET)
    if not mail_ready:
        return _result(WEEKLY_UNCONFIGURED, mails)
    return _result(WEEKLY_SENT, mails)


def assemble(
    profiles: list[dict],
    plans: list[dict],
    activities: list[dict],
    bikes: list[dict],
    sends: list[dict],
) -> list[dict]:
    """One bundle per opted-in account, using only that account's rows."""
    opted = []
    for profile in profiles or []:
        if not isinstance(profile, dict) or profile.get("weekly_email") is not True:
            continue
        user_id = str(profile.get("id") or "")
        email = profile.get("email") if isinstance(profile.get("email"), str) else ""
        if not user_id or not _email_ok(email):
            continue
        opted.append((user_id, email.strip()))
    found: list[dict] = []
    for user_id, email in opted:
        plan_row = _newest([row for row in plans or [] if isinstance(row, dict) and str(row.get("user_id") or "") == user_id])
        plan = plan_row.get("plan") if isinstance(plan_row, dict) and isinstance(plan_row.get("plan"), dict) else {}
        actuals = plan_row.get("actuals") if isinstance(plan_row, dict) and isinstance(plan_row.get("actuals"), dict) else {}
        marks = plan_row.get("marks") if isinstance(plan_row, dict) and isinstance(plan_row.get("marks"), dict) else {}
        found.append(
            {
                "user_id": user_id,
                "email": email,
                "weekly_email": True,
                "current_time": _text(plan_row, "current_time"),
                "start_date": _text(plan_row, "start_date") or _text_dict(plan, "start_date"),
                "goal_time": _text(plan_row, "goal_time"),
                "goal_date": _text(plan_row, "goal_date") or _text_dict(plan, "goal_date"),
                "plan": plan,
                "actuals": actuals,
                "marks": marks,
                "activities": [_manual_activity(row) for row in activities or [] if _owned(row, user_id)],
                "bikes": [_bike_row(row) for row in bikes or [] if _owned(row, user_id)],
                "sent_weeks": sorted(
                    {
                        str(row.get("week_key"))
                        for row in sends or []
                        if _owned(row, user_id) and isinstance(row.get("week_key"), str) and row.get("week_key")
                    }
                ),
            }
        )
    found.sort(key=lambda item: item["user_id"])
    return found


def deliver(plan: dict, *, key: str, opener, record) -> str:
    """POST each message, then record the week. A closed plan sends nothing."""
    code = str(plan.get("reason_code") or WEEKLY_UNREADY)
    if code != WEEKLY_SENT:
        return code
    key_text = key.strip() if isinstance(key, str) else ""
    if not key_text or opener is None:
        return WEEKLY_UNCONFIGURED
    mails = plan.get("mails")
    if not isinstance(mails, list) or not mails:
        return WEEKLY_QUIET
    for mail in mails:
        if not isinstance(mail, dict):
            continue
        send_resend(mail, key_text, opener)
        if callable(record):
            record(str(mail.get("user_id") or ""), str(mail.get("week_key") or ""))
    return WEEKLY_SENT


def send_resend(mail: dict, key: str, opener=None) -> None:
    """POST one message. The key stays in the header and out of the error."""
    payload = json.dumps(
        {
            "from": SENDER,
            "to": [mail["to"]],
            "subject": mail["subject"],
            "html": mail["html"],
            "text": mail["text"],
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        SEND_URL,
        data=payload,
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(request, timeout=20) as response:
            status = getattr(response, "status", None)
            if status is None:
                status = getattr(response, "code", 200)
            if int(status) >= 400:
                raise DigestError(WEEKLY_UNSENT)
    except DigestError:
        raise
    except (HTTPError, URLError, TimeoutError, OSError):
        raise DigestError(WEEKLY_UNSENT) from None


def load_bundles(client) -> list[dict]:
    """Read opted-in accounts and each account's own season rows."""
    profiles = _pages(client, "profiles", "id,email,weekly_email", eqs=(("weekly_email", True),))
    plans: list[dict] = []
    activities: list[dict] = []
    bikes: list[dict] = []
    sends: list[dict] = []
    for profile in profiles:
        if not isinstance(profile, dict):
            continue
        user_id = str(profile.get("id") or "")
        if not user_id:
            continue
        plans.extend(_user_rows(client, "plans", "*", user_id, newest=True))
        activities.extend(
            _user_rows(
                client,
                "manual_activities",
                "user_id,activity_id,start_local,laps,source,reason_code",
                user_id,
            )
        )
        bikes.extend(_user_rows(client, "bike_sessions", "user_id,done_on,minutes", user_id))
        sends.extend(_user_rows(client, "weekly_digest_sends", "user_id,week_key", user_id))
    return assemble(profiles, plans, activities, bikes, sends)


def main(argv: list[str] | None = None) -> int:
    """Run one digest. Prints the reason code. Exit 1 when the send failed."""
    del argv
    if not digest_enabled():
        print(WEEKLY_OFF)
        return 0
    try:
        code = _run()
    except DigestError as exc:
        print(exc.reason_code)
        return 1 if exc.reason_code == WEEKLY_UNSENT else 0
    except Exception:
        print(WEEKLY_UNREADY)
        return 1
    print(code)
    return 0 if code != WEEKLY_UNSENT else 1


def _run() -> str:
    url = os.environ.get("RIO_SUPABASE_URL", "").strip()
    service = os.environ.get("RIO_SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url or not service:
        return WEEKLY_UNCONFIGURED
    from ui.cloud_store import supabase_client

    client = supabase_client(url, service)
    bundles = load_bundles(client)
    key = os.environ.get(ENV_KEY, "")
    key_text = key.strip() if isinstance(key, str) else ""
    origin = os.environ.get("RIO_FRONTEND_ORIGIN", "")
    plan = plan_weekly(
        bundles,
        today=datetime.now(timezone.utc).date(),
        enabled=True,
        send_day=digest_send_day(),
        origin=origin if isinstance(origin, str) else "",
        mail_ready=bool(key_text),
    )

    def record(user_id: str, week_key: str) -> None:
        if not user_id or not week_key:
            return
        client.table("weekly_digest_sends").insert(
            {
                "user_id": user_id,
                "week_key": week_key,
                "sent_at": datetime.now(timezone.utc).isoformat(),
            }
        ).execute()

    return deliver(plan, key=key_text, opener=urllib.request.urlopen, record=record)


def _mail_for(bundle: object, today: date, origin: str) -> dict | None:
    if not isinstance(bundle, dict) or bundle.get("weekly_email") is not True:
        return None
    user_id = bundle.get("user_id") if isinstance(bundle.get("user_id"), str) else ""
    email = bundle.get("email") if isinstance(bundle.get("email"), str) else ""
    if not user_id or not _email_ok(email):
        return None
    built = _content(bundle, today, origin)
    if built is None:
        return None
    subject, html, text, week_key = built
    sent = bundle.get("sent_weeks")
    if isinstance(sent, (list, tuple, set)) and week_key in sent:
        return None
    if _has_banned(subject) or _has_banned(html) or _has_banned(text):
        return None
    return {
        "user_id": user_id,
        "week_key": week_key,
        "to": email.strip(),
        "subject": subject,
        "html": html,
        "text": text,
    }


def _content(bundle: dict, today: date, origin: str) -> tuple[str, str, str, str] | None:
    review = _open_review(bundle, today)
    if review is None:
        return None
    week, body, sunday = review
    start = _text(bundle, "start_date") or _text_dict(bundle.get("plan"), "start_date")
    week_key = f"{start}:{week}"
    went = _lines(body.get("went_well"))
    watch = _lines(body.get("to_watch"))
    picks = _pick_lines(bundle.get("plan"), sunday)
    races = _race_lines(bundle.get("plan"), sunday)
    note = ""
    if not went and not watch and not picks and not races:
        note = "No listed line this week."
    title = f"Week {week}"
    span = f"{sunday.isoformat()} to {(sunday + timedelta(days=6)).isoformat()}"
    subject = f"Your RIO week {week}"
    text = _plain(title, span, went, watch, picks, races, note, bundle, origin)
    html = _html(title, span, went, watch, picks, races, note, bundle, origin)
    if not html or not text:
        return None
    return subject, html, text, week_key


def _open_review(bundle: dict, today: date) -> tuple[int, dict, date] | None:
    plan = bundle.get("plan")
    if not isinstance(plan, dict):
        return None
    start_text = _text(bundle, "start_date") or _text_dict(plan, "start_date")
    goal_text = _text(bundle, "goal_date") or _text_dict(plan, "goal_date")
    try:
        start = date.fromisoformat(start_text)
        date.fromisoformat(goal_text)
    except ValueError:
        return None
    length = plan.get("season_length_weeks")
    if isinstance(length, bool) or not isinstance(length, int) or length <= 0:
        return None
    season = SimpleNamespace(
        inputs=(
            _text(bundle, "current_time") or _text_dict(plan, "current_time"),
            start_text,
            _text(bundle, "goal_time") or _text_dict(plan, "goal_time"),
            goal_text,
        ),
        plan=plan,
        marks=bundle.get("marks") if isinstance(bundle.get("marks"), dict) else {},
        actuals=bundle.get("actuals") if isinstance(bundle.get("actuals"), dict) else {},
        activities=bundle.get("activities") if isinstance(bundle.get("activities"), list) else [],
        notes={},
        digest="",
    )
    try:
        from api.errors import ApiError
        from api.screens import plan_view

        view = plan_view(
            season,
            today,
            {},
            None,
            heart=None,
            learned=None,
            bikes=bundle.get("bikes") if isinstance(bundle.get("bikes"), list) else [],
        )
    except (ApiError, ValueError, TypeError, KeyError):
        return None
    reviews = view.get("week_reviews") if isinstance(view, dict) else None
    if not isinstance(reviews, dict):
        return None
    chosen: int | None = None
    body: dict | None = None
    for key, row in reviews.items():
        if not isinstance(row, dict) or row.get("shown") is not True:
            continue
        try:
            number = int(key)
        except (TypeError, ValueError):
            continue
        if chosen is None or number > chosen:
            chosen = number
            body = row
    if chosen is None or body is None:
        return None
    from ui.progress import week_sunday

    return chosen, body, week_sunday(start, chosen)


def _pick_lines(plan: object, sunday: date) -> list[str]:
    if not isinstance(plan, dict):
        return []
    picks = plan.get("rio_picks")
    if not isinstance(picks, dict):
        return []
    end = sunday + timedelta(days=6)
    lines: list[tuple[str, str]] = []
    names = _day_names(plan)
    for day, row in picks.items():
        if not isinstance(day, str) or not isinstance(row, dict):
            continue
        try:
            when = date.fromisoformat(day[:10])
        except ValueError:
            continue
        if not sunday <= when <= end:
            continue
        who = names.get(when.isoformat()) or _WEEKDAYS[when.weekday()]
        lines.append((when.isoformat(), f"{who} {when.isoformat()} is a coach pick."))
    lines.sort(key=lambda item: item[0])
    return [line for _, line in lines]


def _race_lines(plan: object, sunday: date) -> list[str]:
    if not isinstance(plan, dict):
        return []
    from ui.week_review import is_race_day, race_dates_of

    dates = race_dates_of(plan)
    end = sunday + timedelta(days=6)
    lines: list[tuple[str, str]] = []
    seen: set[str] = set()
    sessions = plan.get("sessions")
    if isinstance(sessions, list):
        for session in sessions:
            if not isinstance(session, dict) or not is_race_day(session, dates):
                continue
            day = _day(session.get("date"))
            if not day or day in seen:
                continue
            try:
                when = date.fromisoformat(day)
            except ValueError:
                continue
            if not sunday <= when <= end:
                continue
            seen.add(day)
            who = str(session.get("day_of_week") or "").strip() or _WEEKDAYS[when.weekday()]
            lines.append((day, f"{who} {day} is a race day."))
    for day in sorted(dates):
        if day in seen:
            continue
        try:
            when = date.fromisoformat(day[:10])
        except ValueError:
            continue
        if not sunday <= when <= end:
            continue
        lines.append((when.isoformat(), f"{_WEEKDAYS[when.weekday()]} {when.isoformat()} is a race day."))
    lines.sort(key=lambda item: item[0])
    return [line for _, line in lines]


def _plain(
    title: str,
    span: str,
    went: list[str],
    watch: list[str],
    picks: list[str],
    races: list[str],
    note: str,
    bundle: dict,
    origin: str,
) -> str:
    lines = ["Your week", title, span, ""]
    _section(lines, "Went well", went)
    _section(lines, "To watch", watch)
    _section(lines, "Coach picks", picks)
    _section(lines, "Race days", races)
    if note:
        lines.append(note)
        lines.append("")
    lines.append(_opt_out_text(bundle, origin))
    return "\n".join(lines).rstrip() + "\n"


def _section(lines: list[str], heading: str, rows: list[str]) -> None:
    if not rows:
        return
    lines.append(heading)
    for row in rows:
        lines.append(row)
    lines.append("")


def _html(
    title: str,
    span: str,
    went: list[str],
    watch: list[str],
    picks: list[str],
    races: list[str],
    note: str,
    bundle: dict,
    origin: str,
) -> str:
    template = _template()
    if not template:
        return ""
    filled = (
        template.replace("{{WEEK_TITLE}}", escape(title))
        .replace("{{WEEK_DATES}}", escape(span))
        .replace("{{WENT_WELL_BLOCK}}", _block("Went well", went))
        .replace("{{TO_WATCH_BLOCK}}", _block("To watch", watch))
        .replace("{{COACH_PICKS_BLOCK}}", _block("Coach picks", picks))
        .replace("{{RACE_DAYS_BLOCK}}", _block("Race days", races))
        .replace("{{NOTE_BLOCK}}", _note_block(note))
        .replace("{{UNSUBSCRIBE_BLOCK}}", _opt_out_html(bundle, origin))
    )
    return filled


def _block(heading: str, rows: list[str]) -> str:
    if not rows:
        return ""
    items = "".join(
        f'<li style="margin:0 0 6px;">{escape(row)}</li>' for row in rows
    )
    return (
        '<h2 style="margin:20px 0 8px;font-size:16px;line-height:1.3;font-weight:700;color:#121110;">'
        f"{escape(heading)}</h2>"
        '<ul style="margin:0;padding-left:20px;font-size:16px;line-height:1.5;color:#121110;">'
        f"{items}</ul>"
    )


def _note_block(note: str) -> str:
    if not note:
        return ""
    return f'<p style="margin:20px 0 0;font-size:16px;line-height:1.5;color:#121110;">{escape(note)}</p>'


def _opt_out_text(bundle: dict, origin: str) -> str:
    url = _opt_out_url(bundle, origin)
    if url:
        return "Weekly email is on. Turn it off.\n" + url
    return "Weekly email is on. Turn it off in Settings."


def _opt_out_html(bundle: dict, origin: str) -> str:
    url = _opt_out_url(bundle, origin)
    if url:
        href = escape(url, quote=True)
        return (
            '<p style="margin:0;font-size:14px;line-height:1.5;color:#6e6a64;">Weekly email is on. '
            f'<a href="{href}" style="color:#E25A32;">Turn it off.</a></p>'
        )
    return (
        '<p style="margin:0;font-size:14px;line-height:1.5;color:#6e6a64;">'
        "Weekly email is on. Turn it off in Settings.</p>"
    )


def _opt_out_url(bundle: dict, origin: str) -> str:
    base = origin.strip().rstrip("/") if isinstance(origin, str) else ""
    if not (base.startswith("https://") or base.startswith("http://")):
        return ""
    from api.weekly_email import configured, unsubscribe_path

    if not configured():
        return ""
    user_id = bundle.get("user_id") if isinstance(bundle.get("user_id"), str) else ""
    path = unsubscribe_path(user_id)
    if not path:
        return ""
    return base + path


def _template() -> str:
    try:
        return TEMPLATE.read_text(encoding="utf-8")
    except OSError:
        return ""


def _lines(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item]


def _day_names(plan: dict) -> dict[str, str]:
    names: dict[str, str] = {}
    sessions = plan.get("sessions")
    if not isinstance(sessions, list):
        return names
    for session in sessions:
        if not isinstance(session, dict):
            continue
        day = _day(session.get("date"))
        who = str(session.get("day_of_week") or "").strip()
        if day and who:
            names[day] = who
    return names


def _manual_activity(row: dict) -> dict:
    laps = row.get("laps") if isinstance(row.get("laps"), list) else []
    return {
        "id": str(row.get("activity_id") or ""),
        "date": _day(row.get("start_local")),
        "source": "rio",
        "reason_codes": ["activity_manual_run"],
        "reps": laps,
    }


def _bike_row(row: dict) -> dict:
    found = {
        "date": _day(row.get("done_on") or row.get("date")),
        "minutes": row.get("minutes"),
    }
    if row.get("strava_id"):
        found["strava_id"] = row.get("strava_id")
    return found


def _owned(row: object, user_id: str) -> bool:
    return isinstance(row, dict) and str(row.get("user_id") or "") == user_id


def _newest(rows: list[dict]) -> dict | None:
    if not rows:
        return None

    def _key(row: dict) -> tuple:
        updated = row.get("updated_at")
        ident = row.get("id")
        return ("" if not isinstance(updated, str) else updated, "" if ident is None else str(ident))

    return max(rows, key=_key)


def _text(row: object, key: str) -> str:
    if not isinstance(row, dict):
        return ""
    value = row.get(key)
    return value if isinstance(value, str) else ""


def _text_dict(row: object, key: str) -> str:
    return _text(row, key)


def _day(value: object) -> str:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        text = value.strip()
        if len(text) >= 10:
            try:
                date.fromisoformat(text[:10])
            except ValueError:
                return ""
            return text[:10]
    return ""


def _has_banned(text: str) -> bool:
    lowered = text.lower()
    return any(word in lowered for word in _BANNED)


def _weekday_index(name: str) -> int:
    if name not in _WEEKDAYS:
        name = DEFAULT_SEND_DAY
    return _WEEKDAYS.index(name)


def _result(reason: str, mails: list[dict] | None = None) -> dict:
    return {"reason_code": reason, "mails": list(mails or [])}


def _email_ok(value: object) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip()
    if text.count("@") != 1 or any(mark in text for mark in (" ", "\n", "\t")):
        return False
    local, _, host = text.partition("@")
    return bool(local) and "." in host and not host.startswith(".") and not host.endswith(".")


def _pages(client, table: str, columns: str, eqs: tuple = ()) -> list[dict]:
    rows: list[dict] = []
    start = 0
    while True:
        query = client.table(table).select(columns)
        for key, value in eqs:
            query = query.eq(key, value)
        found = query.range(start, start + PAGE - 1).execute()
        batch = found.data or []
        for row in batch:
            if isinstance(row, dict):
                rows.append(row)
        if len(batch) < PAGE:
            return rows
        start += PAGE


def _user_rows(client, table: str, columns: str, user_id: str, newest: bool = False) -> list[dict]:
    if newest:
        found = (
            client.table(table)
            .select(columns)
            .eq("user_id", user_id)
            .order("updated_at", desc=True)
            .limit(1)
            .execute()
        )
        batch = found.data or []
        return [row for row in batch if isinstance(row, dict)]
    return _pages(client, table, columns, eqs=(("user_id", user_id),))


if __name__ == "__main__":
    raise SystemExit(main())
