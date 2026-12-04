# test_flags.py — RIO_FEATURE_TEAMS defaults off; the allowlist narrows who passes.

"""No network. No athlete personal data. Reason codes stay on the gate."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.flags import (
    REASON_TEAMS_ALLOWED,
    REASON_TEAMS_FLAG_OFF,
    REASON_TEAMS_USER_NOT_ALLOWLISTED,
    feature_teams_enabled,
    parse_teams_users,
    teams_access,
    teams_allowed,
)
from api.settings import load_settings


def _clear_teams_env() -> dict[str, str | None]:
    previous = {
        "RIO_FEATURE_TEAMS": os.environ.get("RIO_FEATURE_TEAMS"),
        "RIO_FEATURE_TEAMS_USERS": os.environ.get("RIO_FEATURE_TEAMS_USERS"),
    }
    os.environ.pop("RIO_FEATURE_TEAMS", None)
    os.environ.pop("RIO_FEATURE_TEAMS_USERS", None)
    return previous


def _restore(previous: dict[str, str | None]) -> None:
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def test_teams_flag_defaults_off() -> None:
    previous = _clear_teams_env()
    try:
        if feature_teams_enabled():
            raise AssertionError("unset RIO_FEATURE_TEAMS must stay off")
        ok, reason = teams_access("ada@example.com")
        if ok or reason != REASON_TEAMS_FLAG_OFF:
            raise AssertionError((ok, reason))
        if teams_allowed("ada@example.com"):
            raise AssertionError("closed gate must refuse")
    finally:
        _restore(previous)


def test_teams_flag_truthy_values() -> None:
    for raw in ("1", "true", "TRUE", " yes ", "on"):
        if not feature_teams_enabled(raw):
            raise AssertionError(raw)
    for raw in ("", "0", "false", "no", "off", "maybe"):
        if feature_teams_enabled(raw):
            raise AssertionError(raw)


def test_empty_allowlist_passes_when_flag_on() -> None:
    ok, reason = teams_access("ada@example.com", enabled=True, users=frozenset())
    if not ok or reason != REASON_TEAMS_ALLOWED:
        raise AssertionError((ok, reason))


def test_allowlist_turns_teams_on_for_listed_users_only() -> None:
    users = parse_teams_users("Ada@Example.com, coach-user-id")
    if users != frozenset({"ada@example.com", "coach-user-id"}):
        raise AssertionError(users)
    allowed, reason = teams_access("ada@example.com", enabled=True, users=users)
    if not allowed or reason != REASON_TEAMS_ALLOWED:
        raise AssertionError((allowed, reason))
    by_id, id_reason = teams_access(user_id="Coach-User-Id", enabled=True, users=users)
    if not by_id or id_reason != REASON_TEAMS_ALLOWED:
        raise AssertionError((by_id, id_reason))
    denied, denied_reason = teams_access("other@example.com", enabled=True, users=users)
    if denied or denied_reason != REASON_TEAMS_USER_NOT_ALLOWLISTED:
        raise AssertionError((denied, denied_reason))


def test_settings_loads_teams_flags_from_the_environment() -> None:
    previous = _clear_teams_env()
    try:
        os.environ["RIO_FEATURE_TEAMS"] = "true"
        os.environ["RIO_FEATURE_TEAMS_USERS"] = "pilot@example.com"
        settings = load_settings("http://localhost:3000")
        if not settings.feature_teams:
            raise AssertionError(settings)
        if settings.feature_teams_users != frozenset({"pilot@example.com"}):
            raise AssertionError(settings.feature_teams_users)
    finally:
        _restore(previous)


def test_flags_module_stays_rules_only() -> None:
    source = (ROOT / "api" / "flags.py").read_text(encoding="utf-8")
    for banned in ("score", "probability", "readiness", "openai", "anthropic"):
        if banned in source:
            raise AssertionError(banned)
    for code in (
        REASON_TEAMS_FLAG_OFF,
        REASON_TEAMS_USER_NOT_ALLOWLISTED,
        REASON_TEAMS_ALLOWED,
    ):
        if code not in source:
            raise AssertionError(code)
