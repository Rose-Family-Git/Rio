-- Intervals.icu oauth, connection, and activities (INT-02).
-- Spec name 026_intervals.sql is not used. This file is 043.
-- 004 stays unused. 025 and 026 stay reserved.
-- Safe to run more than once, including when rows are already present.
-- Running this file writes no rows. It does not update team_notices.
-- Row level security is on. public, anon, and authenticated have no grant.
-- The service role keeps the tables. There is no policy for other roles.
-- access_token and refresh_token are ciphertext (f2.) or empty.
-- This file stores no token.
-- Run this in the SQL editor after 042_weekly_digest_sends.sql. The app does not apply it.
-- Until it has been run, rio still has no Intervals.icu client.

create table if not exists public.intervals_oauth (
  user_id uuid primary key references public.profiles (id) on delete cascade,
  nonce text not null,
  state text not null,
  redirect_uri text not null default '',
  expires_at timestamptz not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint intervals_oauth_nonce check (char_length(nonce) between 1 and 128),
  constraint intervals_oauth_state check (char_length(state) between 1 and 128),
  constraint intervals_oauth_redirect check (char_length(redirect_uri) <= 300)
);

create table if not exists public.connections (
  user_id uuid primary key references public.profiles (id) on delete cascade,
  athlete_id text not null default '',
  scope text not null default '',
  status text not null default 'disconnected',
  access_token text not null default '',
  refresh_token text not null default '',
  expires_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint connections_status check (status in ('connected', 'disconnected')),
  constraint connections_scope check (scope = '' or scope = 'ACTIVITY:READ'),
  constraint connections_athlete check (char_length(athlete_id) <= 80),
  constraint connections_access_sealed check (
    access_token = '' or left(access_token, 3) = 'f2.'
  ),
  constraint connections_refresh_sealed check (
    refresh_token = '' or left(refresh_token, 3) = 'f2.'
  ),
  constraint connections_connected_has_seal check (
    status <> 'connected' or left(access_token, 3) = 'f2.'
  ),
  constraint connections_connected_scope check (
    status <> 'connected' or scope = 'ACTIVITY:READ'
  )
);

create table if not exists public.intervals_activities (
  user_id uuid not null references public.profiles (id) on delete cascade,
  activity_id text not null,
  name text not null default '',
  sport_type text not null default '',
  start_local text not null default '',
  distance_m double precision,
  moving_seconds integer,
  elapsed_seconds integer,
  confirmed boolean not null default false,
  reason_code text not null default 'activity_intervals_hub',
  ontology_version text not null default '',
  source text not null default 'intervals',
  created_at timestamptz not null default now(),
  primary key (user_id, activity_id),
  constraint intervals_activities_id check (char_length(activity_id) between 1 and 80),
  constraint intervals_activities_name check (char_length(name) <= 80),
  constraint intervals_activities_sport check (char_length(sport_type) <= 40),
  constraint intervals_activities_start check (char_length(start_local) <= 40),
  constraint intervals_activities_source check (source = 'intervals'),
  constraint intervals_activities_reason check (
    reason_code in (
      'activity_intervals_hub',
      'activity_runner_confirmed',
      'activity_intervals_flag_off',
      'activity_strava_excluded'
    )
  ),
  constraint intervals_activities_ontology check (
    ontology_version = '' or ontology_version in ('v0.1', 'rio/v0.3')
  ),
  constraint intervals_activities_confirmed check (
    confirmed = false or reason_code = 'activity_runner_confirmed'
  ),
  constraint intervals_activities_distance check (distance_m is null or distance_m > 0),
  constraint intervals_activities_moving check (moving_seconds is null or moving_seconds > 0),
  constraint intervals_activities_elapsed check (elapsed_seconds is null or elapsed_seconds > 0)
);

alter table public.intervals_oauth enable row level security;
alter table public.connections enable row level security;
alter table public.intervals_activities enable row level security;

revoke all on table public.intervals_oauth from public;
revoke all on table public.intervals_oauth from anon;
revoke all on table public.intervals_oauth from authenticated;
grant all on table public.intervals_oauth to service_role;

revoke all on table public.connections from public;
revoke all on table public.connections from anon;
revoke all on table public.connections from authenticated;
grant all on table public.connections to service_role;

revoke all on table public.intervals_activities from public;
revoke all on table public.intervals_activities from anon;
revoke all on table public.intervals_activities from authenticated;
grant all on table public.intervals_activities to service_role;

create index if not exists intervals_oauth_expires_at on public.intervals_oauth (expires_at);

comment on table public.intervals_oauth is
  'Intervals.icu oauth nonce. Service role only. No athlete token.';

comment on table public.connections is
  'Intervals.icu athlete connection. access_token and refresh_token are ciphertext. Service role only.';

comment on table public.intervals_activities is
  'Intervals.icu activities waiting for the runner. Service role only. A hub row does not count.';
