# flags.py — process feature flags. Values stay in the environment.

"""Roadmap F1. Flags default off. An allowlist can narrow who sees one.

Coach mode (teams) needs RIO_FEATURE_TEAMS on. When RIO_FEATURE_TEAMS_USERS
is set, only those emails or user ids pass. A closed gate is a missing
path, not an empty coach payload. Each check emits a reason code.
"""

from __future__ import annotations

import os
from typing import Iterable

from ui.accounts import normalize_email

ENV_TEAMS = "RIO_FEATURE_TEAMS"
ENV_TEAMS_USERS = "RIO_FEATURE_TEAMS_USERS"

REASON_TEAMS_FLAG_OFF = "teams_flag_off"
REASON_TEAMS_USER_NOT_ALLOWLISTED = "teams_user_not_allowlisted"
REASON_TEAMS_ALLOWED = "teams_allowed"


def _truthy(raw: object) -> bool:
    if not isinstance(raw, str):
        return False
    text = raw.strip().casefold()
    return text in {"1", "true", "yes", "on"}


def feature_enabled(name: str, raw: object | None = None) -> bool:
    """True when this RIO_FEATURE_* name is on. Unset and junk stay off."""
    if raw is None:
        raw = os.environ.get(name, "")
    return _truthy(raw)


def feature_teams_enabled(raw: object | None = None) -> bool:
    """RIO_FEATURE_TEAMS. Defaults off."""
    if raw is None:
        raw = os.environ.get(ENV_TEAMS, "")
    return _truthy(raw)


def parse_teams_users(raw: object | None = None) -> frozenset[str]:
    """Emails and user ids from RIO_FEATURE_TEAMS_USERS.

    Commas, semicolons, and whitespace separate entries. Emails are
    normalized. Other tokens stay as stripped casefold text so a hosted
    user id can match. Empty and junk entries are dropped.
    """
    if raw is None:
        raw = os.environ.get(ENV_TEAMS_USERS, "")
    if not isinstance(raw, str):
        return frozenset()
    found: set[str] = set()
    for part in raw.replace(";", ",").replace("\n", ",").split(","):
        token = part.strip()
        if not token:
            continue
        email = normalize_email(token)
        if email is not None:
            found.add(email)
            continue
        cleaned = token.casefold()
        if cleaned and len(cleaned) <= 128:
            found.add(cleaned)
    return frozenset(found)


def _identity_tokens(email: object = None, user_id: object = None) -> set[str]:
    tokens: set[str] = set()
    cleaned = normalize_email(email)
    if cleaned is not None:
        tokens.add(cleaned)
    if isinstance(user_id, str):
        text = user_id.strip().casefold()
        if text and len(text) <= 128:
            tokens.add(text)
    return tokens


def teams_access(
    email: object = None,
    user_id: object = None,
    *,
    enabled: object | None = None,
    users: Iterable[str] | None = None,
) -> tuple[bool, str]:
    """Whether this account may use coach/teams routes.

    Returns (allowed, reason_code). The process flag must be on. An empty
    allowlist means every signed-in caller may pass once the flag is on.
    When the allowlist is set, the email or user id has to match.
    """
    if enabled is None:
        on = feature_teams_enabled()
    elif isinstance(enabled, bool):
        on = enabled
    else:
        on = _truthy(enabled)
    if not on:
        return False, REASON_TEAMS_FLAG_OFF
    allowlist = frozenset(users) if users is not None else parse_teams_users()
    if not allowlist:
        return True, REASON_TEAMS_ALLOWED
    if _identity_tokens(email, user_id) & allowlist:
        return True, REASON_TEAMS_ALLOWED
    return False, REASON_TEAMS_USER_NOT_ALLOWLISTED


def teams_allowed(
    email: object = None,
    user_id: object = None,
    *,
    enabled: object | None = None,
    users: Iterable[str] | None = None,
) -> bool:
    """True only when teams_access allows this account."""
    ok, _reason = teams_access(email, user_id, enabled=enabled, users=users)
    return ok
