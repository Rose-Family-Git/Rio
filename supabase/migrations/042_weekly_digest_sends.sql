-- Weekly digest send ledger (TB-42). Safe to run more than once.
-- Run this in the SQL editor after 041_team_notices.sql. The app does not apply it.
-- Running this file writes no rows. It does not update team_notices.
--
-- One row per account per week key, written by scripts/weekly_digest.py after a send.
-- A second run in that week finds the row and sends nothing.
-- The row is the account id and the week key. The message body is not stored.
-- Row level security is on. anon and authenticated have no grant.
-- The service role keeps the table.
-- 004 stays unused. 025 and 026 stay reserved.

create table if not exists public.weekly_digest_sends (
  user_id uuid not null references public.profiles (id) on delete cascade,
  week_key text not null,
  sent_at timestamptz not null default now(),
  primary key (user_id, week_key),
  constraint weekly_digest_sends_week_key check (char_length(week_key) between 1 and 80)
);

alter table public.weekly_digest_sends enable row level security;

revoke all on table public.weekly_digest_sends from public;
revoke all on table public.weekly_digest_sends from anon;
revoke all on table public.weekly_digest_sends from authenticated;
grant all on table public.weekly_digest_sends to service_role;
