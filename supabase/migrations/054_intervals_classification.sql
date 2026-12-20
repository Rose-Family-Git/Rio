-- Stored classification on Intervals.icu and upload rows (CLS-02).
-- Safe to run more than once, including when rows are already present.
-- Running this file writes no rows. It does not update team_notices.
-- Existing intervals_activities rows keep a null classification.
-- Row level security stays on. public, anon, and authenticated have no grant.
-- The service role keeps intervals_activities. This file adds no policy.
-- 046, 047, and 049 stay reserved. 054 is this file.
-- 004 stays unused. 025 and 026 stay reserved.
-- Run this in the SQL editor after 053_drop_strava.sql. The app does not apply it.

do $$
begin
  if exists (
    select 1
    from information_schema.tables
    where table_schema = 'public'
      and table_name = 'intervals_activities'
  ) then
    alter table public.intervals_activities
      add column if not exists classification jsonb;
    alter table public.intervals_activities
      add column if not exists reference jsonb;

    if not exists (
      select 1 from pg_constraint where conname = 'intervals_activities_classification_object'
    ) then
      alter table public.intervals_activities
        add constraint intervals_activities_classification_object
        check (classification is null or jsonb_typeof(classification) = 'object');
    end if;
    if not exists (
      select 1 from pg_constraint where conname = 'intervals_activities_reference_object'
    ) then
      alter table public.intervals_activities
        add constraint intervals_activities_reference_object
        check (reference is null or jsonb_typeof(reference) = 'object');
    end if;

    alter table public.intervals_activities enable row level security;
    revoke all on table public.intervals_activities from public;
    revoke all on table public.intervals_activities from anon;
    revoke all on table public.intervals_activities from authenticated;
    grant all on table public.intervals_activities to service_role;

    comment on column public.intervals_activities.classification is
      'Rules classification for this imported run. Null on rows stored before this file.';
    comment on column public.intervals_activities.reference is
      'Reference 800 used when the run was classified. Null when none was stored.';
  end if;
end $$;
