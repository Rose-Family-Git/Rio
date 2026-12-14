# RIO API

The live site is `https://www.riorunning.com`. This process is the FastAPI backend for that Next.js app. It imports `engines/` and `services/`. It does not copy them. The Streamlit app stays up at `https://riotraining.streamlit.app` behind a moved screen and does not call these routes.

## Run it locally

From the repository root, with Python 3.12:

```bash
pip install -r requirements.txt -r api/requirements.txt
uvicorn api.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000/health`. It returns `{"ok": true}`. That same `GET /health` is the Render health check. The test deploy is `docs/migration/deploy-test.md`. The browser calls `/api/*` on the Next host, which rewrites to this process. It does not call the Render host itself.

Settings come from the environment. A `.env` file in the repository root is read the same way the Streamlit app reads it, and an existing environment value wins. Do not commit that file.

| Name | What it is |
| --- | --- |
| `RIO_FRONTEND_ORIGIN` | The one browser origin allowed to call this API. Default `http://localhost:3000`. A wildcard is refused. |
| `RIO_CALLBACK_BASE_URL` | Public origin of the Next.js app. When `RIO_STRAVA_REDIRECT_URI` is unset, the Strava redirect is `{base}/strava/callback`. Unset keeps the Streamlit callback. |
| `RIO_STRAVA_REDIRECT_URI` | Full Strava redirect. It wins over `RIO_CALLBACK_BASE_URL`. |
| `RIO_SUPABASE_URL` | Hosted accounts. When this and the anon key are set, sign-in uses Supabase. |
| `RIO_SUPABASE_ANON_KEY` | The anon key. It stays on the server. |
| `RIO_SUPABASE_SERVICE_ROLE_KEY` | Required for the hosted session table. It is not sent to the browser. |
| `RIO_APP_URL` | Streamlit's own confirmation and reset links. The API does not use it for those mails. |
| `RIO_ACCOUNTS_PATH` | Local account file when Supabase is not configured. Tests set this. |

When the Supabase URL or anon key is missing, sign-in uses the local account file, the same accounts the Streamlit app uses on a laptop.

## Auth

`POST /auth/sign-in` with `email` and `password` sets a `rio_hosted` cookie. The value is an opaque `rio1.` id. The cookie is `HttpOnly`, `Secure`, and `SameSite=Lax`. Lax matches the OAuth return the app already depends on. The Supabase access token and the local seal stay on the server. They are not in the cookie and not in `localStorage`.

`GET /auth/me` returns the signed-in athlete, or 401 when there is no session. `GET /auth/session` is the page probe: 200 `{"signed_in": false}` when signed out, and the athlete plus `"signed_in": true` when signed in. `POST /auth/sign-out` drops the server session and clears the cookie. The cookie lasts the rest of the original 24 hours. Refreshing the Supabase token does not extend it.

`POST /auth/sign-up` creates an account and sets the same cookie when a session comes back. Its confirmation link is `{RIO_FRONTEND_ORIGIN}/confirm`. `POST /auth/forgot-password` sends reset mail to `{RIO_FRONTEND_ORIGIN}/update-password`, and `POST /auth/reset-password` sets the password from `token` or from a recovery hash (`access_token`, `refresh_token`, `type=recovery`). `/reset-password` is the same form. Streamlit's own screens still use `RIO_APP_URL`. The local account file sends no mail. The public site, the apex, and the old Vercel hosts are sent as `https://www.riorunning.com`. `POST /auth/password` and `POST /auth/email` change this account. `POST /auth/delete` requires `confirm: true`. `GET /auth/google` and `GET /auth/google/callback` are the redirect Google sign-in. `RIO_GOOGLE_REDIRECT_URI` defaults to `{RIO_FRONTEND_ORIGIN}/auth/callback`. `POST /auth/google/id-token` takes `{token, nonce}` from the button on riorunning.com and calls Supabase `signInWithIdToken` (`provider` `google`). The nonce is the raw value. Google was given its SHA-256 hash. The cookie is the same one email sign-in sets. The Next button stays hidden until `NEXT_PUBLIC_GOOGLE_AUTH_ENABLED` is `true`. The official button also needs `NEXT_PUBLIC_GOOGLE_CLIENT_ID`.

