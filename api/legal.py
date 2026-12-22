# legal.py — current Terms and Privacy version, acceptance, and the startup gate.

"""The version id covers both the Terms and the Privacy Policy.
Editing LEGAL_UPDATED alone does not re-prompt. Bumping LEGAL_VERSION does.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from api.errors import ApiError
from api.identity import Principal
from ui.accounts import last_key, read_record, write_record
from ui.cloud_store import CloudAuthError, MemoryDirectory, SupabaseDirectory

LEGAL_VERSION = "2026-12-v2"
LEGAL_UPDATED = "December 22, 2026"
TERMS_REQUIRED = "Please agree to the Terms and Privacy Policy to continue."
AGE_REQUIRED = "Confirm you are 13 or older."
LEGAL_RECORD = "rio.api.legal.v1"
SOURCES = ("signup", "signup_confirm", "google", "existing_user", "reprompt")

# Signed-in calls that stay open before the current version is accepted.
OPEN_PREFIXES = (
    "/health",
    "/auth/",
    "/username",
    "/legal",
)


def terms_required_body() -> dict:
    return {"code": "terms_required", "legal_version": LEGAL_VERSION}


def path_open_before_terms(path: str) -> bool:
    if path in ("/health", "/health/auth", "/username", "/auth"):
        return True
    return any(path == prefix.rstrip("/") or path.startswith(prefix) for prefix in OPEN_PREFIXES)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _blank() -> dict:
    return {"acceptances": [], "pending": None}


def _copy(raw: dict) -> dict:
    rows = []
    for item in raw.get("acceptances") or []:
        if isinstance(item, dict) and isinstance(item.get("legal_version"), str):
            rows.append(
                {
                    "legal_version": item["legal_version"],
                    "terms_updated": str(item.get("terms_updated") or ""),
                    "accepted_at": str(item.get("accepted_at") or ""),
                    "source": str(item.get("source") or ""),
                }
            )
    pending = raw.get("pending")
    kept = None
    if isinstance(pending, dict) and pending.get("legal_version") == LEGAL_VERSION:
        kept = {
            "legal_version": LEGAL_VERSION,
            "terms_updated": str(pending.get("terms_updated") or LEGAL_UPDATED),
            "source": "signup_confirm",
        }
    return {"acceptances": rows, "pending": kept}


def _hosted(directory) -> bool:
    """Real hosted tables. Test doubles keep acceptance in process memory."""
    if isinstance(directory, SupabaseDirectory):
        return True
    return getattr(directory, "rio_hosted_tables", False) is True


def _memory_bag(directory) -> dict:
    bag = getattr(directory, "api_legal", None)
    if not isinstance(bag, dict):
        bag = {}
        setattr(directory, "api_legal", bag)
    return bag


def _memory_state(directory, user_id: str) -> dict:
    bag = _memory_bag(directory)
    found = bag.get(user_id)
    if not isinstance(found, dict):
        found = _blank()
        bag[user_id] = found
    return _copy(found)


def _save_memory(directory, user_id: str, state: dict) -> None:
    _memory_bag(directory)[user_id] = _copy(state)


def _local_state(principal: Principal) -> dict:
    raw = read_record(principal.accounts_path, principal.email, principal.seal, LEGAL_RECORD)
    if not isinstance(raw, str) or not raw.strip():
        return _blank()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return _blank()
    if not isinstance(parsed, dict):
        return _blank()
    return _copy(parsed)


def _save_local(principal: Principal, state: dict) -> None:
    body = json.dumps(_copy(state), separators=(",", ":"), sort_keys=True)
    previous = last_key(principal.accounts_path, principal.email, principal.seal)
    write_record(principal.accounts_path, principal.email, principal.seal, LEGAL_RECORD, body)
    if isinstance(previous, str) and previous and previous != LEGAL_RECORD:
        kept = read_record(principal.accounts_path, principal.email, principal.seal, previous)
        if isinstance(kept, str) and kept:
            write_record(principal.accounts_path, principal.email, principal.seal, previous, kept)


def _rows(result) -> list:
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        return [data]
    return []


def _hosted_state(directory, token: str, user_id: str) -> dict:
    try:
        client = directory._user_client(token)
        rows = _rows(
            client.table("legal_acceptances")
            .select("legal_version,terms_updated,accepted_at,source")
            .eq("user_id", user_id)
            .execute()
        )
    except CloudAuthError:
        raise
    except Exception as exc:
        raise ApiError(503, "Terms acceptance could not be checked. Run migration 055.") from exc
    pending = _hosted_pending(directory, token)
    return _copy({"acceptances": rows, "pending": pending})


def _hosted_pending(directory, token: str) -> dict | None:
    reader = getattr(directory, "legal_pending", None)
    if not callable(reader):
        return None
    try:
        found = reader(token)
    except Exception:
        return None
    return found if isinstance(found, dict) else None


def _save_hosted_row(directory, token: str, user_id: str, row: dict) -> None:
    try:
        client = directory._user_client(token)
        client.table("legal_acceptances").insert({"user_id": user_id, **row}).execute()
    except CloudAuthError:
        raise
    except Exception as exc:
        text = str(exc).lower()
        if "duplicate" in text or "unique" in text or "23505" in text:
            return
        raise ApiError(503, "Terms acceptance could not be saved. Run migration 055.") from exc


def _clear_hosted_pending(directory, token: str) -> None:
    clearer = getattr(directory, "clear_legal_pending", None)
    if callable(clearer):
        try:
            clearer(token)
        except Exception:
            return


def _read_for(principal: Principal, directory) -> dict:
    if principal.kind == "local":
        return _local_state(principal)
    if principal.kind == "hosted" and isinstance(directory, MemoryDirectory):
        return _memory_state(directory, principal.user_id)
    if _hosted(directory) and isinstance(principal.token, str) and principal.token:
        return _hosted_state(directory, principal.token, principal.user_id)
    if directory is not None:
        return _memory_state(directory, principal.user_id)
    return _blank()


def accepted(principal: Principal, directory) -> bool:
    state = _read_for(principal, directory)
    return any(row.get("legal_version") == LEGAL_VERSION for row in state["acceptances"])


def status_payload(principal: Principal, directory) -> dict:
    apply_pending(principal, directory)
    state = _read_for(principal, directory)
    current = next((row for row in state["acceptances"] if row.get("legal_version") == LEGAL_VERSION), None)
    older = any(row.get("legal_version") != LEGAL_VERSION for row in state["acceptances"])
    return {
        "legal_version": LEGAL_VERSION,
        "legal_accepted": current is not None,
        "accepted_at": None if current is None else current.get("accepted_at"),
        "source": None if current is None else current.get("source"),
        "reprompt": current is None and older,
        "terms_updated": LEGAL_UPDATED,
    }


def _source_for(principal: Principal, directory, requested: str) -> str:
    state = _read_for(principal, directory)
    if any(row.get("legal_version") != LEGAL_VERSION for row in state["acceptances"]):
        return "reprompt"
    pending = state.get("pending")
    if isinstance(pending, dict) and pending.get("legal_version") == LEGAL_VERSION:
        return "signup_confirm"
    if requested in SOURCES:
        return requested
    if principal.kind == "hosted":
        return "existing_user"
    return "signup"


def accept(principal: Principal, directory, *, source: str = "") -> dict:
    apply_pending(principal, directory)
    if accepted(principal, directory):
        return status_payload(principal, directory)
    chosen = _source_for(principal, directory, source)
    row = {
        "legal_version": LEGAL_VERSION,
        "terms_updated": LEGAL_UPDATED,
        "accepted_at": _now(),
        "source": chosen,
    }
    state = _read_for(principal, directory)
    state["acceptances"] = [item for item in state["acceptances"] if item.get("legal_version") != LEGAL_VERSION]
    state["acceptances"].append(row)
    state["pending"] = None
    _write(principal, directory, state, row)
    return status_payload(principal, directory)


def _write(principal: Principal, directory, state: dict, row: dict) -> None:
    if principal.kind == "local":
        _save_local(principal, state)
        return
    if isinstance(directory, MemoryDirectory):
        _save_memory(directory, principal.user_id, state)
        user = directory.users.get(principal.user_id)
        if isinstance(user, dict):
            user.pop("legal_pending", None)
        return
    if _hosted(directory) and isinstance(principal.token, str) and principal.token:
        _save_hosted_row(directory, principal.token, principal.user_id, row)
        _clear_hosted_pending(directory, principal.token)
        return
    if directory is not None:
        _save_memory(directory, principal.user_id, state)
        return
    raise ApiError(503, "Terms acceptance could not be saved. Run migration 055.")


def record_signup(principal: Principal, directory, *, source: str) -> None:
    """Write the current version for a signup that already ticked the box."""
    if accepted(principal, directory):
        return
    row = {
        "legal_version": LEGAL_VERSION,
        "terms_updated": LEGAL_UPDATED,
        "accepted_at": _now(),
        "source": source if source in SOURCES else "signup",
    }
    state = _read_for(principal, directory)
    state["acceptances"].append(row)
    state["pending"] = None
    _write(principal, directory, state, row)


def store_pending(directory, user_id: str, token: str = "") -> None:
    pending = {
        "legal_version": LEGAL_VERSION,
        "terms_updated": LEGAL_UPDATED,
        "source": "signup_confirm",
    }
    if isinstance(directory, MemoryDirectory):
        user = directory.users.get(user_id)
        if isinstance(user, dict):
            user["legal_pending"] = pending
        state = _memory_state(directory, user_id)
        state["pending"] = pending
        _save_memory(directory, user_id, state)
        return
    writer = getattr(directory, "store_legal_pending", None)
    if callable(writer) and token:
        writer(token, pending)


def apply_pending(principal: Principal, directory) -> None:
    if accepted(principal, directory):
        return
    state = _read_for(principal, directory)
    pending = state.get("pending")
    if not isinstance(pending, dict) or pending.get("legal_version") != LEGAL_VERSION:
        if isinstance(directory, MemoryDirectory):
            user = directory.users.get(principal.user_id)
            raw = user.get("legal_pending") if isinstance(user, dict) else None
            if isinstance(raw, dict) and raw.get("legal_version") == LEGAL_VERSION:
                pending = raw
            else:
                return
        elif _hosted(directory) and isinstance(principal.token, str) and principal.token:
            pending = _hosted_pending(directory, principal.token)
            if not isinstance(pending, dict) or pending.get("legal_version") != LEGAL_VERSION:
                return
        else:
            return
    record_signup(principal, directory, source="signup_confirm")


def require_signup_accepted(legal_accepted: bool, legal_version: str, *, hosted: bool) -> None:
    """Hosted email signup refuses a missing or false box. Local signup still records the row."""
    if not hosted:
        return
    if legal_accepted is True and legal_version == LEGAL_VERSION:
        return
    raise ApiError(400, TERMS_REQUIRED)


def require_age_confirmed(age_confirmed: bool, *, hosted: bool) -> None:
    """Hosted email signup refuses a missing or false 13+ box. Local signup matches Terms."""
    if not hosted:
        return
    if age_confirmed is True:
        return
    raise ApiError(400, AGE_REQUIRED)


def attach_status(payload: dict, principal: Principal, directory) -> dict:
    apply_pending(principal, directory)
    payload["legal_accepted"] = accepted(principal, directory)
    payload["legal_version"] = LEGAL_VERSION
    return payload
