# Supabase accounts

Run `001_accounts.sql` in the Supabase SQL editor. The project was created with new tables hidden and row level security on, so this file grants the signed-in role what it needs and adds the policies.

The service role bypasses those policies. The app uses it only on the server, and only to list accounts or delete an auth user.

`002_lock_roles.sql` stops a signed-in person from changing `profiles.role`. New profiles still default to athlete. The service role can still set the role. Run it the same way, in the SQL editor, after `001_accounts.sql`. It is safe to run again.

`003_strava.sql` adds Strava tokens and activities. Tokens are not granted to signed-in users. Activities are. Run it after 002. It is safe to run again.

`005_lock_profile_email.sql` stops a signed-in person from changing `profiles.email`. Admin is decided from the confirmed auth user, not from that column. Run it after 003. It is safe to run again.

`006_app_sessions.sql` stores hosted session tokens on the server. The browser cookie holds only an id. Run it after 005. It is safe to run again. Until it has been run, the app still writes the older cookie so a login is not lost.

`007_plans_season_key.sql` keeps one row per season and deletes older copies of that same season. A different season stays. Run it after 006. It is safe to run again. Until it has been run, a save still writes a new row, and a reload reads the newest `updated_at`.

`008_delete_past_season.sql` deletes one past season and the results tied to it, in one transaction, for the signed-in athlete. A goal date of today or later is refused. Run it after 007. It is safe to run again. Until it has been run, the app deletes those same rows one by one.

`009_season_state.sql` stores the quality base and the workout notes for one season. The plan row is unchanged. A signed-in athlete can read only their own rows. Run it after 008. It is safe to run again. It also updates `delete_past_season` so deleting a past season removes that row. Until it has been run, the API rebuilds a missing quality base from the stored marks, earliest week first. The Streamlit app does not read this table.

`010_strava_oauth.sql` stores the Strava OAuth nonce on the server. The service role is the only role granted the table. Run it after 009. It is safe to run again. Until it has been run, a hosted API connect cannot start. The Streamlit callback does not read this table.

`011_explain_spend.sql` stores the explain spend counter in one row. The service role is the only role granted the table and the functions. Run it after 010. It is safe to run again. It does not have to run before a deploy. Until it has been run, Streamlit and the API keep the JSON file. After it has been run, a process that is not pinned to `RIO_EXPLAIN_SPEND_PATH` uses the row.

`012_app_sessions_expires_at.sql` indexes `app_sessions.expires_at` so expired-session cleanup does not scan the table. Run it after 011. It is safe to run again.

`013_delete_any_owned_season.sql` lets the signed-in athlete delete any one of their seasons, including the season they are training on. It replaces `delete_past_season`. A goal date of today or later is no longer refused. Other athletes stay behind `auth.uid()`. Run it after 012. It is safe to run again. Until it has been run, a goal date of today or later is still refused by the function from 009.

`014_stretch.sql` adds `stretch_completions` and `sore_spots`. Completions store the runner, the calendar date (`done_on`), and the routine id. Sore spots store the region, the severity, the day they started, the check-in date, and whether they were cleared. A signed-in athlete can read and write only their own rows, scoped to `auth.uid()`. Run it after 013. It is safe to run again. Until it has been run, the Stretching tab cannot save Done or a sore spot. The exercise text is not in the database.

`017_injury_prevention.sql` stores rebuilding areas and injury-prevention done marks. An area row stores the area id, the level at the anchor date (`0` easy, `1` medium, `2` hard), and that anchor date. A completion stores the runner, the calendar date (`done_on`), and the block id (`general` or an area id). A signed-in athlete can read and write only their own rows, scoped to `auth.uid()`. Run it after 016. It is safe to run again. Until it has been run, a hosted account cannot save a rebuilding area or a done mark. The exercise text is not in the database.

`018_core_completions.sql` stores a done mark for the day’s core circuit. The row is the runner and the calendar date (`done_on`). A signed-in athlete can read and write only their own rows, scoped to `auth.uid()`. Run it after 017. It is safe to run again. Until it has been run, a hosted account cannot save a core done mark. The exercise text is not in the database.

