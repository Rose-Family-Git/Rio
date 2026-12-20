-- Opt-in native heart-rate samples for one run (HR-02b).
-- Safe to run more than once, including when rows are already present.
-- Running this file writes no rows. It does not update team_notices.
-- Row level security is on. public and anon have no grant.
-- A signed-in athlete can read and write only their own rows.
-- Coaches have no policy and no grant on this table.
-- samples is packed bytea, gzip of packed-v1. jsonb is not used.
-- 90-day retention is enforced by the app on read and write.
-- 046, 047, and 049 stay reserved. 057 is this file.
-- 004 stays unused. 025 and 026 stay reserved.
-- Run this in the SQL editor after 056_intervals_summary_hr.sql. The app does not apply it.

create table if not exists public.run_hr_samples (
  user_id uuid not null references public.profiles (id) on delete cascade,
  activity_id text not null,
  source text not null,
  started_at timestamptz not null,
  sample_count integer not null,
  encoding text not null,
  cadence_unit text not null,
  samples bytea not null,
  created_at timestamptz not null default now(),
  primary key (user_id, activity_id),
  constraint run_hr_samples_activity check (activity_id <> ''),
  constraint run_hr_samples_source check (source in ('intervals', 'fit', 'tcx')),
  constraint run_hr_samples_count check (sample_count >= 0),
  constraint run_hr_samples_encoding check (encoding = 'packed-v1-gzip'),
  constraint run_hr_samples_cadence check (cadence_unit in ('spm', 'unknown', 'none'))
);

alter table public.run_hr_samples enable row level security;

revoke all on table public.run_hr_samples from public;
revoke all on table public.run_hr_samples from anon;
grant select, insert, update, delete on table public.run_hr_samples to authenticated;
grant all on table public.run_hr_samples to service_role;

drop policy if exists run_hr_samples_own on public.run_hr_samples;
create policy run_hr_samples_own on public.run_hr_samples
  for all to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create index if not exists run_hr_samples_started_at
  on public.run_hr_samples (user_id, started_at);

comment on table public.run_hr_samples is
  'Opt-in native HR samples. Packed bytea, gzip. 90 days from started_at.';
