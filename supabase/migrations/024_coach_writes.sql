-- Coach writes. Safe to run more than once.
-- Run this in the SQL editor after 023_teams.sql. The app does not apply it.
-- 004 stays unused. 025 and 026 stay reserved.
--
-- coach_exercises are prescribed from the frozen menu.
-- coach_exercise_logs are written only by that athlete.
-- team_events stores a race or an event. A main-race change is pending
-- until the athlete accepts. The plan row is not updated.
-- coach_session_locks store a coach-picked workout. A template id that is
-- not on the frozen menu is rejected.
-- coach_edit_log stores the row before and after each write.
--
-- Row level security is on. anon is revoked. There is no insert policy
-- and no update policy on the write tables. Authenticated has select only.
-- Changes go through the functions below.
-- Leaving a team, or being removed, deletes future locks and assignments
-- and logs each deleted row.

create table if not exists public.coach_allowed_templates (
  template_id text primary key,
  constraint coach_allowed_templates_id check (template_id ~ '^[a-z0-9_]+$')
);

-- Frozen menu ids from rio/templates/800m. This is the allowed list.
insert into public.coach_allowed_templates (template_id) values
  ('aer_10000_r0_x1'),
  ('aer_10500_r0_x1'),
  ('aer_11000_r0_x1'),
  ('aer_11500_r0_x1'),
  ('aer_12000_r0_x1'),
  ('aer_12500_r0_x1'),
  ('aer_13000_r0_x1'),
  ('aer_13500_r0_x1'),
  ('aer_14000_r0_x1'),
  ('aer_14500_r0_x1'),
  ('aer_15000_r0_x1'),
  ('aer_15500_r0_x1'),
  ('aer_16000_r0_x1'),
  ('aer_16500_r0_x1'),
  ('aer_17000_r0_x1'),
  ('aer_17500_r0_x1'),
  ('aer_18000_r0_x1'),
  ('aer_18500_r0_x1'),
  ('aer_19000_r0_x1'),
  ('aer_19500_r0_x1'),
  ('aer_20000_r0_x1'),
  ('aer_4000_r0_x1'),
  ('aer_4500_r0_x1'),
  ('aer_5000_r0_x1'),
  ('aer_5500_r0_x1'),
  ('aer_6000_r0_x1'),
  ('aer_6500_r0_x1'),
  ('aer_7000_r0_x1'),
  ('aer_7500_r0_x1'),
  ('aer_8000_r0_x1'),
  ('aer_8500_r0_x1'),
  ('aer_9000_r0_x1'),
  ('aer_9500_r0_x1'),
  ('an_400_r45_x4'),
  ('an_400_r45_x6'),
  ('an_500_r150_x3'),
  ('an_500_r150_x4'),
  ('an_600_r180_x3'),
  ('an_800_r240_x2'),
  ('an_800_r240_x3'),
  ('an_dn_800to400_r180_x3'),
  ('an_up_400to800_r180_x3'),
  ('ap_1000_r120_x4'),
  ('ap_600_r75_x6'),
  ('ap_600_r75_x8'),
  ('ap_700_r90_x5'),
  ('ap_800_r90_x4'),
  ('ap_800_r90_x5'),
  ('ap_800_r90_x6'),
  ('ap_py_400to800_r90_x5'),
  ('mv_100_r180_x6'),
  ('mv_100_r180_x8'),
  ('mv_120_r180_x4'),
  ('mv_120_r180_x6'),
  ('mv_40_r90_x12'),
  ('mv_60_r120_x10'),
  ('mv_60_r120_x8'),
  ('mv_80_r180_x6'),
  ('mv_80_r180_x8'),
  ('mv_up_40to120_r150_x4'),
  ('rr_150_r180_x4'),
  ('rr_200_r180_x4'),
  ('rr_300_r180_x2'),
  ('rr_300_r180_x3'),
  ('rr_400_r240_x2'),
  ('rr_800_r0_x1'),
  ('rr_up_150to300_r180_x3'),
  ('rr_up_150to400_r180_x4'),
  ('se_300_r75_x8'),
  ('se_350_r90_x6'),
  ('se_400_r90_x6'),
  ('se_500_r120_x4'),
  ('se_500_r120_x5'),
  ('se_py_200to400_r90_x5'),
  ('spd_150_r150_x10'),
  ('spd_150_r150_x6'),
  ('spd_150_r150_x8'),
  ('spd_200_r180_x6'),
  ('spd_200_r180_x8'),
  ('spd_250_r180_x5'),
  ('spd_250_r180_x6'),
  ('spd_300_r180_x4'),
  ('spd_300_r180_x5'),
  ('spd_py_150to300_r150_x5'),
  ('thr_1000_r60_x5'),
  ('thr_1200_r60_x4'),
  ('thr_1600_r90_x3'),
  ('thr_1600_r90_x4'),
  ('thr_2000_r90_x3'),
  ('thr_2400_r120_x2'),
  ('thr_5000_r0_x1'),
  ('thr_up_800to1600_r60_x3')
