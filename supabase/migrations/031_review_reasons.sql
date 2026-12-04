-- Hold reasons on a review (REV-07). Safe to run more than once.
-- Run this in the SQL editor after 030_review_pr.sql. The app does not apply it.
-- Running this file writes no rows.
--
-- reviews.reason_code stays published or held_medical, and may also be a hold
-- reason from the one list: link, personal, abuse, confidential, fake, medical.
-- published is the public row. Every other code stays off the public page.
-- A report count is not a column. Reports do not change this code.
-- Row level security stays on. anon and authenticated stay revoked.
-- The service role keeps the table.

alter table public.reviews drop constraint if exists reviews_reason;

alter table public.reviews
  add constraint reviews_reason
  check (
    reason_code in (
      'published',
      'held_medical',
      'link',
      'personal',
      'abuse',
      'confidential',
      'fake',
      'medical'
    )
  );

alter table public.reviews enable row level security;
alter table public.review_reports enable row level security;
alter table public.review_log enable row level security;

revoke all on table public.reviews from public;
revoke all on table public.reviews from anon;
revoke all on table public.reviews from authenticated;
grant all on table public.reviews to service_role;

revoke all on table public.review_reports from public;
revoke all on table public.review_reports from anon;
revoke all on table public.review_reports from authenticated;
grant all on table public.review_reports to service_role;

revoke all on table public.review_log from public;
revoke all on table public.review_log from anon;
revoke all on table public.review_log from authenticated;
grant all on table public.review_log to service_role;