Supabase Auth, URL configuration, redirect allow list. The live origin is `https://www.riorunning.com`. Add these, using that origin (scheme and host, no path, no trailing slash). Leave the Streamlit entries and the old Vercel entries in place. This process does not edit the allow list.

- `https://www.riorunning.com/update-password`
- `https://www.riorunning.com/reset-password`
- `https://www.riorunning.com/confirm`
- `https://www.riorunning.com/auth/callback*`

When `RIO_FRONTEND_ORIGIN` is unset it is `http://localhost:3000`, so the laptop entries are `http://localhost:3000/update-password`, `http://localhost:3000/reset-password`, and `http://localhost:3000/confirm`. A wildcard `{RIO_FRONTEND_ORIGIN}/**` also covers both, the same way the Streamlit list uses `/**`. Signup confirmation and email change use `/confirm`. Password reset mail uses `/update-password`. `/reset-password` is the same form.

## Seasons

All of these require the cookie.

| Method | Path | What it does |
| --- | --- | --- |
| `GET` | `/seasons/current` | Plan, marks, actuals, digest, notes, and the saved prefs. |
| `POST` | `/seasons` | Generate. Body is `current_time`, `start_date`, `goal_time`, `goal_date`, the same four Start fields. Calls `sequence()`. |
| `POST` | `/seasons/current/results` | One result. Calls `judge`, then `adapt`. |
| `POST` | `/seasons/current/watchless` | A Done completion. Body is `date`, an optional `outcome` (ignored as a mark), and an optional `time`. A time is graded by the rules. Done with no time stores the completion and does not store a mark. |
| `POST` | `/seasons/current/marks` | Not registered. The response is 404. |
| `POST` | `/seasons/current/race-date` | Move the stored 800 onto the goal date. Body may include `goal_time`. A different goal time is refused. An open season with no marks is already repaired on read. The same tap replays a season that still has `moved_back_one_phase`. |
| `POST` | `/seasons/current/ignore` | Body is `{week}`. Replays the season without that stored mark. The week is `ignored_weeks`. Those sessions include `mark_ignored`. A week with no mark is refused. `choice` is not accepted. |
| `POST` | `/seasons/current/notes` | Save a note for a date. This does not call the model. |
| `GET` | `/seasons/past` | Seasons whose goal date is before today. |
| `POST` | `/seasons/reset` | Delete every stored season. `confirm` must be true. The account stays. |
| `DELETE` | `/seasons/past` | Delete one past season. `confirm` must be true. A current season is refused. The response lists the same stats as the confirm panel. |

A season write can send `If-Match` with the digest it loaded. A mismatch is `412` and nothing is saved. A missing header still lets the later write win.

Today is the calendar date in the Settings time zone (`local_today`). Pace units, the no-watch preference, and the easy pace are read with the same helpers as Settings and included on the athlete and on the season. `logging` is `done` when no-watch is on and `times` otherwise. The easy pace is not passed into `sequence()` or `adapt()`.

The plan write finishes before a note is stored. A result or Done save does not wait on the model. When the day can take a note, the response includes `insight.status` of `pending`, and `GET /insights/workout/{date}` returns the note after the model finishes. A note that is the wrong shape is left out and the plan stays saved.

## Quality base and notes

`season_quality_base` is the plan from before each week's adapt. It is stored in `public.season_state.quality_base`, keyed by the same four season fields as `plans`. Week numbers are JSON strings. The API turns them back into ints.

`rio_workout_notes` is `{date: {note, viewed}}` in `workout_notes` on that same row. The note has `headline`, `body`, `carry_forward`, and `used_result_band`.

Run `supabase/migrations/009_season_state.sql` in the Supabase SQL editor. The app does not apply it. The table has row level security so an athlete sees only their own rows. Deleting a past season removes the row.

Until that migration has been run, a hosted save still writes the plan. A missing base is rebuilt before the next adapt:

1. Start from `sequence()` for the four inputs, not from the saved plan.
2. Apply marked weeks from the smallest week number to the largest.
3. Each week's base is the plan from before that week is adapted. Later weeks' bases are dropped when an earlier week is adapted again.

That is the order `auto_adapt` already uses. A later week is not adapted twice.

Local accounts store the same JSON in a sealed record, `rio.api.state.v1`, which is not a plan key. The plan key is written after it so Streamlit still opens the plan. If the sealed record cannot hold every base, the bases are left empty and the next request rebuilds them in the order above.

