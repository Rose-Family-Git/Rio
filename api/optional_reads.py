# optional_reads.py — optional page pieces fail loud, and the page still loads.

"""One helper for HR, bike, and device-lap reads that a screen can skip.

Expected unavailability is a warning. Auth failures stay 401. Anything
else is an error with a traceback. The fallback keeps the page up.
Logs name the feature and the error type. They do not include tokens,
emails, user ids, or row contents.
"""

from __future__ import annotations

import logging
import time

from api.errors import ApiError
from api.hr_consent import _missing_table
from ui.cloud_store import CloudAuthError
from ui.intervals_store import IntervalsStoreError

_LOG = logging.getLogger("rio.screens")
_WARN_EVERY_S = 600.0
_warned_at: dict[str, float] = {}


def reset_optional_warnings() -> None:
    """Clear the per-feature warning clock. Tests use this."""
    _warned_at.clear()


def _unavailable_message(message: str) -> bool:
    text = message.lower()
    return (
        "could not be loaded" in text
        or "could not be saved" in text
        or "run migration" in text
    )


def _expected_unavailable(exc: BaseException) -> bool:
    if isinstance(exc, IntervalsStoreError):
        return True
    if isinstance(exc, Exception) and _missing_table(exc):
        return True
    if isinstance(exc, ApiError) and exc.status == 503:
        return _unavailable_message(exc.message or str(exc))
    return False


def _warn_unavailable(feature: str, exc: BaseException) -> None:
    now = time.monotonic()
    last = _warned_at.get(feature)
    if last is not None and now - last < _WARN_EVERY_S:
        return
    _warned_at[feature] = now
    _LOG.warning("optional feature unavailable: %s: %s", feature, type(exc).__name__)


def log_compute_failure(feature: str) -> None:
    """A shape or code bug on data already loaded. The caller keeps its fallback."""
    _LOG.error("optional read failed: %s", feature, exc_info=True)


def optional_read(feature: str, fn, fallback):
    """Run one optional read. Auth errors re-raise. Other failures return fallback."""
    try:
        return fn()
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except ApiError as exc:
        if exc.status == 401:
            raise
        if _expected_unavailable(exc):
            _warn_unavailable(feature, exc)
            return fallback
        _LOG.error("optional read failed: %s", feature, exc_info=exc)
        return fallback
    except Exception as exc:
        if _expected_unavailable(exc):
            _warn_unavailable(feature, exc)
            return fallback
        _LOG.error("optional read failed: %s", feature, exc_info=exc)
        return fallback
