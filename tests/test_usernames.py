# test_usernames.py — handle shape, case duplicates, and one refusal message.

"""No network. No model. The lists in data/ are the rules under test.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.usernames import (
    ABUSE_REFUSED,
    REFUSED_MESSAGE,
    USERNAME_INVALID,
    USERNAME_REASONS,
    USERNAME_REFUSED,
    USERNAME_RESERVED,
    USERNAME_SET,
    USERNAME_TAKEN,
    check_blocked,
    check_duplicate,
    check_shape,
    fold,
    reason_for,
)

DATA = ROOT / "data"
LISTS = (
    DATA / "username_blocklist.txt",
    DATA / "reserved_athletes.txt",
    DATA / "reserved_words.txt",
)
MIGRATION = ROOT / "supabase" / "migrations" / "028_usernames.sql"


def test_fold_collapses_letter_case_and_separators() -> None:
    """The unique key is lowercase letters and digits."""
    if fold("Rio") != "rio" or fold("rIo") != "rio" or fold("RIO") != "rio":
        raise AssertionError((fold("Rio"), fold("rIo"), fold("RIO")))
    if fold("  Usain  Bolt  ") != "usainbolt":
        raise AssertionError(fold("  Usain  Bolt  "))
    if fold("Sha'Carri Richardson") != "shacarririchardson":
        raise AssertionError(fold("Sha'Carri Richardson"))
    if fold(fold("Lane4")) != fold("lane4"):
        raise AssertionError("fold is not stable")
    for blank in (None, "", "   ", "---", 12, "!!!", "…"):
        if fold(blank) != "":
            raise AssertionError(blank)


def test_shape_is_one_to_forty_letters_and_digits() -> None:
    """Trim, lowercase, require one letter, and refuse anything else."""
    if check_shape("  Rio  ") != "rio" or check_shape("Lane4") != "lane4":
        raise AssertionError((check_shape("  Rio  "), check_shape("Lane4")))
    if check_shape("a") != "a" or check_shape("a" * 40) != "a" * 40:
        raise AssertionError("the length bounds moved")
    if check_shape("a1") != "a1" or check_shape("1a") != "1a":
        raise AssertionError("a digit beside a letter was refused")
    if check_shape("lane4\n") != "lane4" or check_shape("\tlane4 ") != "lane4":
        raise AssertionError("trim dropped a handle that is letters and digits")
    refused = (
        "",
        "   ",
        "a" * 41,
        "1",
        "111",
        "ri o",
        "rio_run",
        "rio-run",
        "Río",
        "ＲＩＯ",
        "usain bolt",
        "lane4\nextra",
        None,
        12,
        "!!!",
    )
    for sample in refused:
        if check_shape(sample) is not None:
            raise AssertionError(sample)
        if reason_for(sample) != USERNAME_INVALID:
            raise AssertionError(reason_for(sample))


def test_duplicates_in_any_letter_case_are_refused() -> None:
    """RIO and rio are one key. A different key is free."""
    if check_duplicate("Lane4", ["lane4"]) != USERNAME_TAKEN:
        raise AssertionError("Lane4 was not the same key as lane4")
    if check_duplicate("LANE4", "lane4") != USERNAME_TAKEN:
        raise AssertionError("a single held handle ignored case")
    if check_duplicate("lane4", ["ada", "morningrun"]) is not None:
        raise AssertionError("a different handle was treated as taken")
    if check_duplicate("!!!", ["!!!"]) is not None or check_duplicate("", ["lane4"]) is not None:
        raise AssertionError("an empty key matched")
    if reason_for("Lane4", ["lane4"]) != USERNAME_TAKEN:
        raise AssertionError(reason_for("Lane4", ["lane4"]))
    if reason_for("LANE4", "lane4") != USERNAME_TAKEN:
        raise AssertionError(reason_for("LANE4", "lane4"))
    if reason_for("lane4") != USERNAME_SET or reason_for("morningrun", []) != USERNAME_SET:
        raise AssertionError("a free handle was not username_set")
    for free in ("ada", "lane4", "morningrun", "easymiles", "trackclub", "priorun"):
        if reason_for(free) != USERNAME_SET:
            raise AssertionError(free)


def test_blocked_reserved_and_impersonating_names_share_one_message() -> None:
    """The reply does not say which list matched. The reason code still does."""
    samples = (
        ("usainbolt", USERNAME_RESERVED),
        ("UsainBolt", USERNAME_RESERVED),
        ("USAINBOLT", USERNAME_RESERVED),
        ("admin", USERNAME_REFUSED),
        ("ADMIN", USERNAME_REFUSED),
        ("Rio", USERNAME_REFUSED),
        ("fuck", USERNAME_REFUSED),
        ("FUCK", USERNAME_REFUSED),
        ("killyourself", ABUSE_REFUSED),
        ("KILLYOURSELF", ABUSE_REFUSED),
    )
    for name, code in samples:
        hit = check_blocked(name)
        if hit is None or hit.reason_code != code or hit.message != REFUSED_MESSAGE:
            raise AssertionError((name, hit))
        if reason_for(name) != code:
            raise AssertionError((name, reason_for(name)))
    lowered = REFUSED_MESSAGE.casefold()
    for clue in ("block", "reserv", "imperson", "abuse", "offensive", "taken"):
        if clue in lowered:
            raise AssertionError(clue)
    if len({check_blocked(name).message for name, _code in samples}) != 1:
        raise AssertionError("the lists returned different messages")


def test_list_order_beats_a_taken_key_and_padding_does_not_hide_a_long_entry() -> None:
    """A listed handle is refused before it is called taken. Short words stay exact."""
    if reason_for("killyourself", ["killyourself"]) != ABUSE_REFUSED:
        raise AssertionError("abuse lost to the taken check")
    if reason_for("rio", ["rio"]) != USERNAME_REFUSED:
        raise AssertionError("a reserved word lost to the taken check")
    if reason_for("usainbolt99") != USERNAME_RESERVED:
        raise AssertionError("a longer impersonating handle was accepted")
    if reason_for("administrators") != USERNAME_REFUSED:
        raise AssertionError("administrator lost its longer form")
    allowed = (
        "prior",
        "patriot",
        "scenario",
        "rapid",
        "therapist",
        "grape",
        "cocktail",
        "dickens",
        "spice",
        "supportive",
        "cybersecurity",
        "hello",
        "priorun",
    )
    for name in allowed:
        hit = check_blocked(name)
        if hit is not None or reason_for(name) != USERNAME_SET:
            raise AssertionError((name, hit, reason_for(name)))
    for name in ("rapist", "rape", "dick", "cock", "pedo", "kys", "spic", "fag"):
        hit = check_blocked(name)
        if hit is None or hit.message != REFUSED_MESSAGE:
            raise AssertionError(name)


def test_every_listed_entry_returns_that_same_message() -> None:
    """Each starter entry is a hit, in either case. Comments are not entries."""
    count = 0
    for path in LISTS:
        text = path.read_text(encoding="utf-8")
        if "@" in text or "http" in text or "https" in text:
            raise AssertionError(path.name)
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            entry = line[1:].strip() if line.startswith("=") else line
            for sample in (entry, entry.casefold(), entry.upper()):
                hit = check_blocked(sample)
                if hit is None or hit.message != REFUSED_MESSAGE:
                    raise AssertionError((path.name, sample, hit))
                if hit.reason_code not in (
                    USERNAME_RESERVED,
                    USERNAME_REFUSED,
                    ABUSE_REFUSED,
                ):
                    raise AssertionError((path.name, sample, hit))
            count += 1
    if count < 40:
        raise AssertionError(count)


def test_representative_codes_follow_the_save_order() -> None:
    """Athletes, reserved words, blocked words, and abuse words keep their codes."""
    if check_blocked("David Rudisha").reason_code != USERNAME_RESERVED:
        raise AssertionError("an impersonation name missed username_reserved")
    if check_blocked("Chase Rose").reason_code != USERNAME_RESERVED:
        raise AssertionError("a creator name missed username_reserved")
    if check_blocked("helpdesk").reason_code != USERNAME_REFUSED:
        raise AssertionError("a reserved word missed username_refused")
    if check_blocked("nigger").reason_code != USERNAME_REFUSED:
        raise AssertionError("a blocked word missed username_refused")
    if check_blocked("pedophile").reason_code != ABUSE_REFUSED:
        raise AssertionError("an abuse word missed abuse_refused")
    if reason_for("usain bolt") != USERNAME_INVALID:
        raise AssertionError("a space skipped the shape rule")
    if tuple(USERNAME_REASONS) != (
        USERNAME_INVALID,
        USERNAME_RESERVED,
        USERNAME_REFUSED,
        ABUSE_REFUSED,
        USERNAME_TAKEN,
        USERNAME_SET,
    ):
        raise AssertionError(USERNAME_REASONS)


def test_migration_028_has_the_key_the_shape_check_rls_and_no_inserts() -> None:
    """028 is the username migration. 004 stays empty. History does not reserve a key."""
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(numbers) != len(set(numbers)):
        raise AssertionError(names)
    if 28 not in numbers or 4 in numbers:
        raise AssertionError(names)
    sql = MIGRATION.read_text(encoding="utf-8").lower()
    if "information_schema.statistics" in sql or "insert into" in sql:
        raise AssertionError("028 inserts no rows and does not use information_schema.statistics")
    for needle in (
        "create table if not exists public.usernames",
        "create table if not exists public.username_history",
        "constraint usernames_username_key unique (username_key)",
        "constraint usernames_shape check",
        "constraint username_history_shape check",
        "username_key = lower(username)",
        "char_length(username) between 1 and 40",
        "enable row level security",
        "revoke all on table public.usernames from anon",
        "revoke all on table public.username_history from anon",
        "revoke all on table public.username_history from authenticated",
        "grant all on table public.usernames to service_role",
        "grant all on table public.username_history to service_role",
        "grant select, insert, update, delete on table public.usernames to authenticated",
        "auth.uid() = user_id",
        "references public.profiles (id) on delete cascade",
        "create unique index if not exists usernames_lower_username",
    ):
        if needle not in sql:
            raise AssertionError(needle)
    if sql.count("enable row level security") < 2:
        raise AssertionError("both tables need row level security")
    if sql.count("auth.uid() = user_id") < 2:
        raise AssertionError("usernames need using and with check on auth.uid()")
    history = sql.split("create table if not exists public.username_history", 1)[1]
    history = history.split("create index if not exists username_history_user_id", 1)[0]
    if "unique" in history:
        raise AssertionError("username_history must not reserve a released handle")
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "028_usernames.sql" not in readme or "Run it after 020" not in readme:
        raise AssertionError("the migration note is missing")
    source = (ROOT / "ui" / "usernames.py").read_text(encoding="utf-8")
    for name in ("username_blocklist.txt", "reserved_athletes.txt", "reserved_words.txt"):
        if name not in source:
            raise AssertionError(name)
    for banned in ("openai", "anthropic", "score", "probability", "readiness"):
        if banned in source or banned in sql:
            raise AssertionError(banned)
