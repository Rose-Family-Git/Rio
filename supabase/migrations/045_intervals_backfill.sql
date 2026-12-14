-- Intervals.icu backfill progress (INT-06).
-- Safe to run more than once, including when rows are already present.
-- Running this file writes no rows. It does not update team_notices.
-- 046 is reserved for another change. 045 is this file.
-- Row level security is on. public, anon, and authenticated have no grant.
-- The service role keeps the tables. There is no policy for other roles.
-- The budget row is one shared counter. It is not an athlete.
-- 004 stays unused. 025 and 026 stay reserved.
-- Run this in the SQL editor after 044_season_reminders.sql. The app does not apply it.

create table if not exists public.intervals_backfill (
  user_id uuid primary key references public.profiles (id) on delete cascade,
  cursor_day date,
  mode text not null default 'recent',
  last_polled_at timestamptz,
  updated_at timestamptz not null default now(),
  constraint intervals_backfill_mode check (mode in ('recent', 'older', 'poll'))
);

create table if not exists public.intervals_backfill_budget (
  id text primary key,
  calls integer not null default 0,
  calls_day date,
  updated_at timestamptz not null default now(),
  constraint intervals_backfill_budget_id check (id = 'global'),
  constraint intervals_backfill_budget_calls check (calls >= 0 and calls <= 1000)
);

alter table public.intervals_backfill enable row level security;
alter table public.intervals_backfill_budget enable row level security;

revoke all on table public.intervals_backfill from public;
revoke all on table public.intervals_backfill from anon;
revoke all on table public.intervals_backfill from authenticated;
grant all on table public.intervals_backfill to service_role;

revoke all on table public.intervals_backfill_budget from public;
revoke all on table public.intervals_backfill_budget from anon;
revoke all on table public.intervals_backfill_budget from authenticated;
grant all on table public.intervals_backfill_budget to service_role;

-- Splits for a full activity. Totals-only rows leave this null.
-- Skipped when 043 has not created intervals_activities yet.
do $$
begin
  if exists (
    select 1
    from information_schema.tables
    where table_schema = 'public'
      and table_name = 'intervals_activities'
  ) then
    alter table public.intervals_activities
      add column if not exists splits jsonb;
    if not exists (
      select 1 from pg_constraint where conname = 'intervals_activities_splits_array'
    ) then
      alter table public.intervals_activities
        add constraint intervals_activities_splits_array
        check (splits is null or jsonb_typeof(splits) = 'array');
    end if;
  end if;
end $$;

comment on table public.intervals_backfill is
  'Intervals.icu backfill cursor. Service role only. No athlete token.';

comment on table public.intervals_backfill_budget is
  'Shared daily hub-call count for backfill. Service role only. Not an athlete row.';