on conflict (template_id) do nothing;

create table if not exists public.coach_exercises (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams (id) on delete cascade,
  athlete_id uuid not null references public.profiles (id) on delete cascade,
  coach_id uuid not null references public.profiles (id) on delete cascade,
  placed_on date not null,
  exercise_id text not null,
  reason_code text not null,
  ontology_version text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint coach_exercises_reason check (reason_code = 'coach_exercise_placed'),
  constraint coach_exercises_version check (
    ontology_version = btrim(ontology_version)
    and char_length(ontology_version) between 1 and 40
  )
);

create unique index if not exists coach_exercises_one_day
  on public.coach_exercises (athlete_id, placed_on, exercise_id);

create index if not exists coach_exercises_team
  on public.coach_exercises (team_id, athlete_id, placed_on);

create table if not exists public.coach_exercise_logs (
  id uuid primary key default gen_random_uuid(),
  assignment_id uuid not null unique references public.coach_exercises (id) on delete cascade,
  team_id uuid not null references public.teams (id) on delete cascade,
  athlete_id uuid not null references public.profiles (id) on delete cascade,
  logged_on date not null,
  reason_code text not null,
  created_at timestamptz not null default now(),
  constraint coach_exercise_logs_reason check (reason_code = 'coach_exercise_logged')
);

create index if not exists coach_exercise_logs_athlete
  on public.coach_exercise_logs (athlete_id, logged_on);

create table if not exists public.team_events (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams (id) on delete cascade,
  athlete_id uuid not null references public.profiles (id) on delete cascade,
  coach_id uuid not null references public.profiles (id) on delete cascade,
  event_on date not null,
  kind text not null,
  name text not null,
  is_main boolean not null default false,
  status text not null,
  reason_code text not null,
  ontology_version text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint team_events_kind check (kind in ('race', 'event')),
  constraint team_events_name check (
    name = btrim(name)
    and char_length(name) between 1 and 80
  ),
  constraint team_events_status check (
    (
      is_main
      and kind = 'race'
      and status in ('pending', 'accepted')
      and reason_code in ('coach_main_race_proposed', 'coach_main_race_accepted')
    )
    or (
      not is_main
      and status = 'placed'
      and reason_code = 'coach_event_placed'
    )
  ),
  constraint team_events_version check (
    ontology_version = btrim(ontology_version)
    and char_length(ontology_version) between 1 and 40
  )
);

create unique index if not exists team_events_one_pending_main
  on public.team_events (team_id, athlete_id)
  where is_main and status = 'pending';

create index if not exists team_events_athlete_day
  on public.team_events (athlete_id, event_on);

create table if not exists public.coach_session_locks (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams (id) on delete cascade,
  athlete_id uuid not null references public.profiles (id) on delete cascade,
  coach_id uuid not null references public.profiles (id) on delete cascade,
  locked_on date not null,
  template_id text not null,
  reason_code text not null,
  ontology_version text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint coach_session_locks_reason check (reason_code = 'coach_session_locked'),
  constraint coach_session_locks_version check (
    ontology_version = btrim(ontology_version)
    and char_length(ontology_version) between 1 and 40
  )
);

