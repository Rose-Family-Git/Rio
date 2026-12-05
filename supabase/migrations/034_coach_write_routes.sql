-- Coach write routes. Safe to run more than once.
-- Run this in the SQL editor after 024_coach_writes.sql. The app does not apply it.
-- 004 stays unused. 025 and 026 stay reserved.
--
-- These functions are the patch, delete, decline, team-wide place, and
-- notice path. They do not update plans, results, or marks, and they do
-- not read Strava tables. A main-race row stays pending until the athlete
-- accepts. A smaller race or a calendar event is placed and a notice is
-- stored for that athlete.
--
-- Row level security stays on. anon stays revoked. There is still no
-- insert, update, or delete policy. Authenticated has select only.

alter table public.coach_edit_log drop constraint if exists coach_edit_log_reason;

alter table public.coach_edit_log
  add constraint coach_edit_log_reason check (reason_code in (
    'coach_exercise_placed',
    'coach_exercise_logged',
    'coach_exercise_updated',
    'coach_exercise_removed',
    'coach_event_placed',
    'coach_event_updated',
    'coach_event_cancelled',
    'coach_main_race_proposed',
    'coach_main_race_accepted',
    'coach_main_race_declined',
    'coach_session_locked',
    'coach_future_cleared'
  ));

create table if not exists public.team_notices (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams (id) on delete cascade,
  athlete_id uuid not null references public.profiles (id) on delete cascade,
  event_id uuid,
  reason_code text not null,
  created_at timestamptz not null default now()
);

alter table public.team_notices drop constraint if exists team_notices_reason;

alter table public.team_notices
  add constraint team_notices_reason check (reason_code = 'coach_athlete_notified');

create index if not exists team_notices_athlete
  on public.team_notices (athlete_id, created_at);

alter table public.team_notices enable row level security;

revoke all on table public.team_notices from public;
revoke all on table public.team_notices from anon;
revoke all on table public.team_notices from authenticated;
grant select on table public.team_notices to authenticated;
grant all on table public.team_notices to service_role;

create or replace function public.coach_notify(
  p_team_id uuid,
  p_athlete_id uuid,
  p_event_id uuid
) returns void
language plpgsql
security definer
set search_path = public
as $$
begin
  if p_team_id is null or p_athlete_id is null then
    raise exception 'not allowed';
  end if;
  perform set_config('rio.coach_write', 'on', true);
  insert into public.team_notices (team_id, athlete_id, event_id, reason_code)
  values (p_team_id, p_athlete_id, p_event_id, 'coach_athlete_notified');
end;
$$;

-- Same place as 024, plus a notice when the row is not a pending main race.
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
  if not v_main then
    perform public.coach_notify(v_team, p_athlete_id, v_row.id);
  end if;
  return v_row.id;
end;
$$;

-- Null athlete places one row for every active member, in one transaction.
create or replace function public.coach_place_exercises(
  p_team_id uuid,
  p_athlete_id uuid,
  p_on date,
  p_exercise_id text
) returns jsonb
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_id uuid;
  v_ids jsonb := '[]'::jsonb;
  rec record;
begin
  if auth.uid() is null or p_team_id is null or p_on is null or p_exercise_id is null then
    raise exception 'not allowed';
  end if;
  if not public.caller_coaches_team(p_team_id) then
    raise exception 'not allowed';
  end if;
  if p_athlete_id is not null then
    if public.coach_team_for(p_athlete_id) is distinct from p_team_id then
      raise exception 'not allowed';
    end if;
    v_id := public.coach_place_exercise(p_athlete_id, p_on, p_exercise_id);
    return jsonb_build_array(v_id);
  end if;
  if not exists (
    select 1 from public.coach_allowed_templates t
    where t.template_id = p_exercise_id
  ) then
    raise exception 'template is not on the menu';
  end if;
  for rec in
    select m.athlete_id
    from public.team_members m
    join public.teams t on t.id = m.team_id
    where m.team_id = p_team_id
      and m.status = 'active'
      and m.adult_confirmed_at is not null
      and m.athlete_id <> t.coach_id
    order by m.joined_at
  loop
    v_id := public.coach_place_exercise(rec.athlete_id, p_on, p_exercise_id);
    v_ids := v_ids || jsonb_build_array(v_id);
  end loop;
  if v_ids = '[]'::jsonb then
    raise exception 'not allowed';
  end if;
  return v_ids;
end;
$$;

