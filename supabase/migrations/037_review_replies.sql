-- One owner reply per review (RV8). Safe to run more than once.
-- Run this in the SQL editor after 036_athlete_coach_name.sql. The app does not apply it.
-- Running this file writes no rows.
--
-- review_replies already exists from 029. This file keeps one reply on a review.
-- The row stays the review id, the author id, and the text. The label is not a
-- column. A link is refused in the app and is not stored.
-- Row level security stays on. anon and authenticated stay revoked.
-- The service role keeps the table. 004 stays unused. 025 and 026 stay reserved.

create unique index if not exists review_replies_one
  on public.review_replies (review_id);

alter table public.review_replies enable row level security;

revoke all on table public.review_replies from public;
revoke all on table public.review_replies from anon;
revoke all on table public.review_replies from authenticated;
grant all on table public.review_replies to service_role;
