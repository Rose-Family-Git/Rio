-- Shared Intervals.icu daily hub-call budget (F3).
-- Safe to run more than once, including when rows are already present.
-- Running this file writes no rows. It does not update team_notices.
-- 051 is the coach-request table. 052 is this file.
-- Row level security stays on. public, anon, and authenticated have no grant.
-- The service role keeps the table. There is no policy for other roles.
-- The budget row is one shared counter. It is not an athlete.
-- 004 stays unused. 025 and 026 stay reserved.
-- Run this in the SQL editor after 051_coach_requests.sql. The app does not apply it.

alter table public.intervals_backfill_budget
  add column if not exists backfill_calls integer not null default 0;

alter table public.intervals_backfill_budget
  drop constraint if exists intervals_backfill_budget_calls;

do $$
begin
  if not exists (
    select 1 from pg_constraint where conname = 'intervals_backfill_budget_calls'
  ) then
    alter table public.intervals_backfill_budget
      add constraint intervals_backfill_budget_calls
      check (calls >= 0);
  end if;
  if not exists (
    select 1 from pg_constraint where conname = 'intervals_backfill_budget_backfill_calls'
  ) then
    alter table public.intervals_backfill_budget
      add constraint intervals_backfill_budget_backfill_calls
      check (backfill_calls >= 0);
  end if;
end $$;

alter table public.intervals_backfill_budget enable row level security;

revoke all on table public.intervals_backfill_budget from public;
revoke all on table public.intervals_backfill_budget from anon;
revoke all on table public.intervals_backfill_budget from authenticated;
grant all on table public.intervals_backfill_budget to service_role;

comment on table public.intervals_backfill_budget is
  'Shared daily hub-call count. Service role only. Not an athlete row.';