create unique index if not exists coach_session_locks_one_day
  on public.coach_session_locks (athlete_id, locked_on);

create index if not exists coach_session_locks_team
  on public.coach_session_locks (team_id, athlete_id, locked_on);

create table if not exists public.coach_edit_log (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams (id) on delete cascade,
  athlete_id uuid not null references public.profiles (id) on delete cascade,
  actor_id uuid references public.profiles (id) on delete set null,
  table_name text not null,
  row_id uuid not null,
  action text not null,
  before_row jsonb not null,
  after_row jsonb not null,
  reason_code text not null,
  created_at timestamptz not null default now(),
  constraint coach_edit_log_action check (action in ('insert', 'update', 'delete')),
  constraint coach_edit_log_table check (table_name in (
    'coach_exercises',
    'coach_exercise_logs',
    'team_events',
    'coach_session_locks'
  )),
  constraint coach_edit_log_reason check (reason_code in (
    'coach_exercise_placed',
    'coach_exercise_logged',
    'coach_event_placed',
    'coach_main_race_proposed',
    'coach_main_race_accepted',
    'coach_session_locked',
    'coach_future_cleared'
  ))
);

create index if not exists coach_edit_log_athlete
  on public.coach_edit_log (athlete_id, created_at);

alter table public.coach_allowed_templates enable row level security;
alter table public.coach_exercises enable row level security;
alter table public.coach_exercise_logs enable row level security;
alter table public.team_events enable row level security;
alter table public.coach_session_locks enable row level security;
alter table public.coach_edit_log enable row level security;

revoke all on table public.coach_allowed_templates from public;
revoke all on table public.coach_allowed_templates from anon;
revoke all on table public.coach_allowed_templates from authenticated;
grant all on table public.coach_allowed_templates to service_role;

revoke all on table public.coach_exercises from public;
revoke all on table public.coach_exercises from anon;
revoke all on table public.coach_exercises from authenticated;
grant select on table public.coach_exercises to authenticated;
grant all on table public.coach_exercises to service_role;

revoke all on table public.coach_exercise_logs from public;
revoke all on table public.coach_exercise_logs from anon;
revoke all on table public.coach_exercise_logs from authenticated;
grant select on table public.coach_exercise_logs to authenticated;
grant all on table public.coach_exercise_logs to service_role;

revoke all on table public.team_events from public;
revoke all on table public.team_events from anon;
revoke all on table public.team_events from authenticated;
grant select on table public.team_events to authenticated;
grant all on table public.team_events to service_role;

revoke all on table public.coach_session_locks from public;
revoke all on table public.coach_session_locks from anon;
revoke all on table public.coach_session_locks from authenticated;
grant select on table public.coach_session_locks to authenticated;
grant all on table public.coach_session_locks to service_role;

revoke all on table public.coach_edit_log from public;
revoke all on table public.coach_edit_log from anon;
revoke all on table public.coach_edit_log from authenticated;
grant select on table public.coach_edit_log to authenticated;
grant all on table public.coach_edit_log to service_role;

create or replace function public.coach_plan_ontology(p_athlete_id uuid)
returns text
language sql
stable
security definer
set search_path = public
as $$
  select nullif(btrim(p.plan ->> 'ontology_version'), '')
  from public.plans p
  where p.user_id = p_athlete_id
    and jsonb_typeof(p.plan) = 'object'
    and jsonb_typeof(p.plan -> 'ontology_version') = 'string'
    and char_length(btrim(p.plan ->> 'ontology_version')) between 1 and 40
    and btrim(p.plan ->> 'ontology_version') = (p.plan ->> 'ontology_version')
  order by p.updated_at desc nulls last, p.id
  limit 1;
$$;

