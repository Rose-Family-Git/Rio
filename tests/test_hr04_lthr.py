# test_hr04_lthr.py — optional LTHR zones, suggestion cards, and Strava cleanup.

"""Synthetic data only. Golden fixtures stay byte-for-byte with main."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.hr_consent import seed_stream_for_tests
from api.main import create_app
from engines.heart_rate import lthr_zones_for, profile_from_stored, zones_for
from engines.hr_stream import pack_samples
from engines.hr_suggest import (
    cooldown_until,
    highest_30s_median,
    lthr_eligible,
    max_hr_candidate_from_streams,
    max_hr_eligible,
)
from engines.zone_time import zone_report
from ui.cloud_store import MemoryDirectory

ORIGIN = "http://localhost:3000"
MIGRATIONS = ROOT / "supabase" / "migrations"
GOLDEN = ROOT / "tests" / "fixtures" / "hr_golden"
FIXTURE = GOLDEN / "hr04_lthr.json"


def _client(directory=None) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _sign_up(directory: MemoryDirectory, email: str = "ada@example.com") -> TestClient:
    directory.sign_up(email, "correct-horse", "Ada")
    client = _client(directory)
    signed = client.post("/auth/sign-in", json={"email": email, "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    return client


def _cases() -> dict[str, dict]:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return {case["id"]: case for case in payload["cases"]}


def _edges(zones: list) -> list[tuple[int, int, int, str]]:
    return [(row["zone"], row["low_bpm"], row["high_bpm"], row["name"]) for row in zones]


def _steady_samples(seconds: int, bpm: int, peak: int | None = None) -> list[dict]:
    samples = []
    for index in range(seconds):
        hr = peak if peak is not None and index >= seconds - 30 else bpm
        samples.append({"t_s": index, "hr": hr, "cadence_spm": 168, "speed_mps": 3.2})
    return samples


def _packed_row(activity_id: str, samples: list[dict], started: datetime) -> dict:
    packed = pack_samples({"samples": samples, "cadence_unit": "spm"})
    return {
        "activity_id": activity_id,
        "source": "fit",
        "started_at": started.isoformat(),
        "samples": packed,
        "cadence_unit": "spm",
        "sample_count": len(samples),
        "encoding": "packed-v1-gzip",
    }


def _series(times: list[int], rates: list[int]) -> dict:
    return {"time": times, "hr": rates, "flags": ["clean"] * len(times)}


def _seed(directory: MemoryDirectory, user_id: str, activity_id: str, samples: list[dict], started: datetime) -> None:
    packed = pack_samples({"samples": samples, "cadence_unit": "spm"})
    seed_stream_for_tests(
        directory,
        user_id,
        {
            "activity_id": activity_id,
            "source": "fit",
            "started_at": started.isoformat(),
            "samples": packed,
            "cadence_unit": "spm",
            "sample_count": len(samples),
            "encoding": "packed-v1-gzip",
        },
    )


def test_golden_files_stay_present_and_synthetic() -> None:
    required = [
        GOLDEN / "README.md",
        GOLDEN / "manifest.json",
        GOLDEN / "hr03_quality.json",
        GOLDEN / "hr04_lthr.json",
        GOLDEN / "hr05_hints.json",
        ROOT / "tests" / "test_hr_golden_fixtures.py",
    ]
    for path in required:
        if not path.is_file():
            raise AssertionError(path)
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if payload.get("synthetic") is not True or payload.get("spec") != "HR-04":
        raise AssertionError(payload)


def test_lthr_zones_match_golden_edges_and_cover_every_bpm() -> None:
    from engines.zone_time import _slot

    for case in _cases().values():
        if not str(case["id"]).endswith("-edges"):
            continue
        body = lthr_zones_for(case["inputs"]["lthr"])
        got = [
            {"zone": row["zone"], "name": row["name"], "low_bpm": row["low_bpm"], "high_bpm": row["high_bpm"]}
            for row in body["zones"]
        ]
        if got != case["expected"]["zones"]:
            raise AssertionError((case["id"], got, case["expected"]["zones"]))
        if body["cut_points"] != case["expected"]["cut_points"]:
            raise AssertionError((case["id"], body["cut_points"]))
    for lthr in range(100, 221):
        zones = lthr_zones_for(lthr)["zones"]
        if zones[0]["low_bpm"] != 30 or zones[-1]["high_bpm"] != 230:
            raise AssertionError((lthr, zones))
        for index in range(4):
            if zones[index]["high_bpm"] + 1 != zones[index + 1]["low_bpm"]:
                raise AssertionError((lthr, zones))
        bands = [(row["zone"], row["name"], row["low_bpm"], row["high_bpm"]) for row in zones]
        for bpm in range(30, 231):
            slot = _slot(bpm, bands)
            if slot is None:
                raise AssertionError((lthr, bpm, zones))
            hits = [row for row in zones if row["low_bpm"] <= bpm <= row["high_bpm"]]
            if len(hits) != 1:
                raise AssertionError((lthr, bpm, hits))
    karvonen = zones_for(60, 180)
    expected = _cases()["hr04-karvonen-default-unchanged"]["expected"]["zones"]
    got = [
        {"zone": row["zone"], "name": row["name"], "low_bpm": row["low_bpm"], "high_bpm": row["high_bpm"]}
        for row in karvonen["zones"]
    ]
    if got != expected or karvonen["method"] != "karvonen":
        raise AssertionError(karvonen)


def test_lthr_only_save_and_time_in_zone() -> None:
    directory = MemoryDirectory()
    client = _sign_up(directory)
    opened = client.get("/heart-rate")
    if opened.json().get("zone_method") != "karvonen" or opened.json().get("zones") != []:
        raise AssertionError(opened.text)
    saved = client.put("/heart-rate", json={"zone_method": "lthr", "lthr": 170})
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    body = saved.json()
    if "Enter a resting heart rate" in saved.text:
        raise AssertionError(saved.text)
    if body.get("resting_hr") is not None or body.get("max_hr") is not None:
        raise AssertionError(body)
    if body.get("lthr") != 170 or body.get("zone_method") != "lthr":
        raise AssertionError(body)
    expected = _cases()["hr04-lthr-only-profile"]["expected"]["zones"]
    got = [
        {"zone": row["zone"], "name": row["name"], "low_bpm": row["low_bpm"], "high_bpm": row["high_bpm"]}
        for row in body["zones"]
    ]
    if got != expected:
        raise AssertionError(got)
    report = zone_report({"time": [0, 10, 20, 30, 40], "hr": [140, 150, 160, 170, 180]}, body["zones"], None)
    if report is None or sum(row["seconds"] for row in report["zones"]) <= 0:
        raise AssertionError(report)
    stored = profile_from_stored({"zone_method": "lthr", "lthr": 170, "resting_hr": None, "max_hr": None, "zones": None})
    if stored["zones"][0]["high_bpm"] != 144:
        raise AssertionError(stored)
    from api.heart_rate_store import training_profile
    from api.identity import Principal

    user_id = directory.by_email["ada@example.com"]
    token = next(iter(directory.sessions))
    who = Principal(
        kind="memory",
        email="ada@example.com",
        display_name="Ada",
        user_id=user_id,
        role="athlete",
        token=token,
        refresh=None,
        seal=None,
        accounts_path=None,
        issued_at=0,
        sid="",
    )
    trained = training_profile(who, directory)
    if trained is None or trained.get("resting_hr") is not None or trained.get("max_hr") is not None:
        raise AssertionError(trained)
    if trained["zones"][-1]["low_bpm"] != 170 or trained.get("lthr") != 170:
        raise AssertionError(trained)


def test_switching_methods_keeps_resting_and_max_and_prompts_for_custom() -> None:
    directory = MemoryDirectory()
    client = _sign_up(directory)
    saved = client.put("/heart-rate", json={"resting_hr": 60, "max_hr": 180})
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    custom = client.put(
        "/heart-rate",
        json={
            "zones": [
                {"zone": 1, "low_bpm": 118, "high_bpm": 130},
                {"zone": 2, "low_bpm": 130, "high_bpm": 144},
                {"zone": 3, "low_bpm": 144, "high_bpm": 156},
                {"zone": 4, "low_bpm": 156, "high_bpm": 168},
                {"zone": 5, "low_bpm": 168, "high_bpm": 182},
            ]
        },
    )
    if custom.status_code != 200 or custom.json()["custom"] is not True:
        raise AssertionError(custom.text)
    refused = client.put("/heart-rate", json={"zone_method": "lthr", "lthr": 170})
    if refused.status_code != 400 or "Switching will replace your edited zones." not in refused.json()["detail"]:
        raise AssertionError(refused.text)
    kept = client.get("/heart-rate").json()
    if kept["zone_method"] != "karvonen" or kept["custom"] is not True or kept["resting_hr"] != 60:
        raise AssertionError(kept)
    switched = client.put(
        "/heart-rate",
        json={"zone_method": "lthr", "lthr": 170, "replace_custom": True, "reset": True},
    )
    if switched.status_code != 200 or switched.json()["zone_method"] != "lthr":
        raise AssertionError(switched.text)
    if switched.json()["resting_hr"] != 60 or switched.json()["max_hr"] != 180:
        raise AssertionError(switched.json())
    back = client.put("/heart-rate", json={"zone_method": "karvonen", "resting_hr": 60, "max_hr": 180})
    if back.status_code != 200 or back.json()["method"] != "karvonen" or back.json()["zones"][0]["low_bpm"] != 120:
        raise AssertionError(back.text)


def test_suggestion_floor_sessions_opt_in_and_cooldown() -> None:
    plus4 = _cases()["hr04-suggestion-plus-4"]
    plus5 = _cases()["hr04-suggestion-plus-5"]
    lower = _cases()["hr04-suggestion-lower"]
    one = _cases()["hr04-max-hr-one-session"]
    two = _cases()["hr04-max-hr-two-sessions"]
    if lthr_eligible(**{k: plus4["inputs"][k] for k in ("current_bpm", "candidate_bpm", "clean_share", "steady_minutes")})["show_card"]:
        raise AssertionError("plus 4")
    shown = lthr_eligible(**{k: plus5["inputs"][k] for k in ("current_bpm", "candidate_bpm", "clean_share", "steady_minutes")})
    if shown != {**shown, **{k: plus5["expected"][k] for k in ("show_card", "suggested_bpm", "copy", "buttons", "equal_weight")}}:
        if not shown["show_card"] or shown["copy"] != plus5["expected"]["copy"]:
            raise AssertionError(shown)
    if lthr_eligible(**{k: lower["inputs"][k] for k in ("current_bpm", "candidate_bpm", "clean_share", "steady_minutes")})["show_card"]:
        raise AssertionError("lower")
    if max_hr_eligible(**{k: one["inputs"][k] for k in ("current_bpm", "candidate_bpm", "sessions_within_60_days")})["show_card"]:
        raise AssertionError("one session")
    if not max_hr_eligible(**{k: two["inputs"][k] for k in ("current_bpm", "candidate_bpm", "sessions_within_60_days")})["show_card"]:
        raise AssertionError("two sessions")

    directory = MemoryDirectory()
    client = _sign_up(directory)
    user_id = directory.by_email["ada@example.com"]
    client.put("/heart-rate", json={"zone_method": "lthr", "lthr": 170, "resting_hr": 60, "max_hr": 180})
    quiet = client.get("/heart-rate").json()
    if quiet.get("suggestions"):
        raise AssertionError(quiet)
    client.put("/hr-consent", json={"streams_opt_in": True})
    now = datetime.now(timezone.utc)
    _seed(directory, user_id, "steady-a", _steady_samples(22 * 60, 179), now)
    carded = client.get("/heart-rate").json()
    cards = carded.get("suggestions") or []
    lthr_cards = [row for row in cards if row["kind"] == "lthr"]
    if len(lthr_cards) != 1 or lthr_cards[0]["suggested_bpm"] < 175:
        raise AssertionError(carded)
    if "threshold heart rate may be about" not in lthr_cards[0]["copy"]:
        raise AssertionError(lthr_cards)
    used = client.post("/heart-rate/suggestions", json={"kind": "lthr", "action": "use"})
    if used.status_code != 200:
        raise AssertionError(used.text)
    decision = used.json()["decision"]
    if decision["status"] != "accepted" or decision["cooldown_days"] != 42:
        raise AssertionError(decision)
    decided = datetime.fromisoformat(decision["decided_at"].replace("Z", "+00:00"))
    until = datetime.fromisoformat(decision["cooldown_until"].replace("Z", "+00:00"))
    if until != cooldown_until(decided):
        raise AssertionError(decision)
    if used.json()["lthr"] != lthr_cards[0]["suggested_bpm"]:
        raise AssertionError(used.json())
    again = client.get("/heart-rate").json()
    if any(row["kind"] == "lthr" for row in again.get("suggestions") or []):
        raise AssertionError(again)

    directory2 = MemoryDirectory()
    client2 = _sign_up(directory2, "bea@example.com")
    user2 = directory2.by_email["bea@example.com"]
    client2.put("/heart-rate", json={"resting_hr": 60, "max_hr": 180})
    client2.put("/hr-consent", json={"streams_opt_in": True})
    _seed(directory2, user2, "max-a", _steady_samples(10 * 60, 188), now)
    one_session = client2.get("/heart-rate").json()
    if any(row["kind"] == "max_hr" for row in one_session.get("suggestions") or []):
        raise AssertionError(one_session)
    _seed(directory2, user2, "max-b", _steady_samples(10 * 60, 188), now - timedelta(days=2))
    two_sessions = client2.get("/heart-rate").json()
    max_cards = [row for row in two_sessions.get("suggestions") or [] if row["kind"] == "max_hr"]
    if len(max_cards) != 1 or max_cards[0]["suggested_bpm"] < 185:
        raise AssertionError(two_sessions)
    kept = client2.post("/heart-rate/suggestions", json={"kind": "max_hr", "action": "keep"})
    if kept.json()["decision"]["status"] != "kept" or kept.json()["max_hr"] != 180:
        raise AssertionError(kept.text)
    dismissed_dir = MemoryDirectory()
    client3 = _sign_up(dismissed_dir, "cam@example.com")
    user3 = dismissed_dir.by_email["cam@example.com"]
    client3.put("/heart-rate", json={"zone_method": "lthr", "lthr": 170})
    client3.put("/hr-consent", json={"streams_opt_in": True})
    _seed(dismissed_dir, user3, "steady-c", _steady_samples(22 * 60, 179), now)
    shown_card = client3.get("/heart-rate").json()
    if not shown_card.get("suggestions"):
        raise AssertionError(shown_card)
    closed = client3.post("/heart-rate/suggestions", json={"kind": "lthr", "action": "dismiss"})
    if closed.json()["decision"]["status"] != "dismissed" or closed.json()["lthr"] != 170:
        raise AssertionError(closed.text)

    skip = MemoryDirectory()
    client4 = _sign_up(skip, "dee@example.com")
    user4 = skip.by_email["dee@example.com"]
    client4.put("/heart-rate", json={"no_monitor": True})
    client4.put("/hr-consent", json={"streams_opt_in": True})
    _seed(skip, user4, "steady-d", _steady_samples(22 * 60, 179), now)
    none = client4.get("/heart-rate").json()
    if none.get("suggestions"):
        raise AssertionError(none)


def test_max_hr_candidate_uses_peak_seen_in_two_sessions() -> None:
    now = datetime.now(timezone.utc)
    distinct = max_hr_candidate_from_streams(
        [
            _packed_row("peak-a", _steady_samples(10 * 60, 188), now),
            _packed_row("peak-b", _steady_samples(10 * 60, 191), now - timedelta(days=1)),
        ],
        now=now,
    )
    if distinct != {"candidate_bpm": 188, "sessions_within_60_days": 2}:
        raise AssertionError(distinct)
    shown = max_hr_eligible(
        current_bpm=180,
        candidate_bpm=distinct["candidate_bpm"],
        sessions_within_60_days=distinct["sessions_within_60_days"],
    )
    if not shown.get("show_card") or shown.get("suggested_bpm") != 188:
        raise AssertionError(shown)
    triple = max_hr_candidate_from_streams(
        [
            _packed_row("peak-c", _steady_samples(10 * 60, 188), now),
            _packed_row("peak-d", _steady_samples(10 * 60, 188), now - timedelta(days=1)),
            _packed_row("peak-e", _steady_samples(10 * 60, 189), now - timedelta(days=2)),
        ],
        now=now,
    )
    if triple != {"candidate_bpm": 188, "sessions_within_60_days": 3}:
        raise AssertionError(triple)
    shown_triple = max_hr_eligible(
        current_bpm=180,
        candidate_bpm=triple["candidate_bpm"],
        sessions_within_60_days=triple["sessions_within_60_days"],
    )
    if not shown_triple.get("show_card") or shown_triple.get("suggested_bpm") != 188:
        raise AssertionError(shown_triple)
    one = max_hr_candidate_from_streams(
        [_packed_row("peak-one", _steady_samples(10 * 60, 191), now)],
        now=now,
    )
    if one != {"candidate_bpm": 191, "sessions_within_60_days": 1}:
        raise AssertionError(one)


def test_thirty_second_median_ignores_short_streams_and_isolated_spikes() -> None:
    short = _series(list(range(20)), [188] * 20)
    if highest_30s_median(short) is not None:
        raise AssertionError(highest_30s_median(short))
    spike_at_start = _series([0], [210])
    if highest_30s_median(spike_at_start) is not None:
        raise AssertionError(highest_30s_median(spike_at_start))
    after_gap = _series([0, 1, 2, 40], [150, 151, 152, 210])
    if highest_30s_median(after_gap) is not None:
        raise AssertionError(highest_30s_median(after_gap))
    held = _series(list(range(30)), [188] * 30)
    if highest_30s_median(held) != 188:
        raise AssertionError(highest_30s_median(held))


def test_lthr_only_max_hr_patch_requires_resting_pair() -> None:
    directory = MemoryDirectory()
    client = _sign_up(directory)
    saved = client.put("/heart-rate", json={"zone_method": "lthr", "lthr": 170})
    if saved.status_code != 200 or saved.json().get("resting_hr") is not None:
        raise AssertionError(saved.text)
    refused = client.put("/heart-rate", json={"max_hr": 195})
    if refused.status_code != 400 or refused.json()["detail"] != "Enter a resting heart rate and a max heart rate.":
        raise AssertionError(refused.text)
    again = client.get("/heart-rate").json()
    if again.get("max_hr") is not None or again.get("resting_hr") is not None or again.get("lthr") != 170:
        raise AssertionError(again)
    paired = client.put(
        "/heart-rate",
        json={"zone_method": "lthr", "lthr": 170, "resting_hr": 60, "max_hr": 180},
    )
    if paired.status_code != 200 or paired.json().get("max_hr") != 180:
        raise AssertionError(paired.text)
    updated = client.put("/heart-rate", json={"max_hr": 195})
    if updated.status_code != 200 or updated.json().get("max_hr") != 195 or updated.json().get("resting_hr") != 60:
        raise AssertionError(updated.text)
    if updated.json().get("zone_method") != "lthr" or updated.json().get("lthr") != 170:
        raise AssertionError(updated.json())


def test_plus_four_stream_shows_no_lthr_card() -> None:
    directory = MemoryDirectory()
    client = _sign_up(directory)
    user_id = directory.by_email["ada@example.com"]
    client.put("/heart-rate", json={"zone_method": "lthr", "lthr": 170})
    client.put("/hr-consent", json={"streams_opt_in": True})
    _seed(directory, user_id, "steady-low", _steady_samples(22 * 60, 178), datetime.now(timezone.utc))
    body = client.get("/heart-rate").json()
    if any(row["kind"] == "lthr" for row in body.get("suggestions") or []):
        raise AssertionError(body)


def test_migration_058_is_idempotent_and_own_row() -> None:
    sql = (MIGRATIONS / "058_lthr_and_hr_suggestions.sql").read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "add column if not exists zone_method",
        "add column if not exists lthr",
        "zone_method in ('karvonen', 'lthr')",
        "create table if not exists public.hr_zone_suggestions",
        "enable row level security",
        "revoke all on table public.hr_zone_suggestions from public",
        "revoke all on table public.hr_zone_suggestions from anon",
        "auth.uid() = user_id",
        "safe to run more than once",
        "primary key (user_id, kind, shown_at)",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    if "insert into" in lowered:
        raise AssertionError("058 writes a row")
    if "team_notices" in lowered and "does not update team_notices" not in lowered:
        raise AssertionError("team_notices")
    names = sorted(path.name for path in MIGRATIONS.glob("*.sql"))
    if names[-1] != "058_lthr_and_hr_suggestions.sql":
        raise AssertionError(names[-1])
    readme = (MIGRATIONS / "README.md").read_text(encoding="utf-8")
    if "058_lthr_and_hr_suggestions.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("readme")
    engine = (ROOT / "engines" / "heart_rate.py").read_text(encoding="utf-8")
    form = (ROOT / "web" / "components" / "HeartRateForm.tsx").read_text(encoding="utf-8")
    lib = (ROOT / "web" / "lib" / "heart-rate.ts").read_text(encoding="utf-8")
    if "strava_prefill" in engine or "STRAVA_PREFILL_NOTE" in engine or "anchors_from_strava" in engine:
        raise AssertionError("engine still has Strava prefill")
    if "strava_prefill" in form or "Strava" in form or "strava_prefill" in lib:
        raise AssertionError("heart-rate UI still mentions Strava")
    if "max_hr_from_age" not in engine:
        raise AssertionError("age stub")
