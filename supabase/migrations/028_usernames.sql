-- Public usernames. One row per account. Safe to run more than once.
-- Run this in the SQL editor. The app does not apply it.
-- This file inserts no rows. The word lists live in data/, not here.
--
-- username is the stored handle: lowercase ASCII letters and digits, 1 to 40
-- characters, with at least one letter. username_key is that same handle.
-- The unique key refuses a second row when the letters match in any case,
-- because every stored handle is lowercase.
--
-- username_history is the draft relation for a previous handle. It has no
-- unique key, so a released handle is free. Replacing a username does not
-- write a history row (REV-01). Deleting the profile cascades both tables,
-- so the delete leaves no tombstone.
--
-- Row level security is on. anon has no grant. A signed-in athlete can read
-- and write only their own usernames row. username_history is granted to the
-- service role only. The service role bypasses row level security. The public
-- page reads through the service role.

create table if not exists public.usernames (
  user_id uuid primary key references public.profiles (id) on delete cascade,
  username text not null,
  username_key text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint usernames_username_key unique (username_key),
  constraint usernames_shape check (
    char_length(username) between 1 and 40
    and username = lower(username)
    and username ~ '^[a-z0-9]+$'
    and username ~ '[a-z]'
    and username_key = lower(username)
  )
);

create unique index if not exists usernames_lower_username
  on public.usernames (lower(username));

create table if not exists public.username_history (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles (id) on delete cascade,
  username text not null,
  username_key text not null,
  changed_at timestamptz not null default now(),
  constraint username_history_shape check (
    char_length(username) between 1 and 40
    and username = lower(username)
    and username ~ '^[a-z0-9]+$'
    and username ~ '[a-z]'
    and username_key = lower(username)
  )
);

create index if not exists username_history_user_id
  on public.username_history (user_id);

alter table public.usernames enable row level security;
alter table public.username_history enable row level security;

revoke all on table public.usernames from public;
revoke all on table public.usernames from anon;
revoke all on table public.username_history from public;
revoke all on table public.username_history from anon;
revoke all on table public.username_history from authenticated;

grant select, insert, update, delete on table public.usernames to authenticated;
grant all on table public.usernames to service_role;
grant all on table public.username_history to service_role;

drop policy if exists usernames_own on public.usernames;
create policy usernames_own on public.usernames
  for all to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create or replace function public.touch_usernames_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists usernames_touch_updated_at on public.usernames;
create trigger usernames_touch_updated_at
  before insert or update on public.usernames
  for each row
  execute function public.touch_usernames_updated_at();