create or replace function public.coach_update_exercise(
  p_id uuid,
  p_on date,
  p_exercise_id text
) returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_row public.coach_exercises%rowtype;
  v_new public.coach_exercises%rowtype;
  v_team uuid;
begin
  if auth.uid() is null or p_id is null or p_on is null or p_exercise_id is null then
    raise exception 'not allowed';
  end if;
  select * into v_row
  from public.coach_exercises
  where id = p_id;
  if not found then
    raise exception 'not allowed';
  end if;
  v_team := public.coach_team_for(v_row.athlete_id);
  if v_team is null or v_team is distinct from v_row.team_id then
    raise exception 'not allowed';
  end if;
  if not exists (
    select 1 from public.coach_allowed_templates t
    where t.template_id = p_exercise_id
  ) then
    raise exception 'template is not on the menu';
  end if;
  if v_row.placed_on = p_on and v_row.exercise_id = p_exercise_id then
    return v_row.id;
  end if;

  perform set_config('rio.coach_write', 'on', true);
  begin
    update public.coach_exercises
    set placed_on = p_on,
        exercise_id = p_exercise_id,
        coach_id = auth.uid(),
        updated_at = now()
    where id = v_row.id
    returning * into v_new;
  exception
    when unique_violation then
      raise exception 'exercise is already placed';
  end;

  perform public.coach_edit_record(
    v_new.team_id, v_new.athlete_id, auth.uid(), 'coach_exercises', v_new.id,
    'update', to_jsonb(v_row), to_jsonb(v_new), 'coach_exercise_updated'
  );
  return v_new.id;
end;
$$;

create or replace function public.coach_delete_exercise(p_id uuid)
returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_row public.coach_exercises%rowtype;
  v_team uuid;
  rec record;
begin
  if auth.uid() is null or p_id is null then
    raise exception 'not allowed';
  end if;
  select * into v_row
  from public.coach_exercises
  where id = p_id;
  if not found then
    raise exception 'not allowed';
  end if;
  v_team := public.coach_team_for(v_row.athlete_id);
  if v_team is null or v_team is distinct from v_row.team_id then
    raise exception 'not allowed';
  end if;

  perform set_config('rio.coach_write', 'on', true);
  for rec in
    select *
    from public.coach_exercise_logs
    where assignment_id = v_row.id
  loop
    perform public.coach_edit_record(
      rec.team_id, rec.athlete_id, auth.uid(), 'coach_exercise_logs', rec.id,
      'delete', to_jsonb(rec), null::jsonb, 'coach_exercise_removed'
    );
    delete from public.coach_exercise_logs where id = rec.id;
  end loop;

  perform public.coach_edit_record(
    v_row.team_id, v_row.athlete_id, auth.uid(), 'coach_exercises', v_row.id,
    'delete', to_jsonb(v_row), null::jsonb, 'coach_exercise_removed'
  );
  delete from public.coach_exercises where id = v_row.id;
  return v_row.id;
end;
$$;

create or replace function public.coach_update_event(
  p_id uuid,
  p_on date,
  p_name text
) returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_row public.team_events%rowtype;
  v_new public.team_events%rowtype;
  v_team uuid;
  v_name text;
begin
  if auth.uid() is null or p_id is null or p_on is null then
    raise exception 'not allowed';
  end if;
  select * into v_row
  from public.team_events
  where id = p_id;
  if not found then
    raise exception 'not allowed';
  end if;
  if v_row.is_main and v_row.status = 'accepted' then
    raise exception 'main race is accepted';
  end if;
  v_team := public.coach_team_for(v_row.athlete_id);
  if v_team is null or v_team is distinct from v_row.team_id then
    raise exception 'not allowed';
  end if;
  v_name := btrim(p_name);
  if v_name is null
     or char_length(v_name) < 1
     or char_length(v_name) > 80
     or v_name ~ '[[:cntrl:]]' then
    raise exception 'not allowed';
  end if;
  if v_row.event_on = p_on and v_row.name = v_name then
    return v_row.id;
  end if;

  perform set_config('rio.coach_write', 'on', true);
  update public.team_events
  set event_on = p_on,
      name = v_name,
      coach_id = auth.uid(),
      updated_at = now()
  where id = v_row.id
  returning * into v_new;

  perform public.coach_edit_record(
    v_new.team_id, v_new.athlete_id, auth.uid(), 'team_events', v_new.id,
    'update', to_jsonb(v_row), to_jsonb(v_new), 'coach_event_updated'
  );
  if not v_new.is_main then
    perform public.coach_notify(v_new.team_id, v_new.athlete_id, v_new.id);
  end if;
  return v_new.id;
