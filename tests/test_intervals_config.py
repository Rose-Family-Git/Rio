# test_intervals_config.py — the Intervals flag, empty placeholders, and a closed route.

"""No network. No stored credential. Test values are the single letter x.

A closed flag or a blank credential makes /intervals/* missing.
The schema, the nav, and Settings gain no connect control.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.intervals_config import (
    CREDENTIAL_NAMES,
    ENV_FLAG,
    configured,
    flag_on,
)
from api.intervals_routes import router as intervals_router
from api.main import create_app

_PATHS = (
    "/intervals",
    "/intervals/",
    "/intervals/oauth",
    "/intervals/webhook",
    "/intervals/oauth/callback",
)
_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
_TEXT_SUFFIXES = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".md",
    ".yml",
    ".yaml",
    ".json",
    ".html",
    ".sql",
    ".example",
    ".txt",
    ".toml",
    ".css",
    ".svg",
}
_SKIP_PARTS = {"node_modules", ".git", "__pycache__", ".next"}


def _clear(monkeypatch) -> None:
    monkeypatch.delenv(ENV_FLAG, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)


def _fill(monkeypatch, value: str = "x") -> None:
    for name in CREDENTIAL_NAMES:
        monkeypatch.setenv(name, value)


def _client() -> TestClient:
    app = create_app(directory=None, frontend_origin="http://localhost:3000", load_env=False)
    return TestClient(app, base_url="https://testserver")


def _assert_missing(response) -> None:
    if response.status_code != 404:
        raise AssertionError(response.status_code)
    if response.json() != {"detail": "Not Found"}:
        raise AssertionError(response.text)
    folded = response.text.casefold()
    for banned in ("interval", "secret", "webhook", "client", "readiness", "probability", "score"):
        if banned in folded:
            raise AssertionError(banned)


def test_flag_defaults_off(monkeypatch) -> None:
    _clear(monkeypatch)
    if flag_on() or configured():
        raise AssertionError("unset flag must stay off")


def test_flag_truthy_values(monkeypatch) -> None:
    _clear(monkeypatch)
    _fill(monkeypatch)
    for raw in ("1", "true", "TRUE", " yes ", "on"):
        monkeypatch.setenv(ENV_FLAG, raw)
        if not flag_on() or not configured():
            raise AssertionError(raw)
    for raw in ("", "0", "false", "no", "off", "maybe"):
        monkeypatch.setenv(ENV_FLAG, raw)
        if flag_on() or configured():
            raise AssertionError(raw)


def test_configured_needs_every_credential(monkeypatch) -> None:
    _clear(monkeypatch)
    monkeypatch.setenv(ENV_FLAG, "true")
    if configured():
        raise AssertionError("flag alone must stay closed")
    _fill(monkeypatch)
    if not configured():
        raise AssertionError("flag and four values must open")
    for blank in ("", "   "):
        for name in CREDENTIAL_NAMES:
            monkeypatch.setenv(name, blank)
            if configured():
                raise AssertionError(name)
            monkeypatch.setenv(name, "x")
        if not configured():
            raise AssertionError("restoring x must open again")
    _fill(monkeypatch, " x ")
    if not configured():
        raise AssertionError("surrounding spaces still count as set")
    monkeypatch.setenv(ENV_FLAG, "false")
    if configured():
        raise AssertionError("flag off closes a full set")


def test_intervals_paths_are_missing_when_closed(monkeypatch) -> None:
    _clear(monkeypatch)
    client = _client()
    for path in _PATHS:
        for method in _METHODS:
            _assert_missing(client.request(method, path, json={"n": "x"}))
    monkeypatch.setenv(ENV_FLAG, "on")
    for name in CREDENTIAL_NAMES:
        monkeypatch.setenv(name, "")
        for path in ("/intervals", "/intervals/webhook"):
            _assert_missing(client.get(path))
        monkeypatch.setenv(name, "x")


def test_configured_process_still_has_no_handler(monkeypatch) -> None:
    _clear(monkeypatch)
    monkeypatch.setenv(ENV_FLAG, "true")
    _fill(monkeypatch)
    if not configured():
        raise AssertionError("the guard case was not configured")
    client = _client()
    for path in _PATHS:
        _assert_missing(client.get(path))
        if path == "/intervals/webhook":
            refused = client.post(path, json={"n": "x"})
            if refused.status_code != 401 or refused.json() != {"detail": "Unauthorized"}:
                raise AssertionError(refused.text)
            if "interval" in refused.text.casefold():
                raise AssertionError(refused.text)
            continue
        _assert_missing(client.post(path, json={"n": "x"}))
    health = client.get("/health")
    if health.status_code != 200 or health.json() != {"ok": True}:
        raise AssertionError(health.text)


def test_guard_is_mounted_and_left_out_of_the_schema(monkeypatch) -> None:
    _clear(monkeypatch)
    app = create_app(directory=None, frontend_origin="http://localhost:3000", load_env=False)
    included = [route.include_context.included_router for route in app.routes]
    if intervals_router not in included:
        raise AssertionError("the guard router is not registered")
    mounted = sorted(route.path for route in intervals_router.routes)
    for path in ("/intervals", "/intervals/", "/intervals/{rest:path}"):
        if path not in mounted:
            raise AssertionError(mounted)
    for route in intervals_router.routes:
        if route.include_in_schema:
            raise AssertionError(route.path)
    schema = app.openapi()
    for path in schema.get("paths", {}):
        if path == "/intervals" or path.startswith("/intervals/"):
            raise AssertionError(path)
    guard = (ROOT / "api" / "intervals_routes.py").read_text(encoding="utf-8")
    if "configured()" not in guard:
        raise AssertionError("the guard does not check configured()")
    routes = (ROOT / "api" / "routes.py").read_text(encoding="utf-8")
    season = (ROOT / "api" / "season_service.py").read_text(encoding="utf-8")
    for source in (routes, season):
        if "intervals_router" in source or 'prefix="/intervals"' in source:
            raise AssertionError("the guard was added outside its module")


def test_env_example_placeholders_are_empty() -> None:
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for name in (ENV_FLAG, *CREDENTIAL_NAMES):
        if f"{name}=" not in example:
            raise AssertionError(name)
        for line in example.splitlines():
            if line.startswith(name + "=") and line != name + "=":
                raise AssertionError(name)
    web = ROOT / "web" / ".env.example"
    web_text = web.read_text(encoding="utf-8")
    for name in CREDENTIAL_NAMES:
        if name in web_text:
            raise AssertionError(name)


def test_modules_do_not_call_out_or_store_a_credential() -> None:
    for rel in ("api/intervals_config.py", "api/intervals_routes.py"):
        source = (ROOT / rel).read_text(encoding="utf-8")
        for banned in (
            "urllib",
            "requests",
            "httpx",
            "socket",
            "http.client",
            "access_token",
            "refresh_token",
            "read_setting",
            "st.secrets",
            "supabase",
            "score",
            "probability",
            "readiness",
        ):
            if banned in source:
                raise AssertionError((rel, banned))
    flow = (ROOT / "api" / "insight_flow.py").read_text(encoding="utf-8")
    if "def reject_score(" not in flow:
        raise AssertionError("reject_score was removed")
    migrations = ROOT / "supabase" / "migrations"
    named = sorted(
        path.name for path in migrations.iterdir() if "interval" in path.name.casefold()
    )
    # INT-01 still stores no credential. 043 is the service-role store from INT-02.
    # 045 is the backfill cursor from INT-06. 048 is the webhook cursor from INT-07.
    # 050 is the dedupe columns from INT-09. 052 raises the shared daily budget.
    # 054 stores the classification on intervals_activities.
    # 056 stores summary average and max heart rate on intervals_activities.
    # Any other intervals file is refused.
    allowed = {
        "043_intervals.sql",
        "045_intervals_backfill.sql",
        "048_intervals_webhook.sql",
        "050_intervals_dedupe.sql",
        "052_intervals_budget.sql",
        "054_intervals_classification.sql",
        "056_intervals_summary_hr.sql",
        "057_run_hr_samples.sql",
    }
    if "043_intervals.sql" not in named or any(name not in allowed for name in named):
        raise AssertionError(named)


def test_nothing_about_a_connection_shows_in_the_ui() -> None:
    for path in (ROOT / "web").rglob("*.tsx"):
        if any(part in _SKIP_PARTS for part in path.parts):
            continue
        text = path.read_text(encoding="utf-8")
        if 'href="/intervals"' in text or "href='/intervals'" in text:
            raise AssertionError(path)
    settings = (ROOT / "web" / "components" / "SettingsView.tsx").read_text(encoding="utf-8")
    streamlit = (ROOT / "ui" / "streamlit_app.py").read_text(encoding="utf-8")
    for label, text in (("settings", settings), ("streamlit", streamlit)):
        if "Connect Intervals" in text:
            raise AssertionError(label)


def _line_leaks(line: str) -> bool:
    """True when a credential name is assigned something other than empty or x."""
    names = "|".join(re.escape(name) for name in CREDENTIAL_NAMES)
    patterns = (
        rf"(?:{names})\s*=\s*['\"]?(?P<v1>[^'\"\s#]*)",
        rf"setenv\(\s*['\"](?:{names})['\"]\s*,\s*['\"](?P<v2>[^'\"]*)['\"]",
        rf"\[\s*['\"](?:{names})['\"]\s*\]\s*=\s*['\"](?P<v3>[^'\"]*)['\"]",
        rf"['\"](?:{names})['\"]\s*:\s*['\"](?P<v4>[^'\"]*)['\"]",
    )
    for pattern in patterns:
        for found in re.finditer(pattern, line):
            value = next(group for group in found.groups() if group is not None)
            if value not in {"", "x"}:
                return True
    return False


def _banned_literals() -> tuple[tuple[str, str], ...]:
    return (
        ("live key", "sk_" + "live_"),
        ("test key", "sk_" + "test_"),
        ("webhook signing", "wh" + "sec_"),
        ("cloud access key", "AK" + "IA"),
        ("github token", "gh" + "p_"),
        ("github fine token", "github_" + "pat_"),
        ("slack bot", "xo" + "xb-"),
        ("slack user", "xo" + "xp-"),
        ("private key", "BEGIN " + "PRIVATE KEY"),
        ("rsa key", "BEGIN " + "RSA PRIVATE KEY"),
        ("openssh key", "BEGIN " + "OPENSSH PRIVATE KEY"),
    )


def _tracked_text_files() -> list[Path]:
    listed = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    found: list[Path] = []
    for raw in listed.split(b"\0"):
        if not raw:
            continue
        rel = raw.decode("utf-8")
        path = ROOT / rel
        if path.suffix.lower() not in _TEXT_SUFFIXES:
            continue
        if any(part in _SKIP_PARTS for part in path.parts):
            continue
        if path.name == ".env":
            raise AssertionError("a .env file is tracked")
        found.append(path)
    return found


def test_credential_scanner_allows_only_empty_or_x() -> None:
    name = CREDENTIAL_NAMES[0]
    if _line_leaks(name + "=") or _line_leaks(name + "=x"):
        raise AssertionError("empty and x are the allowed values")
    if _line_leaks('ENV = "' + name + '"'):
        raise AssertionError("the name constant is not a credential")
    if not _line_leaks(name + "=" + "y"):
        raise AssertionError("a filled value must fail")
    if not _line_leaks('setenv("' + name + '", "' + "y" + '")'):
        raise AssertionError("a filled setenv must fail")
    if _line_leaks('setenv("' + name + '", "x")'):
        raise AssertionError("setenv x is allowed")


def test_repo_has_no_secret_literal() -> None:
    banned = _banned_literals()
    live_key = re.compile(r"sk-[A-Za-z0-9]{20,}")
    for path in _tracked_text_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(ROOT)
        for line in text.splitlines():
            if _line_leaks(line):
                raise AssertionError(f"{rel} sets an Intervals credential")
        for label, needle in banned:
            if needle in text:
                raise AssertionError(f"{rel} contains a {label}")
        if live_key.search(text):
            raise AssertionError(f"{rel} contains a live key")
