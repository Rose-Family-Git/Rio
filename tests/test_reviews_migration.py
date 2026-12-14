# test_reviews_migration.py — migration 029 is idempotent and no file writes a review row.

"""The CI check fails when a file inserts or seeds a review row.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MIGRATION = ROOT / "supabase" / "migrations" / "029_reviews.sql"
DB_NAME = "rio_reviews_029_test"

SKIP_DIRS = {
    ".git",
    ".next",
    ".venv",
    "__pycache__",
    "coverage",
    "dist",
    "node_modules",
    "playwright-report",
    "test-results",
}
SKIP_SUFFIXES = {
    ".db",
    ".gif",
    ".ico",
    ".jpeg",
    ".jpg",
    ".pdf",
    ".png",
    ".sqlite",
    ".webp",
    ".woff",
    ".woff2",
    ".zip",
}

# The reviews table, not review_counters, review_log, review_reports, or review_replies.
_SQL_INSERT = re.compile(
    r"""(?is)\binsert\s+into\s+(?:(?:"public"|public)\s*\.\s*)?(?:"reviews"|reviews)(?!\w)"""
)
_SQL_COPY = re.compile(
    r"""(?is)\bcopy\s+(?:(?:"public"|public)\s*\.\s*)?(?:"reviews"|reviews)(?!\w)"""
)
_JS_INSERT = re.compile(
    r"""(?is)\.(?:from|table)\(\s*[`'"]reviews[`'"]\s*\)\s*\.\s*(?:insert|upsert)\b"""
)
_SEED_BODY = re.compile(r"""(?i)["']body["']\s*:""")


def inserts_into_reviews(text: str) -> bool:
    """True when the text writes a row into the reviews table."""
    return bool(_SQL_INSERT.search(text) or _SQL_COPY.search(text) or _JS_INSERT.search(text))


def _is_seed_path(path: Path) -> bool:
    """A seed file or a file inside a seed directory."""
    if "seed" in path.name.casefold():
        return True
    return any(part.casefold() == "seed" for part in path.parts)


def seeds_a_review(path: Path, text: str) -> bool:
    """True when this file inserts a review, or a seed file carries a review row."""
    if inserts_into_reviews(text):
        return True
    if not _is_seed_path(path):
        return False
    if not re.search(r"(?i)\breviews\b", text):
        return False
    return _SEED_BODY.search(text) is not None


def files_that_insert_into_reviews(root: Path) -> list[str]:
    """Relative paths under root whose text writes or seeds a reviews row."""
    hits: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        for name in filenames:
            path = Path(dirpath) / name
            if path.suffix.lower() in SKIP_SUFFIXES:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if seeds_a_review(path, text):
                hits.append(str(path.relative_to(root)))
    return sorted(hits)


def _joined(*parts: str) -> str:
    return "".join(parts)


# REV-05. The review store is the one writer. Every other file still fails this check.
_REVIEW_WRITER = "ui/reviews_store.py"


def test_ci_fails_when_a_file_inserts_into_reviews() -> None:
    """A file that writes the reviews table fails this check. Other tables do not."""
    repo_hits = files_that_insert_into_reviews(ROOT)
    unexpected = [hit for hit in repo_hits if hit != _REVIEW_WRITER]
    if unexpected:
        raise AssertionError(unexpected)
    if _REVIEW_WRITER not in repo_hits:
        raise AssertionError("the review store does not write a review")
    direct = _joined("insert into ", "reviews (body) values ('x')")
    qualified = _joined("insert into public.", "reviews (body) values ('x')")
    quoted = _joined('insert into "public".', '"reviews" (body) values (\'x\')')
    broken = _joined("INSERT\nINTO\n", "reviews (body) values ('x')")
    copied = _joined("copy ", "reviews from stdin")
    client = _joined('.from("', 'reviews").insert({')
    table_client = _joined(".table('", "reviews').insert(")
    allowed = "insert into public.review_counters (user_id, counter_name, n) values ('x', 'prompt', 1)"
    if not all(inserts_into_reviews(sample) for sample in (direct, qualified, quoted, broken, copied, client, table_client)):
        raise AssertionError("the check missed a write to reviews")
    if inserts_into_reviews(allowed):
        raise AssertionError("the check treated review_counters as reviews")
    if inserts_into_reviews("insert into public.review_log (reason_code) values ('published')"):
        raise AssertionError("the check treated review_log as reviews")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "seed.sql").write_text(qualified + ";\n", encoding="utf-8")
        (folder / "ok.sql").write_text(allowed + ";\n", encoding="utf-8")
        hits = files_that_insert_into_reviews(folder)
        if hits != ["seed.sql"]:
            raise AssertionError(hits)


