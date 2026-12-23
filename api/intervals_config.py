# intervals_config.py — Intervals.icu flag and server credentials.

"""configured() is true only when the flag is on and the four values are set.

The flag is RIO_FEATURE_INTERVALS. It defaults off. The four values are
RIO_INTERVALS_CLIENT_ID, RIO_INTERVALS_CLIENT_SECRET,
RIO_INTERVALS_WEBHOOK_SECRET, and RIO_INTERVALS_REDIRECT_URI.
POST /intervals/webhook reads that webhook secret. An empty value keeps
configured() false, so the route is missing.
Nothing here calls the network or stores a credential.
"""

from __future__ import annotations

import os

from api.flags import feature_enabled

ENV_FLAG = "RIO_FEATURE_INTERVALS"
ENV_CLIENT_ID = "RIO_INTERVALS_CLIENT_ID"
ENV_CLIENT_SECRET = "RIO_INTERVALS_CLIENT_SECRET"
ENV_WEBHOOK_SECRET = "RIO_INTERVALS_WEBHOOK_SECRET"
ENV_REDIRECT_URI = "RIO_INTERVALS_REDIRECT_URI"
INTERVALS_USER_AGENT = "RIO-Running/1.0"

CREDENTIAL_NAMES = (
    ENV_CLIENT_ID,
    ENV_CLIENT_SECRET,
    ENV_WEBHOOK_SECRET,
    ENV_REDIRECT_URI,
)


def flag_on() -> bool:
    """RIO_FEATURE_INTERVALS. Unset and junk stay off."""
    return feature_enabled(ENV_FLAG)


def _nonempty(name: str) -> bool:
    raw = os.environ.get(name, "")
    if not isinstance(raw, str):
        return False
    return bool(raw.strip())


def configured() -> bool:
    """True only when the flag is on and all four env values are non-empty."""
    if not flag_on():
        return False
    return all(_nonempty(name) for name in CREDENTIAL_NAMES)


def credential(name: str) -> str:
    """The stripped value for one of the four names. Empty when unset or unknown."""
    if name not in CREDENTIAL_NAMES:
        return ""
    raw = os.environ.get(name, "")
    if not isinstance(raw, str):
        return ""
    return raw.strip()