create or replace function public.coach_team_for(p_athlete_id uuid)
returns uuid
language sql
stable
security definer
set search_path = public
as $$
  select t.id
  from public.team_members m
  join public.teams t on t.id = m.team_id
  where m.athlete_id = p_athlete_id
    and m.status = 'active'
    and m.adult_confirmed_at is not null
    and t.coach_id = auth.uid()
    and t.coach_adult_confirmed_at is not null
    and public.coach_can_write(p_athlete_id)
  order by m.joined_at
  limit 1;
$$;

create or replace function public.coach_edit_record(
  p_team_id uuid,
  p_athlete_id uuid,
  p_actor_id uuid,
  p_table text,
  p_row_id uuid,
  p_action text,
  p_before jsonb,
  p_after jsonb,
  p_reason text
) returns void
language plpgsql
security definer
set search_path = public
as $$
begin
  perform set_config('rio.coach_write', 'on', true);
  insert into public.coach_edit_log (
    team_id, athlete_id, actor_id, table_name, row_id, action,
    before_row, after_row, reason_code
  ) values (
    p_team_id,
    p_athlete_id,
    p_actor_id,
    p_table,
    p_row_id,
    p_action,
    coalesce(p_before, 'null'::jsonb),
    coalesce(p_after, 'null'::jsonb),
    p_reason
  );
end;
$$;

-- The flag is set only inside the write functions. A direct insert, update,
-- or delete is rejected, including one from the table owner.
create or replace function public.guard_coach_write()
returns trigger
language plpgsql
set search_path = public
as $$
begin
  if tg_op = 'INSERT' and tg_table_name = 'coach_exercise_logs' then
    if auth.uid() is not null and auth.uid() is distinct from new.athlete_id then
      raise exception 'not allowed';
    end if;
    if not exists (
      select 1
      from public.coach_exercises e
      where e.id = new.assignment_id
        and e.athlete_id = new.athlete_id
        and e.team_id = new.team_id
        and e.placed_on = new.logged_on
    ) then
      raise exception 'not allowed';
    end if;
  end if;

  if tg_op in ('INSERT', 'UPDATE') and tg_table_name = 'coach_exercises' then
    if not exists (
      select 1 from public.coach_allowed_templates t
      where t.template_id = new.exercise_id
    ) then
      raise exception 'template is not on the menu';
    end if;
  end if;

  if tg_op in ('INSERT', 'UPDATE') and tg_table_name = 'coach_session_locks' then
    if not exists (
      select 1 from public.coach_allowed_templates t
      where t.template_id = new.template_id
    ) then
      raise exception 'template is not on the menu';
    end if;
  end if;

  if current_setting('rio.coach_write', true) = 'on' then
    if tg_op = 'DELETE' then
      return old;
    end if;
    return new;
  end if;

  raise exception 'not allowed';
end;
$$;

create or replace function public.coach_clear_future_assignments()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  rec record;
  v_actor uuid;
