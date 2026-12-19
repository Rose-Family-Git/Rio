-- Drop stored Strava tables and Strava-only columns (STR-REMOVE-2).
-- Safe to run more than once, on an empty database and on one that already has rows.
-- Running this file writes no rows. It does not update team_notices.
-- 052 is the Intervals daily budget. 053 is this file.
-- Does not drop or change intervals_* tables, intervals_activities.strava_stub,
-- manual_activities, or any upload, coach, team, review, or other non-Strava table.
-- strava_prompt_seen lives in Auth user metadata, not in a table column.
-- 004 stays unused. 025 and 026 stay reserved.
-- Run this in the SQL editor after 052_intervals_budget.sql. The app does not apply it.

begin;

-- Keep the coach Strava gate at least as strict for JSON rows. Dropping the
-- stored tables does not rewrite this function, so the two exists lookups
-- on those tables are removed here. Signature, security definer, search_path,
-- and the JSON checks stay.
create or replace function public.coach_row_is_strava(p_athlete_id uuid, p_row jsonb)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select
    p_athlete_id is null
    or p_row is null
    or jsonb_typeof(p_row) is distinct from 'object'
    or coalesce(p_row ->> 'source', '') = 'strava'
    or coalesce(p_row ->> 'strava_id', '') <> ''
    or p_row ?| array[
      'laps', 'streams', 'gps', 'latlng', 'polyline',
      'sample_hr', 'sample_time', 'average_hr', 'max_hr',
      'heart_rate', 'distance_m', 'pace', 'pace_s_per_km',
      'moving_seconds', 'elapsed_seconds', 'sport_type',
      'work_m', 'matched'
    ];
$$;

revoke all on function public.coach_row_is_strava(uuid, jsonb) from public;
revoke all on function public.coach_row_is_strava(uuid, jsonb) from anon;
revoke all on function public.coach_row_is_strava(uuid, jsonb) from authenticated;
grant execute on function public.coach_row_is_strava(uuid, jsonb) to current_user;

do $$
begin
  if exists (
    select 1
    from pg_catalog.pg_class c
    join pg_catalog.pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'strava_oauth'
  ) then
    drop trigger if exists strava_oauth_touch_updated_at on public.strava_oauth;
  end if;
  if exists (
    select 1
    from pg_catalog.pg_class c
    join pg_catalog.pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'run_hr_streams'
  ) then
    drop trigger if exists run_hr_streams_touch_updated_at on public.run_hr_streams;
  end if;
end $$;

drop index if exists public.strava_oauth_expires_at;

drop table if exists public.strava_tokens;
drop table if exists public.strava_activities;
drop table if exists public.strava_oauth;
drop table if exists public.run_hr_streams;

drop function if exists public.touch_strava_oauth_updated_at();
drop function if exists public.touch_run_hr_streams_updated_at();

do $$
begin
  if exists (
    select 1
    from information_schema.columns
    where table_schema = 'public'
      and table_name = 'bike_sessions'
      and column_name = 'strava_id'
  ) then
    alter table public.bike_sessions drop column if exists strava_id;
  end if;
end $$;

commit;
