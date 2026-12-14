# Operator runbook: account-deletion requests

HIGH. Personal-data handling. Docs only. No migration.

Use this when someone asks to delete a RIO account and cannot finish **Settings → Danger zone → Delete my account**, or when mail arrives at the privacy contact asking for deletion. Prefer the in-app delete when the person can sign in: it already confirms, revokes Strava, removes the rows, and signs them out. This page is the operator path when that flow is unavailable.

Do not paste secrets, tokens, passwords, heart-rate samples, activity payloads, or other athlete data into chat, tickets, fixtures, or git. Work from the account email and the auth user id only. Log counts and table names, not row contents.

## 1. Verify the requester

1. Take the request from the privacy contact address on the privacy page (`riorunning.app@gmail.com`), or from another channel Chase already uses for legal requests.
2. Match the address in the request to the signed-in account email. In Supabase Auth, find the user by that email and copy the user id. In `public.profiles`, the same id is `profiles.id` and the email is `profiles.email`.
3. If the request names a different address than the account, stop. Ask the person to send the request from the account email, or to prove control of that mailbox, before any delete.
4. A Google-only account still has one email on the Auth user and on `profiles`. Match that email the same way.
5. Under-13 requests follow the privacy page: delete the account on request once the account is identified. Still complete verification and the confirmation step below.
6. Do not use Admin, a coach link, or another athlete's session to “look around” for the account. Service-role SQL and the Auth admin UI are the operator tools.

If no Auth user and no `profiles` row match the email, tell the requester that RIO has no account for that address. Stop. Do not invent a delete.

## 2. Confirmation step

Do not revoke tokens or delete rows until every item below is true:

1. The account email and user id from step 1 are written in the operator note (email and id only).
2. The requester has confirmed, in writing, that they want the account permanently deleted. A checkbox in Settings is the confirmation for the self-serve path. For this operator path, a clear reply such as “Yes, delete my RIO account” from the verified address is the confirmation.
3. The operator has stated back that the delete removes the account, seasons, logged results, Strava connection and imported runs, heart-rate and support rows, and that there is no undelete in the app.
4. Chase (or the named operator for that request) has approved the delete for this user id.

Wrong-password and unconfirmed Settings deletes must never reach Strava revoke. The same rule applies here: no confirmation, no revoke, no delete.

## 3. Strava tokens

Strava rows live in `public.strava_tokens`, `public.strava_oauth`, and `public.strava_activities`. Tokens are service-role only. Imported runs and the connect nonce are per user.

1. With the service role, read only the fields needed to revoke: whether a `strava_tokens` row exists for this `user_id`, and the current `access_token` value in memory for the revoke call. Do not write the token into a ticket or a screenshot.
2. Call Strava's deauthorize endpoint with that access token (the same step `api/strava_flow.revoke_connection` and `ui/strava_ui.revoke_before_account_delete` use). A network failure does not stop the rest of the delete; the stored token still has to go.
3. Delete this user's Strava rows, in any order:

   - `public.strava_activities` where `user_id = <user_id>`
   - `public.strava_tokens` where `user_id = <user_id>`
   - `public.strava_oauth` where `user_id = <user_id>`

4. Confirm each of those three queries returns zero rows for `<user_id>`. Prefer `count(*)` checks. Do not export the deleted payloads.
5. Heart-rate streams tied to Strava runs are `public.run_hr_streams` for the same `user_id`. Remove them with the other per-user tables in section 5 (or rely on profile cascade after section 5). They are Strava-derived personal data and must not remain after the account is gone.

The person can also revoke RIO inside their Strava account settings. That does not replace the deletes above.

## 4. Intervals tokens