begin
  if tg_op is distinct from 'UPDATE' then
    return null;
  end if;
  if new.status not in ('left', 'removed')
     or new.status is not distinct from old.status then
    return null;
  end if;

  perform set_config('rio.coach_write', 'on', true);
  v_actor := coalesce(auth.uid(), new.athlete_id);

  for rec in
    select l.*
    from public.coach_exercise_logs l
    join public.coach_exercises e on e.id = l.assignment_id
    where e.team_id = new.team_id
      and e.athlete_id = new.athlete_id
      and e.placed_on > current_date
  loop
    perform public.coach_edit_record(
      rec.team_id, rec.athlete_id, v_actor, 'coach_exercise_logs', rec.id,
      'delete', to_jsonb(rec), null::jsonb, 'coach_future_cleared'
    );
    delete from public.coach_exercise_logs where id = rec.id;
  end loop;

  for rec in
    select *
    from public.coach_exercises
    where team_id = new.team_id
      and athlete_id = new.athlete_id
      and placed_on > current_date
  loop
    perform public.coach_edit_record(
      rec.team_id, rec.athlete_id, v_actor, 'coach_exercises', rec.id,
      'delete', to_jsonb(rec), null::jsonb, 'coach_future_cleared'
    );
    delete from public.coach_exercises where id = rec.id;
  end loop;

  for rec in
    select *
    from public.team_events
    where team_id = new.team_id
      and athlete_id = new.athlete_id
      and event_on > current_date
  loop
    perform public.coach_edit_record(
      rec.team_id, rec.athlete_id, v_actor, 'team_events', rec.id,
      'delete', to_jsonb(rec), null::jsonb, 'coach_future_cleared'
    );
    delete from public.team_events where id = rec.id;
  end loop;

  for rec in
    select *
    from public.coach_session_locks
    where team_id = new.team_id
      and athlete_id = new.athlete_id
      and locked_on > current_date
  loop
    perform public.coach_edit_record(
      rec.team_id, rec.athlete_id, v_actor, 'coach_session_locks', rec.id,
      'delete', to_jsonb(rec), null::jsonb, 'coach_future_cleared'
    );
    delete from public.coach_session_locks where id = rec.id;
  end loop;

  return null;
end;
$$;

create or replace function public.coach_place_exercise(
  p_athlete_id uuid,
  p_on date,
  p_exercise_id text
) returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_team uuid;
  v_version text;
  v_row public.coach_exercises%rowtype;
begin
  if auth.uid() is null or p_athlete_id is null or p_on is null or p_exercise_id is null then
    raise exception 'not allowed';
  end if;
  v_team := public.coach_team_for(p_athlete_id);
  if v_team is null then
    raise exception 'not allowed';
  end if;
  v_version := public.coach_plan_ontology(p_athlete_id);
  if v_version is null then
    raise exception 'no plan';
  end if;
  if not exists (
    select 1 from public.coach_allowed_templates t
    where t.template_id = p_exercise_id
  ) then
    raise exception 'template is not on the menu';
  end if;

  select * into v_row
  from public.coach_exercises
  where athlete_id = p_athlete_id
    and placed_on = p_on
    and exercise_id = p_exercise_id;
  if found then
    return v_row.id;
  end if;

  perform set_config('rio.coach_write', 'on', true);
  begin
    insert into public.coach_exercises (
      team_id, athlete_id, coach_id, placed_on, exercise_id, reason_code, ontology_version
    ) values (
      v_team, p_athlete_id, auth.uid(), p_on, p_exercise_id,
      'coach_exercise_placed', v_version
    )
    returning * into v_row;
  exception
    when unique_violation then
      select * into v_row
      from public.coach_exercises
      where athlete_id = p_athlete_id
        and placed_on = p_on
        and exercise_id = p_exercise_id;
      return v_row.id;
  end;

  perform public.coach_edit_record(
    v_team, p_athlete_id, auth.uid(), 'coach_exercises', v_row.id,
    'insert', null::jsonb, to_jsonb(v_row), 'coach_exercise_placed'
  );
  return v_row.id;
end;
$$;

create or replace function public.coach_log_exercise(p_assignment_id uuid)
returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_ex public.coach_exercises%rowtype;
  v_log public.coach_exercise_logs%rowtype;
begin
  if auth.uid() is null or p_assignment_id is null then
    raise exception 'not allowed';
  end if;
  select * into v_ex
  from public.coach_exercises
  where id = p_assignment_id;
  if not found or auth.uid() is distinct from v_ex.athlete_id then
    raise exception 'not allowed';
  end if;
  select * into v_log
  from public.coach_exercise_logs
  where assignment_id = v_ex.id;
  if found then
    return v_log.id;
  end if;

  perform set_config('rio.coach_write', 'on', true);
  insert into public.coach_exercise_logs (
    assignment_id, team_id, athlete_id, logged_on, reason_code
  ) values (
    v_ex.id, v_ex.team_id, v_ex.athlete_id, v_ex.placed_on, 'coach_exercise_logged'
  )
  returning * into v_log;

  perform public.coach_edit_record(
    v_ex.team_id, v_ex.athlete_id, auth.uid(), 'coach_exercise_logs', v_log.id,
    'insert', null::jsonb, to_jsonb(v_log), 'coach_exercise_logged'
  );
  return v_log.id;
