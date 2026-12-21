# hr_suggest_store.py — persist runner-accepted LTHR and max-HR suggestion cards.

"""Shown cards survive reloads and other devices. Use, Keep mine, and dismiss
write decided_at and a 42-day cooldown. Suggestions never change workouts,
paces, or custom zone edges.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from api.errors import ApiError
from api.identity import Principal
from engines.heart_rate import parse_bpm
from engines.hr_suggest import (
    cooldown_until,
    lthr_candidate_from_streams,
    lthr_eligible,
    max_hr_candidate_from_streams,
    max_hr_eligible,
    suggestion_copy,
)
from ui.accounts import last_key, read_record, write_record
from ui.cloud_store import CloudAuthError, MemoryDirectory

SUGGEST_RECORD = "rio.api.hr_zone_suggestions.v1"
KINDS = ("lthr", "max_hr")
ACTIONS = {"use": "accepted", "keep": "kept", "dismiss": "dismissed", "kept": "kept", "dismissed": "dismissed"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def _hosted(directory) -> bool:
    return directory is not None and not isinstance(directory, MemoryDirectory) and hasattr(directory, "_user_client")


def _rows(result) -> list:
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        return [data]
    return []


def _memory_bag(directory) -> dict:
    bag = getattr(directory, "api_hr_zone_suggestions", None)
    if not isinstance(bag, dict):
        bag = {}
        setattr(directory, "api_hr_zone_suggestions", bag)
    return bag


def _copy_row(row: dict) -> dict:
    return {
        "kind": row.get("kind"),
        "suggested_bpm": row.get("suggested_bpm"),
        "current_bpm": row.get("current_bpm"),
        "status": row.get("status"),
        "shown_at": row.get("shown_at"),
        "decided_at": row.get("decided_at"),
        "cooldown_until": row.get("cooldown_until"),
    }


def _local_rows(principal: Principal) -> list:
    raw = read_record(principal.accounts_path, principal.email, principal.seal, SUGGEST_RECORD)
    if not isinstance(raw, str) or not raw.strip():
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [_copy_row(row) for row in parsed if isinstance(row, dict)]


def _save_local(principal: Principal, rows: list) -> None:
    body = json.dumps([_copy_row(row) for row in rows], separators=(",", ":"), sort_keys=True)
    previous = last_key(principal.accounts_path, principal.email, principal.seal)
    write_record(principal.accounts_path, principal.email, principal.seal, SUGGEST_RECORD, body)
    if isinstance(previous, str) and previous and previous != SUGGEST_RECORD:
        kept = read_record(principal.accounts_path, principal.email, principal.seal, previous)
        if isinstance(kept, str) and kept:
            write_record(principal.accounts_path, principal.email, principal.seal, previous, kept)


def _read_rows(principal: Principal, directory) -> list:
    if principal.kind == "local":
        return _local_rows(principal)
    if not isinstance(principal.token, str) or not principal.token:
        raise ApiError(401, "Sign in again.")
    if _hosted(directory):
        try:
            client = directory._user_client(principal.token)
            user_id = directory._token_user(client, principal.token)
            return [
                _copy_row(row)
                for row in _rows(
                    client.table("hr_zone_suggestions")
                    .select("kind,suggested_bpm,current_bpm,status,shown_at,decided_at,cooldown_until")
                    .eq("user_id", user_id)
                    .execute()
                )
            ]
        except CloudAuthError:
            raise
        except Exception as exc:
            raise ApiError(503, "Heart-rate suggestions could not be loaded. Run migration 058.") from exc
    user_id = directory.user_id(principal.token)
    found = _memory_bag(directory).get(user_id)
    return [_copy_row(row) for row in found] if isinstance(found, list) else []


def _write_rows(principal: Principal, directory, rows: list) -> None:
    stored = [_copy_row(row) for row in rows]
    if principal.kind == "local":
        _save_local(principal, stored)
        return
    if not isinstance(principal.token, str) or not principal.token:
        raise ApiError(401, "Sign in again.")
    if _hosted(directory):
        try:
            client = directory._user_client(principal.token)
            user_id = directory._token_user(client, principal.token)
            for row in stored:
                payload = {"user_id": user_id, **row}
                client.table("hr_zone_suggestions").upsert(payload, on_conflict="user_id,kind,shown_at").execute()
        except CloudAuthError:
            raise
        except Exception as exc:
            raise ApiError(503, "Heart-rate suggestions could not be saved. Run migration 058.") from exc
        return
    user_id = directory.user_id(principal.token)
    _memory_bag(directory)[user_id] = stored


def _kind_rows(rows: list, kind: str) -> list:
    return [row for row in rows if row.get("kind") == kind]


def _shown(rows: list, kind: str) -> dict | None:
    open_rows = [row for row in _kind_rows(rows, kind) if row.get("status") == "shown"]
    if not open_rows:
        return None
    open_rows.sort(key=lambda row: str(row.get("shown_at") or ""), reverse=True)
    return open_rows[0]


def _latest_decided(rows: list, kind: str) -> dict | None:
    decided = [row for row in _kind_rows(rows, kind) if row.get("status") in ("accepted", "kept", "dismissed")]
    if not decided:
        return None
    decided.sort(key=lambda row: str(row.get("decided_at") or row.get("shown_at") or ""), reverse=True)
    return decided[0]


def _in_cooldown(rows: list, kind: str, now: datetime) -> bool:
    latest = _latest_decided(rows, kind)
    if latest is None:
        return False
    until = _parse(latest.get("cooldown_until"))
    if until is None:
        decided = _parse(latest.get("decided_at"))
        until = cooldown_until(decided) if decided is not None else None
    if until is None:
        return False
    return now < until


def _public_card(row: dict) -> dict:
    kind = str(row.get("kind") or "")
    bpm = int(row.get("suggested_bpm") or 0)
    return {
        "kind": kind,
        "suggested_bpm": bpm,
        "current_bpm": int(row.get("current_bpm") or 0),
        "status": "shown",
        "shown_at": row.get("shown_at"),
        "copy": suggestion_copy(kind, bpm),
        "use_label": f"Use {bpm} bpm",
        "keep_label": "Keep mine",
        "equal_weight": True,
    }


def _current_for(kind: str, profile: dict) -> int | None:
    if kind == "lthr":
        value = parse_bpm(profile.get("lthr"))
    else:
        value = parse_bpm(profile.get("max_hr"))
    if value is None:
        return None
    return int(value)


def refresh_suggestions(principal: Principal, directory, profile: dict, *, now: datetime | None = None) -> list:
    """Return currently shown cards, creating a shown row when a candidate is eligible."""
    if profile.get("no_monitor") is True:
        return []
    clock = now or _now()
    try:
        rows = _read_rows(principal, directory)
    except ApiError:
        return []
    cards = []
    streams = []
    from api.hr_consent import opted_in, read_streams

    if opted_in(principal, directory):
        try:
            streams = read_streams(principal, directory)
        except ApiError:
            streams = []
    changed = False
    for kind in KINDS:
        shown = _shown(rows, kind)
        if shown is not None:
            cards.append(_public_card(shown))
            continue
        if _in_cooldown(rows, kind, clock):
            continue
        current = _current_for(kind, profile)
        if current is None or not streams:
            continue
        if kind == "lthr":
            found = lthr_candidate_from_streams(streams)
            if found is None:
                continue
            verdict = lthr_eligible(
                current_bpm=current,
                candidate_bpm=found["candidate_bpm"],
                clean_share=found["clean_share"],
                steady_minutes=found["steady_minutes"],
            )
        else:
            found = max_hr_candidate_from_streams(streams, now=clock)
            if found is None:
                continue
            verdict = max_hr_eligible(
                current_bpm=current,
                candidate_bpm=found["candidate_bpm"],
                sessions_within_60_days=found["sessions_within_60_days"],
            )
        if not verdict.get("show_card"):
            continue
        row = {
            "kind": kind,
            "suggested_bpm": int(verdict["suggested_bpm"]),
            "current_bpm": current,
            "status": "shown",
            "shown_at": _iso(clock),
            "decided_at": None,
            "cooldown_until": None,
        }
        rows.append(row)
        cards.append(_public_card(row))
        changed = True
    if changed:
        try:
            _write_rows(principal, directory, rows)
        except ApiError:
            pass
    return cards


def decide_suggestion(principal: Principal, directory, kind: object, action: object, *, now: datetime | None = None) -> dict:
    if kind not in KINDS:
        raise ApiError(400, "That suggestion could not be saved.")
    status = ACTIONS.get(str(action or "").strip().lower())
    if status is None:
        raise ApiError(400, "That suggestion could not be saved.")
    clock = now or _now()
    rows = _read_rows(principal, directory)
    shown = _shown(rows, str(kind))
    if shown is None:
        raise ApiError(400, "That suggestion is no longer open.")
    decided = _iso(clock)
    until = _iso(cooldown_until(clock))
    for row in rows:
        if row is shown or (
            row.get("kind") == shown.get("kind")
            and row.get("shown_at") == shown.get("shown_at")
            and row.get("status") == "shown"
        ):
            row["status"] = status
            row["decided_at"] = decided
            row["cooldown_until"] = until
            shown = row
            break
    _write_rows(principal, directory, rows)
    return {
        "kind": shown.get("kind"),
        "suggested_bpm": shown.get("suggested_bpm"),
        "current_bpm": shown.get("current_bpm"),
        "status": status,
        "shown_at": shown.get("shown_at"),
        "decided_at": decided,
        "cooldown_until": until,
        "cooldown_days": 42,
    }
