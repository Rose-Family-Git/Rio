-- Teams, membership, consent, and coach reads. Safe to run more than once.
-- Run this in the SQL editor. The app does not apply it.
-- Run this after 022. 024 stays reserved for the rest of coaching.
--
-- team_members.share defaults plan and results on, health off (D2).
-- adult_confirmed_at is required. The coach's confirmation is
-- teams.coach_adult_confirmed_at, also required. Both are 18+ flags.
-- An invite stores one sha256 hash of an 8-character code and expires
-- 14 days after it is issued. The code itself is not stored.
--
-- Row level security is on. anon is revoked. Authenticated coaches do
-- not get a policy on plans, season_state, or any other athlete table.
-- coach_can_read and coach_can_write are security definer. A read
-- returns null unless the caller is the coach of an active member and
-- that scope is on. Plan sessions keep date, weekday, template id,
-- reason codes, target outcome, and ontology_version. Results keep a
-- typed result's numbers and rules mark, and a week mark that is not
-- tied to a Strava row. Health is heart_rate, injury_areas,
-- injury_completions, and sore_spots. Strava tables are not returned.
-- strava_activities and run_hr_streams are read only to drop a result
-- whose activity id is one of those rows.

create schema if not exists extensions;

do $$
declare
  ext_schema text;
begin
  if not exists (select 1 from pg_extension where extname = 'pgcrypto') then
    create extension pgcrypto with schema extensions;
  end if;
  select n.nspname into ext_schema
  from pg_extension e
  join pg_namespace n on n.oid = e.extnamespace
  where e.extname = 'pgcrypto';
  if ext_schema is distinct from 'extensions' then
    execute format(
      'create or replace function extensions.digest(text, text) returns bytea language sql immutable as $fn$ select %I.digest($1, $2) $fn$',
      ext_schema
    );
  end if;
end $$;

create table if not exists public.teams (
  id uuid primary key default gen_random_uuid(),
  coach_id uuid not null references public.profiles (id) on delete cascade,
  coach_adult_confirmed_at timestamptz not null,
  created_at timestamptz not null default now()
);

create table if not exists public.team_members (
  team_id uuid not null references public.teams (id) on delete cascade,
  athlete_id uuid not null references public.profiles (id) on delete cascade,
  share jsonb not null default '{"plan": true, "results": true, "health": false}'::jsonb,
  adult_confirmed_at timestamptz not null,
  status text not null default 'active',
  joined_at timestamptz not null default now(),
  removed_at timestamptz,
  updated_at timestamptz not null default now(),
  primary key (team_id, athlete_id),
  constraint team_members_status check (status in ('active', 'left', 'removed')),
  constraint team_members_share_scopes check (
    jsonb_typeof(share) = 'object'
    and share - 'plan' - 'results' - 'health' = '{}'::jsonb
    and jsonb_typeof(share -> 'plan') = 'boolean'
    and jsonb_typeof(share -> 'results') = 'boolean'
    and jsonb_typeof(share -> 'health') = 'boolean'
  )
);

alter table public.team_members
  alter column share set default '{"plan": true, "results": true, "health": false}'::jsonb;

create table if not exists public.team_invites (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams (id) on delete cascade,
  code_hash text not null,
  created_by uuid not null references public.profiles (id) on delete cascade,
  created_at timestamptz not null default now(),
  expires_at timestamptz not null default (now() + interval '14 days'),
  consumed_at timestamptz,
  constraint team_invites_code_hash check (code_hash ~ '^[0-9a-f]{64}$'),
  constraint team_invites_window check (
    expires_at > created_at
    and expires_at <= created_at + interval '14 days'
  )
);

create table if not exists public.team_consent_log (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams (id) on delete cascade,
  user_id uuid not null references public.profiles (id) on delete cascade,
  actor_id uuid not null references public.profiles (id) on delete cascade,
  reason_code text not null,
  share jsonb,
  created_at timestamptz not null default now(),
  constraint team_consent_reason check (reason_code in (
    'team_adult_confirmed',
    'team_member_joined',
    'team_share_set',
    'team_member_left',
    'team_member_removed',
    'team_invite_issued'
  )),
  constraint team_consent_share check (share is null or jsonb_typeof(share) = 'object')
);

