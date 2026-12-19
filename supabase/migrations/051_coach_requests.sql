-- Coach sign-up requests (CS-ENG). Safe to run more than once.
-- Run this in the SQL editor after 050_intervals_dedupe.sql. The app does not apply it.
-- Running this file writes no rows. It does not update profiles, team_notices, or roles.
--
-- One row is a coach application: the account, the email from that account,
-- the submitted name, optional team or club, the 18+ confirmation, the goals,
-- and the review status. At most one pending request per account.
-- Row level security is on. public, anon, and authenticated have no grant.
-- The service role keeps the table.
-- 046, 047, and 049 stay reserved. 004 stays unused. 025 and 026 stay reserved.

create table if not exists public.coach_requests (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles (id) on delete cascade,
  email text not null,
  full_name text not null,
  team_or_club text not null default '',
  confirmed_adult_18_plus boolean not null,
  coaching_goals text not null,
  status text not null default 'pending',
  created_at timestamptz not null default now(),
  reviewed_at timestamptz,
  reviewed_by uuid
);

alter table public.coach_requests add column if not exists email text;
alter table public.coach_requests add column if not exists full_name text;
alter table public.coach_requests add column if not exists team_or_club text default '';
alter table public.coach_requests add column if not exists confirmed_adult_18_plus boolean;
alter table public.coach_requests add column if not exists coaching_goals text;
alter table public.coach_requests add column if not exists status text default 'pending';
alter table public.coach_requests add column if not exists created_at timestamptz default now();
alter table public.coach_requests add column if not exists reviewed_at timestamptz;
alter table public.coach_requests add column if not exists reviewed_by uuid;

alter table public.coach_requests alter column team_or_club set default '';
alter table public.coach_requests alter column status set default 'pending';
alter table public.coach_requests alter column created_at set default now();

alter table public.coach_requests drop constraint if exists coach_requests_status;
alter table public.coach_requests
  add constraint coach_requests_status check (status in ('pending', 'approved', 'declined'));

alter table public.coach_requests drop constraint if exists coach_requests_adult;
alter table public.coach_requests
  add constraint coach_requests_adult check (confirmed_adult_18_plus is true);

alter table public.coach_requests drop constraint if exists coach_requests_email_len;
alter table public.coach_requests
  add constraint coach_requests_email_len check (char_length(email) between 3 and 254);

alter table public.coach_requests drop constraint if exists coach_requests_name_len;
alter table public.coach_requests
  add constraint coach_requests_name_len check (char_length(btrim(full_name)) between 1 and 80);

alter table public.coach_requests drop constraint if exists coach_requests_team_len;
alter table public.coach_requests
  add constraint coach_requests_team_len check (char_length(team_or_club) between 0 and 80);

alter table public.coach_requests drop constraint if exists coach_requests_goals_len;
alter table public.coach_requests
  add constraint coach_requests_goals_len check (char_length(btrim(coaching_goals)) between 1 and 2000);

create unique index if not exists coach_requests_one_pending
  on public.coach_requests (user_id)
  where status = 'pending';

create index if not exists coach_requests_user_created
  on public.coach_requests (user_id, created_at desc);

create index if not exists coach_requests_status_created
  on public.coach_requests (status, created_at desc);

alter table public.coach_requests enable row level security;

revoke all on table public.coach_requests from public;
revoke all on table public.coach_requests from anon;
revoke all on table public.coach_requests from authenticated;
grant all on table public.coach_requests to service_role;
