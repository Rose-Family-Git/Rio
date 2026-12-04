-- Self-reported 800 on a review (REV-05). Safe to run more than once.
-- Run this in the SQL editor after 029_reviews.sql. The app does not apply it.
-- Running this file writes no rows.
--
-- pr_text is the clock the runner wrote. pr_label is self-reported.
-- That time is not a pace mark. A row from before this file may leave both null.
-- A label other than self-reported is refused. Row level security stays on.
-- anon and authenticated stay revoked. The service role keeps the table.

alter table public.reviews add column if not exists pr_text text;
alter table public.reviews add column if not exists pr_label text;

do $$
begin
  if not exists (
    select 1 from pg_constraint where conname = 'reviews_pr_text'
  ) then
    alter table public.reviews
      add constraint reviews_pr_text
      check (
        pr_text is null
        or (
          pr_text = btrim(pr_text)
          and char_length(pr_text) between 1 and 16
        )
      );
  end if;
  if not exists (
    select 1 from pg_constraint where conname = 'reviews_pr_label'
  ) then
    alter table public.reviews
      add constraint reviews_pr_label
      check (pr_label is null or pr_label = 'self-reported');
  end if;
  if not exists (
    select 1 from pg_constraint where conname = 'reviews_pr_pair'
  ) then
    alter table public.reviews
      add constraint reviews_pr_pair
      check (
        (pr_text is null and pr_label is null)
        or (pr_text is not null and pr_label = 'self-reported')
      );
  end if;
end $$;

alter table public.reviews enable row level security;

revoke all on table public.reviews from public;
revoke all on table public.reviews from anon;
revoke all on table public.reviews from authenticated;
grant all on table public.reviews to service_role;
