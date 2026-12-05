-- Coach read of rio-owned manual runs. Safe to run more than once.
-- Run this in the SQL editor after 023 and 021. The app does not apply it.
-- 004 stays unused. 025 and 026 stay reserved.
--
-- The result is the day, the distance, the elapsed time, the reason code,
-- and the ontology version. The row identifier and the name stay off.
-- Null unless this coach can read results.

create or replace function public.coach_read_runs(p_athlete_id uuid)
returns jsonb
language sql
stable
security definer
set search_path = public
as $$
  select case
    when not public.coach_can_read(p_athlete_id, 'results') then null
    else coalesce((
      select jsonb_agg(jsonb_build_object(
        'date', left(m.start_local, 10),
        'distance_m', m.distance_m,
        'elapsed_seconds', m.elapsed_seconds,
        'reason_code', m.reason_code,
        'ontology_version', m.ontology_version
      ) order by m.start_local)
      from (
        select start_local, distance_m, elapsed_seconds, reason_code, ontology_version
        from public.manual_activities
        where user_id = p_athlete_id
          and source = 'rio'
          and reason_code = 'activity_manual_run'
          and left(start_local, 10) ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
          and distance_m > 0
          and elapsed_seconds > 0
        order by start_local
        limit 500
      ) m
    ), '[]'::jsonb)
  end;
$$;

revoke all on function public.coach_read_runs(uuid) from public;
revoke all on function public.coach_read_runs(uuid) from anon;
grant execute on function public.coach_read_runs(uuid) to authenticated, service_role;
