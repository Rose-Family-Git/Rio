-- Weekly email opt-in on profiles. Off by default.
-- A signed-in athlete can flip only their own weekly_email flag.
-- One-click unsubscribe uses the service role after a signed link check.
-- Safe to run more than once. Run this in the SQL editor after 021. The app does not apply it.
-- Until it has been run, a hosted account cannot store the opt-in.

alter table public.profiles
  add column if not exists weekly_email boolean not null default false;

alter table public.profiles
  alter column weekly_email set default false;

alter table public.profiles enable row level security;

revoke all on table public.profiles from public;
revoke all on table public.profiles from anon;

revoke update on table public.profiles from authenticated;
grant select, insert, delete on table public.profiles to authenticated;
grant update (display_name, weekly_email) on table public.profiles to authenticated;
grant all on table public.profiles to service_role;

drop policy if exists profiles_own on public.profiles;
create policy profiles_own on public.profiles
  for all to authenticated
  using (auth.uid() = id)
  with check (auth.uid() = id);
