-- Coach pick and unlock. Safe to run more than once.
-- Run this in the SQL editor after 039_review_keep_scrub.sql. The app does not apply it.
-- 004 stays unused. 025 and 026 stay reserved.
--
-- coach_apply_session locks one day to a workout on that day's phase menu,
-- or unlocks it. The plan session changes. Marks and actuals do not.
-- Rio's previous session is stored on the plan as rio_picks so unlock can
-- restore it. The hit line is derived here from the stored goal. The
-- caller does not send a pace. A finished day is refused. An unconfirmed
-- fill is not a finished day.
--
-- coach_team_for requires auth.uid() to be the coach of that athlete's
-- team, with profiles.role = coach.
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

-- auth.uid() has to be the coach on this athlete's active team.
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
  join public.profiles coach on coach.id = auth.uid()
  where m.athlete_id = p_athlete_id
    and m.status = 'active'
    and m.adult_confirmed_at is not null
    and t.coach_id = auth.uid()
    and coach.role = 'coach'
    and t.coach_adult_confirmed_at is not null
    and public.coach_can_write(p_athlete_id)
    and m.athlete_id is distinct from t.coach_id
  order by m.joined_at
  limit 1;
$$;

-- The phase-and-weekday list. prescribe() still filters this list on the
-- server. A template outside this list is not allowed for the day.
create or replace function public.coach_day_allows(
  p_phase int,
  p_weekday text,
  p_template_id text,
  p_race boolean
) returns boolean
language plpgsql
stable
security definer
set search_path = public
as $$
declare
  v_meters int;
begin
  if p_template_id is null or btrim(p_template_id) = '' then
    return false;
  end if;
  if p_race is true then
    return p_template_id = 'rr_800_r0_x1';
  end if;
  if p_phase is null or p_phase < 1 or p_phase > 8 or p_weekday is null then
    return false;
  end if;
  if p_weekday in ('Tuesday', 'Thursday') then
    return case p_phase
      when 1 then p_template_id in ('mv_60_r120_x10', 'spd_150_r150_x8')
      when 2 then p_template_id in ('spd_150_r150_x8', 'mv_80_r180_x8')
      when 3 then p_template_id in ('thr_1000_r60_x5', 'thr_1200_r60_x4', 'ap_600_r75_x6')
      when 4 then p_template_id in ('se_300_r75_x8', 'ap_600_r75_x6', 'spd_150_r150_x8')
      when 5 then p_template_id in ('se_400_r90_x6', 'se_500_r120_x4', 'ap_800_r90_x5', 'ap_700_r90_x5')
      when 6 then p_template_id in ('an_600_r180_x3', 'an_400_r45_x6', 'se_400_r90_x6', 'spd_150_r150_x8')
      when 7 then p_template_id in ('rr_400_r240_x2', 'rr_300_r180_x3', 'se_400_r90_x6')
      when 8 then p_template_id in ('rr_200_r180_x4', 'rr_300_r180_x3', 'mv_60_r120_x10')
      else false
    end;
  end if;
  if p_weekday = 'Saturday' then
    if p_template_id !~ '^aer_[0-9]+_r0_x1$' then
      return false;
    end if;
    v_meters := split_part(p_template_id, '_', 2)::int;
    if p_phase = 8 then
      return v_meters in (4000, 5000, 5500, 6000, 6500, 7000, 7500, 8000, 8500, 9000);
    end if;
    return v_meters between 5000 and 20000 and v_meters % 500 = 0;
  end if;
  if p_weekday in ('Sunday', 'Monday', 'Wednesday') or (p_phase = 8 and p_weekday = 'Friday') then
    if p_phase = 8 then
      return p_template_id in ('aer_4000_r0_x1', 'aer_5000_r0_x1');
    end if;
    return p_template_id = 'aer_5000_r0_x1';
  end if;
  return false;
end;
$$;

-- Short-rep goal pace from rio/v0.3: mv 0.82, spd 0.96, times the goal 800.
create or replace function public.coach_short_rep_pace(p_template text, p_goal text)
returns text
language plpgsql
immutable
security definer
set search_path = public
as $$
declare
  v_family text;
  v_meters int;
  v_mult numeric;
  v_seconds numeric;
  v_raw numeric;
  v_min int;
  v_sec numeric;