end;
$$;

create or replace function public.coach_place_event(
  p_athlete_id uuid,
  p_on date,
  p_kind text,
  p_name text,
  p_main boolean
) returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_team uuid;
  v_version text;
  v_name text;
  v_main boolean;
  v_row public.team_events%rowtype;
begin
  if auth.uid() is null or p_athlete_id is null or p_on is null then
    raise exception 'not allowed';
  end if;
  v_team := public.coach_team_for(p_athlete_id);
  if v_team is null then
    raise exception 'not allowed';
  end if;
  v_version := public.coach_plan_ontology(p_athlete_id);
  if v_version is null then
    raise exception 'no plan';
  end if;
  if p_kind not in ('race', 'event') then
    raise exception 'not allowed';
  end if;
  v_main := p_main is true;
  if v_main and p_kind <> 'race' then
    raise exception 'not allowed';
  end if;
  v_name := btrim(p_name);
  if v_name is null
     or char_length(v_name) < 1
     or char_length(v_name) > 80
     or v_name ~ '[[:cntrl:]]' then
    raise exception 'not allowed';
  end if;

  perform set_config('rio.coach_write', 'on', true);
  begin
    insert into public.team_events (
      team_id, athlete_id, coach_id, event_on, kind, name, is_main,
      status, reason_code, ontology_version
    ) values (
      v_team,
      p_athlete_id,
      auth.uid(),
      p_on,
      p_kind,
      v_name,
      v_main,
      case when v_main then 'pending' else 'placed' end,
      case
        when v_main then 'coach_main_race_proposed'
        else 'coach_event_placed'
      end,
      v_version
    )
    returning * into v_row;
  exception
    when unique_violation then
      raise exception 'main race is already pending';
  end;

  perform public.coach_edit_record(
    v_team,
    p_athlete_id,
    auth.uid(),
    'team_events',
    v_row.id,
    'insert',
    null::jsonb,
    to_jsonb(v_row),
    v_row.reason_code
  );
  return v_row.id;
end;
$$;

create or replace function public.coach_accept_main_race(p_event_id uuid)
returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_row public.team_events%rowtype;
  v_new public.team_events%rowtype;
begin
  if auth.uid() is null or p_event_id is null then
    raise exception 'not allowed';
  end if;
  select * into v_row
  from public.team_events
  where id = p_event_id;
  if not found or auth.uid() is distinct from v_row.athlete_id or not v_row.is_main then
    raise exception 'not allowed';
  end if;
  if not exists (
    select 1
    from public.team_members m
    where m.team_id = v_row.team_id
      and m.athlete_id = auth.uid()
      and m.status = 'active'
  ) then
    raise exception 'not allowed';
  end if;
  if v_row.status = 'accepted' then
    return v_row.id;
  end if;
  if v_row.status <> 'pending' then
    raise exception 'not allowed';
  end if;

  perform set_config('rio.coach_write', 'on', true);
  update public.team_events
  set status = 'accepted',
      reason_code = 'coach_main_race_accepted',
      updated_at = now()
  where id = v_row.id
  returning * into v_new;

  perform public.coach_edit_record(
    v_new.team_id, v_new.athlete_id, auth.uid(), 'team_events', v_new.id,
    'update', to_jsonb(v_row), to_jsonb(v_new), 'coach_main_race_accepted'
  );
  return v_new.id;
end;
$$;

create or replace function public.coach_lock_session(
  p_athlete_id uuid,
  p_on date,
  p_template_id text
) returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_team uuid;
  v_version text;
  v_row public.coach_session_locks%rowtype;
  v_new public.coach_session_locks%rowtype;
  v_have boolean;