## Strava

`GET /strava/connect` stores a nonce on the server and returns the authorize URL. `GET /strava/callback` accepts the code only when that nonce matches. Tokens are written with the service role and are not in the JSON.

`RIO_STRAVA_REDIRECT_URI` is the redirect this process sends. When it is unset, the redirect is the Streamlit callback (`RIO_APP_URL` + `/`), so that registration keeps working. The new site sets the variable when its own callback is registered.

`POST /strava/sync` with `{"scope": "recent"}` or `{"scope": "all"}` imports runs. Marks from that import use the stored quality base. A failed import does not move `last_sync_at`. When Strava is not connected, the same route uses the Intervals fallback.

Run `supabase/migrations/010_strava_oauth.sql` before a hosted connect. The Streamlit app does not read that table.

## Coach mode

Membership, consent, coach reads, prescribed exercises, races and events, and coach-picked workouts are registered. The contract is in `docs/architecture.md` under "Coach mode impact note", and the Strava points are in `docs/strava-terms.md`. `docs/migration/api-contract.md` lists the routes.

These routes require the same `rio_hosted` cookie. They also require `RIO_FEATURE_TEAMS` on this process. `NEXT_PUBLIC_RIO_TEAMS_ENABLED` gates the Next screens. If `RIO_FEATURE_TEAMS_USERS` is set, the account has to be on that list. A closed gate is a missing path, not a coach payload with empty fields. Every `/teams` response sends `Cache-Control: no-store`. The store uses the user token. The service role is not used.

The caller is a coach only when `profiles.role` is `coach`. `api/identity.py` reads that column with the user token. `POST /auth/sign-up` continues to leave the role `athlete`. Migration 002 already stops the signed-in user from writing `role`. Admin stays `RIO_ADMIN_EMAIL` and is not this role.

`POST /admin/role` is how that admin sets or removes the coach role. It uses the service role. The body is `email` and `role` (`coach` or `athlete`). `coach` returns `coach_role_set`. Returning a coach to `athlete` returns `coach_role_removed`. The same role again returns `coach_role_unchanged` and writes nothing. Any other role, including `admin`, is `coach_role_refused` and writes nothing. A body with `score`, `probability`, or `readiness` is `400`.

`GET /admin/membership` lists team links for that same admin. Each row is the coach and athlete names and emails, the status (`active`, `left`, or `removed`), and the share toggles (`plan`, `results`, `health`). It does not return an invite code, a Strava row, or a health measurement. There is no route that changes a membership. A missing server key, or a local account file, is `available: false`. A closed `RIO_FEATURE_TEAMS` flag does not hide this admin read. Both routes send `Cache-Control: no-store`. A cookie that is not the admin is `403`. A missing cookie is `401`.

| Method | Path | What it does |
| --- | --- | --- |
| `POST` | `/teams` | A coach who sends `adult: true` opens a team. `adult: false` is `422` and writes nothing. |
| `POST` | `/teams/{team_id}/invites` | One new 8-character code. The previous live code is consumed. The response is the only place the code appears. The row stores the sha256. |
| `POST` | `/teams/join` | Body is `code`, `adult`, `consent_version` (`teams/v1`), and optional `share`. |
| `GET` | `/teams/mine` | Teams this coach owns, and this athlete's active membership. |
| `PATCH` | `/teams/mine/share` | Toggles `plan`, `results`, and `health`. Each toggle that changes writes one consent-log row. |
| `POST` | `/teams/mine/leave` | The athlete drops the link. |
| `POST` | `/teams/{team_id}/athletes/{athlete_id}/remove` | The coach drops the link. The account and the plan stay. |
| `DELETE` | `/teams/{team_id}/athletes/{athlete_id}` | The same removal. |
| `GET` | `/teams/{team_id}/roster` | Active athletes. Flagged first, then Not hitting, then name. The one-line Strava note is `strava_note`. |
| `GET` | `/teams/{team_id}/athletes/{athlete_id}` | Plan sessions, reps against the rules mark, hand-logged runs, and health only when that toggle is on. |
| `POST` | `/teams/{team_id}/exercises` | Place an exercise from the frozen menu. `athlete_id` null, or omitted, places it for every active member. |
| `PATCH` | `/teams/{team_id}/exercises/{assignment_id}` | Change the day or the exercise id. |
| `DELETE` | `/teams/{team_id}/exercises/{assignment_id}` | Remove that exercise. |
| `POST` | `/teams/mine/exercises/{assignment_id}/complete` | The athlete logs it. A coach call is `403` and writes nothing. |
| `POST` | `/teams/{team_id}/events` | Place a race or an event for one athlete. A main race stays `pending`. |
| `PATCH` | `/teams/{team_id}/events/{event_id}` | Change the day or the name. A pending main race still does not move the taper. |
| `DELETE` | `/teams/{team_id}/events/{event_id}` | Cancel it. |
| `POST` | `/teams/mine/events/{event_id}/accept` | The athlete accepts a pending main race. The stored goal and taper dates move. |
| `POST` | `/teams/mine/events/{event_id}/decline` | The athlete declines. The stored goal stays. |
| `GET` | `/teams/{team_id}/athletes/{athlete_id}/days/{date}/allowed-workouts` | Workouts prescribe allows for that phase and day. Coach only. |
| `POST` | `/teams/{team_id}/athletes/{athlete_id}/days/{date}/session` | Lock that day to one allowed template. Rio sets the pace. A template outside the list is `422` `workout_not_allowed`. A done day is `409` `day_done`. An athlete is `403`. |
| `DELETE` | `/teams/{team_id}/athletes/{athlete_id}/days/{date}/session` | Unlock. Rio's session returns. |