Migration `043_intervals.sql` (the spec name 026 is not used; 025 and 026 stay reserved) creates `public.intervals_oauth`, `public.connections`, and `public.intervals_activities`. The service role is the only role granted those tables. Athlete tokens live in `public.connections` as ciphertext (`f2.` or empty), sealed with `RIO_INTERVALS_TOKEN_KEY`. This phase still has no Intervals.icu client: `RIO_FEATURE_INTERVALS` defaults off, and `/intervals/*` stays missing. Server app credentials, when set, are env vars only: `RIO_INTERVALS_CLIENT_ID`, `RIO_INTERVALS_CLIENT_SECRET`, `RIO_INTERVALS_WEBHOOK_SECRET`, and `RIO_INTERVALS_REDIRECT_URI`. Those are product secrets, not athlete tokens. Never commit them, and never copy them, the token key, or a ciphertext value into a deletion ticket.

For every deletion request:

1. Check whether `public.connections`, `public.intervals_oauth`, or `public.intervals_activities` exists in the live project. Until 043 has been run, they do not.
2. If no Intervals athlete-token table exists, record “no Intervals tokens stored for this user” in the operator note and continue.
3. If those tables exist:

   - Read the access token only long enough to revoke or disconnect at Intervals.icu, on the server. Do not put the token in the ticket, a log line, or the reply.
   - Delete every row for this `user_id` from `public.connections`, `public.intervals_oauth`, `public.intervals_activities`, and `public.intervals_backfill` (045; the shared `intervals_backfill_budget` row is not an athlete and stays).
   - Confirm zero remaining rows for that `user_id`.
4. Do not delete the shared `RIO_INTERVALS_*` env values during one athlete's request. Those are app configuration, not that athlete's data.
5. Synthetic files under `tests/fixtures/intervals/` are fixtures, not athlete stores. Leave them alone.

## 5. Every table and store

After Strava (and Intervals, when present) tokens are handled, remove the account data. Prefer deleting the Auth user with the service role after the per-user rows below are gone, or delete `public.profiles` for that id and then the Auth user. Most training tables reference `public.profiles (id) on delete cascade`. `public.app_sessions` does not; it must be deleted by `user_id` explicitly. Reviews are not a training table. `029_reviews.sql` removes a review with the profile when `kept` is false, and sets `reviews.user_id` null when `kept` is true. `039_review_keep_scrub.sql` also clears `pr_text` and `pr_label` on that kept row. The Settings checkbox Keep my review starts unchecked and is what sets `kept`.

### Hosted Postgres (per user)

Delete or confirm cascade for this `user_id` / `profiles.id`:

