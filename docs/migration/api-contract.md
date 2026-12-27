# API contract

The FastAPI app in `api/` is the backend for the Next.js app. The live site is `https://www.riorunning.com`. The Streamlit app stays up at `https://riotraining.streamlit.app` and does not call these routes. Every route below is implemented. Shapes are JSON.

Auth, unless a route says otherwise, is the `rio_hosted` cookie set by `POST /auth/sign-in`. The value is an opaque `rio1.` id. The cookie is `HttpOnly`, `Secure`, and `SameSite=Lax`. Lax is what lets the Strava redirect send the cookie back. The Supabase access token and the local seal stay on the server. They are not in the cookie, not in `localStorage`, and not in these responses.

A missing or expired cookie is `401` `{"detail": "Sign in again."}`.

Errors from the app are `{"detail": "<sentence>"}`. A body that is not the shape below is `422` from the framework. `400` is a rejected value. `403` is a page this login is not allowed to open. `404` is a missing season, day, or job. `409` is a conflict (Strava already connected, or deleting the current season). `412` is a stale `If-Match` digest. `429` is a rate limit (Strava, or too many sign-up or sign-in attempts). `503` is Strava or Google not configured, or migration 010 not applied.

The browser origin that may call the API with credentials is `RIO_FRONTEND_ORIGIN` (default `http://localhost:3000`). A wildcard is refused.

Model keys (`RIO_EXPLAIN_API_KEY`, `RIO_EXPLAIN_MODEL`, `RIO_EXPLAIN_BASE_URL`) are read from the environment only. A request cannot pass a key.

## Shared shapes

`inputs`:

```json
{"current_time": "2:02.9", "start_date": "2026-04-19", "goal_time": "1:55.0", "goal_date": "2027-03-19"}
```

`prefs` on the athlete and on a season:

| Field | Values |
| --- | --- |
| `timezone` | An id from the Settings list, such as `Pacific/Auckland`. A zone already stored outside that list is still returned. `today` uses a listed zone, then the suggestion. |
| `pace_units` | `mi` or `km` |
| `no_watch` | bool |
| `easy_pace` | `m:ss`, or `""` |
| `easy_pace_unit` | `mi` or `km` |
| `easy_pace_phrase` | Display text, or `""` |
| `units` | `miles` when pace is `mi`, otherwise `km` |
| `date_format` | `iso` or `short` |
| `start_date` | `today` or `sunday` |
| `confirm_adapt` | bool. The client shows the confirm dialog before a logged result or a timed Done. The API grades that save. It does not take a hand-picked week mark. |
| `today` | `YYYY-MM-DD` in the saved time zone. Popped onto the parent object on season and athlete responses. |
| `logging` | `done` when `no_watch` is true, otherwise `times` |
| `intro_seen` | `true`, `false`, or `null` when the athlete has not stored it |
| `strava_prompt_seen` | bool |
| `preferred` | Nickname, or `""` |
| `show_ids` | bool. Template ids on Library, and on the hidden Activity tables. Admin is the only Settings toggle. |
| `compact` | bool. Tighter hero and library rows. |

`season` (the body of the season routes):

| Field | Meaning |
| --- | --- |
| `inputs` | The four Start fields |
| `plan` | The season dict from `sequence` / `adapt`. `probability`, `readiness`, and `readiness_score` are removed. |
| `marks` | `{"1": "on_track"}`. Choices are `on_track`, `not_hitting`, `smashing`. |
| `actuals` | `{date: row}` |
| `digest` | Hash of inputs, plan, marks, and actuals |
| `notes` | `{date: {"note": insight, "viewed": bool}}` |
| `today` | The athlete's today |
| `prefs` | The table above, without `today` |
| `logging` | `done` or `times` |
| `quality_base_weeks` | Week numbers whose pre-adapt plan is held |
| `quality_base_source` | `stored`, `recomputed`, or `empty` |
| `quality_base_stored` | bool |
| `activities` | Stored rows. A Strava row has `source: "strava"`. Tokens are not included. |
| `race`, `race_today` | Present only when `today` is a race day (`rr_800_r0_x1`). `race` splits the season goal into 200 / 400 / 600 / finish. `race_today` splits today's 800 the same way. Any other day omits both keys. Neither object has `score`, `probability`, or `readiness`. |

An insight note has `headline`, `body`, `carry_forward`, and `used_result_band` (`on_track`, `fell_short`, or `went_better`).

`athlete` (`GET /auth/me` and `PATCH /settings`):

```json
{"id": "", "email": "", "display_name": "", "role": "athlete", "kind": "hosted", "today": "2026-11-09", "prefs": {}}
```

`kind` is `hosted` or `local`.

## Health

### `GET /health`

No cookie. `200` `{"ok": true}`.

### `GET /health/auth`

No cookie. `200` `{"ok": true}`. It does not call Supabase, and it does not return the project host, key format, or session-key status. Use `GET /health` for the same uptime check.

`/docs` and `/openapi.json` are off unless `RIO_ENABLE_DOCS=1`.

A hosted session save, load, update, drop, or refresh that fails is still `401` `{"detail": "Sign in again."}` on the route that needed the row. The same failure is a WARNING on the `rio.cloud` logger: exception class, HTTP status, error code, error message, whether the service key is set, and the key format. The log does not include the key, a token, a session id, or an email. A rejected hosted cookie also logs `session step failed` with `step` set to `row missing`, `row load error`, `decrypt failed or empty`, `encryption key missing`, `token rejected`, or `refresh failed`, and `sid_hash` set to the first 12 hex characters of the session id's hash, or `-` when the id is not available. The cookie value is not logged.

## Auth

### `POST /auth/sign-in`

Body: `{"email": "", "password": ""}`.

`200` sets the cookie and returns `{"email": "", "display_name": "", "kind": "hosted"}`. `401` when the email or password does not match. The body never includes a token or a seal.

### `POST /auth/sign-out`

Cookie. `200` `{"ok": true}` and the cookie is cleared.

### `GET /auth/me`

Cookie. `200` is `athlete`. `today` is `YYYY-MM-DD` in the Settings time zone. `next_session` is the next planned date on or after that day, or the latest planned date when the season is over, or `null` when there is no current season. Start session opens that date. `401` when there is no session.

### `GET /auth/session`

The browser's session probe. `200` `{"signed_in": false}` when there is no session, so a public page does not log a 401. `200` is `athlete` plus `"signed_in": true` when the cookie is a session. Protected routes still answer `401`.

### `POST /auth/sign-up`

No cookie. Body: `{"email": "", "password": "", "name": "", "username": ""}`. `username` may be omitted. When it is sent, the handle rules run before the account is created. A refusal is `400` with `detail` and `reason_code`, and no account is created.

`200` when the account is created and a session exists. The cookie is set, the same way sign-in sets it. The body is `{"email": "", "display_name": "", "kind": "hosted", "confirm": false, "username": "", "needs_username": false}`. `needs_username` is true when the body did not include a handle. `kind` is `local` when this process has no Supabase directory. The account name in `display_name` is not a greeting.

`200` `{"confirm": true, "message": "Check your email to confirm your account, then log in."}` when the project creates the user and returns no session. The cookie is not set. The Streamlit login screen still hides that sentence and shows "The account could not be created." The API returns the directory’s outcome so the new client can show the inbox screen.

The confirmation link is `{RIO_FRONTEND_ORIGIN}/confirm`. On the live service that origin is `https://www.riorunning.com`. Signup confirmation and email change both use `/confirm`. Leave the Streamlit redirect URLs and the old Vercel redirect URLs (`https://rio-one-mocha.vercel.app` and `https://rio-rio-44fa.vercel.app`) on the Supabase allow list.

`400` for a bad email, a bad name, a short password, or an email that already has an account. `429` when sign-up is rate limited. The body never includes a token or a seal.

### `POST /auth/forgot-password`

No cookie. Body: `{"email": ""}`.

`200` `{"ok": true, "message": "Check your email for the reset link."}`. An address with no account gets the same body. The reset token is not in the JSON. `400` when the text is not an email, or when this process is the local account file (that file has no mail). `400` when the reset mail could not be sent.

The link in that mail is `{RIO_FRONTEND_ORIGIN}/update-password`. `RIO_FRONTEND_ORIGIN` is the Next origin, scheme and host, no path. On the live service that origin is `https://www.riorunning.com`. The apex and the old Vercel hosts are rewritten to that origin. `/reset-password` is the same form. Streamlit's own forgot screen still sends `{RIO_APP_URL}/?reset=password` (or `https://riotraining.streamlit.app/?reset=password` when `RIO_APP_URL` is unset). Add `https://www.riorunning.com/update-password`, `https://www.riorunning.com/reset-password`, and `https://www.riorunning.com/confirm` to the Supabase Auth redirect allow list. Leave the Streamlit URLs and the old Vercel URLs there. Log in shows the request link only when `NEXT_PUBLIC_PASSWORD_RESET_ENABLED` is `true`.

