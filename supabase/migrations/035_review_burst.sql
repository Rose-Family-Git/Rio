-- Burst hold on a review (REV-10). Safe to run more than once.
-- Run this in the SQL editor after 034_coach_write_routes.sql. The app does not apply it.
-- Running this file writes no rows.
--
-- reviews.reason_code may be held_burst, beside the codes from 031.
-- held_burst is off the public page. published stays the public row.
-- The digest job stores held_burst. It does not add a review row.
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
      'medical',
      'held_burst'
    )
  );

alter table public.reviews enable row level security;
alter table public.review_reports enable row level security;
alter table public.review_log enable row level security;
alter table public.review_digest_state enable row level security;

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

revoke all on table public.review_digest_state from public;
revoke all on table public.review_digest_state from anon;
revoke all on table public.review_digest_state from authenticated;
grant all on table public.review_digest_state to service_role;
