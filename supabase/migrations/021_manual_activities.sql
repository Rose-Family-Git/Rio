-- Rio-owned manual runs (E6). Same columns as strava_activities, plus source,
-- reason_code, and ontology_version. Runs only. Delete and re-log (no update grant).
-- A signed-in athlete can read and write only their own rows. auth.uid() is the scope.
-- Safe to run more than once. Run this in the SQL editor. The app does not apply it.

create table if not exists public.manual_activities (
  user_id uuid not null references public.profiles (id) on delete cascade,
  activity_id text not null,
  name text not null default 'Run',
  sport_type text not null default 'Run',
  start_local text not null default '',
  distance_m double precision,
  moving_seconds integer,
  elapsed_seconds integer,
  pace_s_per_km double precision,
  average_hr integer,
  max_hr integer,
  laps jsonb not null default '[]'::jsonb,
  template_id text not null default '',
  matched boolean not null default false,
  source text not null default 'rio',
  reason_code text not null default 'activity_manual_run',
  ontology_version text not null,
  created_at timestamptz not null default now(),
  primary key (user_id, activity_id),
  constraint manual_activities_activity_id check (activity_id <> ''),
  constraint manual_activities_source check (source = 'rio'),
  constraint manual_activities_sport check (sport_type = 'Run'),
  constraint manual_activities_reason check (reason_code = 'activity_manual_run'),
  constraint manual_activities_ontology check (ontology_version <> ''),
  constraint manual_activities_distance check (distance_m is null or distance_m > 0),
  constraint manual_activities_elapsed check (elapsed_seconds is null or elapsed_seconds > 0),
  constraint manual_activities_moving check (moving_seconds is null or moving_seconds > 0),
  constraint manual_activities_hr check (average_hr is null or (average_hr >= 30 and average_hr <= 230)),
  constraint manual_activities_max_hr check (max_hr is null or (max_hr >= 30 and max_hr <= 230)),
  constraint manual_activities_laps check (jsonb_typeof(laps) = 'array')
);

alter table public.manual_activities enable row level security;

revoke all on table public.manual_activities from public;
revoke all on table public.manual_activities from anon;
grant select, insert, delete on table public.manual_activities to authenticated;
grant all on table public.manual_activities to service_role;

drop policy if exists manual_activities_own on public.manual_activities;
create policy manual_activities_own on public.manual_activities
  for all to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);