Join codes: an expired code is `410`, a wrong code is `400`, and the 6th attempt in an hour is `429`. `adult: false` is `422` and writes nothing. A second active join is `409`. `plan: false` is `422` while the athlete is a member, and the share stays as it was. Health defaults off. A body with `score`, `probability`, or `readiness` is `400`.

A team link requires both accounts to be 18 or older, with that confirmation stored. The link is refused until then.

A coach read for a linked athlete returns the display name, the plan sessions, a result the athlete typed, the rules mark on that day, week marks from those results or from the week buttons, and the exercises, races, events, and workouts this coach wrote. A main-race change is a proposal until the athlete accepts it.

A coach write places a prescribed exercise, places a race or event, locks a day to an allowed workout, or removes the athlete from the team. Removing the athlete drops the link and leaves the account, the plan, and the Strava rows in place. None of these calls `judge()`, `adapt()`, or a model, and none of them writes a mark. Rio sets the pace on a locked day. Unlock restores rio's session.

Migration `024_coach_writes.sql` stores the write rows. Each function records the row before and after on `coach_edit_log`. The read routes return exercises, events, and workouts already stored. They do not call the write functions. `033_coach_read_runs.sql` returns a linked athlete's rio-owned manual runs when results are shared. Until that function is applied, a hosted roster leaves those runs empty. Migration `034_coach_write_routes.sql` adds the patch, delete, decline, team-wide place, and notice functions. A main race stays pending until the athlete accepts. Accept moves the stored goal date and the dates of taper sessions and the race. It does not rebuild the season. Decline leaves that goal where it is. A smaller race or a calendar event is stored immediately and a `coach_athlete_notified` row is written for the athlete. Migration `041_coach_notices.sql` keeps that row and adds one in-app note for each other coach-mode trigger. The note is a fixed sentence. It is not mailed.

Health toggles default off. Coach responses omit `heart_rate`, `injury_areas`, `injury_completions`, and `sore_spots`.

Every coach response omits Strava. That includes `strava_tokens`, `strava_oauth`, `strava_activities`, `run_hr_streams`, a bike row's `strava_id`, and the measurements a Strava ride wrote onto that bike row. It also includes any completion, recap, chart, or total built from a Strava row. `GET /strava/connect`, `GET /strava/callback`, and `POST /strava/sync` stay the athlete's routes. A coach call does not run them and does not receive their bodies.

Marks on a coach response come from `judge`: `on_track`, `not_hitting`, or `smashing`. The 3.0 percent line stays on track. A body or response with `score`, `probability`, or `readiness` is rejected. `reject_score` stays that check.

`adapt()` keeps rebuilding weeks after the judged week. Inside the week it rebuilds, a locked day, a race day, and a day with a typed result stay as written. The kept session carries `adapt_locked_day`, `adapt_race_day`, or `adapt_typed_result`. A Strava import is not a typed result. A watchless Done is not a typed result. Unlocked days in that week still update.

## Reviews and usernames