begin
  if p_template is null or p_template !~ '^(mv|spd)_[0-9]+_r[0-9]+_x[0-9]+$' then
    return '';
  end if;
  v_family := split_part(p_template, '_', 1);
  v_meters := split_part(p_template, '_', 2)::int;
  if v_family = 'mv' then
    v_mult := 0.82;
  elsif v_family = 'spd' then
    v_mult := 0.96;
  else
    return '';
  end if;
  if p_goal is null or p_goal !~ '^[0-9]+:[0-9]{2}(\.[0-9]+)?$' then
    return '';
  end if;
  v_seconds := split_part(p_goal, ':', 1)::numeric * 60 + split_part(p_goal, ':', 2)::numeric;
  if v_seconds < 90 or v_seconds > 250 then
    return '';
  end if;
  v_raw := round((v_meters::numeric * v_seconds / 800) * v_mult, 1);
  if v_raw >= 60 then
    v_min := floor(v_raw / 60)::int;
    v_sec := v_raw - (v_min * 60);
    return v_min::text || ':' || to_char(v_sec, 'FM00.0');
  end if;
  return to_char(v_raw, 'FM999990.0') || ' s';
end;
$$;

create or replace function public.coach_easy_hit(p_meters int)
returns text
language plpgsql
immutable
security definer
set search_path = public
as $$
declare
  v_km numeric;
  v_label text;
begin
  if p_meters = 4000 then
    return 'Hit: one continuous very easy run. Truly easy.';
  elsif p_meters = 5000 then
    return 'Hit: one continuous easy run, talkable the whole way.';
  elsif p_meters = 8000 then
    return 'Hit: one continuous easy run, talkable, with no pace chase.';
  elsif p_meters in (9500, 10000, 10500, 11000, 11500) then
    return 'Hit: one continuous easy run, talkable.';
  end if;
  if p_meters is null or p_meters < 5500 or p_meters > 20000 or p_meters % 500 <> 0 then
    return null;
  end if;
  v_km := p_meters / 1000.0;
  if v_km = trunc(v_km) then
    v_label := trunc(v_km)::int::text || ' km';
  else
    v_label := to_char(v_km, 'FM9990.0') || ' km';
  end if;
  if p_meters >= 12000 then
    return 'Hit: one continuous easy ' || v_label || ', still talkable, not a long threshold.';
  end if;
  return 'Hit: one continuous easy ' || v_label || ', talkable.';
end;
$$;

-- The hit line rio prints. The goal is the plan's stored goal, not a
-- caller argument. A short rep fills {pace} from coach_short_rep_pace.
create or replace function public.coach_session_outcome(p_template text, p_goal text)
returns text
language plpgsql
immutable
security definer
set search_path = public
as $$
declare
  v_goal text := coalesce(p_goal, '');
  v_pace text;
  v_meters int;
  v_line text;
begin
  if p_template is null then
    return null;
  end if;
  if p_template ~ '^aer_[0-9]+_r0_x1$' then
    v_meters := split_part(p_template, '_', 2)::int;
    return public.coach_easy_hit(v_meters);
  end if;
  if p_template in ('mv_60_r120_x10', 'mv_80_r180_x8', 'spd_150_r150_x8') then
    v_pace := public.coach_short_rep_pace(p_template, v_goal);
    if v_pace = '' then
      return null;
    end if;
    if p_template = 'mv_60_r120_x10' then
      return 'Hit: fast reps at ' || v_pace || ', the short-rep goal pace for ' || v_goal
        || ', from a rolling start. Form holds. Stop the set if form breaks.';
    elsif p_template = 'mv_80_r180_x8' then
      return 'Hit: short fast reps at ' || v_pace || ', the short-rep goal pace for ' || v_goal
        || ', with full recovery. Form holds.';
    end if;
    return 'Hit: reps at ' || v_pace || ' or faster, the short-rep goal pace for ' || v_goal
      || ', and rest stays long.';
  end if;
  v_line := case p_template
    when 'thr_1000_r60_x5' then 'Hit: comfortably hard, on the threshold line, not goal 800 pace (' || v_goal || ').'
    when 'thr_1200_r60_x4' then 'Hit: comfortably hard cruise reps on the threshold line, not a quality 800 day.'
    when 'ap_600_r75_x6' then 'Hit: strong reps on the aerobic-power line, slower than goal 800 pace (' || v_goal || '). Breathing is the limiter.'
    when 'ap_700_r90_x5' then 'Hit: strong aerobic reps on the aerobic-power line, not goal 800 pace (' || v_goal || ').'
    when 'ap_800_r90_x5' then 'Hit: strong reps on the aerobic-power line, clearly slower than goal 800 pace (' || v_goal || '). Not a race.'
    when 'se_300_r75_x8' then 'Hit: reps near goal 800 pace (' || v_goal || '), rest kept, last reps honest.'
    when 'se_400_r90_x6' then 'Hit: reps near goal 800 pace (' || v_goal || ') with the rest kept.'
    when 'se_500_r120_x4' then 'Hit: reps near goal 800 pace (' || v_goal || '). Four reps is the cap.'
    when 'an_600_r180_x3' then 'Hit: hard reps completed with the full rest, under control.'
    when 'an_400_r45_x6' then 'Hit: broken 800s near goal 800 pace (' || v_goal || ') or faster, short rest kept.'
    when 'rr_200_r180_x4' then 'Hit: four short reps at goal 800 pace (' || v_goal || ') with long rest. Sharp, not a fitness session.'
    when 'rr_300_r180_x3' then 'Hit: three reps at goal 800 pace (' || v_goal || '), then stop.'
    when 'rr_400_r240_x2' then 'Hit: two reps at goal 800 pace (' || v_goal || ') feel repeatable. Not a 6 × 400.'
    when 'rr_800_r0_x1' then 'Hit: the 800 m race is run on pace for ' || v_goal || '. Next day is easy or off.'
    else null
  end;
  return v_line;