`020_bike_sessions.sql` stores an easy-day bike swap. The row is the plan day. Minutes, distance, an optional average heart rate, a Strava id, and zone seconds are filled when the ride is logged. A signed-in athlete can read and write only their own rows, scoped to `auth.uid()`. Run it after 019. It is safe to run again. Until it has been run, a hosted account cannot save a bike swap. There is no cadence.

`021_manual_activities.sql` stores a rio-owned manual run (E6). Columns match `strava_activities`, plus `source` (`rio`), `reason_code` (`activity_manual_run`), and `ontology_version`. Runs only. A signed-in athlete can select, insert, and delete only their own rows, scoped to `auth.uid()` — no update grant; delete and re-log. Run it after 020. It is safe to run again. Until it has been run, a hosted account cannot save a manual run.

`022_profiles_weekly_email.sql` adds `profiles.weekly_email`, off by default. A signed-in athlete can update only `display_name` and `weekly_email`. One-click unsubscribe uses the service role after a signed link check. Run it after 021. It is safe to run again. Until it has been run, a hosted account cannot store the weekly email opt-in.

`023_teams.sql` stores teams, membership, invites, consent, and join attempts. `team_members.share` defaults plan and results on and health off. `adult_confirmed_at` is required. An invite is one hashed 8-character code that lasts 14 days. Row level security is on and anon is revoked. There is no coach policy on `plans` or `season_state`. `coach_can_read` and `coach_can_write` are security definer. The read functions return null when that scope is off or the athlete is not an active member, and they leave out every Strava row. Run 023 after 022. It is safe to run again. Until it has been run, coach mode has no team tables.

`024_coach_writes.sql` stores prescribed exercises, the athlete's log of those exercises, races and events, session locks, and an edit history. A main-race change is stored as `pending` until the athlete accepts. The plan row is not updated by that file. Exercises and session locks reject a template id that is not on the frozen menu. Row level security is on. There is no insert or update policy on those tables. `anon` is revoked. Writes go through the functions, and each write stores the row before and after. Leaving a team, or being removed, deletes future locks and assignments and logs each one. Run it after 023. It is safe to run again. Until it has been run, a coach cannot place an exercise, a race, or a locked workout. `004` stays unused. `025` and `026` stay reserved.

`033_coach_read_runs.sql` lets a coach read rio-owned manual runs for an athlete whose results toggle is on. The function is security definer. It returns the day, distance, elapsed time, reason code, and ontology version. It returns null when that coach cannot read results. `anon` is revoked. Run it after 023. It is safe to run again. Until it has been run, a hosted coach roster leaves hand-logged runs empty. `004` stays unused. `025` and `026` stay reserved.

`034_coach_write_routes.sql` adds patch, delete, decline, and team-wide exercise placement, and stores a notice when a smaller race or a calendar event is placed, changed, or cancelled. The functions still do not update `plans` or marks. The athlete's accept route is what moves the stored goal and the taper dates. Run it after 024. It is safe to run again. Until it has been run, those patch, delete, and decline calls cannot be saved. `004` stays unused. `025` and `026` stay reserved.

`019_foam_completions.sql` stores a done mark for the day’s foam-rolling routine. The row is the runner and the calendar date (`done_on`). A signed-in athlete can read and write only their own rows, scoped to `auth.uid()`. Run it after 018. It is safe to run again. Until it has been run, a hosted account cannot save a foam-rolling done mark. The exercise text is not in the database.

`016_run_hr_streams.sql` stores the heart-rate stream for one Strava run (`sample_time` and `sample_hr`). Time in zone is counted from those samples, so a later change to resting or max heart rate can recount. A signed-in athlete can read and write only their own rows, scoped to `auth.uid()`. Run it after 015. It is safe to run again. Until it has been run, a hosted account cannot save a stream. The connect scope stays `activity:read_all`. That scope can read activity streams. `profile:read_all` is not added.