end;
$$;

create or replace function public.coach_cancel_event(p_id uuid)
returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_row public.team_events%rowtype;
  v_team uuid;
begin
  if auth.uid() is null or p_id is null then
    raise exception 'not allowed';
  end if;
  select * into v_row
  from public.team_events
  where id = p_id;
  if not found then
    raise exception 'not allowed';
  end if;
  if v_row.is_main and v_row.status = 'accepted' then
    raise exception 'main race is accepted';
  end if;
  v_team := public.coach_team_for(v_row.athlete_id);
  if v_team is null or v_team is distinct from v_row.team_id then
    raise exception 'not allowed';
  end if;

  perform set_config('rio.coach_write', 'on', true);
  if not v_row.is_main then
    perform public.coach_notify(v_row.team_id, v_row.athlete_id, v_row.id);
  end if;
  perform public.coach_edit_record(
    v_row.team_id, v_row.athlete_id, auth.uid(), 'team_events', v_row.id,
    'delete', to_jsonb(v_row), null::jsonb, 'coach_event_cancelled'
  );
  delete from public.team_events where id = v_row.id;
  return v_row.id;
end;
$$;

create or replace function public.coach_decline_main_race(p_event_id uuid)
returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_row public.team_events%rowtype;
begin
  if auth.uid() is null or p_event_id is null then
    raise exception 'not allowed';
  end if;
  select * into v_row
  from public.team_events
  where id = p_event_id;
  if not found
     or auth.uid() is distinct from v_row.athlete_id
     or not v_row.is_main then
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
    raise exception 'main race is accepted';
  end if;
  if v_row.status <> 'pending' then
    raise exception 'not allowed';
  end if;

  perform set_config('rio.coach_write', 'on', true);
  perform public.coach_edit_record(
    v_row.team_id, v_row.athlete_id, auth.uid(), 'team_events', v_row.id,
    'delete', to_jsonb(v_row), null::jsonb, 'coach_main_race_declined'
  );
  delete from public.team_events where id = v_row.id;
  return v_row.id;
end;
$$;

drop trigger if exists team_notices_guard on public.team_notices;
create trigger team_notices_guard
  before insert or update or delete on public.team_notices
  for each row
  execute function public.guard_coach_write();

drop policy if exists team_notices_select on public.team_notices;
create policy team_notices_select on public.team_notices
  for select to authenticated
  using (
    athlete_id = auth.uid()
    or public.caller_coaches_team(team_id)
  );

revoke all on function public.coach_notify(uuid, uuid, uuid) from public;
revoke all on function public.coach_notify(uuid, uuid, uuid) from anon;
revoke all on function public.coach_notify(uuid, uuid, uuid) from authenticated;
grant execute on function public.coach_notify(uuid, uuid, uuid) to current_user;

revoke all on function public.coach_place_exercises(uuid, uuid, date, text) from public;
revoke all on function public.coach_place_exercises(uuid, uuid, date, text) from anon;
grant execute on function public.coach_place_exercises(uuid, uuid, date, text) to authenticated, service_role;

revoke all on function public.coach_update_exercise(uuid, date, text) from public;
revoke all on function public.coach_update_exercise(uuid, date, text) from anon;
grant execute on function public.coach_update_exercise(uuid, date, text) to authenticated, service_role;

revoke all on function public.coach_delete_exercise(uuid) from public;
revoke all on function public.coach_delete_exercise(uuid) from anon;
grant execute on function public.coach_delete_exercise(uuid) to authenticated, service_role;

revoke all on function public.coach_update_event(uuid, date, text) from public;
revoke all on function public.coach_update_event(uuid, date, text) from anon;
grant execute on function public.coach_update_event(uuid, date, text) to authenticated, service_role;

revoke all on function public.coach_cancel_event(uuid) from public;
revoke all on function public.coach_cancel_event(uuid) from anon;
grant execute on function public.coach_cancel_event(uuid) to authenticated, service_role;

revoke all on function public.coach_decline_main_race(uuid) from public;
revoke all on function public.coach_decline_main_race(uuid) from anon;
grant execute on function public.coach_decline_main_race(uuid) to authenticated, service_role;

comment on table public.team_notices is
  'A notice that a smaller race or a calendar event was placed, changed, or cancelled.';
