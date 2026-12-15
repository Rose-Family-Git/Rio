-- Intervals.icu dedupe fields (INT-09).
-- Safe to run more than once, including when rows are already present.
-- Running this file writes no rows. It does not update team_notices.
-- 046, 047, and 049 stay reserved. 048 is the webhook cursor.
-- Row level security stays on. public, anon, and authenticated have no grant.
-- The service role keeps intervals_activities. This file adds no policy.
-- 004 stays unused. 025 and 026 stay reserved.
-- Run this in the SQL editor after 048_intervals_webhook.sql. The app does not apply it.

do $$
begin
  if exists (
    select 1
    from information_schema.tables
    where table_schema = 'public'
      and table_name = 'intervals_activities'
  ) then
    alter table public.intervals_activities
      add column if not exists started_at text not null default '';
    alter table public.intervals_activities
      add column if not exists device_name text not null default '';
    alter table public.intervals_activities
      add column if not exists hub_source text not null default '';
    alter table public.intervals_activities
      add column if not exists strava_stub boolean not null default false;

    if not exists (
      select 1 from pg_constraint where conname = 'intervals_activities_started'
    ) then
      alter table public.intervals_activities
        add constraint intervals_activities_started
        check (char_length(started_at) <= 40);
    end if;
    if not exists (
      select 1 from pg_constraint where conname = 'intervals_activities_device'
    ) then
      alter table public.intervals_activities
        add constraint intervals_activities_device
        check (char_length(device_name) <= 80);
    end if;
    if not exists (
      select 1 from pg_constraint where conname = 'intervals_activities_hub_source'
    ) then
      alter table public.intervals_activities
        add constraint intervals_activities_hub_source
        check (char_length(hub_source) <= 40);
    end if;

    alter table public.intervals_activities enable row level security;
    revoke all on table public.intervals_activities from public;
    revoke all on table public.intervals_activities from anon;
    revoke all on table public.intervals_activities from authenticated;
    grant all on table public.intervals_activities to service_role;

    comment on column public.intervals_activities.started_at is
      'Local start clock from the hub. Empty when the payload had a date only.';
    comment on column public.intervals_activities.device_name is
      'Watch model from the hub, when the payload named one.';
    comment on column public.intervals_activities.hub_source is
      'Provider token from the hub, such as GARMIN_CONNECT or STRAVA.';
    comment on column public.intervals_activities.strava_stub is
      'True when the hub source is Strava. The row stays unconfirmed.';
  end if;
end $$;
