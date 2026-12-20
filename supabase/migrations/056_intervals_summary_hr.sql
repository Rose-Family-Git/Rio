-- Summary average and max heart rate on Intervals.icu and upload rows (HR-02a).
-- Safe to run more than once, including when rows are already present.
-- Running this file writes no rows. It does not update team_notices.
-- Existing intervals_activities rows keep null average_hr, max_hr, and hr_stream_status.
-- Row level security stays on. public, anon, and authenticated have no grant.
-- The service role keeps intervals_activities. This file adds no policy.
-- hr_stream_status stays null in HR-02a. HR-02b fills it.
-- 046, 047, and 049 stay reserved. 056 is this file.
-- 004 stays unused. 025 and 026 stay reserved.
-- Run this in the SQL editor after 055_legal_hr_consent.sql. The app does not apply it.

do $$
begin
  if exists (
    select 1
    from information_schema.tables
    where table_schema = 'public'
      and table_name = 'intervals_activities'
  ) then
    alter table public.intervals_activities
      add column if not exists average_hr smallint;
    alter table public.intervals_activities
      add column if not exists max_hr smallint;
    alter table public.intervals_activities
      add column if not exists hr_stream_status text;

    if not exists (
      select 1 from pg_constraint where conname = 'intervals_activities_average_hr_range'
    ) then
      alter table public.intervals_activities
        add constraint intervals_activities_average_hr_range
        check (average_hr is null or (average_hr >= 30 and average_hr <= 230));
    end if;
    if not exists (
      select 1 from pg_constraint where conname = 'intervals_activities_max_hr_range'
    ) then
      alter table public.intervals_activities
        add constraint intervals_activities_max_hr_range
        check (max_hr is null or (max_hr >= 30 and max_hr <= 230));
    end if;
    if not exists (
      select 1 from pg_constraint where conname = 'intervals_activities_hr_stream_status_allowed'
    ) then
      alter table public.intervals_activities
        add constraint intervals_activities_hr_stream_status_allowed
        check (
          hr_stream_status is null
          or hr_stream_status in ('stored', 'not_opted_in', 'unavailable', 'no_hr', 'budget')
        );
    end if;

    alter table public.intervals_activities enable row level security;
    revoke all on table public.intervals_activities from public;
    revoke all on table public.intervals_activities from anon;
    revoke all on table public.intervals_activities from authenticated;
    grant all on table public.intervals_activities to service_role;

    comment on column public.intervals_activities.average_hr is
      'Summary average heart rate in bpm. Null when missing or outside 30-230.';
    comment on column public.intervals_activities.max_hr is
      'Summary max heart rate in bpm. Null when missing or outside 30-230.';
    comment on column public.intervals_activities.hr_stream_status is
      'HR-02b stream status. Null until that change writes it.';
  end if;
end $$;
