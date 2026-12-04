# test_api_library_focus.py — GET /library/{id} focus card (D-SR3).

"""Name, description, sets and reps, Steps when present, purpose, and pace."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from ui.accounts import create_account
from ui.library import focus_card


def _signed(path: Path) -> TestClient:
    create_account(path, "ada@example.com", "correct-horse", "Ada")
    app = create_app(directory=None, accounts=path, frontend_origin="http://localhost:3000", load_env=False)
    client = TestClient(app, base_url="https://testserver")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    return client


def test_focus_card_order_and_fields() -> None:
    quality = focus_card("se_400_r90_x6")
    if quality is None or list(quality) != ["id", "name", "description", "sets_and_reps", "steps", "purpose", "pace"]:
        raise AssertionError(quality)
    if quality["steps"] is not None or "6 × 400 m" not in quality["sets_and_reps"]:
        raise AssertionError(quality)
    if quality["purpose"] != "build" or quality["pace"] in ("", "—"):
        raise AssertionError(quality)
    ladder = focus_card("an_up_400to800_r180_x3")
    if ladder is None or ladder["steps"] != ["400 m", "600 m", "800 m"]:
        raise AssertionError(ladder)
    if focus_card("aer_5000_r0_x1")["purpose"] != "recover":
        raise AssertionError("easy day purpose")
    if focus_card("rr_800_r0_x1")["purpose"] != "sharpen":
        raise AssertionError("race purpose")
    if focus_card("no_such_id") is not None:
        raise AssertionError("unknown id")


def test_library_focus_route(tmp_path: Path) -> None:
    client = _signed(tmp_path / "accounts.json")
    body = client.get("/library/se_400_r90_x6")
    if body.status_code != 200 or "Add to today" in body.text:
        raise AssertionError(body.text)
    text = body.text.lower()
    if "probability" in text or "readiness" in text or '"score"' in text:
        raise AssertionError(body.text)
    if client.get("/library/not_a_template").status_code != 404:
        raise AssertionError("missing id")
    ladder = client.get("/library/mv_up_40to120_r150_x4")
    if ladder.status_code != 200 or ladder.json()["steps"] != ["40 m", "60 m", "80 m", "120 m"]:
        raise AssertionError(ladder.text)
