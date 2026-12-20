-- Terms acceptance and the separate heart-rate data opt-in (HR-01).
-- Safe to run more than once, including when rows are already present.
-- Running this file writes no rows. It does not update team_notices.
-- Row level security is on. public and anon have no grant.
-- A signed-in athlete can read and insert only their own acceptance rows.
-- Acceptances are append-only for authenticated: no update, delete, or truncate.
-- Heart-rate consent stays own-row read and write.
-- 046, 047, and 049 stay reserved. 055 is this file.
-- 004 stays unused. 025 and 026 stay reserved.
-- Run this in the SQL editor after 054_intervals_classification.sql. The app does not apply it.

create table if not exists public.legal_acceptances (
  user_id uuid not null references public.profiles (id) on delete cascade,
  legal_version text not null,
  terms_updated text not null,
  accepted_at timestamptz not null default now(),
  source text not null,
  primary key (user_id, legal_version),
  constraint legal_acceptances_source check (
    source in ('signup', 'signup_confirm', 'google', 'existing_user', 'reprompt')
  )
);

create table if not exists public.hr_data_consent (
  user_id uuid primary key references public.profiles (id) on delete cascade,
  streams_opt_in boolean not null default false,
  opt_in_at timestamptz,
  opt_in_version text,
  updated_at timestamptz not null default now()
);

alter table public.legal_acceptances enable row level security;
alter table public.hr_data_consent enable row level security;

revoke all on table public.legal_acceptances from public;
revoke all on table public.legal_acceptances from anon;
revoke all on table public.hr_data_consent from public;
revoke all on table public.hr_data_consent from anon;

revoke all on table public.legal_acceptances from authenticated;
grant select, insert on table public.legal_acceptances to authenticated;
grant select, insert, update on table public.hr_data_consent to authenticated;
grant all on table public.legal_acceptances to service_role;
grant all on table public.hr_data_consent to service_role;

drop policy if exists legal_acceptances_own on public.legal_acceptances;
drop policy if exists legal_acceptances_select on public.legal_acceptances;
drop policy if exists legal_acceptances_insert on public.legal_acceptances;
create policy legal_acceptances_select on public.legal_acceptances
  for select to authenticated
  using (auth.uid() = user_id);
create policy legal_acceptances_insert on public.legal_acceptances
  for insert to authenticated
  with check (auth.uid() = user_id);

drop policy if exists hr_data_consent_own on public.hr_data_consent;
create policy hr_data_consent_own on public.hr_data_consent
  for all to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create or replace function public.touch_hr_data_consent_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists hr_data_consent_touch_updated_at on public.hr_data_consent;
create trigger hr_data_consent_touch_updated_at
  before insert or update on public.hr_data_consent
  for each row
  execute function public.touch_hr_data_consent_updated_at();
