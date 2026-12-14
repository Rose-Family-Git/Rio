-- In-app coach-mode notes. Safe to run more than once.
-- Run this in the SQL editor after 040_coach_session_pick.sql. The app does not apply it.
-- 004 stays unused. 025 and 026 stay reserved.
--
-- team_notices already stored one note when a smaller race or a calendar
-- event was placed, changed, or cancelled. This file keeps that row and
-- adds the other coach-mode triggers. Each trigger writes one row.
-- The sentence is fixed. Mail is not sent.
--
-- Row level security stays on. anon stays revoked. There is no client
-- write policy. Athletes read rows addressed to them. Coaches read rows
-- addressed to them. Writes go through the functions.

alter table public.team_notices
  add column if not exists recipient_id uuid references public.profiles (id) on delete cascade;

alter table public.team_notices
  add column if not exists body text;

-- The guard trigger blocks updates unless this is on, for this transaction only.
begin;

select set_config('rio.coach_write', 'on', true);

update public.team_notices
set recipient_id = athlete_id
where recipient_id is null;

update public.team_notices
set body = 'Your coach updated a race or an event.'
where body is null
  and reason_code = 'coach_athlete_notified';

commit;

alter table public.team_notices drop constraint if exists team_notices_reason;

alter table public.team_notices
  add constraint team_notices_reason check (reason_code in (
    'coach_athlete_notified',
    'coach_exercise_assigned',
    'coach_exercise_changed',
    'coach_session_picked',
    'coach_session_unlocked',
    'coach_proposal_opened',
    'coach_hard_day_missed',
    'coach_note_added',
    'coach_proposal_accepted',
    'coach_proposal_declined',
    'coach_member_left'
  ));

alter table public.team_notices drop constraint if exists team_notices_body;

alter table public.team_notices
  add constraint team_notices_body check (body in (
    'Your coach assigned an exercise.',
    'Your coach changed an exercise.',
    'Your coach updated a race or an event.',
    'Your coach picked a workout.',
    'Your coach unlocked a day.',
    'Your coach proposed a main race.',
    'An athlete missed a hard day.',
    'An athlete added a note.',
    'An athlete accepted a main race.',
    'An athlete declined a main race.',
    'An athlete left the team.'
  ));

alter table public.team_notices
  alter column recipient_id set not null;

alter table public.team_notices
  alter column body set not null;

create index if not exists team_notices_recipient
  on public.team_notices (recipient_id, created_at);

create or replace function public.team_notices_fill()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if new.recipient_id is null then
    new.recipient_id := new.athlete_id;
  end if;
  if new.body is null then
    new.body := case new.reason_code
      when 'coach_exercise_assigned' then 'Your coach assigned an exercise.'
      when 'coach_exercise_changed' then 'Your coach changed an exercise.'
      when 'coach_athlete_notified' then 'Your coach updated a race or an event.'
      when 'coach_session_picked' then 'Your coach picked a workout.'
      when 'coach_session_unlocked' then 'Your coach unlocked a day.'
      when 'coach_proposal_opened' then 'Your coach proposed a main race.'
      when 'coach_hard_day_missed' then 'An athlete missed a hard day.'
      when 'coach_note_added' then 'An athlete added a note.'
      when 'coach_proposal_accepted' then 'An athlete accepted a main race.'
      when 'coach_proposal_declined' then 'An athlete declined a main race.'
      when 'coach_member_left' then 'An athlete left the team.'
      else null
    end;
  end if;
  return new;
end;
$$;

drop trigger if exists team_notices_fill on public.team_notices;
create trigger team_notices_fill
  before insert on public.team_notices
  for each row
  execute function public.team_notices_fill();

-- The race and event note. The athlete is the reader.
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
  insert into public.team_notices (
    team_id, athlete_id, recipient_id, event_id, reason_code, body
  ) values (
    p_team_id,
    p_athlete_id,
    p_athlete_id,
    p_event_id,
    'coach_athlete_notified',
    'Your coach updated a race or an event.'
  );
end;
$$;

-- One note. The sentence comes from the reason. The caller does not send text.
create or replace function public.team_notice_send(
  p_athlete_id uuid,
  p_reason text
) returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_team uuid;
  v_coach uuid;
  v_status text;
  v_recipient uuid;
  v_body text;
  v_id uuid;