### `POST /auth/reset-password`

No cookie. Body: `{"token": "", "password": "", "access_token": "", "refresh_token": "", "type": ""}`. `token` is `token_hash` or `token` from the reset link, the same values Streamlit reads, from the query or the hash. When the mail comes back as Supabase's implicit fragment, `access_token`, `refresh_token`, and `type=recovery` are sent instead of `token`, and the password is set on that recovery session. A `type` other than `recovery` does not use the fragment.

`200` `{"ok": true, "message": "Password updated. Log in with the new one."}`. `400` when the token is no longer valid, the password is shorter than 8 characters, or this process is the local account file.

### `POST /auth/password`

Cookie. Body: `{"current_password": "", "new_password": ""}`.

`200` `{"ok": true, "message": "Password updated."}`. The cookie stays. A local account is sealed again under that same cookie. `400` when the current password does not match or the new one is too short. `401` when the cookie is missing.

### `POST /auth/email`

Cookie. Body: `{"email": "", "password": ""}`.

`200` `{"ok": true, "email": "", "message": ""}`. A local account moves to the new email and the message is `Email updated.` A hosted account asks auth to change the address. `profiles.email` is not written. Migration 005 keeps that column locked for the signed-in role. On the in-memory directory the message is `Email updated.` On Supabase the message is `Check your email to confirm the new address.` because secure email change can keep the old address until that mail is confirmed. `400` when the password does not match, the email is unusable, or another account already has it.

### `POST /auth/delete`

Cookie. Body: `{"confirm": false, "email": "", "password": "", "keep_review": false}`.

`confirm` must be true. `400` `{"detail": "Confirm to delete this account."}` otherwise. The cookie is cleared on success. `200` `{"deleted": true}`. `keep_review` defaults false. False removes this account's review. True keeps the review text, removes the username, and clears the self-reported 800. That review is not on `GET /reviews`. The log reason is `review_removed_with_profile` or `review_kept_user_cleared`, and the log stores no review text.

A hosted delete matches Settings: the confirm checkbox is enough. Keep my review is a second checkbox and starts unchecked. The signed-in client deletes that athlete’s rows. The service role is used only to delete the auth user, which is what Streamlit already does. Row level security still applies to the row deletes. When `keep_review` is true and the review cannot be marked kept, the account is not deleted.

A local delete matches Settings too: `email` must be this account’s email, and `password` must match. `400` when either does not. `keep_review` true on a local file is `400` `{"detail": "A local account has no public review to keep."}` and the account stays.

### `GET /auth/google`

No cookie. `200` `{"url": "", "redirect_uri": ""}`. `url` is `directory.google_url` for `redirect_uri`. `503` when this process has no directory.

`RIO_GOOGLE_REDIRECT_URI` is that redirect. When it is unset, the redirect is `{RIO_FRONTEND_ORIGIN}/auth/callback` (`http://localhost:3000/auth/callback` when the origin is unset). `ui/cloud_ui.py` still builds its own link with `app_url() + "/"` and that button stays hidden (`SHOW_GOOGLE_SIGN_IN` is false). The Next button is separate. It is shown only when `NEXT_PUBLIC_GOOGLE_AUTH_ENABLED` is `true`. The page at `/auth/callback` calls this route with `X-RIO-Response: json`, then uses the same post-sign-in destination as email.

### `GET /auth/google/callback?code=&flow=`

No cookie. The provider redirect is a top-level GET.

JSON, when `X-RIO-Response: json` is set: `200` sets the cookie and returns `{"email": "", "display_name": "", "kind": "hosted", "redirect_uri": "", "username": "", "needs_username": false}`. `needs_username` is true only when this sign-in created the account and it has no handle yet. `400` when the code or the PKCE flow does not check out. A code can be used once.

Without that header the response is `302` to `{RIO_FRONTEND_ORIGIN}/?google=connected`, or `?google=error` when the code does not check out. The cookie is set on the success redirect.

### `POST /auth/google/id-token`

No cookie. Body: `{"token": "", "nonce": ""}`. `token` is a Google ID token from the button on `riorunning.com`. `nonce` is the raw nonce. Google's button was given the SHA-256 hex of that same string. This is Supabase `signInWithIdToken` with `provider` `google`.

`200` sets the same `rio_hosted` cookie as email sign-in and returns `{"email": "", "display_name": "", "kind": "hosted", "username": "", "needs_username": false}`. `needs_username` is true only when this sign-in created the account and it has no handle yet. The token and the nonce are not in the body. `400` when the token is not a three-part JWT, the nonce is the wrong shape, or Supabase refuses it. `503` when this process has no directory. A new account then follows the same easy-pace, intro, and Start path as email, after the username step when `needs_username` is true.

### `GET /username`

Cookie. `200` `{"username": "", "can_change": true, "next_change_on": null, "needs_username": true}`. `username` is empty when this account has none. `can_change` is false during the 30-day wait, and `next_change_on` is the `YYYY-MM-DD` when a different handle is allowed. `401` when there is no session. This route stays open when reviews are off.

### `PUT /username`

Cookie. Body: `{"username": ""}`. `200` `{"username": "", "can_change": false, "next_change_on": "", "reason_code": "username_set", "message": "Username saved."}` when the handle is stored, or when the stored handle is the same one. `400` `{"detail": "", "reason_code": ""}` when the save order refuses it. Nothing is stored on a refusal. A body with `score`, `probability`, `readiness`, or `readiness_score` is `400`. `401` when there is no session. This route stays open when reviews are off.

## Reviews

`REVIEWS_ENABLED` defaults on. Unset means on. `0`, `false`, or `off` is a missing path (`404`, `reason_code` `reviews_disabled`) on these routes. Username routes stay open. `GET /reviews` is public and does not use the cookie.

`REVIEWS_FORM_SECRET` signs `form_token`. The value is read from the server environment. `GET /reviews/me` returns the token. A write while the secret is unset stores nothing and returns `form_refused`. The token is bound to the signed-in account and expires. The signature covers the time it was issued. A write less than 4 seconds later is `fill_refused`. A write at 4 seconds is accepted. The hidden field is `rio_hp_field`. The old `website` key is still accepted. A filled value is `hidden_refused`. A write while `REVIEWS_FORM_SECRET` is unset stores nothing and returns `Reviews can't be posted right now. Please try again later.` `REVIEWS_REVALIDATE_SECRET` authorizes a cache drop after a stored change. The API posts that secret in the `x-revalidate-secret` header to `{RIO_FRONTEND_ORIGIN}/revalidate-reviews` when the origin is set. The secret is not in the URL and is not logged. The browser does not receive either secret. The server does not read the client address. The form loads no captcha and no third-party script.

One new review per account. The count is `review_counters.posts`, increased by `bump_counter`. A second new review is `limit_refused` and writes nothing. The count is in Supabase, so a restart and a second instance still refuse. Deleting the review clears that count.

The 800 is `pr`. The LF4 parser reads it. A blank `pr` stores no clock and no label. A time outside 1:30–4:10, and a clock such as `1:75`, is `pr_refused`. A stored 800 is labeled `self-reported`. It is not a pace mark.

A refusal is `400` `{"detail": "", "reason_code": ""}` and stores nothing, including the text. `published` and `held_medical` are the codes that store a row. A body with `score`, `probability`, `readiness`, or `readiness_score` is `400`. An unknown key, including a captcha token, is dropped and is not stored. `401` when there is no session.

### `GET /reviews`

No cookie. `200` `{"reviews": [], "total": 0, "page": 1, "page_size": 20, "sort": "newest"}`. Each review is `username`, `body`, `created_at`, `pr`, `pr_label` (`self-reported`), `founder`, and `reply`. `founder` is true when that account is the founder (`RIO_ADMIN_EMAIL`). `reply` is null, or `{ "body": "", "label": "Reply from the owner" }` when an owner reply is stored. The label is that exact string. A reply whose text has a link is left off. Only a `published` row whose account still has a username is included. A `held_medical` row, a hold reason from `REASONS`, a deleted row, and a kept row with no username are left out. A report count is not read. `sort` is `newest`, `oldest`, `fastest`, or `slowest`. Anything else is `newest`. `page` is 1-based. A page has 20 reviews. `404` `{"detail": "Not found.", "reason_code": "reviews_disabled"}` when reviews are off. The response has no `score`, `probability`, or `readiness`.

### `GET /reviews/prompt`