def test_ci_guard_fails_on_a_seeded_review() -> None:
    """A seed file that carries a review row fails the guard. An empty seed does not."""
    planted = _joined("insert into ", "reviews (body, reason_code) values ('Clear season.', 'published')")
    upserted = _joined('.from("', 'reviews").upsert({ body: "Clear season." })')
    if not inserts_into_reviews(planted) or not inserts_into_reviews(upserted):
        raise AssertionError("the guard missed a seeded or upserted review")
    empty = "-- reviews table only\ncreate table reviews (id int);\n"
    if inserts_into_reviews(empty):
        raise AssertionError("a table with no row was treated as a seed")
    row = '{"reviews":[{"' + 'body":"Clear season.","reason_code":"published"}]}'
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        seed = folder / "seed"
        seed.mkdir()
        (seed / "reviews.json").write_text(row + "\n", encoding="utf-8")
        (folder / "seed.sql").write_text(planted + ";\n", encoding="utf-8")
        (seed / "empty.sql").write_text(empty, encoding="utf-8")
        (folder / "notes.md").write_text("# Lawyer notes\n\nNote:\n", encoding="utf-8")
        hits = files_that_insert_into_reviews(folder)
        if hits != ["seed.sql", "seed/reviews.json"]:
            raise AssertionError(hits)
    repo_hits = files_that_insert_into_reviews(ROOT)
    unexpected = [hit for hit in repo_hits if hit != _REVIEW_WRITER]
    if unexpected:
        raise AssertionError(unexpected)


def test_migration_029_is_idempotent_and_locks_the_tables() -> None:
    """029 has the RV2a objects, RLS, service-role grants, and no review writes."""
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(numbers) != len(set(numbers)):
        raise AssertionError(names)
    if 29 not in numbers or 4 in numbers:
        raise AssertionError(names)
    if not MIGRATION.is_file():
        raise AssertionError("029_reviews.sql is missing")
    sql = MIGRATION.read_text(encoding="utf-8")
    if inserts_into_reviews(sql):
        raise AssertionError("029 writes the reviews table")
    folded = sql.lower()
    for banned in ("openai", "anthropic", "ontology_version", "probability", "readiness", " score"):
        if banned in folded:
            raise AssertionError(banned)
    for needle in (
        "create table if not exists public.reviews",
        "create table if not exists public.review_reports",
        "create table if not exists public.review_log",
        "create table if not exists public.review_replies",
        "create table if not exists public.review_prompt_state",
        "create table if not exists public.review_digest_state",
        "create table if not exists public.review_counters",
        "create or replace function public.bump_counter",
        "create or replace function public.reviews_on_profile_delete",
        "constraint reviews_body check",
        "char_length(body) between 1 and 500",
        "constraint reviews_reason check (reason_code in ('published', 'held_medical'))",
        "constraint reviews_kept_user check (user_id is not null or kept)",
        "user_id uuid unique references public.profiles (id) on delete set null",
        "review_removed_with_profile",
        "review_kept_user_cleared",
        "kept boolean not null default false",
        "drop trigger if exists reviews_profile_delete on public.profiles",
        "execute function public.reviews_on_profile_delete()",
        "execute function public.touch_review_row_updated_at()",
        "on conflict (user_id, counter_name)",
        "grant execute on function public.bump_counter(uuid, text) to service_role",
    ):
        if needle not in folded:
            raise AssertionError(needle)
    tables = (
        "public.reviews",
        "public.review_reports",
        "public.review_log",
        "public.review_replies",
        "public.review_prompt_state",
        "public.review_digest_state",
        "public.review_counters",
    )
    if folded.count("enable row level security") < len(tables):
        raise AssertionError("each reviews table needs row level security")
    for table in tables:
        for needle in (
            "revoke all on table " + table + " from public",
            "revoke all on table " + table + " from anon",
            "revoke all on table " + table + " from authenticated",
            "grant all on table " + table + " to service_role",
        ):
            if needle not in folded:
                raise AssertionError(needle)
    if "grant select" in folded or "grant insert" in folded or "to authenticated" in folded:
        raise AssertionError("authenticated is not granted the reviews tables")
    if "create policy" in folded:
        raise AssertionError("anon and authenticated get no policy")
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "029_reviews.sql" not in readme or "Run it after 028" not in readme:
        raise AssertionError("the migration note is missing")
    if "safe to run again" not in readme.lower():
        raise AssertionError("the note must say the file is safe to run again")