| Store | Notes |
| --- | --- |
| `public.app_sessions` | Hosted session tokens. No FK. Delete by `user_id`. |
| `public.results` | Logged days. |
| `public.plans` | Season plan, marks, actuals. |
| `public.season_state` | Quality bases and workout notes. |
| `public.goals` | 800 m goal fields. |
| `public.stretch_completions` | Stretch done marks. |
| `public.sore_spots` | Sore-spot rows. |
| `public.injury_areas` | Injury-prevention areas. |
| `public.injury_completions` | Injury-prevention done marks. |
| `public.core_completions` | Core done marks. |
| `public.foam_completions` | Foam-rolling done marks. |
| `public.heart_rate` | Resting / max HR and edited zones. |
| `public.run_hr_streams` | HR samples for a run. |
| `public.bike_sessions` | Easy-day bike swaps; may hold a Strava ride id. |
| `public.support_sessions` | Support-session logs (day, part, exercise ids, sets, reps or seconds, load). Removed with the profile. Confirm zero rows. Do not copy `items` or `result` into the ticket. |
| `public.teams` | The coach's team. Removed with the coach profile. |
| `public.team_members` | Membership. Removed with the athlete or the team. |
| `public.team_invites` | Hashed invite codes. Removed with the team. Confirm zero rows for this `created_by`. The code is not stored. |
| `public.team_consent_log` | Consent reason codes. Removed with the profile. Do not copy `share` into the ticket. |
| `public.team_join_attempts` | Join outcomes. Removed with the profile. |
| `public.coach_exercises` | Prescribed exercises. Removed with the profile. Do not copy the row into the ticket. |
| `public.coach_exercise_logs` | The athlete's log of a prescribed exercise. Removed with the profile. |
| `public.team_events` | Races and events, including a pending main-race proposal. Removed with the profile. Do not copy the name into the ticket. |
| `public.coach_session_locks` | Coach-picked workout locks. Removed with the profile. |
| `public.coach_edit_log` | Before and after for a coach write. Removed with the athlete profile. Do not copy `before_row` or `after_row` into the ticket. |
| `public.strava_activities` | Already cleared in section 3; re-check. |
| `public.strava_tokens` | Already cleared in section 3; re-check. |
| `public.strava_oauth` | Already cleared in section 3; re-check. |
| `public.connections`, `public.intervals_oauth`, `public.intervals_activities`, `public.intervals_backfill` | Intervals tokens (ciphertext), oauth nonce, hub activities, and the backfill cursor. Already cleared in section 4; re-check. Do not copy a token or ciphertext into the ticket. The shared `intervals_backfill_budget` row is not this athlete. |
| `public.reviews` | One review per account. Not kept: removed with the profile. Kept: `user_id` set null, `pr_text` and `pr_label` cleared, and the row stays (RV9). The Settings box Keep my review starts unchecked. Confirm zero rows for this `user_id`. Do not copy `body`, `stars`, or `prompt_source` into the ticket. |
| `public.review_reports` | `reporter_id` is set null when that account goes. Confirm zero rows for this `reporter_id`. Do not copy any text into the ticket. |
| `public.review_log` | `actor_id` is set null. A reason code can remain with no account id and no body. Confirm zero rows for this `actor_id`. |
| `public.review_replies` | `author_id` is set null when that account goes. Confirm zero rows for this `author_id`. Do not copy `body` into the ticket. |
| `public.review_prompt_state` | Removed with the profile. |
| `public.review_counters` | Removed with the profile. |
| `public.profiles` | Email, display name, role, created_at. Delete after the rows above, or rely on Auth delete + cascade when that path is used. |

Then delete the Supabase Auth user for that id (`auth.admin.delete_user` / Auth admin UI). That removes sign-in. Confirm Auth no longer lists the email.

When later reserved migrations land (021 manual runs, 028 usernames, and any other per-user table), add those tables to this checklist the same way: delete by `user_id`, confirm zero rows, never paste payloads into tickets.

### Do not delete

| Store | Why |
| --- | --- |
| `public.explain_spend` | One global spend counter. Not an athlete profile. |
| `public.coach_allowed_templates` | Frozen menu ids. Not an athlete profile. |
| Other users' rows | Scope every delete with this `user_id`. |
| Menu YAML, fixtures, `tests/fixtures/**` | Not account data. |
| `data/rio.sqlite` seed content | Local fixture DB from `db/load.py`, not hosted Auth accounts. |

### Local and browser stores

| Store | Action |
| --- | --- |
| Local account file (`data/accounts.json`, or `RIO_ACCOUNTS_PATH`) | If this environment uses the file backend, remove that email's account entry after password confirmation would have passed on the self-serve path. Hosted production uses Supabase, not this file. |
| Cookie `rio_hosted` | Cleared when sessions for `user_id` are deleted and the browser signs out. Ask the person to sign out or clear site data if a tab still looks signed in. |
| `sessionStorage` / `localStorage` | UI state and any old plan keys in that browser. **Settings → Clear local data** clears them without deleting the server account; after a server delete, clearing site data removes leftovers on that device. |
| Host request logs (Vercel, Render) | May retain IP and request metadata outside this database. This runbook does not purge host logs. Note that limit in the reply if asked. |

## 6. Finish and reply

1. Re-run zero-row checks for every per-user table in section 5 for `<user_id>`.
2. Confirm Auth has no user for that email.
3. Reply to the verified address that the account was deleted. Do not attach exports. The app does not send an automatic “delete finished” mail; the operator reply is enough.
4. Keep the operator note to: request date, verified email, user id, who confirmed, who approved, Strava revoke attempted (yes/no), Intervals tokens present (yes/no), and “rows cleared.” Do not keep token values or activity bodies.

There is no undelete.