`GET /reviews` is the public list. `POST`, `PATCH`, and `DELETE /reviews`, and `GET /reviews/me`, are registered. `GET /username` and `PUT /username` are registered. The contract is in `docs/architecture.md` under "Reviews and usernames (impact note)".

`REVIEWS_ENABLED` defaults on. Unset means on. `0`, `false`, or `off` closes the review routes. Username routes stay open. `REVIEWS_HOLD_MEDICAL` defaults off. `REVIEWS_FORM_SECRET` and `REVIEWS_REVALIDATE_SECRET` are server environment variables. The values are not committed. A review write while the form secret is unset stores nothing. A stored change posts to `{RIO_FRONTEND_ORIGIN}/revalidate-reviews` with the header `x-revalidate-secret` when that origin is set. The secret is not logged and is not sent to the browser.

Reviews use no captcha (D-RV5). The form loads no captcha script, and these routes read no captcha token. The hidden field is `website`. A filled value is `hidden_refused`. A write under 4 seconds is `fill_refused`. The post count is `review_counters`, via `bump_counter`, so a restart and a second instance share it. The client address is not read.

| Method | Path | What it does |
| --- | --- | --- |
| `GET` | `/reviews` | Public. No cookie. Each row is the current username, the body, `created_at`, `pr`, `pr_label` (`self-reported`), `founder`, and `reply`, and only where the stored code is `published` and the account has a username. `founder` is true for the `RIO_ADMIN_EMAIL` account. `reply.label` is `Reply from the owner` when a reply is stored. `sort` is `newest`, `oldest`, `fastest`, or `slowest`. `page` is 1-based and holds 20 rows. The flag off is a missing path. |
| `GET` | `/reviews/me` | Cookie required. This account's review, or `review: null`, plus a `form_token` and `hidden_field` (`website`). The flag off is a missing path. |
| `GET` | `/reviews/prompt` | Cookie required. Whether the prompt card asks. `standing=1` is the standing link. A finished block or season end comes from the plan dates. This read writes nothing. Week 1, a prompt under 30 days ago, and don't ask again do not ask. The flag off is a missing path. |
| `POST` | `/reviews/prompt` | Cookie required. `action` is `shown` or `opt_out`. `shown` records the ask. `opt_out` is don't ask again. Any other action writes nothing. |
| `POST` | `/reviews` | Cookie required. The body is `body`, `pr`, the form token, and an empty `website`. The response is one `reason_code` from the list in the architecture note. `published` and `held_medical` are the codes that store a row. A blank `pr` stores no clock. A written 800 is labeled `self-reported`. A filled `website` or a post under 4 seconds stores nothing. |
| `PATCH` | `/reviews` | Cookie required. Same body as POST. Replaces this account's one review. |
| `DELETE` | `/reviews` | Cookie required. `confirm` must be true, with the form token. Removes this account's review row. The log stores `review_deleted` and no body. |
| `POST` | `/reviews/{id}/reply` | Founder cookie (`RIO_ADMIN_EMAIL`). `confirm` must be true. Stores one reply under a published review. The public label is `Reply from the owner`. A link is `link_refused` and stores nothing. A second reply is `reply_limit`. The log stores `reply_stored` and no body. Any other account is 403. A star count is ignored. |
| `POST` | `/reviews/{id}/report` | Cookie required. Any signed-in account. The body is `reason_code` from `REASONS` in `ui/reviews.py`. Stores a report and leaves the review's code as it was. A star count on the body is ignored. |
| `POST` | `/reviews/{id}/hold` | Admin cookie. `confirm` must be true, with a `reason_code` from `REASONS`. Stores that hold. `medical` stores `held_medical` and only while `REVIEWS_HOLD_MEDICAL` is on. One log line, no body. |
| `POST` | `/reviews/{id}/remove` | Admin cookie. `confirm` must be true, with a `reason_code` from `REASONS`. Deletes the row and writes one log line with that reason and no body. |
| `GET` | `/admin/reviews` | Admin cookie. Held reviews only. Each item has `days_left`. Email and the account id stay off it. This read writes no log line. The flag off is a missing path. |
| `GET` | `/admin/reviews/skew` | Admin cookie. Star counts by `block`, `season_end`, and `standing_link`. A distribution is included only when that source has at least 30 reviews. No review body and no account id. The flag off is a missing path. |
| `POST` | `/admin/reviews/{id}/publish` | Admin cookie. `confirm` must be true. Sets the stored code to `published` and writes one log line `review_published` with no body. A row that is already public stays, and that call writes no log line. |
| `POST` | `/admin/reviews/{id}/remove` | Admin cookie. `confirm` must be true, with a `reason_code` from `REASONS`. Deletes the row and writes one log line with that reason and no body. |
| `GET` | `/username` | Cookie required. This account's username, or an empty username when none is set, plus `can_change` and `next_change_on`. This route stays open when reviews are off. |
| `PUT` | `/username` | Cookie required. The body is `username`. Replaces this account's handle and returns one `reason_code`. A different handle within 30 days returns `username_cooldown` and writes nothing. This route stays open when reviews are off. |