Cookie. `200` `{"ask": false, "reason_code": "", "source": "", "detail": ""}`. `ask` is true only for `prompt_ask`. `source` is then `block`, `season_end`, or `standing_link`. `standing=1` is the standing link. Without it, the occasion is season end when today is on or after the goal date, otherwise a finished block when today is in a later phase. Week 1 is `prompt_week_one`. Don't ask again is `prompt_opted_out`. A prompt fewer than 30 days ago is `prompt_recent`. No occasion is `prompt_no_occasion`. This read writes nothing. Marks, actuals, and the session result are not read. The same dates with a different session result return the same body. `404` when reviews are off. `401` when there is no session. The response has no `score`, `probability`, or `readiness`.

### `POST /reviews/prompt`

Cookie. Body: `{"action": "shown"}` or `{"action": "opt_out"}`. `standing=1` matches the GET. `200` `{"ask": false, "reason_code": "prompt_shown", "source": "", "detail": ""}` when the card is recorded. A second `shown` on that same day returns `prompt_shown` and does not move the date. `opt_out` returns `prompt_opted_out` and the card stays away after that. Any other action is `400` `prompt_action_refused` and writes nothing. A body with `score`, `probability`, `readiness`, or `readiness_score` is `400` and writes nothing. `404` when reviews are off.

### `GET /reviews/me`

Cookie. `200` `{"review": null, "form_token": "", "hidden_field": "rio_hp_field"}`. `review` is this account's row when one is stored: `id`, `body`, `pr`, `pr_label` (`self-reported`), `pr_seconds`, `created_at`, `reason_code`, `rule_version`, `stars`. The account id and the email stay off it. `hidden_field` is the input the form leaves empty.

### `POST /reviews`

Cookie. Body: `{"body": "", "pr": "", "form_token": "", "rio_hp_field": "", "stars": 0, "source": ""}`. `rio_hp_field` stays empty. The old `website` key is still accepted. `200` `{"reason_code": "published", "detail": "", "review": {}, "form_token": "", "hidden_field": "rio_hp_field"}` when the row is stored. `held_medical` is the other code that stores a row, and that row is not public. One review per account. A second post is `limit_refused`. A filled hidden field is `hidden_refused`. A post under 4 seconds is `fill_refused`. Both store nothing. `stars` from 1 to 5 is stored and is returned on the runner's own review and on the public review. Any other star count is not stored. `source` is `block`, `season_end`, or `standing_link`. Any other source is not stored. An empty source on an edit leaves the stored source. Neither field changes the reason code. The same text at 1 star or 5 stars takes the same code. The response review includes `stars` and does not include `source`.

### `PATCH /reviews`

Cookie. The same body as POST. Replaces this account's review. `200` is the same shape as POST. An account with no review is `review_missing`.

### `DELETE /reviews`

Cookie. Body: `{"confirm": true, "form_token": "", "rio_hp_field": ""}`. `confirm` must be true. `rio_hp_field` stays empty. The old `website` key is still accepted. The same hidden-field and 4 second checks apply. `200` `{"reason_code": "review_deleted", "detail": "", "review": null, "form_token": "", "hidden_field": "rio_hp_field"}`. The account stays. The post count for that account is cleared. The log stores `review_deleted` and no body.

### `POST /reviews/{id}/reply`

Founder cookie (`RIO_ADMIN_EMAIL`). Any other account is `403`. No cookie is `401`. Body: `{"body": "", "confirm": true}`. `confirm` must be true. `200` `{"reason_code": "reply_stored", "detail": "The reply is under that review."}`. The reply is stored under that published review. The public list shows it with `label` `Reply from the owner`. The log stores `reply_stored` and no body. The review's `reason_code` stays `published`. A second reply is `400` `reply_limit` and the first reply stays. A review that is not published is `400` `reply_refused` and stores nothing. A link in the text is `400` `link_refused` and stores nothing. `confirm` false is `400` `confirm_required`. A missing id is `review_missing`. A body with `score`, `probability`, `readiness`, or `readiness_score` is `400` and writes nothing. A star count is ignored. `404` when reviews are off. The response does not include the reply text.

### `POST /reviews/{id}/report`

Cookie. Any signed-in account. A username, a confirmed email, and a stored season are not required. Body: `{"reason_code": "fake"}`. `reason_code` is one of `link`, `personal`, `abuse`, `confidential`, `fake`, `medical` (`REASONS` in `ui/reviews.py`). `200` `{"reason_code": "report_noted", "detail": ""}`. The review row is unchanged. A second report from the same account is `report_duplicate` and adds no row. A code outside the list is `400` `reason_refused`. `401` when there is no session. A star count on the body is ignored and is not stored. The response has no review body.

### `POST /reviews/{id}/hold`

Admin cookie (`RIO_ADMIN_EMAIL`). Any other account is `403`. Body: `{"reason_code": "fake", "confirm": true}`. `confirm` must be true. `200` `{"reason_code": "fake", "detail": ""}`. The row's `reason_code` becomes that hold reason, so it is not public. `medical` stores `held_medical` and only while `REVIEWS_HOLD_MEDICAL` is on. The switch off is `400` `hold_refused` and the row stays. The log stores the reason from `REASONS` and no body. A star count on the body is ignored.

### `POST /reviews/{id}/remove`

Admin cookie. Body: `{"reason_code": "fake", "confirm": true}`. `confirm` must be true. `200` `{"reason_code": "fake", "detail": "The review was removed."}`. The row is deleted. The log gains one line with that reason and no body. A code outside `REASONS` is `reason_refused` and the row stays. The removal also clears that account's post count.

### `GET /admin/reviews/skew`

Admin cookie. Any other account is `403`. No cookie is `401`. `200` `{"sources": [], "minimum": 30, "reason_code": "prompt_skew"}`. `sources` is `block`, then `season_end`, then `standing_link`. Each item is `source`, `count`, and `shown`. `count` is stored reviews with that source and a star count from 1 to 5. `shown` is true when `count` is at least 30, and then `stars` is the counts for `"1"` through `"5"`. Under 30, `stars` is left off. The response has no review body, no username, and no account id. `404` when reviews are off. The response has no `score`, `probability`, or `readiness`.

### `GET /admin/reviews`

Admin cookie (`RIO_ADMIN_EMAIL`). Any other account is `403`. No cookie is `401`. `200` `{"reviews": [], "total": 0}`. Each review is `id`, `username`, `body`, `pr`, `pr_label` (`self-reported`), `reason_code`, `created_at`, and `days_left`. Only a row whose stored code is not `published` is included. A report count is not read. `username` is empty when the account has none. Email, the account id, and the private display name stay off the item. `days_left` is the whole days still inside a 14-day window that starts on the stored UTC day. That day has 14 left. The count does not go below 0. An unreadable time is 0. This read writes no log line. `404` `{"detail": "Not found.", "reason_code": "reviews_disabled"}` when reviews are off. The response has no `score`, `probability`, or `readiness`.

### `POST /admin/reviews/{id}/publish`

Admin cookie. Body: `{"confirm": true}`. `confirm` must be true. `200` `{"reason_code": "review_published", "detail": "The review is on the public page."}` when a held row becomes `published`. The log gains one line `review_published` and no body. A row that is already `published` stays and returns `{"reason_code": "published", "detail": "The review is already on the public page."}` with no new log line. `confirm` false is `400` `confirm_required` and writes nothing. A missing id is `review_missing`. A body with `score`, `probability`, `readiness`, or `readiness_score` is `400` and writes nothing. A star count is ignored. `404` when reviews are off. `403` for any other account.

### `POST /admin/reviews/{id}/remove`

Admin cookie. Body: `{"reason_code": "fake", "confirm": true}`. `confirm` must be true. `reason_code` is one of `REASONS`. `200` `{"reason_code": "fake", "detail": "The review was removed."}`. The row is deleted. The log gains one line with that reason and no body. A code outside `REASONS` is `400` `reason_refused` and the row stays. `confirm` false is `400` `confirm_required` and writes nothing. The removal also clears that account's post count. A body with `score`, `probability`, `readiness`, or `readiness_score` is `400` and writes nothing. A star count is ignored. `404` when reviews are off. `403` for any other account.

## Seasons

All of these need the cookie. Today follows the Settings time zone. Easy pace, pace units, and no-watch are not passed into `sequence()` or `adapt()`.

A write may send `If-Match` with the `digest` from the season it loaded. Quotes around the digest are ignored. When the header is missing, the later write still wins. When it is present and it is not the current digest, the write is `412` `{"detail": "This season changed in another tab. Reload it and try again."}` and nothing is saved. This covers generate, results, Done, marks, the race-date repair, the ignore replay, smaller-race add, move, and delete, notes, clear, reset, Strava sync, and `POST /insights/digest`. Notes are not part of the digest. A stale tab is still refused before the note is saved.

### `GET /seasons/current`

`200` is `season`. `404` when there is no current season.

