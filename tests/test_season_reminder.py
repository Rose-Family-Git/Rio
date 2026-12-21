# test_season_reminder.py — confirm, one send, unsubscribe, then the row is gone.

"""No network. The Resend key in tests is the single letter x.

RIO_SEASON_REMINDER unset sends nothing and the routes are missing.
A confirm click is required. The season reminder is sent once and the
row is deleted. Unsubscribe is one click and sends nothing.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.insight_flow import reject_score
from api.main import create_app
from api.reminders import router as reminder_router
import scripts.season_reminder as job
from services.reminders import (
    COLUMNS,
    CONFIRM_LEAD,
    CONFIRM_SUBJECT,
    CONFIRM_WAIT,
    ENV_FLAG,
    ENV_KEY,
    MISSING,
    OFF,
    PENDING,
    QUIET,
    REMINDER_HEADING,
    REMINDER_LINE,
    REMINDER_ONCE,
    REMINDER_SUBJECT,
    SENT,
    TEXT_CONFIRM_INVALID,
    TEXT_CONFIRMED,
    TEXT_REFUSED,
    TEXT_UNAVAILABLE,
    TEXT_UNSUBSCRIBE_INVALID,
    TEXT_UNSUBSCRIBED,
    TITLE_CONFIRMED,
    UNCONFIGURED,
    UNSENT,
    UNSUBSCRIBED,
    MemoryReminders,
    ReminderError,
    ServiceReminders,
    TEXT_UNAVAILABLE as UNAVAILABLE,
    clean_email,
    clean_name,
    confirm_token,
    deliver_due,
    hash_token,
    new_token,
    reminder_enabled,
    reminder_mail,
    request_reminder,
    unsubscribe_token,
)

ORIGIN = "http://localhost:3000"
EMAIL = "casey@example.com"
NAME = "Casey"
MIGRATION = ROOT / "supabase" / "migrations" / "044_season_reminders.sql"
_BANNED = ("score", "probability", "readiness", "grade")


class _Resp:
    def __init__(self, status: int = 200) -> None:
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> bool:
        return False


class _Open:
    def __init__(self, status: int = 200, fail_at: int | None = None) -> None:
        self.calls = []
        self.status = status
        self.fail_at = fail_at

    def __call__(self, request, timeout: int = 20):
        del timeout
        self.calls.append(request)
        if self.fail_at is not None and len(self.calls) == self.fail_at:
            raise TimeoutError()
        return _Resp(self.status)


class _Client:
    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}
        self.names: list[str] = []
        self.keys: list[tuple] = []

    def table(self, name: str) -> "_Query":
        self.names.append(name)
        return _Query(self, name)


class _Query:
    def __init__(self, client: _Client, name: str) -> None:
        self.client = client
        self.name = name
        self.action = "select"
        self.payload = None
        self.filters: list[tuple] = []
        self.start = 0

    def select(self, _columns: str) -> "_Query":
        self.action = "select"
        return self

    def insert(self, payload: dict) -> "_Query":
        self.action = "insert"
        self.payload = payload
        self.client.keys.append(tuple(sorted(payload)))
        return self

    def update(self, payload: dict) -> "_Query":
        self.action = "update"
        self.payload = payload
        return self

    def delete(self) -> "_Query":
        self.action = "delete"
        return self

    def eq(self, key: str, value: object) -> "_Query":
        self.filters.append((key, value))
        return self

    def limit(self, _count: int) -> "_Query":
        return self

    def range(self, start: int, _end: int) -> "_Query":
        self.start = start
        return self

    def execute(self) -> SimpleNamespace:
        if self.name != "season_reminders":
            raise AssertionError("table")
        rows = self.client.rows
        if self.action == "insert":
            row = dict(self.payload or {})
            if row.get("token_hash") in rows or any(item.get("email") == row.get("email") for item in rows.values()):
                error = RuntimeError("duplicate")
                error.code = "23505"
                raise error
            rows[row["token_hash"]] = row
            return SimpleNamespace(data=[dict(row)])
        matched = [row for row in rows.values() if _match(row, self.filters)]
        if self.action == "delete":
            for row in matched:
                rows.pop(row["token_hash"], None)
            return SimpleNamespace(data=[])
        if self.action == "update":
            for row in matched:
                row.update(self.payload or {})
            return SimpleNamespace(data=[dict(row) for row in matched])
        if self.start:
            matched = []
        return SimpleNamespace(data=[dict(row) for row in matched])


def _match(row: dict, filters: list[tuple]) -> bool:
    return all(row.get(key) == value for key, value in filters)


def _clear(monkeypatch) -> None:
    monkeypatch.delenv(ENV_FLAG, raising=False)
    monkeypatch.delenv(ENV_KEY, raising=False)


def _client(monkeypatch, store, opener) -> TestClient:
    _clear(monkeypatch)
    app = create_app(directory=None, frontend_origin=ORIGIN, load_env=False)
    app.state.reminder_store = store
    app.state.reminder_opener = opener
    return TestClient(app, base_url="https://testserver")


def _payload(request) -> dict:
    return json.loads(request.data.decode("utf-8"))


def _token(payload: dict, action: str) -> str:
    needle = f"/api/reminders/{action}?t="
    for line in str(payload.get("text") or "").splitlines():
        if needle in line:
            return line.split("t=", 1)[1].strip()
    raise AssertionError(action)


def _assert_missing(response) -> None:
    if response.status_code != 404 or response.json() != {"detail": "Not Found"}:
        raise AssertionError(response.status_code)
    folded = response.text.casefold()
    for banned in ("reminder", "email", "secret", *_BANNED):
        if banned in folded:
            raise AssertionError(banned)


def _row(email: str = EMAIL, *, confirmed: str | None = None, sent: str | None = None, name: str = NAME) -> dict:
    return {
        "token_hash": hash_token(new_token()),
        "name": name,
        "email": email,
        "confirmed_at": confirmed,
        "sent_at": sent,
    }


def test_flag_defaults_off_and_truthy_values_open_it(monkeypatch) -> None:
    _clear(monkeypatch)
    if reminder_enabled():
        raise AssertionError("unset flag must stay off")
    for raw in ("1", "true", "TRUE", " yes ", "on"):
        monkeypatch.setenv(ENV_FLAG, raw)
        if not reminder_enabled():
            raise AssertionError(raw)
    for raw in ("", "0", "false", "no", "off", "maybe"):
        monkeypatch.setenv(ENV_FLAG, raw)
        if reminder_enabled():
            raise AssertionError(raw)


def test_closed_flag_is_a_missing_path(monkeypatch) -> None:
    opener = _Open()
    client = _client(monkeypatch, MemoryReminders(), opener)
    paths = ("/reminders", "/reminders/", "/reminders/confirm", "/reminders/unsubscribe")
    for path in paths:
        for method in ("GET", "POST", "PUT", "PATCH", "DELETE"):
            _assert_missing(client.request(method, path, content=b"{", headers={"content-type": "application/json"}))
    if opener.calls:
        raise AssertionError("sent")
    monkeypatch.setenv(ENV_FLAG, "on")
    missing = client.get("/reminders")
    _assert_missing(missing)


def test_confirm_click_then_one_send_then_the_row_is_deleted(monkeypatch) -> None:
    store = MemoryReminders()
    opener = _Open()
    client = _client(monkeypatch, store, opener)
    monkeypatch.setenv(ENV_FLAG, "on")
    monkeypatch.setenv(ENV_KEY, "x")
    posted = client.post("/reminders", json={"name": "  Casey  ", "email": "Casey@Example.com"})
    if posted.status_code != 200 or posted.json() != {"ok": True, "reason_code": PENDING}:
        raise AssertionError(posted.status_code)
    if EMAIL in posted.text or opener.calls.__len__() != 1:
        raise AssertionError("confirm send")
    confirm = _payload(opener.calls[0])
    if confirm["subject"] != CONFIRM_SUBJECT or confirm["to"] != [EMAIL]:
        raise AssertionError("confirm")
    if EMAIL in confirm["html"] or EMAIL in confirm["text"]:
        raise AssertionError("address in confirm body")
    if CONFIRM_LEAD not in confirm["text"] or CONFIRM_WAIT not in confirm["text"]:
        raise AssertionError("confirm copy")
    if REMINDER_LINE in confirm["text"] or REMINDER_SUBJECT == confirm["subject"]:
        raise AssertionError("reminder sent early")
    if opener.calls[0].full_url != "https://api.resend.com/emails":
        raise AssertionError("url")
    if opener.calls[0].get_header("Authorization") != "Bearer x":
        raise AssertionError("key")
    token = _token(confirm, "confirm")
    unsub = _token(confirm, "unsubscribe")
    if token != unsub:
        raise AssertionError("token")
    page = client.get("/reminders/confirm", params={"t": token})
    if page.status_code != 200 or TEXT_CONFIRMED not in page.text or TITLE_CONFIRMED not in page.text:
        raise AssertionError(page.status_code)
    if EMAIL in page.text or token in page.text:
        raise AssertionError("page leaked")
    stamped = store.all_rows()
    if len(stamped) != 1 or not stamped[0]["confirmed_at"] or stamped[0]["sent_at"]:
        raise AssertionError("confirm stamp")
    again = client.get("/reminders/confirm", params={"t": token})
    if again.status_code != 200 or store.all_rows()[0]["confirmed_at"] != stamped[0]["confirmed_at"]:
        raise AssertionError("second click")
    if len(opener.calls) != 1:
        raise AssertionError("confirm sent the reminder")
    code = deliver_due(store, key="x", origin=ORIGIN, opener=opener)
    if code != SENT or store.all_rows() or len(opener.calls) != 2:
        raise AssertionError(code)
    reminder = _payload(opener.calls[1])
    if reminder["subject"] != REMINDER_SUBJECT or reminder["to"] != [EMAIL]:
        raise AssertionError("reminder")
    if EMAIL in reminder["html"] or EMAIL in reminder["text"]:
        raise AssertionError("address in reminder body")
    if f"{NAME}, {REMINDER_LINE}" not in reminder["text"] or REMINDER_ONCE not in reminder["html"]:
        raise AssertionError("reminder copy")
    if CONFIRM_WAIT in reminder["text"]:
        raise AssertionError("confirm copy in the reminder")
    header = reminder["headers"]["List-Unsubscribe"]
    if "/api/reminders/unsubscribe?t=" not in header:
        raise AssertionError("unsubscribe")
    if deliver_due(store, key="x", origin=ORIGIN, opener=opener) != QUIET or len(opener.calls) != 2:
        raise AssertionError("second run")
    closed = client.get("/reminders/unsubscribe", params={"t": _token(reminder, "unsubscribe")})
    if closed.status_code != 400 or TEXT_UNSUBSCRIBE_INVALID not in closed.text:
        raise AssertionError(closed.status_code)


def test_unsubscribe_before_the_send_deletes_the_row(monkeypatch) -> None:
    store = MemoryReminders()
    opener = _Open()
    client = _client(monkeypatch, store, opener)
    monkeypatch.setenv(ENV_FLAG, "on")
    monkeypatch.setenv(ENV_KEY, "x")
    posted = client.post("/reminders", json={"name": NAME, "email": EMAIL})
    if posted.status_code != 200:
        raise AssertionError(posted.status_code)
    token = _token(_payload(opener.calls[0]), "unsubscribe")
    page = client.post(
        "/reminders/unsubscribe",
        params={"t": token},
        headers={"accept": "application/json"},
    )
    if page.status_code != 200 or page.json() != {"ok": True, "reason_code": UNSUBSCRIBED}:
        raise AssertionError(page.status_code)
    if store.all_rows():
        raise AssertionError("row stayed")
    if confirm_token(store, token) != MISSING:
        raise AssertionError("confirm after unsubscribe")
    if deliver_due(store, key="x", origin=ORIGIN, opener=opener) != QUIET or len(opener.calls) != 1:
        raise AssertionError("sent after unsubscribe")
    repeat = client.get("/reminders/unsubscribe", params={"t": token})
    if repeat.status_code != 400 or TEXT_UNSUBSCRIBE_INVALID not in repeat.text:
        raise AssertionError(repeat.status_code)


def test_a_second_request_does_not_send_or_write(monkeypatch) -> None:
    store = MemoryReminders()
    opener = _Open()
    client = _client(monkeypatch, store, opener)
    monkeypatch.setenv(ENV_FLAG, "on")
    monkeypatch.setenv(ENV_KEY, "x")
    body = {"name": NAME, "email": EMAIL}
    first = client.post("/reminders", json=body)
    second = client.post("/reminders", json=body)
    if first.status_code != 200 or second.status_code != 200:
        raise AssertionError("status")
    if len(opener.calls) != 1 or len(store.all_rows()) != 1:
        raise AssertionError("duplicate")


def test_bad_input_and_score_keys_store_nothing(monkeypatch) -> None:
    store = MemoryReminders()
    opener = _Open()
    client = _client(monkeypatch, store, opener)
    monkeypatch.setenv(ENV_FLAG, "on")
    monkeypatch.setenv(ENV_KEY, "x")
    refused = (
        {"name": "", "email": EMAIL},
        {"name": "A" * 81, "email": EMAIL},
        {"name": "Casey <script>", "email": EMAIL},
        {"name": "Readiness", "email": EMAIL},
        {"name": NAME, "email": "not-an-email"},
        {"name": NAME},
    )
    for body in refused:
        response = client.post("/reminders", json=body)
        if response.status_code != 400 or response.json()["detail"] != TEXT_REFUSED:
            raise AssertionError(response.status_code)
        if EMAIL in response.text and body.get("email") == EMAIL:
            raise AssertionError("address in error")
    scored = client.post("/reminders", json={"name": NAME, "email": EMAIL, "readiness": 1})
    if scored.status_code != 400 or scored.json()["detail"] != "A plan with a score is rejected.":
        raise AssertionError(scored.status_code)
    grade = client.post("/reminders", json={"name": NAME, "email": EMAIL, "score": 1})
    if grade.status_code != 400:
        raise AssertionError(grade.status_code)
    junk = client.post("/reminders", content=b"{", headers={"content-type": "application/json"})
    if junk.status_code != 400:
        raise AssertionError(junk.status_code)
    if store.all_rows() or opener.calls:
        raise AssertionError("stored")
    if clean_name("  Casey  ") != NAME or clean_email("Casey@Example.com") != EMAIL:
        raise AssertionError("normalize")


def test_empty_key_and_failed_confirm_keep_no_row(monkeypatch) -> None:
    store = MemoryReminders()
    opener = _Open()
    client = _client(monkeypatch, store, opener)
    monkeypatch.setenv(ENV_FLAG, "on")
    closed = client.post("/reminders", json={"name": NAME, "email": EMAIL})
    if closed.status_code != 503 or closed.json()["reason_code"] != UNCONFIGURED:
        raise AssertionError(closed.status_code)
    if closed.json()["detail"] != TEXT_UNAVAILABLE or store.all_rows() or opener.calls:
        raise AssertionError("stored without a key")
    monkeypatch.setenv(ENV_KEY, "x")
    boom = _Open(fail_at=1)
    client.app.state.reminder_opener = boom
    failed = client.post("/reminders", json={"name": NAME, "email": EMAIL})
    if failed.status_code != 503 or failed.json()["reason_code"] != UNSENT:
        raise AssertionError(failed.status_code)
    if store.all_rows() or EMAIL in failed.text:
        raise AssertionError("row kept after a failed confirm")
    bare = create_app(directory=None, frontend_origin=ORIGIN, load_env=False)
    bare_client = TestClient(bare, base_url="https://testserver")
    missing = bare_client.post("/reminders", json={"name": NAME, "email": EMAIL})
    if missing.status_code != 503 or missing.json()["detail"] != UNAVAILABLE:
        raise AssertionError(missing.status_code)


def test_unconfirmed_rows_are_not_sent_and_a_failed_send_is_kept(monkeypatch) -> None:
    del monkeypatch
    store = MemoryReminders()
    waiting = _row()
    if not store.insert(waiting):
        raise AssertionError("insert")
    opener = _Open()
    if deliver_due(store, key="x", origin=ORIGIN, opener=opener) != QUIET or opener.calls:
        raise AssertionError("unconfirmed was sent")
    if confirm_token(store, "short") != MISSING:
        raise AssertionError("short token")
    done = _row(email="done@example.com", confirmed="2026-12-01T00:00:00+00:00", sent="2026-12-02T00:00:00+00:00")
    if not store.insert(done):
        raise AssertionError("sent row")
    if deliver_due(store, key="x", origin=ORIGIN, opener=opener) != QUIET or opener.calls:
        raise AssertionError("sent row was mailed again")
    if store.find_email("done@example.com") is not None:
        raise AssertionError("sent row was kept")
    if store.find_email(EMAIL) is None:
        raise AssertionError("unconfirmed row was deleted")
    live = store.find_email(EMAIL)
    confirm_token_hash = live["token_hash"]
    store.confirm(confirm_token_hash, "2026-12-14T00:00:00+00:00")
    failed = _Open(status=500)
    try:
        deliver_due(store, key="x", origin=ORIGIN, opener=failed)
    except ReminderError as exc:
        if exc.reason_code != UNSENT:
            raise AssertionError(exc.reason_code)
    else:
        raise AssertionError("a failed send returned")
    kept = store.get(confirm_token_hash)
    if kept is None or kept["sent_at"] or not kept["confirmed_at"]:
        raise AssertionError("failed send dropped the row")
    if deliver_due(store, key="", origin=ORIGIN, opener=_Open()) != UNCONFIGURED:
        raise AssertionError("empty key")
    mailed = (
        reminder_mail("Casey & Kim", EMAIL, ORIGIN, "a" * 32)
    )
    if mailed is None or "Casey &amp; Kim" not in mailed["html"] or "Casey & Kim" not in mailed["text"]:
        raise AssertionError("escape")
    if EMAIL in mailed["html"] or EMAIL in mailed["text"]:
        raise AssertionError("address in body")
    if request_reminder(store, name=NAME, email=EMAIL, origin="ftp://example.test", key="x", opener=_Open()) != UNCONFIGURED:
        raise AssertionError("bad origin")


def test_service_store_writes_the_five_columns_and_a_duplicate_is_quiet() -> None:
    client = _Client()
    store = ServiceReminders(client)
    token_hash = hash_token(new_token())
    row = {
        "token_hash": token_hash,
        "name": NAME,
        "email": EMAIL,
        "confirmed_at": None,
        "sent_at": None,
    }
    if not store.insert(row) or store.insert(dict(row)) or set(client.keys[0]) != set(COLUMNS.split(",")):
        raise AssertionError("columns")
    if "user_id" in client.keys[0] or any(name != "season_reminders" for name in client.names):
        raise AssertionError("account")
    if store.find_email(EMAIL) is None or store.confirm(token_hash, "2026-12-14T00:00:00+00:00") is not True:
        raise AssertionError("confirm")
    if store.confirm(token_hash, "2026-12-15T00:00:00+00:00") is not True:
        raise AssertionError("second confirm")
    found = store.get(token_hash)
    if found is None or found["confirmed_at"] != "2026-12-14T00:00:00+00:00":
        raise AssertionError("stamp moved")
    if unsubscribe_token(store, "not-a-token") != MISSING or not store.delete(token_hash):
        raise AssertionError("delete")
    if store.all_rows():
        raise AssertionError("left a row")


def test_script_prints_a_reason_code_and_not_an_address(monkeypatch, capsys) -> None:
    monkeypatch.delenv(ENV_FLAG, raising=False)
    if job.main([]) != 0 or capsys.readouterr().out.strip() != OFF:
        raise AssertionError("off")
    monkeypatch.setenv(ENV_FLAG, "on")
    monkeypatch.setenv(ENV_KEY, "x")
    monkeypatch.delenv("RIO_SUPABASE_URL", raising=False)
    monkeypatch.setenv("RIO_SUPABASE_SERVICE_ROLE_KEY", "x")

    def _boom(_url, _key):
        raise AssertionError("client")

    monkeypatch.setattr("ui.cloud_store.supabase_client", _boom)
    monkeypatch.setattr(urllib.request, "urlopen", _Open())
    if job.main([]) != 0 or capsys.readouterr().out.strip() != UNCONFIGURED:
        raise AssertionError("unconfigured")
    fake = _Client()
    token_hash = hash_token("b" * 32)
    fake.rows[token_hash] = {
        "token_hash": token_hash,
        "name": NAME,
        "email": EMAIL,
        "confirmed_at": "2026-12-14T00:00:00+00:00",
        "sent_at": None,
    }
    opener = _Open()
    monkeypatch.setenv("RIO_SUPABASE_URL", "https://example.test")
    monkeypatch.setenv("RIO_FRONTEND_ORIGIN", ORIGIN)
    monkeypatch.setattr("ui.cloud_store.supabase_client", lambda _url, _key: fake)
    monkeypatch.setattr(urllib.request, "urlopen", opener)
    if job.main([]) != 0:
        raise AssertionError("exit")
    captured = capsys.readouterr()
    if captured.out.strip() != SENT or "@" in captured.out or "@" in captured.err:
        raise AssertionError("printed")
    if len(opener.calls) != 1 or fake.rows:
        raise AssertionError("send once")
    reminder = _payload(opener.calls[0])
    if reminder["subject"] != REMINDER_SUBJECT or EMAIL in reminder["html"] or EMAIL in reminder["text"]:
        raise AssertionError("body")
    if job.main([]) != 0 or capsys.readouterr().out.strip() != QUIET or len(opener.calls) != 1:
        raise AssertionError("second run")
    pending = _Client()
    pending.rows[hash_token("c" * 32)] = {
        "token_hash": hash_token("c" * 32),
        "name": NAME,
        "email": EMAIL,
        "confirmed_at": None,
        "sent_at": None,
    }
    quiet = _Open()
    monkeypatch.setattr("ui.cloud_store.supabase_client", lambda _url, _key: pending)
    monkeypatch.setattr(urllib.request, "urlopen", quiet)
    if job.main([]) != 0 or capsys.readouterr().out.strip() != QUIET or quiet.calls:
        raise AssertionError("unconfirmed script send")
    if not pending.rows:
        raise AssertionError("unconfirmed row deleted")


def test_migration_docs_and_the_router_stay_in_their_files() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "create table if not exists public.season_reminders",
        "token_hash text primary key",
        "confirmed_at timestamptz",
        "sent_at timestamptz",
        "enable row level security",
        "revoke all on table public.season_reminders from public",
        "revoke all on table public.season_reminders from anon",
        "revoke all on table public.season_reminders from authenticated",
        "grant all on table public.season_reminders to service_role",
        "044 replaces the spec's 025",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    if "user_id" in lowered or "profiles" in lowered or "insert into" in lowered:
        raise AssertionError("account link or a written row")
    if "create policy" in lowered:
        raise AssertionError("client policy")
    rest = lowered.split("does not update team_notices", 1)[-1]
    if "team_notices" in rest:
        raise AssertionError("team_notices")
    for banned in _BANNED:
        if banned in lowered:
            raise AssertionError(banned)
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "044_season_reminders.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("readme")
    if "replaces the spec's 025" not in readme:
        raise AssertionError("025")
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for name in (ENV_FLAG, ENV_KEY):
        if f"{name}=" not in example:
            raise AssertionError(name)
        for line in example.splitlines():
            if line.startswith(name + "=") and line != name + "=":
                raise AssertionError(name)
    template = (ROOT / "docs" / "email" / "season-reminder.html").read_text(encoding="utf-8")
    for token in ("{{NAME}}", "{{UNSUBSCRIBE_BLOCK}}", REMINDER_HEADING, REMINDER_LINE, REMINDER_ONCE):
        if token not in template:
            raise AssertionError(token)
    for banned in _BANNED:
        if banned in template.lower():
            raise AssertionError(banned)
    cron = (ROOT / "docs" / "email" / "season-reminder-cron.md").read_text(encoding="utf-8")
    if "not in `render.yaml`" not in cron or "disabled" not in cron.lower():
        raise AssertionError("cron")
    blueprint = (ROOT / "render.yaml").read_text(encoding="utf-8")
    if "season_reminder" in blueprint or "rio-season-reminder" in blueprint:
        raise AssertionError("render.yaml gained a season reminder cron")
    main = (ROOT / "api" / "main.py").read_text(encoding="utf-8")
    if main.count("include_router(reminder_router)") != 1:
        raise AssertionError("router")
    for rel in ("api/routes.py", "api/season_service.py"):
        if "reminder" in (ROOT / rel).read_text(encoding="utf-8"):
            raise AssertionError(rel)
    flow = (ROOT / "api" / "insight_flow.py").read_text(encoding="utf-8")
    if "def reject_score(" not in flow:
        raise AssertionError("reject_score was removed")
    reject_score({"ok": True})
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(numbers) != len(set(numbers)) or 4 in numbers:
        raise AssertionError(names)
    if not names[-1].startswith("058_"):
        raise AssertionError(names[-1])
    for rel in ("api/reminders.py", "services/reminders.py", "scripts/season_reminder.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        if "logging." in text or "print(mail" in text or "print(email" in text or "print(row" in text:
            raise AssertionError(rel)
    app = create_app(directory=None, frontend_origin=ORIGIN, load_env=False)
    included = [route.include_context.included_router for route in app.routes]
    if included.count(reminder_router) != 1:
        raise AssertionError("mounted")
    for text in (
        TEXT_CONFIRMED,
        TEXT_CONFIRM_INVALID,
        TEXT_UNSUBSCRIBED,
        TEXT_UNSUBSCRIBE_INVALID,
        TEXT_UNAVAILABLE,
        TEXT_REFUSED,
        CONFIRM_LEAD,
        CONFIRM_WAIT,
        REMINDER_ONCE,
    ):
        for banned in _BANNED:
            if banned in text.lower():
                raise AssertionError(text)