begin
  if auth.uid() is null or p_athlete_id is null or p_on is null or p_template_id is null then
    raise exception 'not allowed';
  end if;
  v_team := public.coach_team_for(p_athlete_id);
  if v_team is null then
    raise exception 'not allowed';
  end if;
  v_version := public.coach_plan_ontology(p_athlete_id);
  if v_version is null then
    raise exception 'no plan';
  end if;
  if not exists (
    select 1 from public.coach_allowed_templates t
    where t.template_id = p_template_id
  ) then
    raise exception 'template is not on the menu';
  end if;

  select * into v_row
  from public.coach_session_locks
  where athlete_id = p_athlete_id
    and locked_on = p_on;
  -- set_config below would replace found, so keep the lookup result.
  v_have := found;
  if v_have and v_row.template_id = p_template_id and v_row.ontology_version = v_version then
    return v_row.id;
  end if;

  perform set_config('rio.coach_write', 'on', true);
  if v_have then
    update public.coach_session_locks
    set template_id = p_template_id,
        ontology_version = v_version,
        coach_id = auth.uid(),
        team_id = v_team,
        updated_at = now()
    where id = v_row.id
    returning * into v_new;
    perform public.coach_edit_record(
      v_team, p_athlete_id, auth.uid(), 'coach_session_locks', v_new.id,
      'update', to_jsonb(v_row), to_jsonb(v_new), 'coach_session_locked'
    );
    return v_new.id;
  end if;

  begin
    insert into public.coach_session_locks (
      team_id, athlete_id, coach_id, locked_on, template_id, reason_code, ontology_version
    ) values (
      v_team, p_athlete_id, auth.uid(), p_on, p_template_id,
      'coach_session_locked', v_version
    )
    returning * into v_new;
  exception
    when unique_violation then
      select * into v_new
      from public.coach_session_locks
      where athlete_id = p_athlete_id
        and locked_on = p_on;
      return v_new.id;
  end;

  perform public.coach_edit_record(
    v_team, p_athlete_id, auth.uid(), 'coach_session_locks', v_new.id,
    'insert', null::jsonb, to_jsonb(v_new), 'coach_session_locked'
  );
  return v_new.id;
end;
$$;

drop trigger if exists coach_exercises_guard on public.coach_exercises;
create trigger coach_exercises_guard
  before insert or update or delete on public.coach_exercises
  for each row
  execute function public.guard_coach_write();

drop trigger if exists coach_exercise_logs_guard on public.coach_exercise_logs;
create trigger coach_exercise_logs_guard
  before insert or update or delete on public.coach_exercise_logs
  for each row
  execute function public.guard_coach_write();

drop trigger if exists team_events_guard on public.team_events;
create trigger team_events_guard
  before insert or update or delete on public.team_events
  for each row
  execute function public.guard_coach_write();

drop trigger if exists coach_session_locks_guard on public.coach_session_locks;
create trigger coach_session_locks_guard
  before insert or update or delete on public.coach_session_locks
  for each row
  execute function public.guard_coach_write();

drop trigger if exists coach_edit_log_guard on public.coach_edit_log;
create trigger coach_edit_log_guard
  before insert or update or delete on public.coach_edit_log
  for each row
  execute function public.guard_coach_write();

drop trigger if exists team_members_clear_future_coach_writes on public.team_members;
create trigger team_members_clear_future_coach_writes
  after update of status on public.team_members
  for each row
  execute function public.coach_clear_future_assignments();

drop policy if exists coach_exercises_select on public.coach_exercises;
create policy coach_exercises_select on public.coach_exercises
  for select to authenticated
  using (
    athlete_id = auth.uid()
    or public.caller_coaches_team(team_id)
  );

drop policy if exists coach_exercise_logs_select on public.coach_exercise_logs;
create policy coach_exercise_logs_select on public.coach_exercise_logs
  for select to authenticated
  using (
    athlete_id = auth.uid()
    or public.caller_coaches_team(team_id)
  );

