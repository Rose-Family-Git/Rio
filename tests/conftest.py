"""Accept the current Terms in existing API fixtures.

The gate stays on. Tests marked keep_terms_gate see the 403 until they accept.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.legal import LEGAL_VERSION

LEGAL = {
    "legal_accepted": True,
    "legal_version": LEGAL_VERSION,
    "age_confirmed_13_plus": True,
}


def pytest_configure(config):
    config.addinivalue_line("markers", "keep_terms_gate: do not auto-accept Terms after sign-in")


def _signed_in_path(path: str) -> bool:
    trimmed = path.split("?", 1)[0].rstrip("/")
    return trimmed.endswith("/auth/sign-up") or trimmed.endswith("/auth/sign-in") or trimmed.endswith(
        "/auth/google/id-token"
    ) or trimmed.endswith("/auth/google/callback")


@pytest.fixture(autouse=True)
def _accept_terms_in_fixtures(request, monkeypatch):
    if request.node.get_closest_marker("keep_terms_gate"):
        return

    original_request = TestClient.request
    original_post = TestClient.post

    def request_wrap(self, method, url, *args, **kwargs):
        path = str(url)
        if str(method).upper() == "POST" and path.split("?", 1)[0].rstrip("/").endswith("/auth/sign-up"):
            body = kwargs.get("json")
            if isinstance(body, dict) and "legal_accepted" not in body:
                kwargs["json"] = {**body, **LEGAL}
        response = original_request(self, method, url, *args, **kwargs)
        if response.status_code in (200, 302) and _signed_in_path(path):
            payload = {}
            try:
                payload = response.json()
            except Exception:
                payload = {}
            if not (isinstance(payload, dict) and payload.get("confirm") is True):
                try:
                    original_post(
                        self,
                        "/legal/accept",
                        json={"legal_version": LEGAL_VERSION, "age_confirmed_13_plus": True},
                    )
                except Exception:
                    pass
        return response

    monkeypatch.setattr(TestClient, "request", request_wrap)
