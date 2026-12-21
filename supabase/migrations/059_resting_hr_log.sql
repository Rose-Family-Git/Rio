-- Optional daily resting heart-rate history (HR-05).
-- Safe to run more than once, including when rows are already present.
-- Running this file writes no rows. It does not update team_notices.
-- One manual value per runner per day, 30–100 bpm.
-- The Karvonen resting anchor on heart_rate is a different column and stays.
-- Row level security is on. public and anon have no grant.
-- A signed-in athlete can read and write only their own rows.
-- Coaches have no policy and no grant.
-- 046, 047, and 049 stay reserved. 059 is this file.
-- 004 stays unused. 025 and 026 stay reserved.
-- Run this in the SQL editor after 058_lthr_and_hr_suggestions.sql. The app does not apply it.

create table if not exists public.resting_hr_log (
  user_id uuid not null references public.profiles (id) on delete cascade,
  day date not null,
  resting_hr smallint not null,
  source text not null default 'manual',
  created_at timestamptz not null default now(),
  primary key (user_id, day)
);

alter table public.resting_hr_log drop constraint if exists resting_hr_log_bpm;
alter table public.resting_hr_log
  add constraint resting_hr_log_bpm check (resting_hr between 30 and 100);

alter table public.resting_hr_log drop constraint if exists resting_hr_log_source;
alter table public.resting_hr_log
  add constraint resting_hr_log_source check (source = 'manual');

alter table public.resting_hr_log enable row level security;

revoke all on table public.resting_hr_log from public;
revoke all on table public.resting_hr_log from anon;
grant select, insert, update, delete on table public.resting_hr_log to authenticated;
grant all on table public.resting_hr_log to service_role;

drop policy if exists resting_hr_log_own on public.resting_hr_log;
create policy resting_hr_log_own on public.resting_hr_log
  for all to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create index if not exists resting_hr_log_user_day
  on public.resting_hr_log (user_id, day desc);

comment on table public.resting_hr_log is
  'Optional daily resting heart rate. Own-row only. Not the Karvonen anchor.';
