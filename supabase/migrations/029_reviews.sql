-- Reviews (RV2a). Safe to run more than once.
-- Run this in the SQL editor after 028_usernames.sql. The app does not apply it.
-- Running this file writes no rows. Counters move only when bump_counter is called.
-- The profile-delete function writes a log reason code. It does not add a review row.
--
-- One review per account: user_id is unique. body is trimmed text, 1 to 500
-- characters. reason_code is published or held_medical. The row does not store
-- email, display name, Strava fields, the plan, heart rate, a form token, or
-- a captcha payload. The log stores a reason code and no body. A reply stores
-- its own text, not a copy of the review.
--
-- RV9. user_id references profiles(id) on delete set null. kept defaults false.
-- On profile delete, a review that is not kept is removed. A kept review stays
-- and user_id is set null, so it has no account. The public read still requires
-- a username, so that row is not public. The check reviews_kept_user refuses a
-- null user_id unless kept is true.
--
-- RV5. review_counters is per account and counter name. bump_counter adds one.
-- Deleting the account removes the counter rows.
--
-- Row level security is on. There is no policy for anon or authenticated.
-- Both roles are revoked. The service role is granted the tables and the
-- functions. The service role bypasses row level security. Another athlete
-- has no table read.

create table if not exists public.reviews (
  id uuid primary key default gen_random_uuid(),
  user_id uuid unique references public.profiles (id) on delete set null,
  body text not null,
  reason_code text not null,
  kept boolean not null default false,
  created_at timestamptz not null default now(),
  constraint reviews_body check (
    body = btrim(body)
    and char_length(body) between 1 and 500
  ),
  constraint reviews_reason check (reason_code in ('published', 'held_medical')),
  constraint reviews_kept_user check (user_id is not null or kept)
);

create table if not exists public.review_reports (
  id uuid primary key default gen_random_uuid(),
  review_id uuid not null references public.reviews (id) on delete cascade,
  reporter_id uuid references public.profiles (id) on delete set null,
  reason_code text not null,
  created_at timestamptz not null default now(),
  constraint review_reports_reason check (reason_code ~ '^[a-z][a-z0-9_]{0,63}$')
);

create unique index if not exists review_reports_one_per_reporter
  on public.review_reports (review_id, reporter_id)
  where reporter_id is not null;

create index if not exists review_reports_review_id
  on public.review_reports (review_id);

create index if not exists review_reports_reporter_id
  on public.review_reports (reporter_id);

create table if not exists public.review_log (
  id uuid primary key default gen_random_uuid(),
  review_id uuid references public.reviews (id) on delete set null,
  actor_id uuid references public.profiles (id) on delete set null,
  reason_code text not null,
  created_at timestamptz not null default now(),
  constraint review_log_reason check (reason_code ~ '^[a-z][a-z0-9_]{0,63}$')
);

create index if not exists review_log_review_id
  on public.review_log (review_id);

create index if not exists review_log_actor_id
  on public.review_log (actor_id);

create table if not exists public.review_replies (
  id uuid primary key default gen_random_uuid(),
  review_id uuid not null references public.reviews (id) on delete cascade,
  author_id uuid references public.profiles (id) on delete set null,
  body text not null,
  created_at timestamptz not null default now(),
  constraint review_replies_body check (
    body = btrim(body)
    and char_length(body) between 1 and 500
  )
);

create index if not exists review_replies_review_id
  on public.review_replies (review_id);

create index if not exists review_replies_author_id
  on public.review_replies (author_id);

create table if not exists public.review_prompt_state (
  user_id uuid primary key references public.profiles (id) on delete cascade,
  prompted_at timestamptz,
  dismissed_at timestamptz,
  updated_at timestamptz not null default now(),
  constraint review_prompt_state_dismiss check (
    dismissed_at is null or prompted_at is not null
  )
);

create table if not exists public.review_digest_state (
  id text primary key,
  last_review_id uuid references public.reviews (id) on delete set null,
  last_created_at timestamptz,
  updated_at timestamptz not null default now(),
  constraint review_digest_state_one check (id = 'global')
);

create table if not exists public.review_counters (
  user_id uuid not null references public.profiles (id) on delete cascade,
  counter_name text not null,
  n bigint not null default 0,
  updated_at timestamptz not null default now(),
  primary key (user_id, counter_name),
  constraint review_counters_n check (n >= 0),
  constraint review_counters_name check (counter_name ~ '^[a-z][a-z0-9_]{0,39}$')
);

