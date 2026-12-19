# test_strava_removed.py — STR-REMOVE-1. Strava is not a live source.

"""App code does not import a Strava client or name a strava.com host.

Every /strava/* API route is missing. Stored-row handling, the watch
warning, and historical docs may still say Strava.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from ui.cloud_store import MemoryDirectory

APP_ROOTS = (
    ROOT / "api",
    ROOT / "ui",
    ROOT / "web" / "app",
    ROOT / "web" / "components",
    ROOT / "web" / "lib",
    ROOT / "services",
    ROOT / "scripts",
    ROOT / "engines",
)
BANNED_IMPORTS = (
    "api.strava_flow",
    "api.strava_routes",
    "ui.strava",
    "ui.strava_store",
    "ui.strava_ui",
    "ui.plan_strava",
)
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".woff", ".woff2", ".ico"}


def _files() -> list[Path]:
    found = []
    for root in APP_ROOTS:
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix in SKIP_SUFFIXES:
                continue
            if "node_modules" in path.parts or ".next" in path.parts:
                continue
            if path.name.endswith(".test.ts") or path.name.endswith(".test.tsx") or path.name.endswith(".spec.ts"):
                continue
            found.append(path)
    return found


def test_app_code_does_not_import_a_strava_client_or_name_the_host() -> None:
    hits = []
    for path in _files():
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        lowered = text.casefold()
        if "strava.com" in lowered:
            hits.append(f"{path.relative_to(ROOT)}: strava.com")
        for table in ("strava_activities", "strava_tokens", "strava_oauth", "run_hr_streams"):
            if table in text:
                hits.append(f"{path.relative_to(ROOT)}: {table}")
        for name in BANNED_IMPORTS:
            if name in text:
                hits.append(f"{path.relative_to(ROOT)}: {name}")
    if hits:
        raise AssertionError(hits)


def test_strava_api_routes_are_missing() -> None:
    directory = MemoryDirectory()
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    client = TestClient(
        create_app(directory=directory, frontend_origin="http://localhost:3000", load_env=False),
        base_url="https://testserver",
    )
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    paths = (
        ("GET", "/strava/status"),
        ("GET", "/strava/connect"),
        ("GET", "/strava/callback"),
        ("POST", "/strava/disconnect"),
        ("POST", "/strava/sync"),
        ("GET", "/strava/reconnect"),
    )
    for method, path in paths:
        response = client.request(method, path, json={"scope": "recent"} if method == "POST" else None)
        if response.status_code != 404:
            raise AssertionError((method, path, response.status_code, response.text))
