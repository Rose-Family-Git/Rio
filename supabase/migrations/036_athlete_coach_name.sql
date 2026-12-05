-- The athlete's coach display name. Safe to run more than once.
-- Run this in the SQL editor. The app does not apply it.
-- Run this after 035. No new table. anon stays revoked.
--
-- profiles row level security lets a person read only their own row.
-- This function returns the coach's display name for the caller's
-- active team, and nothing else. Email stays off.

create or replace function public.athlete_coach_name()
returns text
language sql
stable
security definer
set search_path = public
as $$
  select pr.display_name
  from public.team_members m
  join public.teams t on t.id = m.team_id
  join public.profiles pr on pr.id = t.coach_id
  where m.athlete_id = auth.uid()
    and m.status = 'active'
    and m.adult_confirmed_at is not null
    and t.coach_adult_confirmed_at is not null
  order by m.joined_at desc
  limit 1;
$$;

revoke all on function public.athlete_coach_name() from public;
revoke all on function public.athlete_coach_name() from anon;
grant execute on function public.athlete_coach_name() to authenticated, service_role;

comment on function public.athlete_coach_name() is
  'Display name of the coach on the caller''s active team. No email.';