end;
$$;

create or replace function public.coach_apply_session(
  p_athlete_id uuid,
  p_on date,
  p_template_id text,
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
  v_goal text;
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
  v_phase int;
  v_weekday text;
  v_race boolean;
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

  select p.id, p.plan, p.actuals, p.goal_time
    into v_plan_id, v_plan, v_actuals, v_goal
  from public.plans p
  where p.user_id = p_athlete_id
    and jsonb_typeof(p.plan) = 'object'
  order by p.updated_at desc nulls last, p.id
  limit 1;
  if v_plan_id is null or jsonb_typeof(v_plan -> 'sessions') is distinct from 'array' then
    raise exception 'no plan';
  end if;
  v_goal := coalesce(v_goal, '');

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
       and coalesce(v_actuals -> v_day ->> 'unconfirmed', '') is distinct from 'true'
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
      v_weekday := coalesce(v_session ->> 'day_of_week', '');
      v_race := coalesce(v_session ->> 'template_id', '') = 'rr_800_r0_x1';
      select (regexp_match(code, '^phase_([1-8])$'))[1]::int
        into v_phase
      from jsonb_array_elements_text(
        case
          when jsonb_typeof(v_session -> 'reason_codes') = 'array' then v_session -> 'reason_codes'
          else '[]'::jsonb
        end
      ) as code
      where code ~ '^phase_[1-8]$'
      limit 1;
      if p_template_id is null
         or not exists (
           select 1 from public.coach_allowed_templates t
           where t.template_id = p_template_id
         )
         or not public.coach_day_allows(v_phase, v_weekday, p_template_id, v_race) then
        raise exception 'workout is not allowed';
      end if;
      v_outcome := public.coach_session_outcome(p_template_id, v_goal);
      if v_outcome is null or left(v_outcome, 4) <> 'Hit:' or char_length(v_outcome) > 400 then
        raise exception 'workout is not allowed';
      end if;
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
        'delete', to_jsonb(v_row), 'null'::jsonb, 'coach_session_unlocked'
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

revoke all on function public.coach_team_for(uuid) from public;
revoke all on function public.coach_team_for(uuid) from anon;
revoke all on function public.coach_team_for(uuid) from authenticated;
grant execute on function public.coach_team_for(uuid) to current_user;

revoke all on function public.coach_day_allows(int, text, text, boolean) from public;
revoke all on function public.coach_day_allows(int, text, text, boolean) from anon;
revoke all on function public.coach_day_allows(int, text, text, boolean) from authenticated;
grant execute on function public.coach_day_allows(int, text, text, boolean) to current_user;

revoke all on function public.coach_short_rep_pace(text, text) from public;
revoke all on function public.coach_short_rep_pace(text, text) from anon;
revoke all on function public.coach_short_rep_pace(text, text) from authenticated;
grant execute on function public.coach_short_rep_pace(text, text) to current_user;

revoke all on function public.coach_easy_hit(int) from public;
revoke all on function public.coach_easy_hit(int) from anon;
revoke all on function public.coach_easy_hit(int) from authenticated;
grant execute on function public.coach_easy_hit(int) to current_user;

revoke all on function public.coach_session_outcome(text, text) from public;
revoke all on function public.coach_session_outcome(text, text) from anon;
revoke all on function public.coach_session_outcome(text, text) from authenticated;
grant execute on function public.coach_session_outcome(text, text) to current_user;

revoke all on function public.coach_apply_session(uuid, date, text, boolean) from public;
revoke all on function public.coach_apply_session(uuid, date, text, boolean) from anon;
grant execute on function public.coach_apply_session(uuid, date, text, boolean) to authenticated, service_role;