create table if not exists public.team_join_attempts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles (id) on delete cascade,
  team_id uuid references public.teams (id) on delete set null,
  outcome text not null,
  reason_code text not null,
  created_at timestamptz not null default now(),
  constraint team_join_attempts_outcome check (outcome in ('accepted', 'rejected', 'expired')),
  constraint team_join_attempts_reason check (reason_code in (
    'team_join_accepted',
    'team_join_rejected',
    'team_join_expired',
    'team_adult_required'
  ))
);

create index if not exists teams_coach_id on public.teams (coach_id);

create index if not exists team_members_athlete on public.team_members (athlete_id, status);

create unique index if not exists team_invites_code_hash on public.team_invites (code_hash);

create unique index if not exists team_invites_one_live
  on public.team_invites (team_id)
  where consumed_at is null;

create index if not exists team_consent_log_team on public.team_consent_log (team_id, created_at);

create index if not exists team_join_attempts_user on public.team_join_attempts (user_id, created_at);

alter table public.teams enable row level security;
alter table public.team_members enable row level security;
alter table public.team_invites enable row level security;
alter table public.team_consent_log enable row level security;
alter table public.team_join_attempts enable row level security;

revoke all on table public.teams from public;
revoke all on table public.teams from anon;
revoke all on table public.team_members from public;
revoke all on table public.team_members from anon;
revoke all on table public.team_invites from public;
revoke all on table public.team_invites from anon;
revoke all on table public.team_consent_log from public;
revoke all on table public.team_consent_log from anon;
revoke all on table public.team_join_attempts from public;
revoke all on table public.team_join_attempts from anon;

grant select, insert on table public.teams to authenticated;
grant select, update on table public.team_members to authenticated;
grant select, delete on table public.team_invites to authenticated;
grant select on table public.team_consent_log to authenticated;
grant select on table public.team_join_attempts to authenticated;

grant all on table public.teams to service_role;
grant all on table public.team_members to service_role;
grant all on table public.team_invites to service_role;
grant all on table public.team_consent_log to service_role;
grant all on table public.team_join_attempts to service_role;

-- True only when auth.uid() is the coach of this team and that account's
-- role is coach. Security definer so membership policies can ask without
-- re-entering teams row level security.
create or replace function public.caller_coaches_team(p_team_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from public.teams t
    join public.profiles coach on coach.id = t.coach_id
    where t.id = p_team_id
      and t.coach_id = auth.uid()
      and coach.role = 'coach'
      and t.coach_adult_confirmed_at is not null
  );
$$;