### `POST /seasons`

Body is `inputs`. `200` is `season` plus `committed: true` and `strava_offer` (bool). `strava_offer` is true only when this generate just succeeded, Strava is not connected, and the athlete has not dismissed the prompt. `400` when an input is unusable. When all four strings are present, `detail` is the sentence from `sequence()`: "current_time is not an 800 time", "goal_time is not an 800 time", "goal_date is before start_date", "start_date is not a calendar date", or "goal_date is not a calendar date". A missing field stays "Enter a current time, a start date, a goal time, and a goal date." Nothing is stored on `400`. A plan that contains `probability` or `readiness_score` is rejected by `sequence()`.

### `POST /seasons/current/results`

Body:

```json
{"date": "2026-04-21", "text": "57.5", "slots": null, "intervals": null, "note": null}
```

`text` is the entered result. `slots` is an optional list. `intervals` is an optional reference string. `note`, when present, is an insight note to store. A note that fails the shape check is not stored (`note_saved: false`) and the plan stays saved.

`200` is `season` plus `committed` (bool), `note_saved` (`true`, `false`, or `null` when no note was sent), and `insight`:

```json
{"status": "pending", "date": "2026-04-21", "id": ""}
```

`status` is `pending` when a hard-day note was scheduled, `ready` when that date already has a note for the same insight inputs, or `skipped` when this day does not take a model note. An identical repeat save reuses the pending job or the saved note and does not start a second job. A real change of the result inputs starts a new job. Retries (`GET /insights/workout/{date}` or `GET /insights/jobs/{id}`) return the saved result. The plan is saved before the model runs. The response does not wait for it. `400` when the date is not in the season or the result cannot be judged.

### `POST /seasons/current/watchless`

Body: `{"date": "", "outcome": "", "time": "1:12.4", "note": null}`.

`outcome` is accepted and is not the mark. `time` may be empty. `missed: true` stores Couldn't finish: no time, no mark, and later weeks stay put. `200` matches the result route, including `insight`. A time on a hard day is graded by the rules and can adapt later weeks. Done with no time stores the completion and does not store a mark. `400` when the date or the time is unusable.

### `POST /seasons/current/marks`

Not registered. The response is 404. The old body, `week` plus `choice` (`on_track`, `not_hitting`, or `smashing`), is not accepted on any route.

### `POST /seasons/current/race-date`

Body: `{}` or `{"goal_time": "1:55.0"}`. `200` is `season` plus `committed`. This moves the one stored `rr_800_r0_x1` onto the season's goal date. The goal time stays. No other session changes template. A second race is not added. Weeks before today stay as stored, aside from the race when it sat in one of those weeks. The race session then includes `race_on_goal_date` and `race_adjusted_to_goal_date`, and the plan stores `race_repaired_on` as today. Home shows that repaired-date notice for 14 days, counting the repair day, with the taper sentence.

A request that finds the race already on the goal date, or whose `goal_time` is not the stored goal time, or that would add a second race, changes no template and no date. The race session includes `race_adjustment_bound`. `committed` is false when nothing was saved. `404` when there is no current season. A stale `If-Match` is `412` and the plan stays. This route does not call the model.

An open read (`GET /home`, `GET /seasons/current`, `GET /plan`) repairs a stored season that has no marks and whose 800 is not on the goal date. The same read replays a season that has no marks and still carries `moved_back_one_phase`. That read does not ask. A season with any mark is not changed by the read. `fix` on `GET /home` is true when a marked season's 800 is off the goal date, or when a marked season still has that old whole-phase shift. `fix_label` is "Fix my race date". The tap also replays the collapsed season. `collapse_replayed_on` is that day, and a later read does not replay it again.

### `POST /seasons/current/ignore`

