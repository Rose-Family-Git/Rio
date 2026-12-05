-- Prompt source and star count (REV-14). Safe to run more than once.
-- Run this in the SQL editor after 036_athlete_coach_name.sql. The reviews
-- columns need 031_review_reasons.sql. The app does not apply it.
-- Running this file writes no rows.
--
-- reviews.stars is 1 to 5, or null. It does not change a reason code.
-- reviews.prompt_source is block, season_end, or standing_link, or null.
-- The public read does not select either column.
-- review_prompt_state.source is the occasion last asked.
-- Row level security stays on. anon and authenticated stay revoked.
-- The service role keeps the tables.

alter table public.reviews add column if not exists stars smallint;
alter table public.reviews add column if not exists prompt_source text;
alter table public.review_prompt_state add column if not exists source text;

do $$
begin
  if not exists (
    select 1 from pg_constraint where conname = 'reviews_stars'
  ) then
    alter table public.reviews
      add constraint reviews_stars
      check (stars is null or stars between 1 and 5);
  end if;
  if not exists (
    select 1 from pg_constraint where conname = 'reviews_prompt_source'
  ) then
    alter table public.reviews
      add constraint reviews_prompt_source
      check (
        prompt_source is null
        or prompt_source in ('block', 'season_end', 'standing_link')
      );
  end if;
  if not exists (
    select 1 from pg_constraint where conname = 'review_prompt_state_source'
  ) then
    alter table public.review_prompt_state
      add constraint review_prompt_state_source
      check (
        source is null
        or source in ('block', 'season_end', 'standing_link')
      );
  end if;
end $$;

alter table public.reviews enable row level security;
alter table public.review_prompt_state enable row level security;

revoke all on table public.reviews from public;
revoke all on table public.reviews from anon;
revoke all on table public.reviews from authenticated;
grant all on table public.reviews to service_role;

revoke all on table public.review_prompt_state from public;
revoke all on table public.review_prompt_state from anon;
revoke all on table public.review_prompt_state from authenticated;
grant all on table public.review_prompt_state to service_role;