create or replace function public.coach_active_link(p_athlete_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select p_athlete_id is not null
    and exists (
      select 1
      from public.team_members m
      join public.teams t on t.id = m.team_id
      join public.profiles coach on coach.id = t.coach_id
      where m.athlete_id = p_athlete_id
        and m.status = 'active'
        and m.adult_confirmed_at is not null
        and t.coach_id = auth.uid()
        and t.coach_adult_confirmed_at is not null
        and coach.role = 'coach'
        and m.athlete_id <> t.coach_id
    );
$$;

-- True when the object is a Strava row or points at one. Activity ids are
-- compared and never returned. A typed result with no Strava link is false.
create or replace function public.coach_row_is_strava(p_athlete_id uuid, p_row jsonb)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select
    p_athlete_id is null
    or p_row is null
    or jsonb_typeof(p_row) is distinct from 'object'
    or coalesce(p_row ->> 'source', '') = 'strava'
    or coalesce(p_row ->> 'strava_id', '') <> ''
    or p_row ?| array[
      'laps', 'streams', 'gps', 'latlng', 'polyline',
      'sample_hr', 'sample_time', 'average_hr', 'max_hr',
      'heart_rate', 'distance_m', 'pace', 'pace_s_per_km',
      'moving_seconds', 'elapsed_seconds', 'sport_type',
      'work_m', 'matched'
    ]
    or exists (
      select 1
      from public.strava_activities s
      where s.user_id = p_athlete_id
        and s.activity_id <> ''
        and s.activity_id in (
          nullif(p_row ->> 'intervals', ''),
          nullif(p_row ->> 'activity_id', ''),
          nullif(p_row ->> 'id', '')
        )
    )
    or exists (
      select 1
      from public.run_hr_streams r
      where r.user_id = p_athlete_id
        and r.activity_id <> ''
        and r.activity_id in (
          nullif(p_row ->> 'intervals', ''),
          nullif(p_row ->> 'activity_id', ''),
          nullif(p_row ->> 'id', '')
        )
    );
$$;

-- Numbers and the rules mark. Anything else on the object stays off.
create or replace function public.coach_typed_result(p_row jsonb)
returns jsonb
language plpgsql
stable
security definer
set search_path = public
as $$
declare
  numbers jsonb;
  template text;
begin
  if p_row is null or jsonb_typeof(p_row) is distinct from 'object' then
    return null;
  end if;
  if p_row ->> 'mark' not in ('on_track', 'not_hitting', 'smashing') then
    return null;
  end if;
  numbers := p_row -> 'numbers';
  if jsonb_typeof(numbers) is distinct from 'array'
     or jsonb_array_length(numbers) < 1
     or jsonb_array_length(numbers) > 32 then
    return null;
  end if;
  if exists (
    select 1
    from jsonb_array_elements(numbers) item
    where jsonb_typeof(item) is distinct from 'number'
  ) then
    return null;
  end if;
  template := p_row ->> 'template_id';
  if template is null or template = '' or char_length(template) > 80
     or jsonb_typeof(p_row -> 'template_id') is distinct from 'string' then
    template := null;
  end if;
  return jsonb_strip_nulls(jsonb_build_object(
    'template_id', template,
    'numbers', numbers,
    'mark', p_row ->> 'mark'
  ));
end;
$$;

create or replace function public.coach_can_read(p_athlete_id uuid, p_scope text)
returns boolean
language plpgsql
stable
security definer
set search_path = public
as $$
begin
  if p_athlete_id is null or p_scope is null then
    return false;
  end if;
  if not public.coach_active_link(p_athlete_id) then
    return false;
  end if;
  return exists (
    select 1
    from public.team_members m
    join public.teams t on t.id = m.team_id
    where m.athlete_id = p_athlete_id
      and m.status = 'active'
      and t.coach_id = auth.uid()
      and (
        (p_scope = 'plan' and (m.share -> 'plan') = 'true'::jsonb)
        or (p_scope = 'results' and (m.share -> 'results') = 'true'::jsonb)
        or (p_scope = 'health' and (m.share -> 'health') = 'true'::jsonb)
      )
  );
end;
$$;

create or replace function public.coach_can_write(p_athlete_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select public.coach_active_link(p_athlete_id);
$$;

create or replace function public.coach_read_member(p_athlete_id uuid)
returns jsonb
language sql
stable
security definer
set search_path = public
as $$
  select case
    when not public.coach_active_link(p_athlete_id) then null
    else (
      select jsonb_build_object(
        'display_name', pr.display_name,
        'team_id', t.id,
        'athlete_id', m.athlete_id
      )
      from public.team_members m
      join public.teams t on t.id = m.team_id
      join public.profiles pr on pr.id = m.athlete_id
      where m.athlete_id = p_athlete_id
        and m.status = 'active'
        and t.coach_id = auth.uid()
      order by m.joined_at
      limit 1
    )
  end;
$$;

create or replace function public.coach_read_plan(p_athlete_id uuid)
returns jsonb
language plpgsql
stable
security definer
set search_path = public
as $$
declare
  rec record;
  result jsonb := '[]'::jsonb;
  sessions jsonb;
  session jsonb;
  codes jsonb;
  version jsonb;
  weekday text;
  outcome jsonb;
  n integer;
begin
  if not public.coach_can_read(p_athlete_id, 'plan') then
    return null;
  end if;
  for rec in
    select p.plan
    from public.plans p
    where p.user_id = p_athlete_id
    order by p.start_date, p.id
  loop
    sessions := '[]'::jsonb;
    version := 'null'::jsonb;
    if jsonb_typeof(rec.plan) = 'object'
       and jsonb_typeof(rec.plan -> 'ontology_version') = 'string'
       and char_length(rec.plan ->> 'ontology_version') <= 40 then
      version := rec.plan -> 'ontology_version';
    end if;
    if jsonb_typeof(rec.plan) = 'object'
       and jsonb_typeof(rec.plan -> 'sessions') = 'array' then
      n := 0;
      for session in
        select value
        from jsonb_array_elements(rec.plan -> 'sessions')
      loop
        n := n + 1;
        exit when n > 500;
        if jsonb_typeof(session) is distinct from 'object' then
          continue;
        end if;
        if coalesce(session ->> 'date', '') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' then
          continue;
        end if;
        if jsonb_typeof(session -> 'template_id') is distinct from 'string'
           or coalesce(session ->> 'template_id', '') = ''
           or char_length(session ->> 'template_id') > 80 then
          continue;
        end if;
        select coalesce(
          jsonb_agg(item) filter (
            where jsonb_typeof(item) = 'string' and char_length(item #>> '{}') <= 80
          ),
          '[]'::jsonb
        )
        into codes
        from jsonb_array_elements(
          case
            when jsonb_typeof(session -> 'reason_codes') = 'array' then session -> 'reason_codes'
            else '[]'::jsonb
          end
        ) item;
        codes := coalesce(codes, '[]'::jsonb);
        weekday := session ->> 'day_of_week';
        if jsonb_typeof(session -> 'day_of_week') is distinct from 'string'
           or char_length(weekday) > 20 then
          weekday := null;
        end if;
        if jsonb_typeof(session -> 'target_outcome') = 'string'
           and char_length(session ->> 'target_outcome') <= 400 then
          outcome := session -> 'target_outcome';
        else
          outcome := 'null'::jsonb;
        end if;
        sessions := sessions || jsonb_build_array(jsonb_strip_nulls(jsonb_build_object(
          'date', session -> 'date',
          'weekday', weekday,
          'template_id', session -> 'template_id',
          'reason_codes', codes,
          'target_outcome', outcome
        )));
      end loop;
    end if;
    result := result || jsonb_build_array(jsonb_build_object(
      'ontology_version', version,
      'sessions', sessions
    ));
  end loop;
  return result;
end;
$$;

create or replace function public.coach_read_results(p_athlete_id uuid)
returns jsonb
language plpgsql
stable
security definer
set search_path = public
as $$
declare
  rec record;
  result_row record;
  actual_key text;
  actual jsonb;
  session jsonb;
  mark_key text;
  mark_value text;
  poisoned text[] := '{}';
  week_dates text[];
  typed jsonb := '[]'::jsonb;
  weeks jsonb := '[]'::jsonb;
  one jsonb;
  n integer;
begin
  if not public.coach_can_read(p_athlete_id, 'results') then
    return null;
  end if;
  for rec in
    select p.start_date, p.goal_date, p.plan, p.marks, p.actuals
    from public.plans p
    where p.user_id = p_athlete_id
    order by p.start_date, p.id
  loop
    poisoned := array[]::text[];
    n := 0;
    if jsonb_typeof(rec.actuals) = 'object' then
      for actual_key, actual in
        select key, value
        from jsonb_each(rec.actuals)
      loop
        n := n + 1;
        exit when n > 500;
        if public.coach_row_is_strava(p_athlete_id, actual) then
          poisoned := poisoned || actual_key;
          continue;
        end if;
        one := public.coach_typed_result(actual);
        if one is null or actual_key !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' then
          continue;
        end if;
        typed := typed || jsonb_build_array(one || jsonb_build_object('date', actual_key));
      end loop;
    end if;
    if jsonb_typeof(rec.marks) = 'object'
       and jsonb_typeof(rec.plan) = 'object'
       and jsonb_typeof(rec.plan -> 'sessions') = 'array' then
      for mark_key, mark_value in
        select key, value
        from jsonb_each_text(rec.marks)
      loop
        if jsonb_typeof(rec.marks -> mark_key) is distinct from 'string' then
          continue;
        end if;
        if mark_value not in ('on_track', 'not_hitting', 'smashing') then
          continue;
        end if;
        week_dates := array[]::text[];
        for session in
          select value
          from jsonb_array_elements(rec.plan -> 'sessions')
        loop
          if jsonb_typeof(session) = 'object'
             and session ->> 'week_number' = mark_key
             and coalesce(session ->> 'date', '') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' then
            week_dates := week_dates || (session ->> 'date');
          end if;
        end loop;
        if cardinality(week_dates) = 0 or week_dates && poisoned then
          continue;
        end if;
        weeks := weeks || jsonb_build_array(jsonb_build_object(
          'week', mark_key,
          'mark', mark_value,
          'start_date', rec.start_date,
          'goal_date', rec.goal_date
        ));
      end loop;
    end if;
  end loop;

  n := 0;
  for result_row in
    select r.logged_on, r.template_id, r.payload
    from public.results r
    where r.user_id = p_athlete_id
    order by r.logged_on, r.id
  loop
    n := n + 1;
    exit when n > 500;
    if public.coach_row_is_strava(p_athlete_id, result_row.payload) then
      continue;
    end if;
    one := public.coach_typed_result(result_row.payload);
    if one is null or coalesce(result_row.logged_on, '') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' then
      continue;
    end if;
    if one ->> 'template_id' is null
       and coalesce(result_row.template_id, '') <> ''
       and char_length(result_row.template_id) <= 80 then
      one := one || jsonb_build_object('template_id', result_row.template_id);
    end if;
    typed := typed || jsonb_build_array(
      one || jsonb_build_object('date', result_row.logged_on)
    );
  end loop;

  return jsonb_build_object('typed_results', typed, 'week_marks', weeks);
end;
$$;

create or replace function public.coach_read_health(p_athlete_id uuid)
returns jsonb
language sql
stable
security definer
set search_path = public
as $$
  select case
    when not public.coach_can_read(p_athlete_id, 'health') then null
    else jsonb_build_object(
      'heart_rate', (
        select jsonb_build_object(
          'resting_hr', h.resting_hr,
          'max_hr', h.max_hr,
          'no_monitor', h.no_monitor,
          'zones', h.zones
        )
        from public.heart_rate h
        where h.user_id = p_athlete_id
      ),
      'injury_areas', coalesce((
        select jsonb_agg(jsonb_build_object(
          'area_id', a.area_id,
          'anchor_on', a.anchor_on,
          'level', a.level
        ) order by a.area_id)
        from public.injury_areas a
        where a.user_id = p_athlete_id
      ), '[]'::jsonb),
      'injury_completions', coalesce((
        select jsonb_agg(jsonb_build_object(
          'done_on', c.done_on,
          'block_id', c.block_id
        ) order by c.done_on, c.block_id)
        from public.injury_completions c
        where c.user_id = p_athlete_id
      ), '[]'::jsonb),
      'sore_spots', coalesce((
        select jsonb_agg(jsonb_build_object(
          'region', s.region,
          'severity', s.severity,
          'started_on', s.started_on,
          'check_in_on', s.check_in_on,
          'cleared', s.cleared
        ) order by s.region)
        from public.sore_spots s
        where s.user_id = p_athlete_id
      ), '[]'::jsonb)
    )
  end;
$$;

create or replace function public.hash_team_invite_code(p_code text)
returns text
language sql
immutable
set search_path = public, extensions
as $$
  select case
    when p_code ~ '^[A-Za-z0-9]{8}$'
      then encode(extensions.digest(p_code, 'sha256'), 'hex')
    else null
  end;
$$;

create or replace function public.issue_team_invite(p_team_id uuid, p_code text)
returns timestamptz
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_hash text;
  v_created timestamptz;
  v_expires timestamptz;
begin
  if auth.uid() is null or not public.caller_coaches_team(p_team_id) then
    raise exception 'not allowed';
  end if;
  v_hash := public.hash_team_invite_code(p_code);
  if v_hash is null then
    raise exception 'invite code is not 8 characters';
  end if;
  v_created := now();
  v_expires := v_created + interval '14 days';
  update public.team_invites
  set consumed_at = v_created
  where team_id = p_team_id
    and consumed_at is null;
  insert into public.team_invites (team_id, code_hash, created_by, created_at, expires_at)
  values (p_team_id, v_hash, auth.uid(), v_created, v_expires);
  insert into public.team_consent_log (team_id, user_id, actor_id, reason_code)
  values (p_team_id, auth.uid(), auth.uid(), 'team_invite_issued');
  return v_expires;
exception
  when unique_violation then
    raise exception 'invite code is not available';
end;
$$;

create or replace function public.join_team(p_code text, p_adult boolean)
returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_hash text;
  v_invite public.team_invites%rowtype;
  v_team uuid;
begin
  if auth.uid() is null
     or not exists (select 1 from public.profiles where id = auth.uid()) then
    raise exception 'not allowed';
  end if;
  v_hash := public.hash_team_invite_code(p_code);
  if v_hash is null then
    insert into public.team_join_attempts (user_id, outcome, reason_code)
    values (auth.uid(), 'rejected', 'team_join_rejected');
    return null;
  end if;
  select * into v_invite
  from public.team_invites
  where code_hash = v_hash;
  if not found or v_invite.consumed_at is not null then
    insert into public.team_join_attempts (user_id, outcome, reason_code)
    values (auth.uid(), 'rejected', 'team_join_rejected');
    return null;
  end if;
  if v_invite.expires_at <= now() then
    insert into public.team_join_attempts (user_id, outcome, reason_code)
    values (auth.uid(), 'expired', 'team_join_expired');
    return null;
  end if;
  if exists (
    select 1 from public.teams t
    where t.id = v_invite.team_id and t.coach_id = auth.uid()
  ) then
    insert into public.team_join_attempts (user_id, outcome, reason_code)
    values (auth.uid(), 'rejected', 'team_join_rejected');
    return null;
  end if;
  if p_adult is not true then
    insert into public.team_join_attempts (user_id, outcome, reason_code)
    values (auth.uid(), 'rejected', 'team_adult_required');
    return null;
  end if;
  v_team := v_invite.team_id;
  insert into public.team_members (team_id, athlete_id, adult_confirmed_at, status)
  values (v_team, auth.uid(), now(), 'active')
  on conflict (team_id, athlete_id) do update
    set status = 'active',
        removed_at = null
    where public.team_members.status is distinct from 'active';
  insert into public.team_join_attempts (user_id, team_id, outcome, reason_code)
  values (auth.uid(), v_team, 'accepted', 'team_join_accepted');
  return v_team;
end;
$$;

create or replace function public.touch_team_member_updated_at()
returns trigger
language plpgsql
set search_path = public
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

create or replace function public.guard_team_member()
returns trigger
language plpgsql
set search_path = public
as $$
declare
  v_owner name;
begin
  if tg_op = 'INSERT'
     and new.athlete_id = (
       select t.coach_id from public.teams t where t.id = new.team_id
     ) then
    raise exception 'not allowed';
  end if;

  select pg_catalog.pg_get_userbyid(c.relowner) into v_owner
  from pg_catalog.pg_class c
  join pg_catalog.pg_namespace n on n.oid = c.relnamespace
  where n.nspname = 'public' and c.relname = 'team_members';

  if coalesce(auth.role(), '') = 'service_role'
     or current_user in ('service_role', 'postgres', 'supabase_admin')
     or current_user = v_owner then
    return new;
  end if;

  if tg_op = 'INSERT' then
    if auth.uid() is distinct from new.athlete_id or new.status <> 'active' then
      raise exception 'not allowed';
    end if;
    new.removed_at := null;
    return new;
  end if;

  if new.team_id is distinct from old.team_id
     or new.athlete_id is distinct from old.athlete_id
     or new.joined_at is distinct from old.joined_at then
    raise exception 'not allowed';
  end if;

  if auth.uid() = old.athlete_id then
    if new.adult_confirmed_at is distinct from old.adult_confirmed_at then
      raise exception 'not allowed';
    end if;
    if new.status is distinct from old.status and new.status <> 'left' then
      raise exception 'not allowed';
    end if;
    if old.status <> 'active' and new.share is distinct from old.share then
      raise exception 'not allowed';
    end if;
    if new.status = old.status then
      new.removed_at := old.removed_at;
    end if;
    if new.status = 'left' and old.status = 'active' then
      new.removed_at := now();
    end if;
    return new;
  end if;

  if public.caller_coaches_team(old.team_id) then
    if new.share is distinct from old.share
       or new.adult_confirmed_at is distinct from old.adult_confirmed_at then
      raise exception 'not allowed';
    end if;
    if new.status is distinct from old.status and new.status <> 'removed' then
      raise exception 'not allowed';
    end if;
    if new.status = old.status then
      new.removed_at := old.removed_at;
    end if;
    if new.status = 'removed' and old.status is distinct from 'removed' then
      new.removed_at := now();
    end if;
    return new;
  end if;

  raise exception 'not allowed';
end;
$$;

create or replace function public.log_team_member_consent()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  v_actor uuid;
begin
  v_actor := coalesce(auth.uid(), new.athlete_id);
  if tg_op = 'INSERT'
     or (tg_op = 'UPDATE' and new.status = 'active' and old.status is distinct from 'active') then
    insert into public.team_consent_log (team_id, user_id, actor_id, reason_code, share)
    values (new.team_id, new.athlete_id, v_actor, 'team_adult_confirmed', new.share);
    insert into public.team_consent_log (team_id, user_id, actor_id, reason_code, share)
    values (new.team_id, new.athlete_id, v_actor, 'team_member_joined', new.share);
  end if;
  if tg_op = 'UPDATE' and new.share is distinct from old.share then
    insert into public.team_consent_log (team_id, user_id, actor_id, reason_code, share)
    values (new.team_id, new.athlete_id, v_actor, 'team_share_set', new.share);
  end if;
  if tg_op = 'UPDATE' and new.status = 'left' and old.status is distinct from 'left' then
    insert into public.team_consent_log (team_id, user_id, actor_id, reason_code)
    values (new.team_id, new.athlete_id, v_actor, 'team_member_left');
  end if;
  if tg_op = 'UPDATE' and new.status = 'removed' and old.status is distinct from 'removed' then
    insert into public.team_consent_log (team_id, user_id, actor_id, reason_code)
    values (new.team_id, new.athlete_id, v_actor, 'team_member_removed');
  end if;
  return null;
end;
$$;

drop trigger if exists team_members_guard on public.team_members;
create trigger team_members_guard
  before insert or update on public.team_members
  for each row
  execute function public.guard_team_member();

drop trigger if exists team_members_touch_updated_at on public.team_members;
create trigger team_members_touch_updated_at
  before insert or update on public.team_members
  for each row
  execute function public.touch_team_member_updated_at();

drop trigger if exists team_members_log_consent on public.team_members;
create trigger team_members_log_consent
  after insert or update on public.team_members
  for each row
  execute function public.log_team_member_consent();

drop policy if exists teams_select on public.teams;
create policy teams_select on public.teams
  for select to authenticated
  using (
    coach_id = auth.uid()
    or exists (
      select 1
      from public.team_members m
      where m.team_id = teams.id
        and m.athlete_id = auth.uid()
    )
  );

drop policy if exists teams_insert on public.teams;
create policy teams_insert on public.teams
  for insert to authenticated
  with check (
    coach_id = auth.uid()
    and coach_adult_confirmed_at is not null
    and exists (
      select 1
      from public.profiles p
      where p.id = auth.uid()
        and p.role = 'coach'
    )
  );

drop policy if exists team_members_select on public.team_members;
create policy team_members_select on public.team_members
  for select to authenticated
  using (
    athlete_id = auth.uid()
    or public.caller_coaches_team(team_id)
  );

drop policy if exists team_members_update on public.team_members;
create policy team_members_update on public.team_members
  for update to authenticated
  using (
    athlete_id = auth.uid()
    or public.caller_coaches_team(team_id)
  )
  with check (
    athlete_id = auth.uid()
    or public.caller_coaches_team(team_id)
  );

drop policy if exists team_invites_select on public.team_invites;
create policy team_invites_select on public.team_invites
  for select to authenticated
  using (public.caller_coaches_team(team_id));

drop policy if exists team_invites_delete on public.team_invites;
create policy team_invites_delete on public.team_invites
  for delete to authenticated
  using (public.caller_coaches_team(team_id));

drop policy if exists team_consent_select on public.team_consent_log;
create policy team_consent_select on public.team_consent_log
  for select to authenticated
  using (
    user_id = auth.uid()
    or actor_id = auth.uid()
    or public.caller_coaches_team(team_id)
  );

drop policy if exists team_join_attempts_select on public.team_join_attempts;
create policy team_join_attempts_select on public.team_join_attempts
  for select to authenticated
  using (user_id = auth.uid());

revoke all on function public.caller_coaches_team(uuid) from public;
revoke all on function public.caller_coaches_team(uuid) from anon;
grant execute on function public.caller_coaches_team(uuid) to authenticated, service_role;

revoke all on function public.coach_active_link(uuid) from public;
revoke all on function public.coach_active_link(uuid) from anon;
revoke all on function public.coach_active_link(uuid) from authenticated;
grant execute on function public.coach_active_link(uuid) to current_user;

revoke all on function public.coach_row_is_strava(uuid, jsonb) from public;
revoke all on function public.coach_row_is_strava(uuid, jsonb) from anon;
revoke all on function public.coach_row_is_strava(uuid, jsonb) from authenticated;
grant execute on function public.coach_row_is_strava(uuid, jsonb) to current_user;

revoke all on function public.coach_typed_result(jsonb) from public;
revoke all on function public.coach_typed_result(jsonb) from anon;
revoke all on function public.coach_typed_result(jsonb) from authenticated;
grant execute on function public.coach_typed_result(jsonb) to current_user;

revoke all on function public.hash_team_invite_code(text) from public;
revoke all on function public.hash_team_invite_code(text) from anon;
revoke all on function public.hash_team_invite_code(text) from authenticated;
grant execute on function public.hash_team_invite_code(text) to current_user;

revoke all on function public.coach_can_read(uuid, text) from public;
revoke all on function public.coach_can_read(uuid, text) from anon;
grant execute on function public.coach_can_read(uuid, text) to authenticated, service_role;

revoke all on function public.coach_can_write(uuid) from public;
revoke all on function public.coach_can_write(uuid) from anon;
grant execute on function public.coach_can_write(uuid) to authenticated, service_role;

revoke all on function public.coach_read_member(uuid) from public;
revoke all on function public.coach_read_member(uuid) from anon;
grant execute on function public.coach_read_member(uuid) to authenticated, service_role;

revoke all on function public.coach_read_plan(uuid) from public;
revoke all on function public.coach_read_plan(uuid) from anon;
grant execute on function public.coach_read_plan(uuid) to authenticated, service_role;

revoke all on function public.coach_read_results(uuid) from public;
revoke all on function public.coach_read_results(uuid) from anon;
grant execute on function public.coach_read_results(uuid) to authenticated, service_role;

revoke all on function public.coach_read_health(uuid) from public;
revoke all on function public.coach_read_health(uuid) from anon;
grant execute on function public.coach_read_health(uuid) to authenticated, service_role;

revoke all on function public.issue_team_invite(uuid, text) from public;
revoke all on function public.issue_team_invite(uuid, text) from anon;
grant execute on function public.issue_team_invite(uuid, text) to authenticated, service_role;

revoke all on function public.join_team(text, boolean) from public;
revoke all on function public.join_team(text, boolean) from anon;
grant execute on function public.join_team(text, boolean) to authenticated, service_role;

revoke all on function public.touch_team_member_updated_at() from public;
revoke all on function public.touch_team_member_updated_at() from anon;
grant execute on function public.touch_team_member_updated_at() to authenticated, service_role;

revoke all on function public.guard_team_member() from public;
revoke all on function public.guard_team_member() from anon;
grant execute on function public.guard_team_member() to authenticated, service_role;

revoke all on function public.log_team_member_consent() from public;
revoke all on function public.log_team_member_consent() from anon;
grant execute on function public.log_team_member_consent() to authenticated, service_role;

comment on column public.team_members.share is
  'Scopes plan and results default on. Health defaults off.';

comment on column public.team_members.adult_confirmed_at is
  'When this athlete confirmed they are 18 or older. Required.';

comment on column public.teams.coach_adult_confirmed_at is
  'When this coach confirmed they are 18 or older. Required.';

comment on column public.team_invites.code_hash is
  'sha256 hex of one 8-character code. The code is not stored. Expires 14 days after created_at.';