drop policy if exists team_events_select on public.team_events;
create policy team_events_select on public.team_events
  for select to authenticated
  using (
    athlete_id = auth.uid()
    or public.caller_coaches_team(team_id)
  );

drop policy if exists coach_session_locks_select on public.coach_session_locks;
create policy coach_session_locks_select on public.coach_session_locks
  for select to authenticated
  using (
    athlete_id = auth.uid()
    or public.caller_coaches_team(team_id)
  );

drop policy if exists coach_edit_log_select on public.coach_edit_log;
create policy coach_edit_log_select on public.coach_edit_log
  for select to authenticated
  using (
    athlete_id = auth.uid()
    or public.caller_coaches_team(team_id)
  );

revoke all on function public.coach_plan_ontology(uuid) from public;
revoke all on function public.coach_plan_ontology(uuid) from anon;
revoke all on function public.coach_plan_ontology(uuid) from authenticated;
grant execute on function public.coach_plan_ontology(uuid) to current_user;

revoke all on function public.coach_team_for(uuid) from public;
revoke all on function public.coach_team_for(uuid) from anon;
revoke all on function public.coach_team_for(uuid) from authenticated;
grant execute on function public.coach_team_for(uuid) to current_user;

revoke all on function public.coach_edit_record(uuid, uuid, uuid, text, uuid, text, jsonb, jsonb, text) from public;
revoke all on function public.coach_edit_record(uuid, uuid, uuid, text, uuid, text, jsonb, jsonb, text) from anon;
revoke all on function public.coach_edit_record(uuid, uuid, uuid, text, uuid, text, jsonb, jsonb, text) from authenticated;
grant execute on function public.coach_edit_record(uuid, uuid, uuid, text, uuid, text, jsonb, jsonb, text) to current_user;

revoke all on function public.guard_coach_write() from public;
revoke all on function public.guard_coach_write() from anon;
grant execute on function public.guard_coach_write() to authenticated, service_role;

revoke all on function public.coach_clear_future_assignments() from public;
revoke all on function public.coach_clear_future_assignments() from anon;
grant execute on function public.coach_clear_future_assignments() to authenticated, service_role;

revoke all on function public.coach_place_exercise(uuid, date, text) from public;
revoke all on function public.coach_place_exercise(uuid, date, text) from anon;
grant execute on function public.coach_place_exercise(uuid, date, text) to authenticated, service_role;

revoke all on function public.coach_log_exercise(uuid) from public;
revoke all on function public.coach_log_exercise(uuid) from anon;
grant execute on function public.coach_log_exercise(uuid) to authenticated, service_role;

revoke all on function public.coach_place_event(uuid, date, text, text, boolean) from public;
revoke all on function public.coach_place_event(uuid, date, text, text, boolean) from anon;
grant execute on function public.coach_place_event(uuid, date, text, text, boolean) to authenticated, service_role;

revoke all on function public.coach_accept_main_race(uuid) from public;
revoke all on function public.coach_accept_main_race(uuid) from anon;
grant execute on function public.coach_accept_main_race(uuid) to authenticated, service_role;

revoke all on function public.coach_lock_session(uuid, date, text) from public;
revoke all on function public.coach_lock_session(uuid, date, text) from anon;
grant execute on function public.coach_lock_session(uuid, date, text) to authenticated, service_role;

comment on table public.coach_exercises is
  'A prescribed exercise on one day. Writes go through coach_place_exercise.';

comment on table public.coach_exercise_logs is
  'The athlete logs one prescribed exercise. The coach does not write this table.';

comment on table public.team_events is
  'A race or an event. A main-race change stays pending until the athlete accepts.';

comment on table public.coach_session_locks is
  'A coach-picked workout. The template id has to be on the frozen menu.';

comment on table public.coach_edit_log is
  'Before and after for one coach write. before_row and after_row are both stored.';

comment on table public.coach_allowed_templates is
  'Frozen menu template ids. Not an athlete row.';
