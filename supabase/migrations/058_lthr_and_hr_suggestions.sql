-- Optional LTHR zone mode and runner-accepted heart-rate suggestions (HR-04).
-- Safe to run more than once, including when rows are already present.
-- Running this file writes no rows. It does not update team_notices.
-- Existing heart_rate rows stay on Karvonen. zone_method defaults to karvonen.
-- LTHR-only rows may hold lthr with resting_hr and max_hr both null.
-- Half-filled Karvonen pairs stay rejected.
-- Row level security is on. public and anon have no grant.
-- A signed-in athlete can read and write only their own rows.
-- Coaches have no policy and no grant on hr_zone_suggestions.
-- 046, 047, and 049 stay reserved. 058 is this file.
-- 004 stays unused. 025 and 026 stay reserved.
-- Run this in the SQL editor after 057_run_hr_samples.sql. The app does not apply it.

alter table public.heart_rate add column if not exists zone_method text;
alter table public.heart_rate add column if not exists lthr numeric(5,1);

update public.heart_rate
   set zone_method = 'karvonen'
 where zone_method is null;

alter table public.heart_rate alter column zone_method set default 'karvonen';
alter table public.heart_rate alter column zone_method set not null;

alter table public.heart_rate drop constraint if exists heart_rate_zone_method;
alter table public.heart_rate
  add constraint heart_rate_zone_method check (zone_method in ('karvonen', 'lthr'));

alter table public.heart_rate drop constraint if exists heart_rate_lthr;
alter table public.heart_rate
  add constraint heart_rate_lthr check (lthr is null or (lthr >= 100 and lthr <= 220));

alter table public.heart_rate drop constraint if exists heart_rate_pair;
alter table public.heart_rate
  add constraint heart_rate_pair check (
    (resting_hr is null and max_hr is null)
    or (resting_hr is not null and max_hr is not null)
  );

create table if not exists public.hr_zone_suggestions (
  user_id uuid not null references public.profiles (id) on delete cascade,
  kind text not null,
  suggested_bpm smallint not null,
  current_bpm smallint not null,
  status text not null,
  shown_at timestamptz not null default now(),
  decided_at timestamptz,
  cooldown_until timestamptz,
  primary key (user_id, kind, shown_at),
  constraint hr_zone_suggestions_kind check (kind in ('lthr', 'max_hr')),
  constraint hr_zone_suggestions_suggested check (suggested_bpm >= 100 and suggested_bpm <= 230),
  constraint hr_zone_suggestions_current check (current_bpm >= 100 and current_bpm <= 230),
  constraint hr_zone_suggestions_status check (status in ('shown', 'accepted', 'kept', 'dismissed'))
);

alter table public.hr_zone_suggestions enable row level security;

revoke all on table public.hr_zone_suggestions from public;
revoke all on table public.hr_zone_suggestions from anon;
grant select, insert, update, delete on table public.hr_zone_suggestions to authenticated;
grant all on table public.hr_zone_suggestions to service_role;

drop policy if exists hr_zone_suggestions_own on public.hr_zone_suggestions;
create policy hr_zone_suggestions_own on public.hr_zone_suggestions
  for all to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create index if not exists hr_zone_suggestions_cooldown
  on public.hr_zone_suggestions (user_id, kind, decided_at desc);

create index if not exists hr_zone_suggestions_shown
  on public.hr_zone_suggestions (user_id, kind, shown_at desc);

comment on table public.hr_zone_suggestions is
  'Runner-accepted LTHR and max-HR suggestion cards. Own-row only. 42-day cooldown.';
