-- Coach pick and unlock. Safe to run more than once.
-- Run this in the SQL editor after 034_coach_write_routes.sql. The app does not apply it.
-- 004 stays unused. 025 and 026 stay reserved.
--
-- coach_apply_session locks one day to a menu workout, or unlocks it.
-- The plan session changes. Marks and actuals do not. Rio's previous
-- session is stored on the plan as rio_picks so unlock can restore it.
-- A finished day is refused. The lock row is still coach_session_locks.
--
-- Row level security stays on. anon stays revoked. There is still no
-- insert, update, or delete policy on the coach tables.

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
    'coach_session_unlocked',
    'coach_future_cleared'
  ));

create or replace function public.coach_apply_session(
  p_athlete_id uuid,
  p_on date,
  p_template_id text,
  p_outcome text,
  p_unlock boolean
) returns jsonb
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_team uuid;
  v_version text;
  v_plan_id uuid;
  v_plan jsonb;
  v_actuals jsonb;
  v_session jsonb;
  v_sessions jsonb := '[]'::jsonb;
  v_codes jsonb;
  v_picks jsonb;
  v_saved jsonb;
  v_day text;
  v_found boolean := false;
  v_template text;
  v_outcome text;
  v_lock uuid;
  v_row public.coach_session_locks%rowtype;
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
  v_day := p_on::text;

  select p.id, p.plan, p.actuals
    into v_plan_id, v_plan, v_actuals
  from public.plans p
  where p.user_id = p_athlete_id
    and jsonb_typeof(p.plan) = 'object'
  order by p.updated_at desc nulls last, p.id
  limit 1;
  if v_plan_id is null or jsonb_typeof(v_plan -> 'sessions') is distinct from 'array' then
    raise exception 'no plan';
  end if;

  if p_unlock is not true then
    if p_template_id is null or not exists (
      select 1 from public.coach_allowed_templates t
      where t.template_id = p_template_id
    ) then
      raise exception 'workout is not allowed';
    end if;
    if p_outcome is null
       or left(p_outcome, 4) <> 'Hit:'
       or char_length(p_outcome) > 400 then
      raise exception 'workout is not allowed';
    end if;
  end if;

  v_picks := v_plan -> 'rio_picks';
  if jsonb_typeof(v_picks) is distinct from 'object' then
    v_picks := '{}'::jsonb;
  end if;

  for v_session in
    select value
    from jsonb_array_elements(v_plan -> 'sessions')
  loop
    if coalesce(v_session ->> 'date', '') is distinct from v_day then
      v_sessions := v_sessions || jsonb_build_array(v_session);
      continue;
    end if;
    v_found := true;

    if p_unlock is not true
       and jsonb_typeof(v_actuals) = 'object'
       and jsonb_typeof(v_actuals -> v_day) = 'object'
       and (
         coalesce(v_actuals -> v_day ->> 'template_id', '') = ''
         or (v_actuals -> v_day ->> 'template_id') = (v_session ->> 'template_id')
       )
       and coalesce(v_actuals -> v_day ->> 'source', '') is distinct from 'strava'
       and coalesce(v_actuals -> v_day ->> 'strava_id', '') = ''
       and not (
         coalesce(v_actuals -> v_day ->> 'missed', '') = 'true'
         and coalesce(v_actuals -> v_day ->> 'completed', '') is distinct from 'true'
       )
       and (
         coalesce(v_actuals -> v_day ->> 'completed', '') = 'true'
         or (
           jsonb_typeof(v_actuals -> v_day -> 'numbers') = 'array'
           and jsonb_array_length(v_actuals -> v_day -> 'numbers') > 0
           and coalesce(v_actuals -> v_day ->> 'completed', '') is distinct from 'true'
           and coalesce(v_actuals -> v_day ->> 'missed', '') is distinct from 'true'
         )
       ) then
      raise exception 'day is done';
    end if;

    if p_unlock is true then
      v_saved := v_picks -> v_day;
      if jsonb_typeof(v_saved) is distinct from 'object'
         or coalesce(v_saved ->> 'template_id', '') = '' then
        raise exception 'not allowed';
      end if;
      v_template := v_saved ->> 'template_id';
      v_outcome := coalesce(v_saved ->> 'target_outcome', v_session ->> 'target_outcome', '');
      v_codes := case
        when jsonb_typeof(v_saved -> 'reason_codes') = 'array' then v_saved -> 'reason_codes'
        else '[]'::jsonb
      end;
      v_picks := v_picks - v_day;
    else
      if not (v_picks ? v_day) then
        v_picks := v_picks || jsonb_build_object(
          v_day,
          jsonb_build_object(
            'template_id', v_session ->> 'template_id',
            'reason_codes', case
              when jsonb_typeof(v_session -> 'reason_codes') = 'array' then v_session -> 'reason_codes'
              else '[]'::jsonb
            end,
            'target_outcome', coalesce(v_session ->> 'target_outcome', '')
          )
        );
      end if;
      v_template := p_template_id;
      v_outcome := p_outcome;
      v_codes := case
        when jsonb_typeof(v_session -> 'reason_codes') = 'array' then v_session -> 'reason_codes'
        else '[]'::jsonb
      end;
      if not (v_codes ? 'coach_session_locked') then
        v_codes := v_codes || jsonb_build_array('coach_session_locked');
      end if;
    end if;

    v_sessions := v_sessions || jsonb_build_array(jsonb_build_object(
      'week_number', v_session -> 'week_number',
      'day_of_week', v_session -> 'day_of_week',
      'date', v_session -> 'date',
      'template_id', v_template,
      'reason_codes', v_codes,
      'target_outcome', v_outcome
    ));
  end loop;

  if not v_found then
    raise exception 'not allowed';
  end if;

  perform set_config('rio.coach_write', 'on', true);
  update public.plans
  set plan = jsonb_set(
    jsonb_set(v_plan, '{sessions}', v_sessions, true),
    '{rio_picks}',
    v_picks,
    true
  )
  where id = v_plan_id;

  if p_unlock is true then
    select * into v_row
    from public.coach_session_locks
    where athlete_id = p_athlete_id
      and locked_on = p_on;
    if found then
      perform public.coach_edit_record(
        v_row.team_id, v_row.athlete_id, auth.uid(), 'coach_session_locks', v_row.id,
        'delete', to_jsonb(v_row), null::jsonb, 'coach_session_unlocked'
      );
      delete from public.coach_session_locks where id = v_row.id;
    end if;
    return jsonb_build_object(
      'date', v_day,
      'template_id', v_template,
      'locked', false,
      'reason_code', 'coach_session_unlocked',
      'target_outcome', v_outcome,
      'ontology_version', v_version
    );
  end if;

  v_lock := public.coach_lock_session(p_athlete_id, p_on, p_template_id);
  return jsonb_build_object(
    'date', v_day,
    'template_id', v_template,
    'locked', true,
    'reason_code', 'coach_session_locked',
    'target_outcome', v_outcome,
    'ontology_version', v_version,
    'id', v_lock
  );
end;
$$;

revoke all on function public.coach_apply_session(uuid, date, text, text, boolean) from public;
revoke all on function public.coach_apply_session(uuid, date, text, text, boolean) from anon;
grant execute on function public.coach_apply_session(uuid, date, text, text, boolean) to authenticated, service_role;