`015_heart_rate.sql` adds `heart_rate`. One row per athlete stores resting heart rate, max heart rate, whether they use a heart rate monitor, and any zone boundaries they edited. Empty boundaries mean the Karvonen defaults. A signed-in athlete can read and write only their own row, scoped to `auth.uid()`. Run it after 014. It is safe to run again. Until it has been run, a hosted account cannot save heart rate. `004` was never added; `005` runs after `003`, so this file is `015`.

`027_support_sessions.sql` stores a support session (PA8). The row is the runner, the calendar day, the part, the exercise ids (`items`), and the log (`result`). Each exercise in that log has sets, reps or seconds, and load. The result carries `pace_support_domain` and `ontology_version` `rio/v0.3`. A signed-in athlete can read and write only their own rows, scoped to `auth.uid()`. `anon` has no grant. Run it after 022. It is safe to run again. Until it has been run, a support read is empty. The exercise instructions stay in the app. `004` stays unused. `025` and `026` stay reserved.

`028_usernames.sql` stores one public username per account. The handle is lowercase letters and digits, 1 to 40 characters, with at least one letter. `username_key` is that handle, and it is unique, so a second account cannot take the same letters in another case. `username_history` has no unique key, and this file inserts no rows. A signed-in athlete can read and write only their own `usernames` row, scoped to `auth.uid()`. `anon` has no grant. `username_history` is granted to the service role only. A different handle is refused until 30 days after `updated_at`. The first save is not a change, and saving the same handle does not move that timestamp. Run it after 020. It is safe to run again. Until it has been run, a hosted account cannot save a username. The word lists live in `data/`, not in this file. `004` stays unused.

`029_reviews.sql` stores reviews, reports, the log, replies, prompt state, digest state, and `review_counters`. `bump_counter` adds one to an account's counter (RV5). Running the file writes no rows. Row level security is on. `anon` and `authenticated` have no grant. The service role is granted the tables and `bump_counter`. A review that is not kept is deleted with the profile. A kept review stays and `user_id` is set null (RV9). Run it after 028. It is safe to run again. Until it has been run, a hosted account cannot store a review. `004` stays unused. `025` and `026` stay reserved.

`030_review_pr.sql` adds `pr_text` and `pr_label` on `reviews`. The label is `self-reported`. That time is not a pace mark. Running the file writes no rows. Row level security stays on. `anon` and `authenticated` stay revoked. Run it after 029. It is safe to run again. Until it has been run, a hosted account cannot store the self-reported 800 on a review.

`031_review_reasons.sql` allows `link`, `personal`, `abuse`, `confidential`, `fake`, and `medical` on `reviews.reason_code`, beside `published` and `held_medical`. `published` is the public row. Running the file writes no rows. Row level security stays on. `anon` and `authenticated` stay revoked. Run it after 030. It is safe to run again. Until it has been run, a hosted hold cannot store those reasons. A report does not change `reason_code`.

`032_plans_weekly_km.sql` adds nullable `plans.weekly_km`. That is the current weekly distance from Start, in kilometers, one decimal from 1 to 200. Blank stays null. The four season inputs stay the key. The plan jsonb stores the same number, so a replay works before this file has been run. Row level security stays on. `anon` has no grant. Run it after 031. It is safe to run again. `004` stays unused. `025` and `026` stay reserved.

`035_review_burst.sql` allows `held_burst` on `reviews.reason_code`. That is the digest job's hold for a burst of new accounts. `published` stays the public row. Running the file writes no rows. Row level security stays on. `anon` and `authenticated` stay revoked. Run it after 034. It is safe to run again. Until it has been run, the digest job cannot store `held_burst`. `004` stays unused. `025` and `026` stay reserved.

`036_athlete_coach_name.sql` returns the display name of the coach on the caller's active team. It adds no table. Email stays off. Row level security on the profile stays as it is. `anon` cannot execute the function. Run it after 035. It is safe to run again. Until it has been run, a hosted athlete sees "your coach" in Your team.

