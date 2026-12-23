# intervals_flow.py — Intervals.icu connect, callback, status, and disconnect.

"""Pure steps. The HTTP client and the store client are injected.

Tests pass a stand-in. This module does not open a socket unless the
live client is the one the route selected. Tokens are sealed through
the store. A response carries the connection prefs only.

The verifier is the oauth nonce. It is not put on the authorize URL.
There is no second grant. A hub activity is not written here.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from api.errors import ApiError
from api.insight_flow import reject_score
from api.intervals_config import (
    ENV_CLIENT_ID,
    ENV_CLIENT_SECRET,
    ENV_REDIRECT_URI,
    INTERVALS_USER_AGENT,
    configured,
    credential,
)
from ui.intervals_permission import INTERVALS_SCOPE
from ui.intervals_store import (
    IntervalsStoreError,
    connection_prefs,
    disconnect as drop_all,
    drop_oauth,
    get_oauth,
    put_connection,
    put_oauth,
    release_connection,
    server_tokens,
)

# 32 bytes, unpadded url-safe base64: 43 characters. RFC 7636 allows 43 to 128.
_RANDOM_BYTES = 32
# Intervals.icu requires the code to be exchanged within 2 minutes of the
# redirect, which the callback already does in the same request.
_OAUTH_MINUTES = 5
_CODE_LIMIT = 128
_READ_LIMIT = 65536
_HTTP_TIMEOUT = 20

AUTHORIZE_URL = "https://intervals.icu/oauth/authorize"
TOKEN_URL = "https://intervals.icu/api/oauth/token"
DISCONNECT_URL = "https://intervals.icu/api/v1/disconnect-app"

MSG_FAIL = "Intervals.icu could not be connected."
MSG_CANCEL = "Intervals.icu connect was cancelled."
MSG_EXPIRED = "Intervals.icu connect expired."
MSG_SAVED = "Intervals.icu could not be saved."
MSG_DISCONNECT = "Intervals.icu could not be disconnected."
MSG_ALREADY = "Intervals.icu is already connected."
MSG_NOT_CONNECTED = "Intervals.icu is not connected."
MSG_SCORE = "A plan with a score is rejected."

_QUERY_OK = frozenset({"code", "state", "error"})
_BANNED_KEYS = frozenset({"score", "probability", "readiness", "readiness_score"})


def connect(app, user_id: str) -> dict:
    """A new authorize URL. Already connected stays as it is."""
    _require_configured()
    return begin_connect(store_for(app), user_id, now=clock_for(app), reconnect=False)


def reconnect(app, user_id: str) -> dict:
    """A new authorize URL for an athlete who is already connected."""
    _require_configured()
    return begin_connect(store_for(app), user_id, now=clock_for(app), reconnect=True)


def callback(app, user_id: str, code: str, state: str, error: str, query: dict) -> dict:
    """Check the stored state, then exchange the code once."""
    _require_configured()
    return finish_callback(
        store_for(app),
        user_id,
        code,
        state,
        error,
        query,
        http=http_for(app),
        now=clock_for(app),
    )


def status(app, user_id: str) -> dict:
    """Prefs for this athlete, plus a sync fact when one is already stored."""
    _require_configured()
    prefs = read_status(store_for(app), user_id)
    from api.intervals_sync import describe_status

    return describe_status(
        store_for(app),
        user_id,
        prefs,
        getattr(app.state, "intervals_hub", None),
        getattr(app.state, "intervals_sync_error", ""),
    )


def attempt_sync(app, user_id: str, payload: object) -> dict:
    """One hub read, or the wait when the gate cannot run it now."""
    _require_configured()
    if payload is None or not isinstance(payload, dict):
        raise ApiError(400, MSG_FAIL)
    _refuse_banned(payload)
    if payload:
        raise ApiError(400, MSG_FAIL)
    from api.intervals_sync import run_test_sync

    return run_test_sync(app, store_for(app), user_id)


def disconnect(app, user_id: str, payload: object) -> dict:
    """Call disconnect-app, then remove the connection."""
    _require_configured()
    return finish_disconnect(store_for(app), user_id, payload, http=http_for(app))


def begin_connect(client, user_id: str, *, now: object, reconnect: bool) -> dict:
    """Store a state and a PKCE verifier. Return the authorize URL only."""
    _require_configured()
    try:
        prefs = connection_prefs(client, user_id)
    except IntervalsStoreError:
        raise ApiError(503, MSG_SAVED) from None
    if reconnect and not prefs["connected"]:
        raise ApiError(409, MSG_NOT_CONNECTED)
    if not reconnect and prefs["connected"]:
        raise ApiError(409, MSG_ALREADY)
    moment = _moment(now)
    verifier = _mint()
    state = _mint()
    if verifier == state:
        raise ApiError(400, MSG_FAIL)
    redirect = credential(ENV_REDIRECT_URI)
    expires = _stamp(moment + timedelta(minutes=_OAUTH_MINUTES))
    try:
        put_oauth(
            client,
            user_id,
            {
                "nonce": verifier,
                "state": state,
                "redirect_uri": redirect,
                "expires_at": expires,
            },
        )
    except IntervalsStoreError:
        raise ApiError(503, MSG_SAVED) from None
    url = _authorize_url(state, verifier)
    if verifier in url or "client_secret=" in url or "code_verifier=" in url:
        _drop(client, user_id)
        raise ApiError(400, MSG_FAIL)
    return {"url": url}


def finish_callback(
    client,
    user_id: str,
    code: object,
    state: object,
    error: object,
    query: object,
    *,
    http,
    now: object,
) -> dict:
    """Refuse a bad state. Exchange a good code in one request."""
    _require_configured()
    _refuse_query(query)
    if not isinstance(state, str) or not state or len(state) > 128:
        raise ApiError(400, MSG_FAIL, reason_code="intervals_state_invalid")
    try:
        saved = get_oauth(client, user_id)
    except IntervalsStoreError:
        raise ApiError(503, MSG_SAVED, reason_code="intervals_oauth_read_failed") from None
    if not isinstance(saved, dict) or saved.get("state") != state:
        raise ApiError(400, MSG_FAIL, reason_code="intervals_state_mismatch")
    if _expired(saved.get("expires_at"), _moment(now)):
        _drop(client, user_id)
        raise ApiError(400, MSG_EXPIRED, reason_code="intervals_oauth_expired")
    reason = error.strip() if isinstance(error, str) else ""
    if reason:
        _drop(client, user_id)
        if reason == "access_denied":
            raise ApiError(400, MSG_CANCEL, reason_code="intervals_oauth_cancelled")
        raise ApiError(400, MSG_FAIL, reason_code="intervals_oauth_error")
    if not _code_ok(code):
        _drop(client, user_id)
        raise ApiError(400, MSG_FAIL, reason_code="intervals_code_invalid")
    verifier = saved.get("nonce")
    redirect = saved.get("redirect_uri")
    if not isinstance(verifier, str) or not verifier or redirect != credential(ENV_REDIRECT_URI):
        _drop(client, user_id)
        raise ApiError(400, MSG_FAIL, reason_code="intervals_redirect_mismatch")
    _drop(client, user_id)
    _exchange(client, user_id, code, verifier, str(redirect), http)
    try:
        prefs = connection_prefs(client, user_id)
    except IntervalsStoreError:
        raise ApiError(503, MSG_SAVED, reason_code="intervals_prefs_read_failed") from None
    if not prefs.get("connected"):
        raise ApiError(400, MSG_FAIL, reason_code="intervals_not_connected_after_save")
    return prefs


def read_status(client, user_id: str) -> dict:
    """Prefs for this athlete. A token is not a field.

    A stored hub notice is added when one applies. A quiet account keeps
    the prefs keys only.
    """
    _require_configured()
    try:
        prefs = connection_prefs(client, user_id)
    except IntervalsStoreError:
        raise ApiError(503, MSG_SAVED) from None
    from api.intervals_notice import attach_notice

    return attach_notice(client, user_id, prefs)


def finish_disconnect(client, user_id: str, payload: object, *, http) -> dict:
    """Revoke at the hub, then drop the connection. Runs are optional."""
    _require_configured()
    delete_runs = _delete_runs(payload)
    token = _opened_token(client, user_id)
    if token:
        _revoke(http, token)
    try:
        if delete_runs:
            drop_all(client, user_id)
        else:
            release_connection(client, user_id)
    except IntervalsStoreError:
        raise ApiError(400, MSG_DISCONNECT) from None
    try:
        return connection_prefs(client, user_id)
    except IntervalsStoreError:
        raise ApiError(503, MSG_SAVED) from None


def store_for(app):
    """The injected store, or the service-role client. Never the anon key."""
    found = getattr(app.state, "intervals_client", None)
    if found is not None:
        return found
    directory = getattr(app.state, "directory", None)
    key = getattr(directory, "service_key", None) if directory is not None else None
    opener = getattr(directory, "_client", None) if directory is not None else None
    if not isinstance(key, str) or not key.strip() or not callable(opener):
        raise ApiError(503, MSG_SAVED)
    try:
        client = opener(key.strip())
    except Exception:
        client = None
    if client is None:
        raise ApiError(503, MSG_SAVED)
    return client


def http_for(app):
    """The injected client, or the live one when the route did not replace it."""
    found = getattr(app.state, "intervals_http", None)
    if found is not None:
        return found
    return _UrllibHttp()


def clock_for(app):
    """A test clock on the app, or None for the wall clock."""
    return getattr(app.state, "intervals_clock", None)


class _UrllibHttp:
    """One call. A transport error is a status of 0 and an empty body."""

    def send(self, method: str, url: str, form: dict | None, headers: dict | None):
        import json
        import urllib.error
        import urllib.parse
        import urllib.request

        data = None
        hdrs: dict[str, str] = {}
        for key, value in (headers or {}).items():
            if isinstance(key, str) and isinstance(value, str):
                hdrs[key] = value
        if form is not None:
            pairs = []
            for key, value in form.items():
                if not isinstance(key, str) or not isinstance(value, str):
                    return 0, {}
                pairs.append((key, value))
            data = urllib.parse.urlencode(pairs).encode("ascii")
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"
        if not any(key.casefold() == "user-agent" for key in hdrs):
            hdrs["User-Agent"] = INTERVALS_USER_AGENT
        request = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(request, timeout=_HTTP_TIMEOUT) as response:
                status = int(getattr(response, "status", 0))
                raw = response.read(_READ_LIMIT)
        except urllib.error.HTTPError as exc:
            status = int(getattr(exc, "code", 0) or 0)
            try:
                raw = exc.read(_READ_LIMIT)
            except Exception:
                raw = b""
        except Exception:
            return 0, {}
        if not isinstance(raw, (bytes, bytearray)):
            return status, {}
        try:
            body = json.loads(bytes(raw).decode("utf-8"))
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        return status, body


def _require_configured() -> None:
    if not configured():
        raise ApiError(404, "Not Found")


def _exchange(client, user_id: str, code: str, verifier: str, redirect: str, http) -> None:
    form = {
        "client_id": credential(ENV_CLIENT_ID),
        "client_secret": credential(ENV_CLIENT_SECRET),
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": redirect,
        "code_verifier": verifier,
    }
    failed = False
    result = None
    try:
        result = http.send("POST", TOKEN_URL, form, {"Accept": "application/json"})
    except Exception:
        failed = True
    if failed or not isinstance(result, tuple) or len(result) != 2:
        raise ApiError(400, MSG_FAIL, reason_code="intervals_token_transport")
    status, body = result
    if status != 200:
        if isinstance(status, int):
            http_code = f"intervals_token_http_{int(status)}"
        else:
            http_code = "intervals_token_http_unknown"
        raise ApiError(400, MSG_FAIL, reason_code=http_code)
    if not isinstance(body, dict):
        raise ApiError(400, MSG_FAIL, reason_code="intervals_token_bad_body")
    _refuse_banned(body)
    token = body.get("access_token")
    scope = body.get("scope")
    athlete = body.get("athlete")
    if not isinstance(scope, str) or scope.strip() != INTERVALS_SCOPE:
        raise ApiError(400, MSG_FAIL, reason_code="intervals_scope_mismatch")
    if not isinstance(athlete, dict):
        raise ApiError(400, MSG_FAIL, reason_code="intervals_athlete_missing")
    _refuse_banned(athlete)
    ident = _athlete_id(athlete.get("id"))
    if not _token_ok(token) or not ident:
        raise ApiError(400, MSG_FAIL, reason_code="intervals_token_or_athlete_invalid")
    secret = credential(ENV_CLIENT_SECRET)
    if token == secret or token == ident:
        raise ApiError(400, MSG_FAIL, reason_code="intervals_token_equals_secret")
    try:
        put_connection(
            client,
            user_id,
            access_token=token,
            athlete_id=ident,
            scope=INTERVALS_SCOPE,
        )
    except IntervalsStoreError as exc:
        store_code = getattr(exc, "code", None)
        if not isinstance(store_code, str) or not store_code:
            store_code = "unknown"
        raise ApiError(400, MSG_FAIL, reason_code=f"intervals_store_{store_code}") from None


def _revoke(http, token: str) -> None:
    try:
        http.send("DELETE", DISCONNECT_URL, None, {"Authorization": "Bearer " + token})
    except Exception:
        return


def _opened_token(client, user_id: str) -> str:
    try:
        prefs = connection_prefs(client, user_id)
    except IntervalsStoreError:
        return ""
    if not prefs.get("connected"):
        return ""
    try:
        opened = server_tokens(client, user_id)
    except IntervalsStoreError:
        return ""
    if not isinstance(opened, dict):
        return ""
    token = opened.get("access_token")
    if not _token_ok(token):
        return ""
    return token


def _delete_runs(payload: object) -> bool:
    if payload is None:
        return True
    if not isinstance(payload, dict):
        raise ApiError(400, MSG_DISCONNECT)
    _refuse_banned(payload)
    if any(key != "delete_runs" for key in payload):
        raise ApiError(400, MSG_DISCONNECT)
    if "delete_runs" not in payload:
        return True
    flag = payload["delete_runs"]
    if not isinstance(flag, bool):
        raise ApiError(400, MSG_DISCONNECT)
    return flag


def _refuse_query(query: object) -> None:
    if query is None:
        return
    if not isinstance(query, dict):
        raise ApiError(400, MSG_FAIL)
    _refuse_banned(query)


def _refuse_banned(value: object) -> None:
    reject_score(value)
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str) or _banned_key(key):
                raise ApiError(400, MSG_SCORE)
            _refuse_banned(item)
        return
    if isinstance(value, list):
        for item in value:
            _refuse_banned(item)


def _banned_key(key: str) -> bool:
    folded = key.casefold().replace("-", "_")
    if folded in _BANNED_KEYS:
        return True
    return "score" in folded or "probability" in folded or "readiness" in folded


def _athlete_id(ident: object) -> str:
    """A string or an integer, stored as text. A bool is not an integer."""
    if isinstance(ident, bool):
        return ""
    if isinstance(ident, int):
        text = str(ident)
    elif isinstance(ident, str):
        text = ident
    else:
        return ""
    if text.strip() != text or not text or len(text) > 80:
        return ""
    return text


def _token_ok(token: object) -> bool:
    if not isinstance(token, str) or not token or len(token) > 4000:
        return False
    if token.startswith("f2."):
        return False
    return not any(ch.isspace() or ord(ch) < 33 or ord(ch) == 127 for ch in token)


def _code_ok(code: object) -> bool:
    if not isinstance(code, str) or not code or len(code) > _CODE_LIMIT:
        return False
    return not any(ch.isspace() or ord(ch) < 33 or ord(ch) == 127 for ch in code)


def _mint() -> str:
    raw = secrets.token_urlsafe(_RANDOM_BYTES)
    if not 43 <= len(raw) <= 128:
        raise ApiError(400, MSG_FAIL)
    return raw


def _challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _authorize_url(state: str, verifier: str) -> str:
    from urllib.parse import quote, urlencode

    query = urlencode(
        (
            ("client_id", credential(ENV_CLIENT_ID)),
            ("redirect_uri", credential(ENV_REDIRECT_URI)),
            ("response_type", "code"),
            ("scope", INTERVALS_SCOPE),
            ("state", state),
            ("code_challenge", _challenge(verifier)),
            ("code_challenge_method", "S256"),
        ),
        quote_via=quote,
    )
    return AUTHORIZE_URL + "?" + query


def _drop(client, user_id: str) -> None:
    try:
        drop_oauth(client, user_id)
    except IntervalsStoreError:
        return


def _moment(now: object) -> datetime:
    if callable(now):
        now = now()
    if not isinstance(now, datetime):
        now = datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc).replace(microsecond=0)


def _stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _expired(stamp: object, moment: datetime) -> bool:
    if not isinstance(stamp, str):
        return True
    text = stamp.strip()
    if not text:
        return True
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except (ValueError, TypeError):
        return True
    if parsed.tzinfo is None:
        return True
    try:
        parsed = parsed.astimezone(timezone.utc)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        else:
            moment = moment.astimezone(timezone.utc)
    except (ValueError, TypeError):
        return True
    return moment >= parsed