def _psql_prefix() -> list[str] | None:
    psql = shutil.which("psql")
    if psql is None:
        return None
    probe = subprocess.run(
        [psql, "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-c", "select 1"],
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode != 0:
        return None
    return [psql]


def _psql(prefix: list[str], database: str, sql: str) -> str:
    result = subprocess.run(
        prefix + ["-d", database, "-v", "ON_ERROR_STOP=1", "-At", "-f", "-"],
        input=sql,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr.strip() or result.stdout)
    return result.stdout.strip()


def _into(table: str, rest: str) -> str:
    return "insert into public." + table + " " + rest


def test_migration_029_applies_twice_on_postgres() -> None:
    """Apply 029 twice. Unkept reviews go away. Kept reviews stay with a null user."""
    prefix = _psql_prefix()
    if prefix is None:
        if os.environ.get("RIO_REQUIRE_PG") == "1":
            raise AssertionError("postgres is required for the idempotency check")
        return
    _psql(prefix, "postgres", "drop database if exists " + DB_NAME + " with (force)")
    _psql(prefix, "postgres", "create database " + DB_NAME)
    try:
        _apply_and_check(prefix)
    finally:
        _psql(prefix, "postgres", "drop database if exists " + DB_NAME + " with (force)")


def _apply_and_check(prefix: list[str]) -> None:
    setup = """
    do $$ begin
      create role anon nologin;
    exception when duplicate_object then null;
    end $$;
    do $$ begin
      create role authenticated nologin;
    exception when duplicate_object then null;
    end $$;
    do $$ begin
      create role service_role nologin;
    exception when duplicate_object then null;
    end $$;
    create table public.profiles (
      id uuid primary key,
      email text not null default '',
      display_name text not null default '',
      role text not null default 'athlete',
      created_at timestamptz not null default now()
    );
    """
    _psql(prefix, DB_NAME, setup)
    migration = MIGRATION.read_text(encoding="utf-8")
    _psql(prefix, DB_NAME, migration)
    _psql(prefix, DB_NAME, migration)
    empty = _psql(prefix, DB_NAME, "select count(*) from public.reviews")
    if empty != "0":
        raise AssertionError(empty)
    if _psql(prefix, DB_NAME, "select count(*) from public.review_counters") != "0":
        raise AssertionError("running the file wrote a counter")
    if _psql(prefix, DB_NAME, "select count(*) from public.review_log") != "0":
        raise AssertionError("running the file wrote a log row")

    user_a = "00000000-0000-4000-8000-000000000001"
    user_b = "00000000-0000-4000-8000-000000000002"
    _psql(
        prefix,
        DB_NAME,
        "insert into public.profiles (id, email) values "
        + "('%s', 'a@example.com'), ('%s', 'b@example.com')" % (user_a, user_b),
    )
    _psql(
        prefix,
        DB_NAME,
        _into(
            "reviews",
            "(user_id, body, reason_code, kept) values "
            + "('%s', 'ok', 'published', false), ('%s', 'kept line', 'held_medical', true)"
            % (user_a, user_b),
        ),
    )
    review_b = _psql(
        prefix,
        DB_NAME,
        "select id from public.reviews where user_id = '%s'" % user_b,
    )
    _psql(
        prefix,
        DB_NAME,
        _into(
            "review_replies",
            "(review_id, author_id, body) values ('%s', '%s', 'reply line')" % (review_b, user_b),
        ),
    )
    _psql(
        prefix,
        DB_NAME,
        _into(
            "review_reports",
            "(review_id, reporter_id, reason_code) values ('%s', '%s', 'abuse_refused')"
            % (review_b, user_a),
        ),
    )
    _psql(
        prefix,
        DB_NAME,
        _into(
            "review_prompt_state",
            "(user_id, prompted_at) values ('%s', now())" % user_a,
        ),
    )
    _psql(
        prefix,
        DB_NAME,
        _into(
            "review_digest_state",
            "(id, last_review_id) values ('global', '%s')" % review_b,
        ),
    )
    first = _psql(prefix, DB_NAME, "select public.bump_counter('%s', 'prompt')" % user_a)
    second = _psql(prefix, DB_NAME, "select public.bump_counter('%s', 'prompt')" % user_a)
    if first != "1" or second != "2":
        raise AssertionError((first, second))
    if _psql(prefix, DB_NAME, "select public.bump_counter('%s', 'Prompt')" % user_a) != "":
        raise AssertionError("a bad counter name wrote a row")
    _psql(prefix, DB_NAME, migration)
    if _psql(prefix, DB_NAME, "select count(*) from public.reviews") != "2":
        raise AssertionError("running the file again dropped a review")
    if _psql(prefix, DB_NAME, "select n from public.review_counters where user_id = '%s'" % user_a) != "2":
        raise AssertionError("running the file again reset the counter")

    long_body = "x" * 501
    refused = _psql(
        prefix,
        DB_NAME,
        "select public.bump_counter(null, 'prompt') is null",
    )
    if refused != "t":
        raise AssertionError(refused)
    for bad in (
        _into("reviews", "(user_id, body, reason_code) values ('%s', '%s', 'published')" % (user_a, long_body)),
        _into("reviews", "(user_id, body, reason_code) values ('%s', '  ok', 'published')" % user_a),
        _into("reviews", "(user_id, body, reason_code) values ('%s', 'ok', 'published')" % user_a),
        _into("reviews", "(user_id, body, reason_code, kept) values (null, 'ok', 'published', false)"),
    ):
        result = subprocess.run(
            prefix + ["-d", DB_NAME, "-v", "ON_ERROR_STOP=1", "-c", bad],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            raise AssertionError(bad)

    if _psql(prefix, DB_NAME, "select has_table_privilege('anon', 'public.reviews', 'INSERT')") != "f":
        raise AssertionError("anon can write reviews")
    if _psql(prefix, DB_NAME, "select has_table_privilege('authenticated', 'public.reviews', 'SELECT')") != "f":
        raise AssertionError("authenticated can read reviews")
    if _psql(prefix, DB_NAME, "select has_table_privilege('service_role', 'public.reviews', 'INSERT')") != "t":
        raise AssertionError("service_role cannot write reviews")
    if _psql(
        prefix,
        DB_NAME,
        "select has_function_privilege('anon', 'public.bump_counter(uuid, text)', 'EXECUTE')",
    ) != "f":
        raise AssertionError("anon can call bump_counter")
    if _psql(
        prefix,
        DB_NAME,
        "select has_function_privilege('service_role', 'public.bump_counter(uuid, text)', 'EXECUTE')",
    ) != "t":
        raise AssertionError("service_role cannot call bump_counter")
    locked = _psql(
        prefix,
        DB_NAME,
        "select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "where n.nspname = 'public' and c.relrowsecurity and c.relname in "
        "('reviews', 'review_reports', 'review_log', 'review_replies', "
        "'review_prompt_state', 'review_digest_state', 'review_counters')",
    )
    if locked != "7":
        raise AssertionError(locked)

    _psql(prefix, DB_NAME, "delete from public.profiles where id = '%s'" % user_a)
    if _psql(prefix, DB_NAME, "select count(*) from public.reviews where body = 'ok'") != "0":
        raise AssertionError("an unkept review stayed")
    removed = _psql(
        prefix,
        DB_NAME,
        "select reason_code || ' ' || coalesce(review_id::text, 'null') || ' ' || coalesce(actor_id::text, 'null') "
        "from public.review_log where reason_code = 'review_removed_with_profile'",
    )
    if removed != "review_removed_with_profile null null":
        raise AssertionError(removed)
    if _psql(prefix, DB_NAME, "select count(*) from public.review_reports where reporter_id = '%s'" % user_a) != "0":
        raise AssertionError("the reporter id stayed")
    if _psql(prefix, DB_NAME, "select count(*) from public.review_prompt_state") != "0":
        raise AssertionError("prompt state stayed after the account delete")
    if _psql(prefix, DB_NAME, "select count(*) from public.review_counters") != "0":
        raise AssertionError("the counter stayed after the account delete")

    _psql(prefix, DB_NAME, "delete from public.profiles where id = '%s'" % user_b)
    kept = _psql(
        prefix,
        DB_NAME,
        "select kept::text || ' ' || coalesce(user_id::text, 'null') || ' ' || reason_code || ' ' || body "
        "from public.reviews",
    )
    if kept != "true null held_medical kept line":
        raise AssertionError(kept)
    cleared = _psql(
        prefix,
        DB_NAME,
        "select reason_code || ' ' || coalesce(review_id::text, 'null') || ' ' || coalesce(actor_id::text, 'null') "
        "from public.review_log where reason_code = 'review_kept_user_cleared'",
    )
    if cleared != "review_kept_user_cleared %s null" % review_b:
        raise AssertionError(cleared)
    reply = _psql(
        prefix,
        DB_NAME,
        "select coalesce(author_id::text, 'null') || ' ' || body from public.review_replies",
    )
    if reply != "null reply line":
        raise AssertionError(reply)
    report = _psql(
        prefix,
        DB_NAME,
        "select coalesce(reporter_id::text, 'null') || ' ' || reason_code from public.review_reports",
    )
    if report != "null abuse_refused":
        raise AssertionError(report)

    _psql(prefix, DB_NAME, "delete from public.reviews where id = '%s'" % review_b)
    digest = _psql(
        prefix,
        DB_NAME,
        "select id || ' ' || coalesce(last_review_id::text, 'null') from public.review_digest_state",
    )
    if digest != "global null":
        raise AssertionError(digest)
    if _psql(prefix, DB_NAME, "select count(*) from public.review_replies") != "0":
        raise AssertionError("a reply stayed after the review was removed")


def test_migration_039_clears_the_800_on_a_kept_review() -> None:
    """039 replaces the profile trigger. It writes no review row."""
    path = ROOT / "supabase" / "migrations" / "039_review_keep_scrub.sql"
    if not path.is_file():
        raise AssertionError("039_review_keep_scrub.sql is missing")
    sql = path.read_text(encoding="utf-8")
    if inserts_into_reviews(sql):
        raise AssertionError("033 writes the reviews table")
    folded = sql.lower()
    for needle in (
        "create or replace function public.reviews_on_profile_delete",
        "review_removed_with_profile",
        "review_kept_user_cleared",
        "set user_id = null",
        "pr_text = null",
        "pr_label = null",
        "and kept = true",
        "and kept = false",
        "alter table public.reviews enable row level security",
        "revoke all on table public.reviews from anon",
        "revoke all on table public.reviews from authenticated",
        "grant all on table public.reviews to service_role",
        "revoke all on function public.reviews_on_profile_delete() from anon",
        "grant execute on function public.reviews_on_profile_delete() to service_role",
    ):
        if needle not in folded:
            raise AssertionError(needle)
    for banned in ("openai", "anthropic", "ontology_version", "probability", "readiness", " score"):
        if banned in folded:
            raise AssertionError(banned)
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "039_review_keep_scrub.sql" not in readme or "Run it after 038" not in readme:
        raise AssertionError("the migration note is missing")