begin
  if auth.uid() is null or p_athlete_id is null or p_reason is null then
    raise exception 'not allowed';
  end if;
  v_body := case p_reason
    when 'coach_exercise_assigned' then 'Your coach assigned an exercise.'
    when 'coach_exercise_changed' then 'Your coach changed an exercise.'
    when 'coach_session_picked' then 'Your coach picked a workout.'
    when 'coach_session_unlocked' then 'Your coach unlocked a day.'
    when 'coach_proposal_opened' then 'Your coach proposed a main race.'
    when 'coach_hard_day_missed' then 'An athlete missed a hard day.'
    when 'coach_note_added' then 'An athlete added a note.'
    when 'coach_proposal_accepted' then 'An athlete accepted a main race.'
    when 'coach_proposal_declined' then 'An athlete declined a main race.'
    when 'coach_member_left' then 'An athlete left the team.'
    else null
  end;
  if v_body is null then
    raise exception 'not allowed';
  end if;

  if p_reason = 'coach_member_left' then
    if auth.uid() is distinct from p_athlete_id then
      raise exception 'not allowed';
    end if;
    select t.id, t.coach_id, m.status
      into v_team, v_coach, v_status
    from public.team_members m
    join public.teams t on t.id = m.team_id
    where m.athlete_id = p_athlete_id
      and m.status = 'left'
      and m.athlete_id is distinct from t.coach_id
    order by m.removed_at desc nulls last, m.updated_at desc
    limit 1;
  elsif p_reason in (
    'coach_hard_day_missed',
    'coach_note_added',
    'coach_proposal_accepted',
    'coach_proposal_declined'
  ) then
    if auth.uid() is distinct from p_athlete_id then
      raise exception 'not allowed';
    end if;
    select t.id, t.coach_id, m.status
      into v_team, v_coach, v_status
    from public.team_members m
    join public.teams t on t.id = m.team_id
    where m.athlete_id = p_athlete_id
      and m.status = 'active'
      and m.athlete_id is distinct from t.coach_id
    order by m.joined_at desc
    limit 1;
  else
    select t.id, t.coach_id, m.status
      into v_team, v_coach, v_status
    from public.team_members m
    join public.teams t on t.id = m.team_id
    join public.profiles coach on coach.id = auth.uid()
    where m.athlete_id = p_athlete_id
      and m.status = 'active'
      and t.coach_id = auth.uid()
      and coach.role = 'coach'
      and m.athlete_id is distinct from t.coach_id
    order by m.joined_at desc
    limit 1;
  end if;

  if v_team is null or v_coach is null then
    raise exception 'not allowed';
  end if;

  if p_reason in (
    'coach_exercise_assigned',
    'coach_exercise_changed',
    'coach_session_picked',
    'coach_session_unlocked',
    'coach_proposal_opened'
  ) then
    v_recipient := p_athlete_id;
  else
    v_recipient := v_coach;
  end if;

  perform set_config('rio.coach_write', 'on', true);
  insert into public.team_notices (
    team_id, athlete_id, recipient_id, reason_code, body
  ) values (
    v_team, p_athlete_id, v_recipient, p_reason, v_body
  )
  returning id into v_id;
  return v_id;
end;
$$;

alter table public.team_notices enable row level security;

revoke all on table public.team_notices from public;
revoke all on table public.team_notices from anon;
revoke all on table public.team_notices from authenticated;
grant select on table public.team_notices to authenticated;
grant all on table public.team_notices to service_role;

drop policy if exists team_notices_select on public.team_notices;
create policy team_notices_select on public.team_notices
  for select to authenticated
  using (recipient_id = auth.uid());

revoke all on function public.team_notices_fill() from public;
revoke all on function public.team_notices_fill() from anon;
revoke all on function public.team_notices_fill() from authenticated;

revoke all on function public.coach_notify(uuid, uuid, uuid) from public;
revoke all on function public.coach_notify(uuid, uuid, uuid) from anon;
revoke all on function public.coach_notify(uuid, uuid, uuid) from authenticated;
grant execute on function public.coach_notify(uuid, uuid, uuid) to current_user;

revoke all on function public.team_notice_send(uuid, text) from public;
revoke all on function public.team_notice_send(uuid, text) from anon;
grant execute on function public.team_notice_send(uuid, text) to authenticated, service_role;

comment on table public.team_notices is
  'One in-app note per coach-mode trigger. The sentence is fixed. Mail is not sent.';
