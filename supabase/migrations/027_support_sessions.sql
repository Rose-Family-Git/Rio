-- Support sessions (PA8). One row is one part of one day for the signed-in athlete.
-- items is the exercise list. result logs sets, reps or seconds, and load per exercise.
-- A signed-in athlete can read and write only their own rows. auth.uid() is the scope.
-- anon is revoked. The service role bypasses row level security. The app uses the signed-in key.
-- Safe to run more than once. Run this in the SQL editor. The app does not apply it.
-- Until it has been run, a support read is empty.

create table if not exists public.support_sessions (
  user_id uuid not null references public.profiles (id) on delete cascade,
  day date not null,
  part text not null,
  items jsonb not null,
  result jsonb not null,
  created_at timestamptz not null default now(),
  primary key (user_id, day, part),
  constraint support_sessions_part check (
    part ~ '^[a-z0-9]([a-z0-9-]{0,38}[a-z0-9])?$'
  ),
  constraint support_sessions_items check (
    jsonb_typeof(items) = 'array'
    and jsonb_array_length(items) between 1 and 24
  ),
  constraint support_sessions_result check (
    jsonb_typeof(result) = 'object'
    and result ->> 'reason_code' = 'pace_support_domain'
    and result ->> 'ontology_version' = 'rio/v0.3'
    and jsonb_typeof(result -> 'exercises') = 'array'
    and jsonb_array_length(result -> 'exercises') between 1 and 24
  )
);

alter table public.support_sessions enable row level security;

revoke all on table public.support_sessions from public;
revoke all on table public.support_sessions from anon;
grant select, insert, update, delete on table public.support_sessions to authenticated;
grant all on table public.support_sessions to service_role;

drop policy if exists support_sessions_own on public.support_sessions;
create policy support_sessions_own on public.support_sessions
  for all to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);
