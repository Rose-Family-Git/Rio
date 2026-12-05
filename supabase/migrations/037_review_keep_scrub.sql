-- Keep my review scrubs the username link and the self-reported 800 (REV-15, RV9).
-- Safe to run more than once.
-- Run this in the SQL editor after 036_athlete_coach_name.sql. The app does not apply it.
-- Running this file writes no rows.
--
-- 029 already removes a review that is not kept and sets user_id null on a
-- review that is kept. This replaces that function so the kept row also
-- clears pr_text and pr_label. The username row still goes with the profile.
-- A kept review has no account, so it stays off the public page.
-- Row level security stays on. anon and authenticated stay revoked.
-- The service role keeps the table and the function.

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
  set user_id = null,
      pr_text = null,
      pr_label = null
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

alter table public.reviews enable row level security;

revoke all on table public.reviews from public;
revoke all on table public.reviews from anon;
revoke all on table public.reviews from authenticated;
grant all on table public.reviews to service_role;