Body: `{"week": 1}`. `week` is the stored mark to leave out of the replay. `200` is `season` plus `committed`. The season is rebuilt from `sequence()` and the other stored marks. `ignored_weeks` on the plan lists that week. Sessions in that week include `mark_ignored`. The mark stays in `marks`. The plan names the judged week that moved a later week (`moved_by_week` on that later week's sessions). A week that is not a stored mark is `400` and the plan stays. Sending `choice` is `422`. A second ignore of the same week saves nothing. A stale `If-Match` is `412`. This route does not call the model. A smaller race on the plan stays on its day through this replay.

### `POST /seasons/current/races`

Body: `{"date": "2026-05-16", "meters": 400, "name": "Club 400"}`. `name` may be omitted. `200` is the season body plus `committed` and `reason_code` `smaller_race_added`. The plan stores `races`. That one day becomes `rr_400_r0_x1` with `smaller_race`. The workout that was on the day is stored on the race row. Every other day stays. A smaller race is under 800 m. The goal date stays the 800 and returns `400` `smaller_race_goal`. A day that is not in the season, a second race on the same day, and a score return `400` `smaller_race_refused` and the plan stays. `404` when there is no current season. A stale `If-Match` is `412` and the plan stays. This route does not call the model.

### `PATCH /seasons/current/races/{id}`

Body: `{"date": "2026-05-18"}`. `200` is the season body plus `committed` and `reason_code` `smaller_race_moved`. The old day is restored. The new day is replaced. Every other day stays. The same day returns `smaller_race_bound` and `committed` false, and the plan stays. An unknown id is `400` `smaller_race_unknown`. The goal date is `400` `smaller_race_goal`. A stale `If-Match` is `412`.

### `DELETE /seasons/current/races/{id}`

`200` is the season body plus `committed` and `reason_code` `smaller_race_deleted`. That day is restored. Every other day stays, including any other smaller race. An unknown id is `400` `smaller_race_unknown`. A stale `If-Match` is `412` and the plan stays.

### `POST /seasons/current/notes`

Body: `{"date": "", "note": {}, "viewed": false}`.

`200` is `season` plus `note_saved: true`. This is the Got it write (`viewed: true`) and a hand-saved note. It does not call the model. `400` when the date is not in the season or the note is the wrong shape (including a lap list, Strava, GPS, or a score).

### `POST /seasons/reset`

Body: `{"confirm": true}`. `200` `{"reset": true}`. Every stored season is removed. The account, the name, and the settings stay. `confirm` must be true. `400` otherwise. A stale `If-Match` is `412` and the seasons stay.

### `POST /seasons/current/clear`

Body: `{"confirm": true}`. `200` is `season` plus `committed: true`. The plan is `sequence()` for the same four inputs. Marks, actuals, and quality bases are empty. Notes stay. `confirm` must be true. `400` otherwise.

### `GET /seasons/past`

`200`:

```json
{"today": "2026-11-09", "seasons": [{"inputs": {}, "stats": [{"label": "Season", "value": ""}]}], "open": []}
```

`seasons` is every stored season whose goal date is before today. `open` is every stored season whose goal date is today or later. Both use the same row: `inputs` and `stats`. `stats` is the confirm panel. A missing fact is left out. Dates use the saved date format. Order in each list is start date, then goal date, then goal time, then current time. `500` `{"detail": "This account's seasons could not be read."}` when the account file cannot be opened. A goal date of today is in `open`, not `seasons`.

### `GET /plan` with the four inputs

`current_time`, `start_date`, `goal_time`, and `goal_date` are optional. When all four name a season already stored on this account, the response is that season's plan, including one whose goal date is before today. `sequence()` is not called to build a new season. A past season is not repaired and is not saved. An open season with no marks, whose 800 is not on the goal date, is repaired on this read and saved. A season with any mark is not changed by this read. Marks stored on that season come back on `marks`. `actuals` and `pace_status` are that season's. When any field is missing, or the four inputs are not on this account, the response stays the current season. The current season on `GET /seasons/current` does not change, except that the same unmarked repair can run when that current season is the one opened.

### `DELETE /seasons/past`

Body is `inputs` plus `confirm: true`. `200` `{"deleted": true, "inputs": {}, "stats": []}`. `400` when `confirm` is not true. `404` when that season is not on this account. `409` when the goal date is today or later.

## Strava

Tokens are stored with the service role (`strava_tokens` in `003_strava.sql`). The signed-in role cannot read that table. Activities stay on `strava_activities`. None of these responses include `access_token` or `refresh_token`.

The OAuth nonce is stored on the server, keyed by the athlete, for ten minutes. It is not written to a cookie or `localStorage`. The authorize URL still carries `state`, because that is how Strava echoes it back. The callback accepts the code only when `state` matches the stored nonce for this cookie. A second callback with the same state is refused. A state that was never stored is refused, even when the signature would match.

`RIO_STRAVA_REDIRECT_URI` is the redirect placed in the authorize URL. When it is unset, `RIO_CALLBACK_BASE_URL` (no trailing slash) plus `/strava/callback` is the redirect. On the live service that base is `https://www.riorunning.com`, and Strava's Authorization Callback Domain is `www.riorunning.com`. When both variables are unset, the redirect is the Streamlit callback (`RIO_APP_URL` + `/`). `ui/strava.py` `redirect_uri()` is unchanged, so the parked Streamlit app keeps its own callback when those variables are unset. A browser that lands on `GET /strava/callback` is sent to `{RIO_FRONTEND_ORIGIN}/settings?strava=connected` or `?strava=error`. The Next.js page at `/strava/callback` sends `X-RIO-Response: json` and then opens Settings. A client that sends that header gets the JSON body instead.

Hosted connect needs `supabase/migrations/010_strava_oauth.sql`. Until that has been run, hosted connect returns `503`. The Streamlit app does not read that table.

### `GET /strava/status`

`200`:

```json
{"configured": true, "connected": false, "athlete_name": "", "last_sync_at": null, "redirect_uri": ""}
```

`configured` is false when the Strava client id or secret is missing. `redirect_uri` is empty in that case. When connected, `count` is the number of stored Strava runs. It is omitted when that list cannot be read. `last_sync_at` is a unix second. The page formats it in the Settings time zone.

### `GET /strava/connect`

`200` `{"url": "https://www.strava.com/oauth/authorize?...", "redirect_uri": ""}`. `409` when Strava is already connected. `503` when Strava is not configured, or when the hosted nonce table is missing.

### `GET /strava/callback?code=&state=`

Cookie. The Strava redirect is a top-level GET, so the Lax cookie is sent.

JSON, when `X-RIO-Response: json` is set: `200` `{"connected": true, "athlete_name": "", "redirect_uri": ""}`. `400` when the code or the stored nonce does not check out. `401` when the cookie is missing.

Without that header the response is `302` to the frontend settings URL above. A missing cookie still redirects to `?strava=error` unless the JSON header is set, in which case it is `401`.

### `POST /strava/disconnect`

`200` `{"connected": false}`. Strava is deauthorized, and the token and activity rows for this athlete are deleted. Strava rows are also dropped from the open season. `400` when the delete fails.

### `POST /strava/sync`

Body: `{"scope": "recent"}` or `{"scope": "all"}`. `recent` continues from the last successful sync. `all` is the full history (the season start, and at least 120 days).

`200` is `season` plus:

```json
{"synced": true, "scope": "all", "count": 1, "notice": null, "committed": true}
```

`synced` is false and `notice` is set when the import fails. `last_sync_at` does not move on that failure. `committed` is true when a quality day took a mark. That mark uses the stored quality base, so a week is not adapted twice. This route does not call the model.

`429` when Strava's rate limit is hit. `400` when `scope` is neither `recent` nor `all`. `404` when there is no current season.

When Strava is not connected, the same route does not import runs. It returns `synced: false`, `count: 0`, and `notice` `Strava is not configured.` Stored seasons are left as they are.

## Insights

The model runs in a background task. The HTTP response is `pending` and does not wait. `GET` reads the result. A payload that fails the existing checks is `400` and the model is not called. A body that contains `probability`, `readiness`, or `readiness_score` is `400` `{"detail": "A plan with a score is rejected."}` before the model is called.

A finished workout note is also written to `season.notes` for that date. Pending jobs live in this process. After a restart, `GET /insights/workout/{date}` still returns a note that was saved. A job that had not finished is `absent` and can be requested again.

`status` on these objects is `pending`, `ready`, `absent`, or `skipped`.

### `POST /insights/workout`

Body, one of:

```json
{"payload": {}}
```

```json
{"date": "2026-04-21"}
```

`payload` is the reduced hard-day object `insight_inputs_ok` already checks. A bad payload, including a lap list or the word Strava, is `400` before the model. `date` builds that object on the server from the stored season, so the browser cannot add a lap stream. When that day is not a hard day, the response is `{"status": "skipped", "date": "", "id": "", "kind": "workout"}` and the model is not called.

`200` when a note was scheduled:

```json
{"status": "pending", "date": "2026-12-01", "id": "", "kind": "workout"}
```

Saving a plan or a hand-written note does not go through this route and does not wait on it. The result and Done routes schedule the same task after they have saved.

### `GET /insights/workout/{date}`

`200` is the job object: `id`, `kind` (`workout`), `status`, `date`, `note` (the insight or `null`), `text` (`null` here), `viewed` (bool or `null`). `404` when there is no current season.

### `POST /insights/digest`

Body: `{"payload": {}}`. The payload is the hard-day object plus `week_ended: true`. Anything else is `400` before the model, including a week that has not ended. `200` `{"status": "pending", "id": "", "kind": "digest"}`. The digest is not written onto a plan. Read it with `GET /insights/jobs/{id}`.

### `POST /insights/explain`

Body:

```json
{"kind": "classification", "classification": {"family": "speed_endurance", "reason_codes": [], "confidence": "high"}}
```

`kind` is `classification`, `prescription`, or `decision`. Prescription also needs `template_id`, `reason_codes` (a list), and `goal` (an object). Decision needs `template_id` and `reason_codes`. A body that fails those checks is `400` before the model. `200` `{"status": "pending", "id": "", "kind": "explain"}`. The finished `text` is the rules paragraph when the model is unset or refuses the rephrase.

### `GET /insights/jobs/{id}`

`200` is the job object described above. `404` when this athlete has no such job. One athlete cannot read another's job.

## Screens

These are the reads and writes Home, Plan, Activity, Library, Profile, Settings, and Session use. None of them call the model. None of them pass easy pace into `sequence()` or `adapt()`.

### `GET /home?just_generated=false`

`200`:

```json
{
  "today": "2026-11-09",
  "athlete": {},
  "hello": "Hey Ada",
  "strava": {},
  "strava_offer": false,
  "copy": "",
  "season": null
}
```

`hello` is `Hey, {name}`, or `Welcome back` when the name is blank. The name is the nickname when `preferred` is set, otherwise `display_name`. A blank nickname falls back to the name.

`strava` is the status object. `copy` is the no-plan sentence when `season` is null. When a season is open, `season` is:

| Field | Meaning |
| --- | --- |
| `inputs`, `digest` | The current season |
| `view` | Next workout, days remaining, phase, last mark, and this week's focus, from `dashboard_view` |
| `phase` | The authored phase story, or `null`. Not a model note. |
| `next` | Today's workout, or the next one. No-watch uses the next open workout. Also `label`, `facts` (`distance`, `pace`, `rest`, `reps`), `shown_date`, and `prescription`. |
| `upcoming` | The next three sessions on or after today, with the same card fields as `next` |
| `next_days` | The three calendar days after today. A day with no session is still a card (`label` is `—`). |
| `pace_status` | `No runs yet`, `Not enough data`, `On track`, `Ahead`, or `Behind` |
| `prescription` | `line`, `tolerance`, and `block`. `line` is the time per rep and the rest, or the easy pace, or the sentence that asks for an easy pace. `block` is the session clock for a rep workout. Easy pace is not passed into `sequence()` or `adapt()`. |
| `notes` | Unviewed insight notes: `[{"date": "", "note": {}, "viewed": false}]` |
| `activities` | The same activity rows as `season.activities` |
| `logging` | `done` or `times` |
| `next_session` | The next planned date, or the latest date when the season is over. The same value is on the top-level body. `next.actual` is the stored result for that day when the template still matches, so the Home Done controls can show a miss or a completion. |
| `race`, `race_today` | On the season body only when today is a race day. The same two fields are on a race-day card in `next`, `upcoming`, and `next_days`. Other days omit both keys. `race` is the goal splits. `race_today` is today's 800 on the date this page was read. |

`just_generated=true` is how the client asks whether to show the Strava card after Generate. `POST /seasons` already returns `strava_offer` for that moment.

### `GET /plan?month=YYYY-MM`

`200`:

| Field | Meaning |
| --- | --- |
| `inputs`, `digest`, `marks`, `prefs` | The current season |
| `months` | First day of each month in the plan, `YYYY-MM-DD` |
| `month` | The month in the response, `YYYY-MM`. Omitted query uses the month that contains today. |
| `month_title` | The month name |
| `calendar` | Sunday–Saturday weeks. Each day is `date`, `in_month`, `day`, `label`, `template_id`, `today`. |
| `weeks` | One row per season week: `week`, `phase`, `status`, `days_remaining`, `meters`, `volume` |
| `sessions` | One presented day per stored session. Same fields as the stored day, plus `label`, `shown_date`, `target`, `facts`, and `prescription` (`line`, `tolerance`, `block`). The line is the time per rep, or `Run at …` for an easy or long run. An unset easy pace is `Set your easy pace before this run.` Speed days leave `block` blank. Scores are omitted. |

`sessions` is the same presentation Home already builds for one card, applied to every day so Plan can show the pace line without a second route and without a client-side pace formula. A race-day row includes `race` and `race_today`. Every other row omits both. The stored list is still `plan.sessions` on `GET /seasons/current`. `meters` counts matched WORK distance already on the season. A day with no match is 0. Template meters are not used. `400` when `month` is present and is not `YYYY-MM`. An omitted month is the month that contains today. `404` when there is no current season.

### `GET /activities`

`200` for the current season:

| Field | Meaning |
| --- | --- |
| `strava` | The status object |
| `rows` | Matched sessions: `date`, `shown_date`, `label`, `template_id`, `meters`, `work`, `heart_rate`, `hr`, `id`, `start` |
| `all` | Every activity with a distance or a heart rate. `extra` is true when it is not matched. |
| `cards` | One card per run: `id`, `date`, `shown_date`, `name`, `template_id`, `status`, `detail`, `laps`, `meters`, `heart_rate`, `continuous`, `speed` |
| `groups` | Cards grouped by week, newest first |
| `summary` | This week's distance, run count, and status counts |
| `weekly_meters` | Completed meters for each plan week |
| `heart` | `[{"date": "", "bpm": 0}]` |
| `notice` | `null` when Strava is connected. Otherwise `Strava is not configured.` The page prints "Strava isn't connected" when that text contains "is not set" or "not configured". Any other notice prints "Runs could not be loaded. Try Refresh in a moment." |
| `figures` | `distance` (completed work, pace unit) and `heart` (the figure Streamlit puts on "Latest heart rate", or "—") |
| `length` | Season length in weeks, or `0` when the plan has no positive length |
| `start_date`, `goal_date` | The season range, `YYYY-MM-DD`. The page formats them with the saved date format. They are calendar dates, not server UTC. |

`404` when there is no current season. Refresh is `POST /strava/sync`. The read does not add an environment variable. A key already in the process is the one the pull uses.

### `GET /library?q=&family=&phase=`

`200` `{"count": 0, "workouts": [], "families": [{"id": "", "label": ""}]}`.

A workout is `id`, `description`, `capacity`, `family`, `phases` (ints). `description` is the menu name after `display_training` for this athlete's units. Reps stay in meters. `q` matches the stored name, that shown name, the id, or the capacity. `family` is a family id. `phase` is 1–8. Empty filters leave that side open. `families` is every family on the menu, not the filtered subset, sorted by the capacity label. This is the frozen menu. It does not change, and it does not call explain. A menu that cannot be read is `500` with the exception sentence.

### `GET /profile`

`200`:

```json
{
  "ready": true,
  "fields": [{"label": "Current 800 time", "value": "2:02.9"}],
  "profile_key": "rio.profile.v1\n...",
  "goal_time": "1:55.0",
  "inputs": {},
  "easy_pace": "",
  "easy_pace_unit": "mi",
  "easy_pace_phrase": "",
  "prefs": {}
}
```

`ready` is false and `fields` is empty when there is no season. The four Start values are the season. `goal_time` is the season’s goal and does not change when Profile saves another time. `goal_override` is that saved time, or `null`. `shown_goal` is the override when there is one, otherwise `goal_time`. The Goal 800m time in `fields` is `shown_goal`. Saving it does not call `sequence()` or `adapt()`. Easy pace is saved with `PATCH /settings`.

Streamlit still keeps this override in the browser under `email + profile_key`. It does not read the API’s copy. A local API save is a sealed record, `rio.api.goal.v1`, and the plan key is written again afterward so Streamlit still opens the plan. A hosted save is `goal_overrides` on auth user metadata. `plans` is not written.

### `PUT /profile/goal`

Cookie. Body: `{"goal_time": "1:54.0"}`.

`200` is the profile object, with `goal_override` set. The season digest is unchanged. `400` `{"detail": "goal_time is not an 800 time"}` when the text is not an 800 time. `404` when there is no current season. `401` when the cookie is missing.

### `GET /sessions/{date}`

`200`:

```json
{"date": "", "session": {}, "actual": null, "quality": false, "note": null, "viewed": null, "digest": ""}
```

`session` is the planned day. `actual` is the stored result, or `null`. `quality` is true for a Tuesday or Thursday that is not an easy or long run. `note` is the insight, or `null`. `404` when the date is not in the season, or there is no season. Saving a result is `POST /seasons/current/results`. Got it is `POST /seasons/current/notes` with `viewed: true`.

`race` and `race_today` are present only when this date is the race (`rr_800_r0_x1`). `race` splits the season goal. `race_today` splits today's 800, the athlete's today, not the session date. A rest day and every other workout omit both keys. The shapes match the season body.

The same body also carries the words the session page shows. `label`, `structure`, `target`, and `reasons` are the plain sentences. `prescription` is `line`, `tolerance`, `block`, and `average`. `line` is the time per rep and the rest, or `Run at …` from the saved easy pace, or `Set your easy pace before this run.` `average` is the mean of those prescribed rep times. An easy or long run leaves it blank, and the line is never the 1.55 aerobic fraction. Quality families keep their fractions. `boxes` is the number of result boxes (0 on an easy day, and 0 when logging is Done). `seed` fills those boxes from a saved result or a matched run. `summary` is the saved `{times} · {mark}`. `match` is Reps, Work, and Avg HR from the matched activity. `logging` is `times` or `done`. `confirm_adapt` is the setting. The confirm dialog stays in the browser. `show_id` is the template-id setting.

### `PATCH /settings`

Cookie. Send only the fields to change. `200` is `athlete`.

| Field | Rule |
| --- | --- |
| `pace_units` | `mi` or `km` |
| `timezone` | One id from the Settings list. A saved id outside the list is shown and is not a new value. |
| `no_watch` | bool |
| `easy_pace` and `easy_pace_unit` | Both, or neither. Pace is `m:ss`. |
| `display_name` | A name, 40 characters or fewer |
| `preferred` | A nickname, or `""` to clear it |
| `intro_seen` | bool |
| `strava_prompt_seen` | bool. This dismisses the Home Strava card. |
| `date_format` | `iso` or `short` |
| `start_date` | `today` or `sunday` |
| `confirm_adapt` | bool |
| `show_ids` | bool |
| `compact` | bool |

`400` when a value is unusable, or when the body changes nothing. The plan is not rewritten. A bad easy pace does not replace the one already saved.

Hosted pace, time zone, no-watch, easy pace, intro, and the Strava prompt are the same auth metadata the Streamlit Settings page writes. Date format, start date, confirm-adapt, show-ids, compact, and the nickname are saved on the account as well. The Streamlit page does not read those extra fields, so the live app is unchanged.

## Admin

Admin is the login whose email is `RIO_ADMIN_EMAIL`. Any other cookie is `403` `{"detail": "That page is for the admin account."}`. A missing cookie is `401`. The test season is a different athlete. Loading it does not write the signed-in plan.

### `GET /admin/accounts`

`200` `{"available": true, "accounts": [{"email": "", "display_name": "", "role": "athlete"}]}`. `available` is false when the server key is missing, which is the Streamlit "isn't available on this server yet" line. Passwords and tokens are not included. A local file returns the same shape with `role` `athlete`.

### `POST /admin/test-season`

`200` `{"loaded": true, "created": true, "runs": 0, "name": "TEST Athlete"}`. This is `load_test_season`. `400` when it cannot be saved, including a local file with no directory, and when this login is the TEST athlete.

### `GET /admin/test-season`

`200` `{"loaded": false}` when that athlete has no plan. Otherwise `loaded`, `name`, `inputs` (the four strings), `runs`, and `plan`. This is the read-only preview. It does not replace the caller’s season.

### `DELETE /admin/test-season`

Body: `{"confirm": true}`. `200` `{"deleted": true, "message": "TEST Athlete was removed."}` or `deleted: false` when that athlete is already gone. `confirm` must be true. `400` otherwise.

### `GET /admin/hero`

`200` `{"photos": [{"id": "", "file": "", "credit": "", "source": "", "enabled": true}]}`. The file is `ui/hero_config.py`’s JSON, the same file the Streamlit editor writes.

### `PUT /admin/hero`

Body: `{"photos": [{"id": "", "enabled": true, "credit": ""}]}`. The id list must be the startup set, each once. `200` is the hero object plus `saved: true`. `400` when a credit or an id is unusable. `RIO_HERO_PATH`, when set, is the JSON file. Unset, the file stays `ui/assets/hero_rotation.json`. The splash does not read this file.

### `POST /admin/role`

Admin cookie. Body: `{"email": "", "role": "coach"}` or `"role": "athlete"`. `200` `{"email": "", "role": "coach", "reason_code": "coach_role_set"}`. Removing coach is `coach_role_removed` and stores `athlete`. The same role again is `coach_role_unchanged` and writes nothing. `admin`, a missing account, and a local account file are `400` `coach_role_refused` and write nothing. A profile whose role is already `admin` is left as it is. A body with `score`, `probability`, or `readiness` is `400`. The response sends `Cache-Control: no-store`. Signup still leaves `athlete`. This route uses the service role. `RIO_ADMIN_EMAIL` stays a separate gate.

### `GET /admin/membership`

Admin cookie. `200` `{"available": true, "memberships": [], "reason_code": "admin_membership_read"}`. A row is `team_id`, `coach_name`, `coach_email`, `athlete_name`, `athlete_email`, `status` (`active`, `left`, or `removed`), and `share` (`plan`, `results`, `health` as booleans). No invite code, no Strava field, and no health measurement. `available` is false when the server key is missing or the account file is local. There is no POST, PATCH, or DELETE for this path. The response sends `Cache-Control: no-store`. The teams flag does not have to be on.

`GET /home`, `GET /plan`, `GET /activities`, and `GET /sessions/{day}` accept `preview=test` for the admin. That read uses the TEST athlete and does not replace the caller's season. A missing test season is 404 "Load the test season first." A write that sends `X-RIO-Preview: test` is 400 "This login is not changed.", except `POST /auth/sign-out`. `GET /home` adds `broken: true` when a stored plan has no usable length. The page shows "—" and no tiles.

## Fixtures

The Last Session, Next, Decisions, Ledger, and Goal pages. Admin only, same as `_fixture_allowed`. They call `classify`, `prescribe`, `accept`, and `Ledger`. They do not call the model. Prose is still `POST /insights/explain`.

### `GET /fixtures`

`200` `{"fixtures": ["easy", "race_800"]}`. The names are the stems in `tests/fixtures`.

### `GET /fixtures/session?name=`

Admin. One YAML fixture. `200` includes `laps`, `rows`, `distance_heading`, `date`, `banner`, `family`, `confidence`, `reason_codes`, and `prose`. `banner` is `FIXTURE` when the file says so. `rows` is the lap table in the Settings distance unit. `prose` is the rules paragraph from `explain`. `400` when the name is missing or the file cannot be read. `404` when the name is not a fixture. A normal account is `403`.

### `POST /fixtures/classify`

Body: `{"name": "race_800"}` or `{"payload": {}}`. `payload` is a session object, the same shape `classify` already takes.

`200` `{"family": "", "reason_codes": [], "confidence": "", "ontology_version": "v0.1", "source": ""}`. `source` is present when the fixture or the payload has one. `400` when neither name nor payload is sent, or the session cannot be classified. `404` when the name is not a fixture.

### `POST /fixtures/prescribe`

Body: `{"name": "race_800"}`. `200`:

```json
{"name": "race_800", "on": "2026-11-09", "limiting_capacities": "unknown", "rows": [], "ontology_version": "v0.1"}
```

`on` is today in the Settings time zone. Each row is a `prescribe` row (`template_id`, `parameters`, `reason_codes`, `prescribed_on`) plus `prose` (the rules paragraph from `explain_prescription`) and `parameter_rows`. `banner` is `FIXTURE` when the fixture says so. The ledger is not kept. `400` when the name is missing or the rules refuse it. The paragraph does not mention the spend cap.

### `POST /fixtures/accept`

Body: `{"name": "race_800"}`. A missing name uses `race_800`, the fixture `accept_fixture_prescription` uses. The day is that fixture’s clock (`2026-10-17`), not today, because acceptance refuses a placeholder of today.

`200` `{"name": "race_800.yml", "on": "2026-10-17", "row": {}}`. `row` is the planned acceptance (`template_id`, `parameters`, `placeholder_date`, `ontology_version`, `source`, `reason_codes`). The file is written in a temporary directory and thrown away. The checked-in files in `tests/fixtures/planned` are not replaced.

### `GET /fixtures/planned`

Admin. `200` `{"rows": [{"name": "", "template_id": "", "parameters": {}, "parameter_rows": [], "reason_codes": [], "placeholder_date": "", "ontology_version": "", "source": "", "prose": "", "banner": "FIXTURE"}]}`. These are the checked-in files in `tests/fixtures/planned`. Nothing is written. `prose` is `explain_decision`. A normal account is `403`.

### `GET /fixtures/ledger`

`200` `{"as_of": "2026-11-09", "entries": [], "emerging": [], "decaying": [], "banner": "FIXTURE", "deposits_rows": [], "emerging_rows": [], "decaying_rows": []}`. `as_of` is today in the Settings time zone. Entries are the four fixture deposits. The `*_rows` arrays are the tables the Ledger page shows, with dates in the Settings date format. An empty table is drawn as "—".

### `GET /fixtures/goal`

`200` the four `goal.yml` fields: `current_mark`, `target_time`, `target_date`, `limiting_capacities`. `unknown` stays `unknown`.

## Teams

Migration 023. The cookie is required. `RIO_FEATURE_TEAMS` has to be on. When `RIO_FEATURE_TEAMS_USERS` is set, the account has to be on that list. A closed gate is `404` `{"detail": "Not Found"}`. Every response sends `Cache-Control: no-store`. Calls use the user token. `profiles.role` is read in `api/identity.py`. `POST /admin/role` sets `coach`. Signup leaves `athlete`. Admin membership is `GET /admin/membership` and is not a write.

`consent_version` on join is `teams/v1`. Share scopes are `plan`, `results`, and `health`. Plan and results start on. Health starts off. Plan stays on while the athlete is an active member.

| Result | Status | Reason |
| --- | --- | --- |
| Expired code | `410` | `team_join_expired` |
| Wrong code | `400` | `team_join_rejected` |
| 6th attempt in an hour | `429` | `team_join_limited` |
| `adult` is not true | `422` | `team_adult_required` |
| Already an active member | `409` | `team_already_member` |
| `plan: false` | `422` | `team_plan_required` |

`adult` false, a bad consent version, and `plan: false` write nothing. A wrong or expired code writes a join attempt and no membership. Each share toggle that changes writes one `team_share_set` row.

### `POST /teams`

Coach. Body: `{"adult": true}`. `200` `{"team_id": "", "reason_code": "team_created"}`. An athlete is `403`.

### `POST /teams/{team_id}/invites`

Coach of that team. `200` `{"team_id": "", "code": "", "expires_at": "", "reason_code": "team_invite_issued"}`. `code` is eight letters or digits. It is not stored.

### `POST /teams/join`

Body: `{"code": "", "adult": true, "consent_version": "teams/v1", "share": {"plan": true, "results": true, "health": false}}`. `share` may be omitted. `200` `{"team_id": "", "status": "active", "share": {}, "reason_code": "team_member_joined"}`.

### `GET /teams/mine`

`200` `{"teams": [], "membership": null, "reason_code": "teams_mine"}`. A coach team lists active members with `athlete_id`, `display_name`, `status`, and `share`. `membership` is this athlete's active link: `team_id`, `status`, `share`, `coach_id`.

### `PATCH /teams/mine/share`

Body is any of `plan`, `results`, and `health` as booleans. `200` returns `team_id`, `share`, and `reason_code` `team_share_set`. An unchanged share returns `team_share_unchanged` and writes no consent row.

### `POST /teams/mine/leave`

`200` `{"team_id": "", "status": "left", "reason_code": "team_member_left"}`.

### `POST /teams/{team_id}/athletes/{athlete_id}/remove`

Coach of that team. `200` `{"team_id": "", "athlete_id": "", "status": "removed", "reason_code": "team_member_removed"}`. The plan is not deleted.

### `DELETE /teams/{team_id}/athletes/{athlete_id}`

The same removal as the POST above.

### `GET /teams/{team_id}/roster`

Coach of that team. `200` `team_id`, `strava_note`, `reason_code` `coach_roster`, `reason_codes`, and `athletes`. `strava_note` is "Strava runs stay on the athlete's account." Each athlete is `athlete_id`, `display_name`, `mark`, `flags` (`missed_hard`, `no_runs_7d`), and `share`. Sort is flagged first, then `not_hitting`, then display name. An athlete is `403`. A closed flag is `404`.

### `GET /teams/{team_id}/athletes/{athlete_id}`

Coach of that team, and the athlete is an active member. `200` adds `reps` (target, actual, rules `mark`, grade `reason_code`), `week_marks`, `runs` (hand-logged, `activity_manual_run`), `sessions` when plan is shared, and `health` only when health is shared. Health is `heart_rate`, `injury_areas`, `injury_completions`, and `sore_spots`. A removed athlete is `404`.

Reps use the same 3 percent band as `judge`. The 3.0 percent line is `on_track`. 3.1 percent slow or short is `not_hitting`. 3.1 percent fast or long is `smashing`. A Strava activity id, name, distance, pace, heart rate, lap, or polyline is left out. When one was left out, `reason_codes` includes `activity_strava_excluded`. A body or response with `score`, `probability`, or `readiness` is rejected. `reject_score` stays that check.

Exercises and events use migrations 024 and 034. The exercise id has to be on the frozen menu. The athlete needs a stored plan, and the row keeps that plan's `ontology_version`. A body with `score`, `probability`, or `readiness` is `400` and writes nothing. Each write adds one `coach_edit_log` row with `before_row` and `after_row`. A coach cannot complete an exercise.

A main race is `pending` until the athlete accepts. While it is pending, the stored goal date and the taper session dates stay. Decline leaves that goal. Accept moves the goal date, the taper dates, and the race date by the same number of days. It does not rebuild the season and it does not write a mark. A smaller race (`kind` `race`, `main` false) or a calendar event (`kind` `event`) is `placed` immediately and writes one `coach_athlete_notified` notice.

### `POST /teams/{team_id}/exercises`

Coach. Body: `placed_on`, `exercise_id`, and optional `athlete_id`. Omit `athlete_id`, or send null, to place it for every active member. `200` `{"exercises": [], "reason_code": "coach_exercise_placed"}`. An exercise that is not on the menu is `422` `coach_template_refused`. No plan is `422` `coach_plan_required`.

### `PATCH /teams/{team_id}/exercises/{assignment_id}`

Coach. Body is `placed_on`, `exercise_id`, or both. `200` `{"exercise": {}, "reason_code": "coach_exercise_updated"}`.

### `DELETE /teams/{team_id}/exercises/{assignment_id}`

Coach. `200` `{"id": "", "reason_code": "coach_exercise_removed"}`.

### `POST /teams/mine/exercises/{assignment_id}/complete`

The athlete who owns the exercise. `200` `{"id": "", "assignment_id": "", "reason_code": "coach_exercise_logged"}`. A coach is `403` `coach_cannot_complete` and writes nothing. There is no coach complete route.

### `POST /teams/{team_id}/events`

Coach. Body: `athlete_id`, `event_on`, `kind` (`race` or `event`), `name`, and optional `main`. `200` `{"event": {}, "reason_code": ""}`. A main race uses `coach_main_race_proposed` and `status` `pending`. Anything else uses `coach_event_placed`, `status` `placed`, and `notified` true. A second pending main race is `409` `coach_main_race_pending`.

### `PATCH /teams/{team_id}/events/{event_id}`

Coach. Body is `event_on`, `name`, or both. `200` `{"event": {}, "reason_code": "coach_event_updated"}`. Patching a pending main race does not move the taper.

### `DELETE /teams/{team_id}/events/{event_id}`

Coach. `200` `{"id": "", "status": "cancelled", "reason_code": "coach_event_cancelled"}`. Cancelling a pending main race leaves the goal. An accepted main race is `409` `coach_main_race_closed`.

### `POST /teams/mine/events/{event_id}/accept`

The athlete. `200` `{"id": "", "status": "accepted", "reason_code": "coach_main_race_accepted", "goal_date": ""}`. `goal_date` is the stored goal after the move.

### `POST /teams/mine/events/{event_id}/decline`

The athlete. `200` `{"id": "", "status": "declined", "reason_code": "coach_main_race_declined", "goal_date": ""}`. `goal_date` is the goal that was already stored.

### `GET /teams/{team_id}/athletes/{athlete_id}/days/{date}/allowed-workouts`

Coach of that team. `date` is `YYYY-MM-DD`. `200` returns `date`, `phase`, `workouts` (template ids prescribe allows for that phase and weekday), `reason_code` `workout_allowed`, `reason_codes`, and `ontology_version`. Preferences are not applied. An athlete is `403`. A closed flag is `404`.

### `POST /teams/{team_id}/athletes/{athlete_id}/days/{date}/session`

Coach. Body is `template_id`. `200` `{"date": "", "template_id": "", "locked": true, "reason_code": "coach_session_locked", "target_outcome": "", "ontology_version": "", "paces": {}}`. Rio writes the hit line and the paces. A pace the coach sends is ignored. The mark is not written. A template that is not on that day's allowed list is `422` `workout_not_allowed` and the session stays. A watchless Done, or a time or distance the athlete saved on that template, is `409` `day_done`. A miss and a Strava row are not a done day. An athlete is `403`. A body with `score`, `probability`, or `readiness` is `400` and writes nothing.

### `DELETE /teams/{team_id}/athletes/{athlete_id}/days/{date}/session`

Coach. `200` `{"date": "", "template_id": "", "locked": false, "reason_code": "coach_session_unlocked", "target_outcome": "", "ontology_version": ""}`. The template and the hit line are the session rio had before the lock. The mark stays. An athlete is `403`.

## Support sessions

Migration 027. The signed-in athlete only. A missing table reads as an empty list. A save while the table is missing is `503`. The web form is `web/components/SupportLog.tsx`. It posts one part at a time, with one result line per exercise.

`result` on the response is the per-exercise log. The stored jsonb also carries `reason_code` `pace_support_domain` and `ontology_version` `rio/v0.3`. Those two fields are on the response as well. A body that carries `score`, `probability`, `readiness`, or `readiness_score` is `400`. The log does not move the pace anchor and does not call a model.

### `GET /support`

Optional `day` as `YYYY-MM-DD`. `200`:

```json
{"today": "2026-12-04", "sessions": []}
```

Each session is `day`, `part`, `items` (`[{"id": "gm-clamshell"}]`), `result` (one object per exercise), `reason_code`, `ontology_version`, and `created_at`. An exercise log has `id`, `sets`, `load`, and either `reps` or `seconds`. A bad `day` is `400`.

### `POST /support`

Body:

```json
{
  "part": "strength",
  "day": "2026-12-04",
  "items": [{"id": "gm-clamshell"}, {"id": "ac-iso"}],
  "result": [
    {"id": "gm-clamshell", "sets": 3, "reps": 12, "load": 0},
    {"id": "ac-iso", "sets": 3, "seconds": 30, "load": 12.5}
  ]
}
```

`day` may be omitted. The omitted day is today in the Settings time zone. `200` is the same shape as `GET /support` with no day filter. The same day and part replaces the log and keeps `created_at`. `400` when the part or an exercise id is not a lowercase id, when an exercise lacks sets or load, or when reps and seconds are both present or both missing. The item ids and the result ids are the same list, in the same order, with no duplicate.

## Explain spend

`RIO_EXPLAIN_SPEND_PATH` still selects the JSON file. Tests set it. Leave it unset in production.

When it is unset and the service role is configured, reserve and settle call `public.explain_spend` (migration 011). One row, id `global`. The cap stays `SPEND_CAP_MICRO_USD` in `engines/explain.py` and is passed into the function. A missing table or function uses the JSON file for that call, so Streamlit keeps working before the SQL runs. After it runs, Streamlit and this API share the row and do not also add to the file.

If the file already has a balance, the first shared reserve copies that balance up with `adopt_explain_spend` when the row is still lower. It does not add the file on top of a higher row.

## Left before step 3

The Next.js app can be built against the routes above. These are still not API routes:

- About, Creators, photos, and the startup splash. They are static. The hero order is `GET /admin/hero`. The splash itself is not.
- The Streamlit Google button stays hidden. The Next button is off until `NEXT_PUBLIC_GOOGLE_AUTH_ENABLED` is `true`. The API routes are above. The Streamlit "check your email" screen stays hidden.
- Confirm-before-adapt stays on the client for a logged result and a timed Done. `confirm_adapt` is a setting. The API grades that save. `POST /seasons/current/marks` is not registered.
- Workout and digest jobs still live in this process. A restart loses a job that had not finished. A saved note remains on the season.

Jay runs `supabase/migrations/010_strava_oauth.sql` in the SQL editor before a hosted Strava connect. It is safe to run again. Row level security is on, and only the service role is granted the table. The index is `strava_oauth_pkey` on `user_id` and `strava_oauth_expires_at` on `expires_at`. The trigger is `strava_oauth_touch_updated_at`. Migrations 005 through 009 are already applied. The Streamlit callback does not use this table.

Jay runs `supabase/migrations/011_explain_spend.sql` when this API and Streamlit should share one spend counter. It does not have to run before the merge. Until it has been run, both keep the JSON file. It is safe to run again. Row level security is on, and only the service role is granted the table and `reserve_explain_spend`, `settle_explain_spend`, and `adopt_explain_spend`. The primary key index is `explain_spend_pkey` on `id`. The trigger is `explain_spend_touch_updated_at`. There is no index beyond the primary key. The Streamlit app does not need a code change for the file to keep working before that SQL, or for the row to be used after it.