`037_review_replies.sql` keeps one reply per review. The reply table comes from 029. This file adds a unique index on `review_id`. The row stays the review id, the author id, and the text. The label is not a column. Running the file writes no rows. Row level security stays on. `anon` and `authenticated` stay revoked. The service role keeps the table. Run it after 036. It is safe to run again. Until it has been run, a second reply can still be rejected by the API. `004` stays unused. `025` and `026` stay reserved.

`038_review_prompt.sql` adds `reviews.stars`, `reviews.prompt_source`, and `review_prompt_state.source`. A star count is 1 to 5 or null. A source is `block`, `season_end`, or `standing_link`, or null. The public read does not select them. Running the file writes no rows. Row level security stays on. `anon` and `authenticated` stay revoked. Run it after 037. It is safe to run again. Until it has been run, a hosted prompt cannot be stored. `004` stays unused. `025` and `026` stay reserved.

`039_review_keep_scrub.sql` replaces `reviews_on_profile_delete`. A review that is not kept is still removed with the profile. A kept review still stays, and `user_id` is set null. This file also sets `pr_text` and `pr_label` null on that kept row, so the self-reported 800 is removed with the username. Running the file writes no rows. Row level security stays on. `anon` and `authenticated` stay revoked. Run it after 038. It is safe to run again. Until it has been run, a hosted keep still clears the 800 in the app before the profile goes, and the trigger from 029 still clears the account id. `004` stays unused. `025` and `026` stay reserved.

`040_coach_session_pick.sql` lets a coach lock one day to a workout on that day's phase menu, and unlock it. `coach_apply_session` derives the hit line from the stored goal. It does not take a pace from the caller. `coach_team_for` requires `auth.uid()` to be a coach on that athlete's team. The function writes that session on the athlete's plan and stores rio's previous session under `rio_picks`. It does not write a mark. A finished day is refused. Row level security stays on. `anon` cannot execute the function. Run it after 039. It is safe to run again. Until it has been run, a hosted coach cannot save a picked workout. `004` stays unused. `025` and `026` stay reserved.

`042_weekly_digest_sends.sql` stores one row per account per week after the weekly digest sends. The row is the account id and the week key. The message body is not stored. Running the file writes no rows and does not update `team_notices`. Row level security is on. `anon` and `authenticated` have no grant. The service role keeps the table. Run it after 041. It is safe to run again. Until it has been run, the weekly job does not send. `004` stays unused. `025` and `026` stay reserved.

`043_intervals.sql` stores the Intervals.icu oauth nonce, the athlete connection, and hub activities. It replaces the spec name `026_intervals.sql`. The connection row keeps `access_token` and `refresh_token` as ciphertext (`f2.`) or empty. Running the file writes no rows and does not update `team_notices`. Row level security is on. `public`, `anon`, and `authenticated` have no grant. The service role keeps the tables. Run it after 042. It is safe to run again. Until it has been run, the API still has no Intervals.icu client. `004` stays unused. `025` and `026` stay reserved.

`044_season_reminders.sql` stores a season reminder as a name, an email, and a token hash. There is no account id. `confirmed_at` is set on the confirm click. `sent_at` is set when the one message is sent, and the job then deletes the row. Running the file writes no rows and does not update `team_notices`. Row level security is on. `public`, `anon`, and `authenticated` have no grant. The service role keeps the table. Run it after 042. It is safe to run again. Until it has been run, the season reminder job does not send. This file replaces the spec's 025. `004` stays unused. `025` and `026` stay reserved. `043` is not this file.

`045_intervals_backfill.sql` stores the Intervals.icu backfill cursor and one shared daily call count. It adds a nullable `splits` column on `intervals_activities` when that table already exists. Totals-only rows leave `splits` null. Running the file writes no rows and does not update `team_notices`. Row level security is on. `public`, `anon`, and `authenticated` have no grant. The service role keeps the new tables. Run it after 044. It is safe to run again. Until it has been run, a restart has no stored cursor. `046` is reserved. `004` stays unused. `025` and `026` stay reserved.

