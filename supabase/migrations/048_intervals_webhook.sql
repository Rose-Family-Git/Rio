-- Intervals.icu webhook events and deferred fetches (INT-07).
-- Safe to run more than once, including when rows are already present.
-- Running this file writes no rows. It does not update team_notices.
-- 046 and 047 are reserved for other changes and may not exist yet.
-- 048 is this file.
-- Row level security is on. public, anon, and authenticated have no grant.
-- The service role keeps the tables. There is no policy for other roles.
-- The event key is the idempotency key. A pending row is not an activity.
-- 004 stays unused. 025 and 026 stay reserved.
-- Run this in the SQL editor after 045_intervals_backfill.sql. The app does not apply it.

create table if not exists public.intervals_webhook_events (
  event_key text primary key,
  event_type text not null,
  athlete_id text not null,
  activity_id text not null,
  user_id uuid not null references public.profiles (id) on delete cascade,
  created_at timestamptz not null default now(),
  constraint intervals_webhook_events_type check (
    event_type in ('ACTIVITY_UPLOADED', 'ACTIVITY_ANALYZED')
  ),
  constraint intervals_webhook_events_key check (char_length(event_key) between 1 and 200),
  constraint intervals_webhook_events_athlete check (char_length(athlete_id) between 1 and 80),
  constraint intervals_webhook_events_activity check (char_length(activity_id) between 1 and 80)
);

create table if not exists public.intervals_webhook_pending (
  user_id uuid not null references public.profiles (id) on delete cascade,
  activity_id text not null,
  athlete_id text not null,
  uploaded_at timestamptz not null,
  primary key (user_id, activity_id),
  constraint intervals_webhook_pending_athlete check (char_length(athlete_id) between 1 and 80),
  constraint intervals_webhook_pending_activity check (char_length(activity_id) between 1 and 80)
);

create index if not exists intervals_webhook_events_user
  on public.intervals_webhook_events (user_id);

alter table public.intervals_webhook_events enable row level security;
alter table public.intervals_webhook_pending enable row level security;

revoke all on table public.intervals_webhook_events from public;
revoke all on table public.intervals_webhook_events from anon;
revoke all on table public.intervals_webhook_events from authenticated;
grant all on table public.intervals_webhook_events to service_role;

revoke all on table public.intervals_webhook_pending from public;
revoke all on table public.intervals_webhook_pending from anon;
revoke all on table public.intervals_webhook_pending from authenticated;
grant all on table public.intervals_webhook_pending to service_role;

comment on table public.intervals_webhook_events is
  'Intervals.icu webhook idempotency. Service role only. No token and no activity body.';

comment on table public.intervals_webhook_pending is
  'Deferred Intervals.icu fetch. Service role only. Not an activity row.';
