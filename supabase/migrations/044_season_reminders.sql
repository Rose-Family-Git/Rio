-- Season reminder (NF-32). Safe to run more than once.
-- 044 replaces the spec's 025. 025 and 026 stay reserved. 043 is not this file.
-- Run this in the SQL editor after 042_weekly_digest_sends.sql. The app does not apply it.
-- Running this file writes no rows. It does not update team_notices.
--
-- One row is a name, an email, and a token hash. There is no account id.
-- confirmed_at stays empty until the confirm click. sent_at stays empty until the one send.
-- The job deletes the row after that send.
-- Row level security is on. public, anon, and authenticated have no grant.
-- The service role keeps the table.
-- 004 stays unused.

create table if not exists public.season_reminders (
  token_hash text primary key,
  name text not null,
  email text not null,
  confirmed_at timestamptz,
  sent_at timestamptz,
  constraint season_reminders_name_len check (char_length(btrim(name)) between 1 and 80),
  constraint season_reminders_email_len check (char_length(email) between 3 and 254),
  constraint season_reminders_email_lower check (email = lower(email)),
  constraint season_reminders_token_hash check (char_length(token_hash) = 64),
  constraint season_reminders_email_key unique (email)
);

alter table public.season_reminders enable row level security;

revoke all on table public.season_reminders from public;
revoke all on table public.season_reminders from anon;
revoke all on table public.season_reminders from authenticated;
grant all on table public.season_reminders to service_role;