`POST /auth/delete` with `confirm: true` removes the username with the profile (`on delete cascade`). `keep_review` defaults false. A review that is not kept is removed with the profile. A kept review stays, `user_id` is set null, and the self-reported 800 is cleared. Deleting one season, and `POST /seasons/reset`, leave the username and the review in place.

One review row per account. The unique `user_id` and the 1 to 500 character check are in `supabase/migrations/029_reviews.sql`. `030_review_pr.sql` adds the self-reported 800. `031_review_reasons.sql` allows the hold reasons on `reviews.reason_code`. A report does not change that code. The username primary key and the unique handle are in `supabase/migrations/028_usernames.sql`. `GET /reviews` is the public list. `POST /auth/sign-up` takes an optional `username`. Email sign-up stores it when the session exists, and keeps it on the auth user when the project only sends confirmation mail. A new Google account returns `needs_username: true` until a handle is stored. An older account does not.

A body or response with `score`, `probability`, or `readiness` is rejected. `reject_score` is unchanged. The write calls no model.

## TB-02 marks, grading and adaptation

`docs/architecture.md` holds the rule. `POST /seasons/current/marks` is not registered. `docs/migration/api-contract.md` records that.

A mark is stored only when grading produces it. The removed route is `POST /seasons/current/marks`. Its body, `week` and `choice` (`on_track`, `not_hitting`, or `smashing`), is not accepted on a replacement route.

The code PR emits these reason codes and no others for this rule. Grade and target codes are stored on the actual. The rest are stored on the session `reason_codes`.

| Code | Where |
| --- | --- |
| `grade_on_shown_target` | Actual. Inside the shown window. Mark `on_track`. |
| `grade_short_of_shown_target` | Actual. Slower or shorter than the shown target. Mark `not_hitting`. |
| `grade_past_shown_target` | Actual. Faster or longer than the shown target. Mark `smashing`. |
| `target_family_fraction` | Actual. The shown target was the family's fraction of the scheduled 800. |
| `target_prescribed_distance` | Actual. The shown target was the meters in the template id. |
| `race_on_goal_date` | Session. `rr_800_r0_x1` is on the goal date. |
| `slid_one_week` | Session. A `not_hitting` mark slid later training by one week. |
| `slide_cap_reached` | Session. A further `not_hitting` mark did not slide. Three slides are already used. |
| `race_adjusted_to_goal_date` | Session. A race adjustment moved the race onto the goal date. |
| `race_adjustment_bound` | Session. A race adjustment changed no template and no date. |
| `too_hard_eased_next` | Session. Too hard stepped this quality session one rung down. |
| `too_hard_bound` | Session. Too hard changed no template. |
| `quick_check_today_only` | Session. Quick check recorded this day only. |
| `quick_check_bound` | Session. Quick check changed nothing. |
| `mark_ignored` | Session. This week's stored mark was left out of the replay. |

Grading compares a logged rep with the per-rep time already shown for that family (`engines/pace.py`: scheduled 800, family fraction, shown window of half a percent and at least 0.2 seconds). A distance-only log uses the template meters and the existing 3 percent band. A `not_hitting` week slides later training one week, at most three distinct weeks in the season, and leaves the race on the goal date. `on_track` leaves later weeks. `smashing` stays the one-phase advance. Race adjustment, Too hard, and Quick check each stop at the bound in `docs/architecture.md`. No new model call, and no `score`, `probability`, or `readiness` field.

## The rest of the routes

`docs/migration/api-contract.md` lists every route, the request and response, and who can call it. There is no Next.js app here.