`048_intervals_webhook.sql` stores one webhook event key and one deferred fetch. The event key is the idempotency key. A pending row is not an activity. Running the file writes no rows and does not update `team_notices`. Row level security is on. `public`, `anon`, and `authenticated` have no grant. The service role keeps the tables. Run it after 045. It is safe to run again. Until it has been run, a restart has no stored webhook cursor and the backfill step skips the deferred fetch. `046` and `047` stay reserved and may not exist yet. `004` stays unused. `025` and `026` stay reserved.

`050_intervals_dedupe.sql` adds `started_at`, `device_name`, `hub_source`, and `strava_stub` on `intervals_activities` when that table already exists. A Strava stub stays unconfirmed. Running the file writes no rows and does not update `team_notices`. Row level security stays on. `public`, `anon`, and `authenticated` have no grant. The service role keeps the table. Run it after 048. It is safe to run again. Until it has been run, a hub import cannot store the start clock or the stub flag. `046`, `047`, and `049` stay reserved. `004` stays unused. `025` and `026` stay reserved.

`041_team_notices.sql` keeps the race and event note and adds the other in-app coach-mode notes. The sentence is chosen from the reason. The caller does not send text. Mail is not sent. Athletes read rows addressed to them. Coaches read rows addressed to them. Row level security stays on. `anon` is revoked. There is no client write policy. The backfill sets `rio.coach_write` before it updates existing rows, because the guard trigger blocks that update. Run it after 040. It is safe to run again. Until it has been run, a hosted account still stores the race and event note from 034 and does not store the other notes. `004` stays unused. `025` and `026` stay reserved.

After the SQL:

1. Authentication, URL configuration. Site URL: `https://www.riorunning.com`. The live Render values of `RIO_FRONTEND_ORIGIN` and `RIO_CALLBACK_BASE_URL` are that origin, scheme and host, no path, no trailing slash. Strava's Authorization Callback Domain is `www.riorunning.com`.

   Leave these redirect URLs in place. Do not delete them:

   - `https://riotraining.streamlit.app` and `https://riotraining.streamlit.app/**`
   - `http://localhost:8501` and `http://localhost:8501/**`
   - `https://rio-one-mocha.vercel.app/`, `https://rio-one-mocha.vercel.app/reset-password`, and `https://rio-one-mocha.vercel.app/confirm`
   - `https://rio-rio-44fa.vercel.app/`, `https://rio-rio-44fa.vercel.app/reset-password`, and `https://rio-rio-44fa.vercel.app/confirm`

   The Next app's mail uses `RIO_FRONTEND_ORIGIN`. Add these as well, and do not edit them from the app:

   - `https://www.riorunning.com/update-password` — password reset mail
   - `https://www.riorunning.com/reset-password` — the same new-password form
   - `https://www.riorunning.com/confirm` — signup confirmation and email-change mail
   - `https://www.riorunning.com/`
   - `https://www.riorunning.com/auth/callback*` — Google sign-in. The `*` covers `?flow=` on each attempt. The steps are `docs/google-auth-setup.md`.

   When `RIO_FRONTEND_ORIGIN` is unset the API uses `http://localhost:3000`, so the laptop entries are `http://localhost:3000/update-password`, `http://localhost:3000/reset-password`, and `http://localhost:3000/confirm`. `{RIO_FRONTEND_ORIGIN}/**` also covers both. Signup confirmation uses `/confirm`. Password reset mail uses `/update-password`. Jay adds these in the Supabase dashboard. Nothing in the repo writes the allow list. The Resend steps are `docs/resend-email-setup.md`.
2. Authentication, Providers, Email. Keep "Confirm email" ON. Also turn on "Secure email change" if that switch is shown. Do not turn confirmation off.
3. Authentication, Providers, Google. Turn it on when you want Continue with Google. The click-by-click steps, including the Google Cloud client and the Vercel flag, are `docs/google-auth-setup.md`. The Google Cloud OAuth client needs this redirect URI exactly: `https://<project-ref>.supabase.co/auth/v1/callback`. Copy the client id and secret into the Google provider in Supabase. Do not commit them.
4. Put the four settings in Streamlit Cloud secrets, or in `.env` on a laptop. The names are listed in `.env.example`. Do not commit the values.