alter table public.reviews enable row level security;
alter table public.review_reports enable row level security;
alter table public.review_log enable row level security;
alter table public.review_replies enable row level security;
alter table public.review_prompt_state enable row level security;
alter table public.review_digest_state enable row level security;
alter table public.review_counters enable row level security;

revoke all on table public.reviews from public;
revoke all on table public.reviews from anon;
revoke all on table public.reviews from authenticated;
grant all on table public.reviews to service_role;

revoke all on table public.review_reports from public;
revoke all on table public.review_reports from anon;
revoke all on table public.review_reports from authenticated;
grant all on table public.review_reports to service_role;

revoke all on table public.review_log from public;
revoke all on table public.review_log from anon;
revoke all on table public.review_log from authenticated;
grant all on table public.review_log to service_role;

revoke all on table public.review_replies from public;
revoke all on table public.review_replies from anon;
revoke all on table public.review_replies from authenticated;
grant all on table public.review_replies to service_role;

revoke all on table public.review_prompt_state from public;
revoke all on table public.review_prompt_state from anon;
revoke all on table public.review_prompt_state from authenticated;
grant all on table public.review_prompt_state to service_role;

revoke all on table public.review_digest_state from public;
revoke all on table public.review_digest_state from anon;
revoke all on table public.review_digest_state from authenticated;
grant all on table public.review_digest_state to service_role;

revoke all on table public.review_counters from public;
revoke all on table public.review_counters from anon;
revoke all on table public.review_counters from authenticated;
grant all on table public.review_counters to service_role;

create or replace function public.touch_review_row_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists review_prompt_state_touch_updated_at on public.review_prompt_state;
create trigger review_prompt_state_touch_updated_at
  before insert or update on public.review_prompt_state
  for each row
  execute function public.touch_review_row_updated_at();

drop trigger if exists review_digest_state_touch_updated_at on public.review_digest_state;
create trigger review_digest_state_touch_updated_at
  before insert or update on public.review_digest_state
  for each row
  execute function public.touch_review_row_updated_at();

drop trigger if exists review_counters_touch_updated_at on public.review_counters;
create trigger review_counters_touch_updated_at
  before insert or update on public.review_counters
  for each row
  execute function public.touch_review_row_updated_at();

-- RV5. Adds one to this account's counter. Does not write a review row.
create or replace function public.bump_counter(p_user_id uuid, p_name text)
returns bigint
language plpgsql
security definer
set search_path = public
as $$
declare
  next_n bigint;
begin
  if p_user_id is null or p_name is null then
    return null;
  end if;
  if p_name !~ '^[a-z][a-z0-9_]{0,39}$' then
    return null;
  end if;
  insert into public.review_counters (user_id, counter_name, n)
  values (p_user_id, p_name, 1)
  on conflict (user_id, counter_name)
  do update set n = public.review_counters.n + 1
  returning n into next_n;
  return next_n;
end;
$$;

revoke all on function public.bump_counter(uuid, text) from public;
revoke all on function public.bump_counter(uuid, text) from anon;
revoke all on function public.bump_counter(uuid, text) from authenticated;
grant execute on function public.bump_counter(uuid, text) to service_role;

-- RV9. Remove reviews that are not kept. Set user_id null on reviews that are kept.
-- Log reason codes: review_removed_with_profile, review_kept_user_cleared.
create or replace function public.reviews_on_profile_delete()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.review_log (review_id, actor_id, reason_code)
  select id, old.id, 'review_removed_with_profile'
  from public.reviews
  where user_id = old.id
    and kept = false;

  insert into public.review_log (review_id, actor_id, reason_code)
  select id, old.id, 'review_kept_user_cleared'
  from public.reviews
  where user_id = old.id
    and kept = true;

  update public.reviews
  set user_id = null
  where user_id = old.id
    and kept = true;

  delete from public.reviews
  where user_id = old.id
    and kept = false;

  return old;
end;
$$;

revoke all on function public.reviews_on_profile_delete() from public;
revoke all on function public.reviews_on_profile_delete() from anon;
revoke all on function public.reviews_on_profile_delete() from authenticated;
grant execute on function public.reviews_on_profile_delete() to service_role;

drop trigger if exists reviews_profile_delete on public.profiles;
create trigger reviews_profile_delete
  before delete on public.profiles
  for each row
  execute function public.reviews_on_profile_delete();
