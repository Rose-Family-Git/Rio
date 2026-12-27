# RIO architecture

This is the code as it stands. RIO is a local running-intelligence layer for one 800 m season. Rules choose workouts and labels. A model is allowed only to rephrase a paragraph that the rules already wrote. The app does not compute a goal probability or a readiness score. A season plan that contains either field is rejected.

Activity sources follow the impact note below. A rio-owned manual run counts. Intervals.icu is the hub behind a flag. RIO no longer connects to Strava. Nothing derived from Strava counts. The product is the season, the menu, and the labels.

## Activity sources (impact note)

This section is the contract for the activity-source code PRs. It is not a description of the running app. This change adds no client, no table, no flag check, and no branch in `apply_activity_marks`. The pathways below still describe the code as it runs. `services/activity_pull.py` still restores stored Strava rows. `api/strava_flow.py` still calls `apply_activity_marks` after a successful Strava sync. That call leaves an unconfirmed Strava row unmarked. A rio record, or a row the runner confirmed, can still set the mark, and that calls `auto_adapt` on a matched quality day. `adapters/` still has no activity client. The two JSON files in `tests/fixtures/intervals/` are still synthetic local files.

A number counts in a mark, a completion, a recap, a chart, or a total only when it is a rio record or a row the runner confirmed (Q3, strict). A rio record is a value rio stored because the runner entered it. That already includes a typed session result (`judge()`), a watchless Done (`ui/no_watch.py`), and a week mark from the week buttons. E6 adds the rio-owned manual run: the runner logs the run in rio, with the calendar date, distance in meters, elapsed time in seconds, and optional rep times on a quality day. Optional heart rate counts only when the runner typed it. The row's source is `rio`. It carries reason code `activity_manual_run`. It can match a planned day and supply that day's WORK meters, rep times, and completion. A quality day's rep times still go through `judge()`. The manual-run table is reserved for migration 021. This note adds no migration.

Intervals.icu is the activity hub when the server flag `RIO_FEATURE_INTERVALS` is on. The flag defaults off. Off means rio does not call Intervals.icu and does not accept its webhook. On means rio can read that athlete's activities from Intervals.icu and can write a rio-owned manual run to that athlete's Intervals account. The hub copy of a manual run is the same rio record. An activity that arrives from the hub is stored and waits. It counts after the runner confirms it, with reason code `activity_runner_confirmed`. Reason code `activity_intervals_hub` records that Intervals.icu moved the row while the flag was on. That code does not by itself make the row count. Reason code `activity_intervals_flag_off` records that the flag was off, so rio left Intervals.icu alone. The client id, client secret, webhook secret, and redirect URI are `RIO_INTERVALS_CLIENT_ID`, `RIO_INTERVALS_CLIENT_SECRET`, `RIO_INTERVALS_WEBHOOK_SECRET`, and `RIO_INTERVALS_REDIRECT_URI`. They are server env vars. The code PR that adds the client puts empty names in `.env.example`. This note does not. Athlete tokens are sealed with `RIO_INTERVALS_TOKEN_KEY` before they are stored. The tables are migration 043 (`intervals_oauth`, `connections`, `intervals_activities`), service role only. That file replaces the reserved name 026. `025` and `026` stay unused. This note adds no client.

Strava stays. Connect, `strava_tokens`, `strava_oauth`, and `strava_activities` stay, and so does a ride stored from Strava on `bike_sessions`. Strava is demoted: it is not the hub, and a Strava sync does not apply a mark. A stored Strava row can be shown so the runner can confirm it. Confirmation writes a rio record, and later reads use that record. Distance, time, pace, heart rate, laps, streams, and zone seconds that are still derived from Strava stay out of marks, completions, recaps, charts, and totals (F6). That includes WORK meters, the weekly volume line, heart-rate dots, recap volume, a completion filled from a Strava match, a mark from `apply_activity_marks`, and the minutes, distance, heart rate, and zone seconds on a bike row a Strava ride filled. The same exclusion holds when Intervals.icu forwarded a value that is still a Strava derivation. Reason code `activity_strava_excluded` names each time one of those surfaces leaves a Strava-derived number out. The follow-on work is TB-10, TB-39, NF-07, NF-23, NF-24, and NF-26. This note does not change those screens.

Roadmap, F6a. No total, count, average, trend, zone breakdown, or learned value comes from a Strava activity or stream. The Strava run list stays for the owner. A rio record still counts. Disconnecting Strava changes no number except that list. The weekly volume line, the heart-rate chart, the recap distance, the week summary, the progress meters, the bike week totals, the zone breakdown, and a pace learned from a stream leave a Strava-derived number out. The response that left one out carries `activity_strava_excluded`.

Each of those rules emits the reason code named above. A manual run and a confirmation store the plan's current `ontology_version`. This note changes no template, constraint, or weight, so it does not bump that version. It does not call a model. It does not write `score`, `probability`, or `readiness`. `reject_score` stays. Marks stay `on_track`, `not_hitting`, and `smashing` from `judge()`, the watchless buttons, and the week buttons.

Migration 043 stores the Intervals oauth nonce, connection, and activities for the service role. `025` and `026` stay unused. The later files are idempotent, turn on row level security, and revoke anon. They do not use the 004 gap. This note adds no SQL.

## Coach mode impact note

This section is the contract for the coach-mode code PRs. It is not a description of the running app. This change adds no route, no table, no flag check, and no branch in `adapt()`. The pathways below still describe the code as it runs. `profiles.role` may already be `athlete`, `coach`, or `admin`, and migration 002 keeps a signed-in user from changing that column. Nothing in the API treats `coach` as a caller with another athlete's plan.

Coach mode is adults only. A team link exists only when the coach and the athlete are both 18 or older, and both accounts have that confirmation stored. The terms describe the product as 13 and up. An athlete who is not on a team follows those terms. The app does not collect a birth date today. The age confirmation lands with the team tables. Those tables are reserved for migrations 023 and 024. This note adds no migration.

The pilot flag is the rollout control. Coach routes and coach screens exist only when `RIO_FEATURE_TEAMS` is on, `NEXT_PUBLIC_RIO_TEAMS_ENABLED` is on, and, if `RIO_FEATURE_TEAMS_USERS` is set, the account is on that list. The list is the server allowlist for the first coach and one or two adult athletes. With any of those gates closed, a coach path is missing: the same response as an unknown path, and no coach fields on an athlete payload. Layout C is the decided coach screen (D3). This note does not draw it.

Chase sets `profiles.role` to `coach` from Admin, with the service role (D4). Signup leaves the role `athlete`. That screen can set the role to `coach` or return it to `athlete`, and it can list membership. It cannot edit a membership. `RIO_ADMIN_EMAIL` stays a separate gate from the coach role.

The coach read set, for a linked athlete, is the display name, the team link, the plan sessions (date, weekday, template id, reason codes, target outcome, `ontology_version`), a result the athlete typed (the numbers and the rules mark on that day), a week mark that came from those typed results or from the week buttons, the exercises, races, events, and workouts this coach wrote, and a pending main-race proposal with its accept state.

The coach write set is four operations:

1. Place a prescribed exercise on a day, taken from the frozen menu, with a reason code and the plan's `ontology_version`.
2. Place a race or an event. A change to the main race is stored as a proposal. The plan keeps the current main race until the athlete accepts (D7/D8). Any other race or event is written when the coach places it.
3. Place a coach-picked workout. The template id has to already be on the menu.
4. Remove the athlete from the team (D5). That drops the link. The account, the plan, and the Strava rows stay.

A coach payload omits health rows while the health toggles are off, which is the default (D2): `heart_rate`, `injury_areas`, `injury_completions`, and `sore_spots`. A later change can turn one toggle on. This note leaves them off.

Marks stay rules. `judge()` and the week buttons still choose `on_track`, `not_hitting`, or `smashing`. A coach exercise, a coach-picked workout, and a coach-placed race do not change a mark (D9). The coach path does not call a model. A coach body or response that carries `score`, `probability`, or `readiness` is rejected. `reject_score` remains the check that already does that. Classification stays if-then rules and still stores `ontology_version`. This note changes no template, constraint, or weight, so it does not bump the ontology version. A later PR that does change one of those bumps the version.

`adapt()` already keeps the judged week and every earlier week as written, then rebuilds the weeks after it. Coach mode adds a day check inside those rebuilt weeks. The day stays as written when it is locked, when it is a race day, or when it has a typed result. A locked day is a session whose reason codes include `coach_session_locked`. A race day is `rr_800_r0_x1`, or a race or event the coach placed. A race-readiness workout that is not the race stays eligible for a rebuild. A typed result is a time or a distance the athlete entered and saved on that day. A Strava import is not a typed result, including an import that filled the session boxes. An unconfirmed fill is that import. A watchless Done is not a typed result. A week mark is not a typed result. The skip is a rule, so the day it leaves in place carries `adapt_locked_day`, `adapt_race_day`, or `adapt_typed_result`. When a day is both locked and a race day, the race day stays and the reason is `adapt_race_day`. The 10 percent rule still applies to the days that do change. The caller's plan is still copied, not edited.

No Strava row reaches a coach (D1 option a). The rows are `strava_tokens`, `strava_oauth`, `strava_activities`, and `run_hr_streams`, plus `bike_sessions.strava_id` and the minutes, distance, heart rate, and zone seconds on a bike row that a Strava ride filled. The same ban covers the activity id, name, sport, start, distance, times, pace, heart rate, laps, streams, and GPS, and any completion, recap, chart, or total built from a Strava row. A row the athlete confirmed is still a Strava row on a coach view. The athlete's own screens are unchanged by this note. An unconfirmed Strava import does not apply a mark. A logged result, or reps the runner confirmed, still can. `docs/strava-terms.md` records which Strava agreement points were checked and which are unsettled. The product rule does not depend on the unsettled ones.

## Load caps and support training (impact note)

`docs/load-caps.md` is the contract for taper volume (LF1), the 10% cap on total weekly distance (MB7), the separate hard-session cap (MB9), hold placement (MB4), the weekly strength set (E3), block spacing (MB5), and injury levels that change only after a check-in (MB6). LF1 taper placement is in the season engine. The distance cap sums every planned work meter. Week 1 uses the current weekly kilometers from Start when that input is stored. `sequence()` and a rewritten `adapt()` store `ontology_version: rio/v0.3`. The hard-session distance cap is in the season engine: hard meters rise by at most about 20 percent, or by 400 m from a low week, and that rise does not break the 10 percent total. A cut emits `hard_session_cap`. The Saturday hold is still ahead of the code. Injury levels change only after a check-in. `level_index` returns the stored level. A check-in on `POST /injury/areas/{area_id}/check-in` raises it by one step after 14 days. Until that check-in, a due read emits `injury_level_waiting`. `_pack` still stores an empty hold set.

The taper volumes, the two caps, the Saturday hold, the general-prevention strength set, the block days, and the check-in gate are written out in that file. Each rule there names its reason code. The season engine places the LF1 taper: easy days and a short weekend run stay, and volume is cut by about 42% then 60%. They do not store a score, a probability, or a readiness value.

## Pace contract (impact note)

The pace contract is ontology `rio/v0.3`. The numbers are in `rio/v0.3/pace.yml`, explained in `docs/pace-bands.md`. `engines/pace_config.py` loads that file. A ledger entry stores the version on the classification: `v0.1`, or `rio/v0.3` when the classification names it. An entry already stored as `v0.1` stays `v0.1`. Season rows from `sequence()` and a rewritten `adapt()` store `rio/v0.3`. `engines/pace.py` sets rep targets from today's 800 in `engines/progress.py` and still caps a log correction at the weekly log share in the pace file. `race_splits` applies `RACE_SPLIT_SHARE` (0.229, 0.483, 0.742) at 200 m, 400 m, and 600 m. A smaller race with no goal uses today's 800. The free page `/tools/800` prints that line for each whole-second 800 from 1:30.0 through 4:10.0, and labels the 400 and the 600 as a rough range one second either side of the split (`tool_800_rough_range`). The page is static, works signed out, and sends nothing to the server. `ui/race_gap.py` compares four typed cumulative splits with those clocks. A gap within 3% is on track. The family is the band that 200 m ran. A Strava lap is not a split. A race day in `engines/warmup.py` is the 45, 30, 20, 12, and 5 minute warm-up and the cool-down (`race_warmup_blocks`). Short race-pace reps reach the goal before phase 7. Anaerobic 600 stays on today's 800. Speed and max velocity stay on the goal from the first day. `scheduled_seconds` is the older calendar line. The ceiling, the hold, and the anchor window are in that file. `engines/progress.py` reads those three from the same file. It implements plan weeks, today's 800 from the start point to the goal at the start of phase 7, the anchor, the ceiling, the flat hold, no decay, and a reset on a new proven 800. It stores `ontology_version: rio/v0.3`. Race re-anchoring stays off. A committed 800 can move the anchor by at most 1% in a week. Band labels are not applied to prescription yet.

The anchor is the fastest rio-owned 800 in eight weeks (56 days, counting the day itself). A rio-owned 800 is a time rio recorded for 800 m, or an 800 m row the runner confirmed. A time derived from Strava does not count. When the window has no qualifying 800, the anchor is the Profile mark, the current 800 time on Profile. The bands multiply that anchor. They do not multiply the goal time.

The pace in use gets faster by at most 0.5 percent across any seven days (`0.005`). After it changes, it holds that same time for 21 days. The weekly step waits out the hold.

The aerobic-power line and the threshold line are `intercept − per_second × s` in `rio/v0.3/pace.yml`, where `s` is the 800 time in seconds. Aerobic power is faster than threshold for every whole second from 90 through 250. Easy has one cutoff, `1.55`, at every `s`. A race-rep target is never faster than `0.90` times the anchor. Max velocity and speed use the short-rep goal-pace table: the goal 800 times the family multiplier, from the first day. The other family fractions stay the shared band targets. Steady is band MB1: strictly slower than the threshold line and strictly faster than `1.55`. Support sessions are the PA8 support domain. They do not move the anchor, spend the ceiling, or start the hold. A logged support session is `public.support_sessions` (migration 027). `GET /support` and `POST /support` store the day, the part, the exercise ids, and a result with sets, reps or seconds, and load for each exercise. The reason code is `pace_support_domain`. The result stores `ontology_version` `rio/v0.3`. A missing table reads as empty. The log does not call a model. The runner enters it in `web/components/SupportLog.tsx`, one line per exercise, on the stretch routine, the core circuit, and the injury block. A dynamic sore-spot move is logged with the warm-up, and a hold is logged after the run. The exercise names stay in `web/lib/stretch-content.ts`, `web/lib/core-content.ts`, and `web/lib/injury-content.ts`. `engines/support_rules.py` classifies one logged session into a support family and returns that session's ACSM rest or Behm stretch constants from `rio/v0.3/support.yml`. A hold sets the isometric tag. The ledger stores the family and the tag. The entry is not a capacity deposit. A week, a frequency, and a second session are refused.

Each of those rules emits the reason code named in `docs/pace-bands.md`. The rows this contract writes store `ontology_version: rio/v0.3`. They do not store a score, a probability, or a readiness value.

## Reviews and usernames (impact note)

This section is the contract for the reviews and usernames code PRs. It is not a description of the running app. This change adds no route, no table, no flag check, and no word list. The pathways below still describe the code as it runs. `profiles.display_name` stays the private name Settings already saves. `normalizeName` accepts that name trimmed, from 1 to 40 characters. A username is a separate public handle.

`REVIEWS_ENABLED` defaults on. Unset in the server environment means on. `0`, `false`, or `off` turns it off. It is a kill switch. With it off, review reads and review writes are closed, and the stored rows stay. Username reads and writes stay available. `REVIEWS_HOLD_MEDICAL` defaults off. Unset means off. `1`, `true`, or `on` turns it on. The lawyer review gates nothing in this feature. Both flags ship on the defaults above. The optional lawyer-notes place is `docs/lawyer-notes.md`, an empty template. The app does not read it, and it does not change either flag.

Reviews use no captcha (D-RV5). The form loads no captcha script, and the API reads no captcha token. A captcha key on the body is an unknown key. Unknown keys are dropped and are not stored.

`REVIEWS_FORM_SECRET` and `REVIEWS_REVALIDATE_SECRET` are server environment variables. The empty names are in `.env.example`. The values stay out of git. The form secret signs the token `GET /reviews/me` returns and a signed-in review write sends back. The revalidate secret authorizes a cache drop of the public page after a stored review changes or a public username changes. The browser does not receive either secret. A review write while the form secret is unset stores nothing. The reply is `Reviews can't be posted right now. Please try again later.` and the server logs that `REVIEWS_FORM_SECRET` is unset. `POST /reviews/revalidate` on the Next app checks this secret and drops a cached render of `/reviews`. The public list itself is not cached, so the next request is the rows still stored. `POST /revalidate-reviews` checks the same secret in the `x-revalidate-secret` header and drops the cached landing section. That section sits below the first screen and renders only when 5 or more published reviews are stored. Fewer than 5 renders nothing. After a stored change, including a removal, the API calls that route when `RIO_FRONTEND_ORIGIN` is set. The secret is the header value, not part of the URL, and it is not logged. The browser does not receive it.

### Public usernames

One username per account, stored in Supabase. Migration 028 is reserved for that table. This note adds no SQL. The row is `user_id` referencing `profiles(id)` with `on delete cascade`, plus the username text. `user_id` is the primary key. A unique index on `lower(username)` keeps one handle for the whole site. Row level security is on. The signed-in role can read and write only its own row. `anon` has no grant. The public page reads through the service role.

The athlete sets the username while signed in. Email sign-up and Google sign-up both end with that handle: the create-account form asks for it last, and a Google account created in that sign-in is sent to pick one before the rest of the app. An account that already existed, and has no handle yet, picks one the first time Settings is opened. Review Rio uses the same form when that page exists. The save works while `REVIEWS_ENABLED` is off. The save replaces the account's row. The previous handle is not kept as history. The format rule trims, lowercases, and accepts 1 to 40 characters of letters and digits, including at least one letter. Forty characters is the same bound `normalizeName` already uses for the private name.

A different handle is refused until 30 days after `updated_at`. The first save is not a change. Saving the same handle does not move `updated_at` and returns `username_set`. The refusal code is `username_cooldown`. Home greets with the preferred nickname, then the username. The account name (`profiles.display_name`, including a name from Google) is not the greeting and is not shown on the sign-up finish screen.

Three word lists are rules on that save: the username list, the reserved-athlete list, and the abuse list. The source PDFs contain no word list, so this note writes none. REV-02 adds the lists as drafted. A list with no entries matches nothing. An abuse-list match on the handle returns `abuse_refused`.

A public review shows the account's current username. The private display name, the email, and the account id stay off that page.

### Review data and retention

One review per account, stored in Supabase. `supabase/migrations/029_reviews.sql` is that table. The row is `id`, a unique `user_id` referencing `profiles(id)`, `body`, `reason_code`, `kept`, and `created_at`. `kept` defaults false. Account delete removes a review that is not kept. A kept review stays, and that delete sets `user_id` null and clears `pr_text` and `pr_label` (RV9), so the row has no account and no self-reported 800. Settings asks with Keep my review. The box starts unchecked. `body` is trimmed text. SQL checks `char_length` from 1 to 500. `supabase/migrations/030_review_pr.sql` adds `pr_text` and `pr_label`. `pr_text` is the clock the runner wrote. `pr_label` is `self-reported`. A blank clock stores neither column. The LF4 parser in `engines/time_parse.py` reads that clock, and the pace file's 90–250 second range refuses the rest. That time is not a pace mark and it does not change the Profile mark. The row holds the account id, the text, the reason code, the kept flag, the time, and that self-reported 800. Email, display name, Strava fields, the plan, heart rate, the form token, and any captcha payload stay off the row. The log stores a reason code and no body. A reply stores its own text. The label on that reply is `Reply from the owner`, and it is not a column.

A stored `reason_code` is `published`, `held_medical`, or a hold reason from `REASONS` in `ui/reviews.py` (`link`, `personal`, `abuse`, `confidential`, `fake`, `medical`). `published` is on the public page. Every other stored code stays in the table and stays off the public page. The public read joins the current username and returns that username, the body, `created_at`, the self-reported 800 (`pr`, `pr_label`), `stars`, `founder`, and `reply`. `founder` is true when that account is the founder (`RIO_ADMIN_EMAIL`). `reply` is null until an owner reply is stored, and then it is `body` plus `label` (`Reply from the owner`). A reply whose text has a link is left off the page. The service role runs the read. The query keeps rows whose `reason_code` is `published` and whose account has a username. A null `user_id` has no username, so a kept review is off that page. `anon` has no grant. `authenticated` has no grant. Another athlete has no table read. The service role is the only role granted the reviews tables. A report count is not a column and is not an input to that query.

A published or held review stays until the athlete deletes that review. Deleting the account removes it when `kept` is false. A kept review stays, with `user_id` null. Turning `REVIEWS_ENABLED` off keeps the rows and closes the public page and the form. A refused write stores nothing, including the body. The reviews table is the only copy of that body. The plan, the explain log, SQLite, and fixtures do not receive the text. The row lives here until a delete removes it.

The medical rule runs only while `REVIEWS_HOLD_MEDICAL` is on. A match then stores `held_medical`. With the switch off, a review that meets the other rules stores `published`. The medical match list is not in this note.

### One reason-code list

Username saves and review saves share one closed list. A write returns exactly one code, the first rule that matches. A code outside this list is a bug in the handler.

| Code | Rule |
| --- | --- |
| `username_invalid` | The format rule failed. Nothing is stored. |
| `username_reserved` | The reserved-athlete list matched. Nothing is stored. |
| `username_refused` | The username list matched. Nothing is stored. |
| `username_taken` | Another account holds that handle. Nothing is stored. |
| `username_cooldown` | This account changed the handle less than 30 days ago. Nothing is stored. |
| `username_set` | The username row is saved. |
| `reviews_disabled` | `REVIEWS_ENABLED` is off. Nothing is stored. |
| `form_refused` | The form token is missing or bad, or the form secret is unset. Nothing is stored. |
| `hidden_refused` | The hidden field `rio_hp_field` (or the old `website` key) was filled. Nothing is stored. |
| `fill_refused` | The post arrived less than 4 seconds after the form token was issued. Nothing is stored. |
| `email_unconfirmed` | The account email is not confirmed. Nothing is stored. |
| `not_used_rio` | The account has no stored season and no logged result. Nothing is stored. |
| `username_required` | A review write, and the account has no username. Nothing is stored. |
| `text_invalid` | The review text is empty or longer than 500 characters. Nothing is stored. |
| `link_refused` | The review text has a link. Nothing is stored. |
| `email_refused` | The review text has an email address. Nothing is stored. |
| `phone_refused` | The review text has a phone number. Nothing is stored. |
| `abuse_refused` | The abuse list matched the handle or the review body. Nothing is stored. |
| `pr_refused` | The LF4 parser refused the 800. Nothing is stored. The time is not a mark. |
| `limit_refused` | This account already has a review row. Nothing is stored. |
| `review_missing` | An edit or a delete, and this account has no review. Nothing is stored. |
| `confirm_required` | A delete or an admin queue action, and `confirm` is not true. Nothing is stored. |
| `held_medical` | The medical switch is on and the medical rule matched. The row is stored and is not public. |
| `held_burst` | The digest job held this review because the account is in a burst of new accounts. The row is stored and is not public. A published review from an older account stays `published`. The log stores this code and no body. |
| `published` | The row is stored and is public. The 800 on it is labeled `self-reported`. |
| `review_published` | An admin published a held review. The stored code becomes `published`. The log stores this code and no body. |
| `review_deleted` | This account's review row was removed. The log stores this code and no body. |
| `reason_refused` | A hold, a report, or a removal named a code outside `REASONS`. Nothing is stored. |
| `report_noted` | A signed-in account reported a review. The review row stays as it was. |
| `report_duplicate` | This account already reported that review. Nothing is stored. |
| `hold_refused` | A medical hold while `REVIEWS_HOLD_MEDICAL` is off. The row stays as it was. |
| `prompt_ask` | The prompt card may ask. The occasion is a finished block, season end, or the standing link. |
| `prompt_week_one` | Plan week 1. The card does not ask, including from the standing link. |
| `prompt_recent` | This account was asked fewer than 30 days ago. The card does not ask. |
| `prompt_opted_out` | Don't ask again is on. The card does not ask. |
| `prompt_no_occasion` | There is no finished block, the season has not ended, and this request is not the standing link. The card does not ask. |
| `prompt_shown` | The card was recorded. The 30-day wait starts. A second record on the same day does not move the date. |
| `prompt_action_refused` | The prompt action was not `shown` or `opt_out`. Nothing is stored. |
| `prompt_skew` | The admin source panel. Counts only. A source with fewer than 30 starred reviews has no distribution. |
| `reply_refused` | A reply on a review that is not published. Nothing is stored. The review stays as it was. |
| `reply_limit` | This review already has a reply. Nothing is stored. |
| `reply_stored` | The owner's reply is stored under that review. The log stores this code and no body. The label is `Reply from the owner`. |

Username save order is `username_invalid`, `username_reserved`, `username_refused`, `abuse_refused`, `username_taken`, `username_cooldown`, `username_set`.

Review save order is `reviews_disabled`, `form_refused`, `hidden_refused`, `fill_refused`, `email_unconfirmed`, `not_used_rio`, `username_required`, `review_missing` on an edit, `text_invalid`, `link_refused`, `email_refused`, `phone_refused`, `abuse_refused`, `pr_refused`, `limit_refused`, `held_medical`, `published`. An edit skips `limit_refused`. Delete order is `reviews_disabled`, `form_refused`, `hidden_refused`, `fill_refused`, `confirm_required`, `review_missing`, `review_deleted`. Reply order is `reviews_disabled`, `confirm_required`, `review_missing`, `reply_refused`, `text_invalid`, `link_refused`, `email_refused`, `phone_refused`, `abuse_refused`, `reply_limit`, `reply_stored`. A star count on the write does not change the reason code. The same text at 1 star or 5 stars takes the same code. A count from 1 to 5 is stored on the review for the admin source panel. It is not on the public page. A prompt source on the write is `block`, `season_end`, or `standing_link`. Any other value is not stored. An empty source on an edit leaves the stored source in place. The source does not change the reason code. The digest job sits outside this order. `evaluate` does not return `held_burst`.

### Holds, reports, and removals

`REASONS` in `ui/reviews.py` is the one list for a hold, a report, and a removal: `link`, `personal`, `abuse`, `confidential`, `fake`, `medical`. A code outside that tuple is `reason_refused` and writes nothing.

The hold rule reads the text and does not read the star count. `link` matches the link rule. `personal` matches an email address or a phone number. `abuse` matches the abuse list. `confidential` and `fake` are chosen reasons. The text rule does not infer them. `medical` matches only while `REVIEWS_HOLD_MEDICAL` is on. With the switch off, that text is `published`. A link, an email address, a phone number, or an abuse-list match on a write still stores nothing, under `link_refused`, `email_refused`, `phone_refused`, or `abuse_refused`.

`POST /reviews/{id}/report` is any signed-in account. The body is one code from `REASONS`. The row goes on `review_reports`. The review's `reason_code` stays. One report and many reports leave the same visibility. A second report from the same account is `report_duplicate` and adds no row. `report_noted` is the code when the row is stored.

`POST /reviews/{id}/hold` and `POST /reviews/{id}/remove` are the admin account (`RIO_ADMIN_EMAIL`). `confirm` must be true. A hold stores the reason on the review, or `held_medical` when the reason is `medical`, and writes one log line with the reason and no body. A medical hold while the switch is off is `hold_refused` and leaves the row. A removal deletes the row and writes one log line with the reason and no body. The log does not copy the review text. An admin removal also clears that account's `posts` counter, so the account can post again.

### Admin review queue

`GET /admin/reviews` lists reviews whose stored code is not `published`. A published review stays off this list. A report count is not read and does not add a row. Each item is the review id, the current username (empty when the account has none), the body, the self-reported 800, `pr_label`, the stored reason, `created_at`, and `days_left`. Email, the account id, and the private display name stay off the item. The read writes no log line.

`days_left` is a display count. The window is 14 days. The stored UTC day counts as day 0, so a review stored today has 14 days left. Each later UTC day subtracts one. The count does not go below 0. An unreadable time is 0. A future time stays at 14. The count does not publish or remove the row, does not write a log line, and is not a reason code.

`POST /admin/reviews/{id}/publish` and `POST /admin/reviews/{id}/remove` are the admin account. `confirm` must be true. Publish sets the stored code to `published`, writes one log line `review_published`, and drops the public cache. A row that is already `published` stays, and that call writes no log line. Remove takes one code from `REASONS`, deletes the row, and writes one log line with that code and no body. A code outside the list is `reason_refused` and writes nothing. The flag off is a missing path. Any other account is 403. A body with `score`, `probability`, or `readiness` is rejected and writes nothing.

### Owner replies and the founder chip

The founder is the account named by `RIO_ADMIN_EMAIL`. `POST /reviews/{id}/reply` is that account. Any other account is 403. `confirm` must be true. The reply goes on a published review. A review that is not published returns `reply_refused` and stores nothing. The review's `reason_code` stays as it was.

The reply text uses the review text rules: `text_invalid`, `link_refused`, `email_refused`, `phone_refused`, then `abuse_refused`. A link stores nothing. The reply is not held. A second reply on that review is `reply_limit` and stores nothing. `supabase/migrations/037_review_replies.sql` keeps one reply per review. The stored row is the review id, the author id, and the text. Email stays off the row. The label is not a column. The log stores `reply_stored` and no body. Deleting the review removes the reply.

The public page shows the reply under that review. The label is `Reply from the owner`. A stored reply whose text has a link is left off the page. The reply is text. The page does not turn it into a link.

`founder` is true on a published review whose account is the founder. The page shows the chip `Founder` on that review. Email and the account id stay off the public item. A star count on the reply is ignored.

### Hourly digest and burst breaker

`scripts/reviews_digest.py` is the digest job. `render.yaml` runs it at minute 0 of each hour. `review_digest_state` is the one global cursor (`id` is `global`). `last_review_id` and `last_created_at` are the newest held review included in the last message. `updated_at` is when that message was sent. A second run inside that hour sends nothing.

The job sends one message to `RIO_ADMIN_EMAIL`. Each held review since the cursor is a line in that message. The job does not mail the athlete, and it does not send a second message for the same held review. The message goes out when a held review is newer than the cursor, or a `held_burst` log line is newer than `updated_at`. An empty set sends nothing. `REVIEWS_ENABLED` off skips the job and leaves the stored rows as they are.

`BURST_N`, `BURST_WINDOW_MIN`, and `NEW_ACCOUNT_DAYS` are server environment variables. Unset uses 5, 60, and 7. A positive integer replaces that default. An account is new when its age is under `NEW_ACCOUNT_DAYS`. A burst is on when at least `BURST_N` new accounts have `profiles.created_at` inside the last `BURST_WINDOW_MIN` minutes. Each published review from one of those accounts is stored as `held_burst`. The log line is that code and no body. A published review from an account that is `NEW_ACCOUNT_DAYS` old or older stays `published`.

The message lists the username, the reason, the time, `days_left`, the self-reported 800 when one is stored, and the review text. Email, the account id, and the private display name stay off it. `RIO_REVIEWS_DIGEST_KEY` is the sending key. While it is empty the holds still run and the message waits. The key stays out of git. Auth mail stays on Supabase.

The job's outcome codes are `digest_sent`, `digest_quiet`, `digest_wait`, `digest_off`, `digest_unconfigured`, and `digest_unsent`. They are not stored on the review row. The job calls no model and does not write `score`, `probability`, or `readiness`.

### Weekly digest

`scripts/weekly_digest.py` builds one message per opted-in athlete. `RIO_WEEKLY_DIGEST` unset means the job sends nothing. `1`, `true`, or `on` allows a send. `RIO_WEEKLY_DIGEST_DAY` is the UTC weekday. Unset uses Sunday. `RIO_WEEKLY_DIGEST_KEY` is the sending key. While it is empty the message waits. The key stays out of git.

The job reads `profiles.weekly_email`. Only a true value is included. Each message uses that account's own plan, typed results, rio runs, and bike rows. Another athlete's rows are not added. A coach who is opted in gets their own week, not an athlete's week.

The lines are the week review for the latest open week: went well, to watch, and the easy-days line. A coach pick on a day in that week is one fact line. A race day in that week is one fact line. A Strava row does not change a line. The same inputs return the same message. The message does not carry a grade, a score, a probability, or a readiness value. `reject_score` stays.

The opt-out line uses the signed weekly email link (`RIO_WEEKLY_EMAIL_SECRET`). The template is `docs/email/weekly.html`. `supabase/migrations/042_weekly_digest_sends.sql` stores the account and the week key after a send, so a second run in that week does not send again. The cron snippet in `docs/email/weekly-cron.md` is not in `render.yaml`. Adding it does not send while the flag is unset.

The job calls no model.

These rules call no model. A review body or response that carries `score`, `probability`, or `readiness` is rejected. `reject_score` stays the check on the insight routes. This note changes no template, constraint, or weight, so the ontology version stays `v0.1`. A review row does not store `ontology_version`.

### Review prompt

`should_prompt` asks after a finished block, at season end, or from the standing link. The order is `reviews_disabled`, `prompt_opted_out`, `prompt_week_one`, `prompt_recent`, `prompt_no_occasion`, `prompt_ask`. Week 1 never asks, including from the standing link. A prompt recorded fewer than 30 days ago does not ask again. The day it was recorded is inside that window on a later read. Don't ask again sets `review_prompt_state.dismissed_at` and the card stays away. `shown` records `prompted_at` and the occasion. A second `shown` on that same day returns `prompt_shown` and does not move the date.

The occasion comes from the plan's start date and goal date, and from whether this request is the standing link. A block is finished when today is in a phase after one that has already ended. Season end is the goal date and every day after it. The standing link wins when the request says so. Season end wins over a finished block. Marks, actuals, pace, and the session result are not read. The card copy does not change with them.

`GET /reviews/prompt` is that decision and writes nothing. `POST /reviews/prompt` takes `action` `shown` or `opt_out`. `standing=1` is the standing link. The flag off is a missing path. `GET /admin/reviews/skew` is the admin account. Each source is `block`, `season_end`, or `standing_link`, with a count of stored reviews that have that source and a star count from 1 to 5. A distribution of those stars is included only when the count is at least 30. The response has no review body, no username, and no account id. `supabase/migrations/038_review_prompt.sql` adds `reviews.stars`, `reviews.prompt_source`, and `review_prompt_state.source`. A local account keeps that prompt row in a sidecar next to the account file. The sidecar has no review text, and it does not rewrite the season.

### Limits per account in Supabase

Supabase is the counter. The caps are constraints on that account's rows in migrations 028 and 029.

- One username row per account (`user_id` primary key) and one handle on the site (unique on `lower(username)`).
- One review row per account (`user_id` unique). A second insert returns `limit_refused` and writes nothing. The unique constraint still rejects the insert when the API check is skipped.
- A body of 1 to 500 characters, checked on the column.
- `review_counters` and `bump_counter` count for that account (RV5). They are not a second review row. Deleting the account removes the counter rows.

The post counter is `posts`. `bump_counter` adds one when a new review is about to be stored. A result other than 1 returns `limit_refused` and writes no review. Deleting that review clears the counter, so the account can post again. The count is the Supabase row. A restart and a second instance read that same row. The process does not keep its own copy.

The form has one hidden field, `rio_hp_field`. `GET /reviews/me` returns that name as `hidden_field`. The old `website` key is still accepted for one release. The athlete leaves the field empty. A post, edit, or delete that fills it returns `hidden_refused` and stores nothing. The form token is signed with `REVIEWS_FORM_SECRET`, read from the server environment. The signature covers the time the token was issued. A write that arrives less than 4 seconds later returns `fill_refused` and stores nothing. A write at 4 seconds is accepted. The counter key is the account id. The server does not read the client address. The form loads no captcha and no third-party script.

A unique-username failure returns `username_taken`. A unique-review failure returns `limit_refused`.

### Deletion

`POST /auth/delete` with `confirm: true` deletes the profile and the rows that reference it, then deletes the Supabase Auth user. The body may set `keep_review`. It defaults false. The username row references `profiles(id)` with `on delete cascade`. A review references `profiles(id)` with `on delete set null`. The profile-delete trigger removes a review that is not kept and writes `review_removed_with_profile` on the log. A kept review stays, the trigger sets `user_id` null, clears `pr_text` and `pr_label`, and the log reason is `review_kept_user_cleared`. The handle is free for another account after that. The username delete leaves no tombstone. A review body remains only when that review is kept. The app has no undelete, and it sends no mail that the delete finished. Settings shows Keep my review on a hosted account, unchecked. Checked sets `kept` and clears the 800 before the profile delete. A local file account has no public review to keep.

The athlete can delete their own review and keep the account. That delete requires `confirm: true`. It removes that one row, so the public page loses it. Deleting one season, and reset plan, leave the username and the review in place. Clear local data leaves the server rows in place.

After a publish, a hold, a review delete, a username replace shown on a published review, or an account delete, the server drops the cached public render with `REVIEWS_REVALIDATE_SECRET`. A removal posts to `POST /revalidate-reviews` so the landing section reads the rows still stored. Retention follows the table. The next public read returns the rows that are still stored.

The signed-in form is `/review`. It shows "Posting as" the username, the saved star rating when a review is already stored, and an optional 800. `GET /reviews/me` returns `stars` on that review. A published row ends on "Thanks, it's live". Any other stored code ends on the held state, and that review stays off the public page. The public page is the server-rendered `/reviews` route. `GET /reviews` is the public list: published rows with a username, 20 per page, sorted by `newest`, `oldest`, `fastest`, or `slowest`. It keeps `published` and does not read a report count. `POST`, `PATCH`, and `DELETE /reviews`, `GET /reviews/me`, `POST /reviews/{id}/report`, `POST /reviews/{id}/reply`, `POST /reviews/{id}/hold`, and `POST /reviews/{id}/remove` are registered. The admin queue is `GET /admin/reviews`, `POST /admin/reviews/{id}/publish`, and `POST /admin/reviews/{id}/remove`. The prompt card is `GET /reviews/prompt` and `POST /reviews/prompt`. The source panel is `GET /admin/reviews/skew`. `supabase/migrations/031_review_reasons.sql` allows the hold reasons on `reviews.reason_code`. The privacy and terms pages describe a public username and a public review, including Keep my review. `/reviews` includes How reviews work. That wording does not gate `REVIEWS_ENABLED`.

## TB-02 impact note: marks, grading and adaptation

The Pathways section is the code in this tree. This section is the rule the code PR implements. The note itself leaves the engines, the routes, and the UI as they are.

Rules only. That code PR adds no model call and no `score`, `probability`, `readiness`, or `readiness_score` field. `reject_score` stays the check it already is on a note. A plan that contains `probability` or `readiness_score` is still rejected. Templates, constraints, and weights stay as they are, so `ontology_version` stays `v0.1`. That code PR does not add `rio/v0.3`.

Which Strava rows count is unchanged here. A stored season whose 800 is not on the goal date is repaired with the race-adjustment codes below. `POST /seasons/current/race-date` is that request. An open season with no marks is repaired on the first read, with no prompt. A season with any mark stays as stored until the athlete taps "Fix my race date", and that repair keeps the weeks before today aside from the race itself. Home shows the repaired-date notice for 14 days, counting the repair day. A request that finds the race already on the goal date, or that would change the goal time or add a second race, changes no template and no date.

### Marks come only from rules

A week mark is `on_track`, `not_hitting`, or `smashing` only when the grading rules below produced it from a logged result. The athlete does not choose the mark.

`POST /seasons/current/marks` is removed. The code PR unregisters it. The body it takes today, `week` plus `choice` (`on_track`, `not_hitting`, or `smashing`), is not accepted on any route. `commit_week` and `commit_mark` are not called from a request. The Season and Weekly mark buttons, in the Next app and in the parked Streamlit app, go away with the route. Settings no longer confirms a hand-entered week mark, because that write is gone.

`POST /seasons/current/results` stays. `POST /seasons/current/watchless` stays. On a watchless save the `outcome` string is not the mark. A time on a quality day or on the race is graded by the rules below. Done with no time stores the completion and does not store a mark and does not adapt. `missed: true` stays a completion with no time, no mark, and no adapt.

A mark already stored by the removed route stays in the season record. The code PR does not delete it and does not adapt from it again. A new adapt runs only from a mark the grading rules just produced. Clear and reset still wipe marks with the plan they already wipe.

The week mark is still one word for the week's graded quality days: `not_hitting` wins, then `smashing`, otherwise `on_track`. A day with no graded mark is left out of that list. The judged week stays as written. Later weeks are what `adapt()` may change.

### Grading uses each family's shown target

The shown target for a rep session is the per-rep time `engines/pace.py` already shows: the 800 that family uses, times `family_fraction(family, s)`, times the rep meters, divided by 800. Max velocity and speed use the goal 800. Threshold and aerobic power use the two lines at the 800 the rep is scaled from. The other fractions stay `mv` 0.82, `spd` 0.96, `rr` 1.00, `se` 1.03, `an` 1.06, and easy `1.55`. The window stays the one already shown as the target range: half a percent of that rep time, and at least 0.2 seconds. The edge of the window is inside it.

The logged actual is the average of the rep times, the same average `judge()` uses today. Inside the window the mark is `on_track`. Slower than the window the mark is `not_hitting`. Faster than the window the mark is `smashing`. The goal 800 time is the comparison target only when that formula already shows it.

A distance-only result is compared with the meters in the template id. The band stays the 3 percent band `judge()` already uses for a distance. The 3 percent line stays on track. Shorter is `not_hitting`. Longer is `smashing`.

Grading runs for a Tuesday or Thursday whose template id does not start with `aer_`, and for the race session `rr_800_r0_x1` on the goal date. Easy runs and long runs do not receive a mark. An empty or unreadable result stores nothing and emits no grade code.

Each graded actual stores the mark and two reason codes from the list below: one grade code and one target code. Those codes live on the actual. They are not copied onto the session `reason_codes` list that `sequence()` checks.

### Races sit on the goal date

NF-01 implements this subsection. `sequence()` and `adapt()` follow it. The other subsections in this note are still later code.

`sequence()` places `rr_800_r0_x1` on the goal date. The weekday is the goal date's weekday. Saturday is the race day only when the goal date is a Saturday. Days after the goal date are left out of the plan, the same way days before the start date are left out. The race is the only session on the goal date. A template that would have occupied that date is not placed. The race session includes `race_on_goal_date` in its `reason_codes`, with the phase code it already carries. The season does not place a second `rr_800_r0_x1`.

### A not-hitting mark slides one week, capped at 3

`on_track` leaves later weeks as written. `smashing` stays the rule `adapt()` uses today: later weeks move forward one phase and stop at phase 7, or a template steps up the frozen menu when the phase cannot advance. Phase 8 stays the taper. Those paths keep `advanced_one_phase` and `harder_template`.

`not_hitting` does not move later weeks back one phase and does not write `moved_back_one_phase` or `extra_easy_week`. It slides later training by one week. Dates and week numbers stay. The race stays `rr_800_r0_x1` on the goal date.

The code PR replays graded week marks from the quality base, earliest week first, the same order auto-adapt already uses. A slide counts once per judged week. Adapting that week again replaces the slide and does not count a second time. The first three distinct `not_hitting` weeks that have a later training week each slide once. A further `not_hitting` week does not slide.

One slide rebuilds the weeks after the judged week and before the week that holds the race:

- The next week uses the judged week's template ids on the same weekdays.
- Each week after that takes the template ids the week before it held before this slide.
- The template ids the last week of that span held before this slide are dropped.
- The week that holds the race keeps its template ids. Its race stays on the goal date.
- Every session this slide rebuilds includes `slid_one_week`.
- The 10 percent rule still applies. An existing trim code (`ten_percent_hold`, `ten_percent_easier_template`) may sit beside `slid_one_week`.

A `not_hitting` mark with no later training week stores the mark and does not slide. That includes a mark on the race week. It does not use one of the three slides.

When three slides are already in the replay, the plan's template ids and dates stay, the mark is stored, and the first session of the next week includes `slide_cap_reached` when a next week exists.

`adapt_log` stores the judged week, the reason code, and `moved_week`, the week whose phase moved. The plan names that judged week on the week that moved.

A stored season that still carries `moved_back_one_phase` was shifted a whole phase by the older rule. That season is collapsed. An open season with no marks is replayed from `sequence()` and its marks on the first read. A season with any mark stays as stored until the athlete taps "Fix my race date", and that tap also runs this replay. A different goal time does not replay and does not move the race. `collapse_replayed_on` is the day that replay was stored, so a later read does not replay it again.

`POST /seasons/current/ignore` takes `{week}`. It replays the season without that stored mark. The week is listed on `ignored_weeks`. Sessions in that week include `mark_ignored`. The mark stays stored. A week that is not a stored mark is refused and the plan stays. The body `week` plus `choice` is not this route.

### Race adjustment, Too hard, and Quick check

Each of these is a rule with a hard stop. None of them is a hand mark. None of them is accepted on `POST /seasons/current/marks`. The code PR chooses the route that carries each one, records that route in this file's API notes and in `docs/migration/api-contract.md`, and uses only the reason codes in the list below.

**Race adjustment.** One request moves an existing `rr_800_r0_x1` onto the goal date. No other session changes family. The goal time stays. A second race is not added. The race session then includes `race_on_goal_date` and `race_adjusted_to_goal_date`. A request that finds the race already on the goal date, or that would add a second race, change another session's family, or change the goal time, changes no template and no date. The race session includes `race_adjustment_bound`.

**Too hard.** One request steps the next quality session one rung down the frozen menu, the reverse of the step `harder_template` already uses. It does not change the phase, does not slide a week, and does not write a mark. The 10 percent rule still applies. The eased session includes `too_hard_eased_next`. A second request in the same plan week, a request with no later quality session that can step down, and a request that would slide or write a mark, change no template. The session the athlete opened includes `too_hard_bound`.

**Quick check.** One request records a completion for the opened day only. It does not change another day, a template, or a phase, and it does not slide. The opened session includes `quick_check_today_only`. A time sent with that request is graded by the grading rules, and a `not_hitting` week mark from that grade may slide under the cap above. The quick check itself does not adapt. A request that would change another day, a template, a phase, or a slide changes nothing and the opened session includes `quick_check_bound`.

### Reason codes

This is the closed list. The code PR emits these codes for the rules above and does not give them another meaning. It does not add a further code for these rules.

Grade and target codes are stored on the actual:

| Code | When it is stored |
| --- | --- |
| `grade_on_shown_target` | The logged effort is inside the shown window. The mark is `on_track`. |
| `grade_short_of_shown_target` | The logged effort is slower than the shown pace window, or shorter than the shown distance. The mark is `not_hitting`. |
| `grade_past_shown_target` | The logged effort is faster than the shown pace window, or longer than the shown distance. The mark is `smashing`. |
| `target_family_fraction` | The shown target was that family's fraction of the scheduled 800. |
| `target_prescribed_distance` | The shown target was the meters in the template id. |

Session `reason_codes` gain these, and the code PR adds them to the season reason order. Existing codes stay in that order. `moved_back_one_phase` and `extra_easy_week` stay in the order and are not emitted for a `not_hitting` mark.

| Code | When it is stored |
| --- | --- |
| `race_on_goal_date` | `rr_800_r0_x1` is placed on the goal date. |
| `slid_one_week` | This session was rebuilt because a `not_hitting` mark slid later training by one week. |
| `slide_cap_reached` | A further `not_hitting` mark did not slide. The season already has three slides. |
| `race_adjusted_to_goal_date` | A race adjustment moved the race session onto the goal date. |
| `race_adjustment_bound` | A race adjustment changed no template and no date. |
| `too_hard_eased_next` | Too hard stepped this quality session one rung down. |
| `too_hard_bound` | Too hard changed no template. |
| `quick_check_today_only` | Quick check recorded this day and left every other day as written. |
| `quick_check_bound` | Quick check changed nothing. |

### Removed route

`POST /seasons/current/marks` is not registered. A request for it is 404. The body it used to take, `week` plus `choice` (`on_track`, `not_hitting`, or `smashing`), is not accepted on any route. `commit_mark` is gone. `docs/migration/api-contract.md` records the removal.

## Heart-rate data and Terms gate (planned, spec set v4)

This section is the contract for the planned heart-rate upgrade. It is not a description of the running app. This change adds no route, no table, no migration, and no Terms gate. The pathways below still describe the code as it runs. Latest migration on main is `054_intervals_classification.sql`. Migrations `055` through `059` are reserved for the later code PRs. Those files are run by hand in the SQL editor. The app does not apply them. A runner who marked `no_monitor` stays on the no-monitor path. Heart-rate work does not block, gate, or nag that runner. Heart rate stays advise-only: a zone change waits for the runner to press a button. The existing safety note stays: "This is not medical advice. Stop and seek help if your heart rate stays unusually high or you feel unwell."

### Planned tables and columns

Migration `055` adds `legal_acceptances` and `hr_data_consent`. `legal_acceptances` stores `user_id` referencing `profiles(id)` on delete cascade, `legal_version` (starts at `2026-12-v1`), `terms_updated`, `accepted_at`, and `source` (`signup`, `signup_confirm`, `google`, `existing_user`, or `reprompt`). The primary key is (`user_id`, `legal_version`). `hr_data_consent` stores `user_id` as the primary key referencing `profiles(id)` on delete cascade, `streams_opt_in` default false, `opt_in_at`, `opt_in_version`, and `updated_at`.

Migration `056` adds `intervals_activities.average_hr`, `intervals_activities.max_hr`, and `intervals_activities.hr_stream_status`. Uploaded `.fit` and `.tcx` runs are stored on `intervals_activities` too, so one migration covers both.

Migration `057` adds `run_hr_samples`: `user_id` referencing `profiles(id)` on delete cascade, `activity_id`, `source` (`intervals`, `fit`, or `tcx`), `started_at`, `sample_count`, `encoding` (`packed-v1-gzip`), `cadence_unit` (`spm`, `unknown`, or `none`), `samples`, and `created_at`. The primary key is (`user_id`, `activity_id`).

Migration `058` adds `heart_rate.zone_method` (default `karvonen`; `karvonen` or `lthr`), `heart_rate.lthr`, and `hr_zone_suggestions`. `hr_zone_suggestions` stores `user_id` referencing `profiles(id)` on delete cascade, `kind` (`lthr` or `max_hr`), `suggested_bpm`, `current_bpm`, `status` (`shown`, `accepted`, `kept`, or `dismissed`), `shown_at`, `decided_at`, and `cooldown_until`. The primary key is (`user_id`, `kind`, `shown_at`). The `heart_rate_pair` check is relaxed so a row may hold `lthr` with resting and max null.

Migration `059` adds `resting_hr_log`: `user_id` referencing `profiles(id)` on delete cascade, `day`, `resting_hr`, `source` default `manual`, and `created_at`. The primary key is (`user_id`, `day`).

### Separate heart-rate opt-in

The toggle "Save detailed heart-rate data" starts off. Per-second streams in `run_hr_samples` and resting-HR history in `resting_hr_log` need that opt-in. Summary `average_hr` and `max_hr` on a run, and the zone inputs already in `heart_rate` (resting, max, `no_monitor`, and zones), stay available without it. The Terms gate alone is not health-data consent.

### 90-day stream retention

`run_hr_samples` rows expire 90 days after `started_at`. Cleanup runs when that runner's streams are read or written, and deletes that runner's rows older than 90 days. Every read keeps `started_at` inside the last 90 days, so an expired row is unused even before deletion. The two existing crons, `rio-reviews-digest` and `rio-intervals-backfill`, stay as they are. Run summaries follow the run row. Resting-HR history lasts until the runner deletes it.

### Deletion paths

Turning the opt-in off, or pressing "Delete my HR data", deletes that runner's `run_hr_samples` and `resting_hr_log` rows and turns the opt-in off. Zones and run summaries stay. Intervals disconnect deletes that runner's Intervals-sourced `run_hr_samples` rows. Account deletion removes the new heart-rate rows through `on delete cascade`. Season reset leaves heart-rate data in place.

### Terms and Privacy gate

The current legal version is `2026-12-v1`. Existing accounts meet the gate on next login. `/username` is covered. Email-confirm signup keeps the pending acceptance and writes `legal_acceptances` on the first confirmed sign-in. Until the current version is accepted, signed-in API reads and writes for app data return HTTP `403` with body `{"detail": {"code": "terms_required", "legal_version": "2026-12-v1"}}`.

### Row level security

All new tables turn on row level security, own-row only (`auth.uid() = user_id`). `public` and `anon` have no grant. Coaches do not see heart-rate streams or resting history.

## Pathways

These are the paths that exist. They do not all meet.

1. **Season plan.** Start takes four inputs: current 800 time, start date, goal 800 time, goal date. It also takes an optional current weekly distance in kilometers. `sequence()` builds an ordered list of sessions from the frozen menu and the locked 800 m weights. The four inputs go in the URL. The weekly distance is stored on the plan. Marks, entered results, and pulled activities stay in this browser. Season and Weekly show a stored week mark and do not write one. A logged result, or reps the runner confirmed, sets the mark, and `adapt()` then rewrites only the weeks after that week. Session can enter rep times, and the same adapt runs. The Next app does not fill those boxes from a local JSON file. Opening Dashboard, Weekly, Session, Progress, or Activity data restores stored rows. A matched Tuesday or Thursday can fill that day's boxes. Those boxes stay editable. Unconfirmed Strava laps do not store a mark. Confirming them, or logging the times, does.

2. **Classify a session.** A fixture YAML file becomes laps in `normalize()`. `classify()` applies if-then rules and returns one family, reason codes, a confidence word (`high` or `unsure`), and `ontology_version` `v0.1`. Last Session shows that. The CLI prints it. The ledger can store it in memory. This path does not change the season plan. The shared API does not read a live activity service other than Strava. The activity-sources impact note names Intervals.icu as the hub behind `RIO_FEATURE_INTERVALS`. This path does not call it.

3. **Prescribe the next one to three days.** `prescribe()` reads the in-memory ledger, `constraints.yml`, and every template file. It returns one to three menu ids. Next shows that for one fixture. Accept can write the first row to a planned YAML file. Decisions reads that file. This path does not call `sequence()` or `adapt()`, and it does not call Intervals.

4. **Explain.** Last Session, Next, and Decisions ask `explain.py` for one paragraph. If the explain API is configured and recorded spend is under $25, the paragraph may be rephrased. A rephrase that changes the family, the template id, or the reasons is dropped. The rules text remains. No other page calls the model.

5. **Pull activities.** Strava is the only source in the running app. Opening Dashboard, Weekly, Session, Progress, or Activity data restores stored Strava rows. When Strava is not connected, the page says so and does not fetch runs. A Strava sync does not apply a mark from an unconfirmed row. The reduced rows are saved. The full activity JSON is not stored. A number derived from Strava does not count. F6a leaves Strava-derived numbers out of totals, counts, averages, trends, zone breakdowns, and learned values. A logged result, or reps the runner confirmed, still sets a mark.

6. **Load fixtures into SQLite.** `db/load.py` can create `data/rio.sqlite` from `db/schema.sql` and the four YAML fixtures. The Streamlit app does not open that database.

## Fixtures and activities

| Piece | Fetches runs | Stays on fixtures or local files |
| --- | --- | --- |
| `ui/last_session.py` `to_normalize_input` | No | Reads a JSON object already on disk |
| `ui/activities.py` | No. Matches records already in memory | Strava rows are restored by the Strava store |
| `ui/auto_adapt.py` | No | Judges rows already stored from a pull or a test |
| `ui/last_session.py` | No | Reads `tests/fixtures/intervals/*.json` |
| `ui/activity_data.py` | No | Displays stored rows and, for a planned day with no match, a local JSON file named by the result |
| Session page result fill | No | Select box reads the same local JSON directory |
| Last Session, Next, Ledger | No | `tests/fixtures/*.yml` |
| Decisions, `engines/accept.py` | No | `tests/fixtures/planned/*.yml`, source `fixture` |
| `engines/season.py`, `engines/prescribe.py`, `engines/classify.py` | No | Menu files, paper files, and fixture YAML |
| `db/load.py` | No | Writes fixture workouts into SQLite |

The two JSON files in `tests/fixtures/intervals/` are synthetic. A file whose name or text says synthetic is labeled `SYNTHETIC / FIXTURE` on the parked Streamlit Last Session. The Next Last Session does not open them.

## Paper files

`rio/v0.1/` is ontology version `v0.1`. The folder name is the version the ledger stores when a classification does not name one. The pace contract tag is `rio/v0.3`.

`rio/v0.3/` keeps the v0.1 paper, plus `pace.yml`. A diff of the shared paper files changes only the version string in `constraints.yml`: the comment and `ontology_version` say `rio/v0.3`. `pace.yml` is not in `rio/v0.1/`. `engines/pace_config.py` is the reader for `rio/v0.3/pace.yml`. `engines/support_rules.py` is the reader for `rio/v0.3/support.yml`. No engine reads the other files in `rio/v0.3/`. The ledger and prescribe still read `rio/v0.1/`. A classification that names `v0.1` is stored as `v0.1`. A classification that names `rio/v0.3` is stored as `rio/v0.3`. An entry already stored keeps that version. Prescribe still writes `v0.1` on its rows. The season still reads the v0.1 weights and stores `rio/v0.3` on the plan. The prescriber, the classifier, and the ledger print the pace file's ontology version, which is a different line from a stored `v0.1`.

`rio/v0.1/capacities.yml` is read by the ledger. Eight capacities: max velocity, speed, speed endurance, anaerobic capacity, aerobic power, threshold, aerobic, race readiness. Each row has a dose, an expression window, a decay window, and a recovery cost. Aerobic dose is 0. The other doses are 1.0. Description text is not copied onto a ledger entry.

`rio/v0.1/constraints.yml` is read by prescribe. Four absolute rules, then two preferences, in that order: `no_quality_after_high_recovery`, `no_second_hard_day`, `no_back_to_back_speed_endurance`, `closed_menu_only`, `prefer_gap`, `prefer_variety`.

`rio/v0.1/event_weights.yml` is read by the season. The `800` block is checked against the weights locked in `engines/season.py`. They sum to 1. Speed endurance 0.28, anaerobic capacity 0.18, speed 0.16, aerobic power 0.16, max velocity 0.10, threshold 0.07, aerobic 0.03, race readiness 0.02.

`rio/v0.1/goal.yml` is read by the ledger, prescribe, the Goal page, and prescription prose. The four fields are `current_mark` `2:02.90`, `target_time` `1:55.00`, `target_date` `unknown`, `limiting_capacities` `unknown`. Unknown stays the word unknown.

`rio/v0.1/events.yml` lists 800 as the scored event and 400, 1500, 3000, and 5000 as unscored. No Python file reads it.

`rio/v0.1/adaptations.yml` lists useful, fade, recovery, and evidence notes per capacity. No Python file reads it. Season adaptation is the code in `adapt()`, not this file.

`docs/goal.md` is a paper note: current 2:02.9 on 4.19.26, target 1:55.0 on 3.19.27, meet Stanford Invitational qualifying standard, secondary event 400 m unscored, limiting capacity written as Speed Endurance. No code reads it. `classify()` compares pace with the runner's reference 800 from `reference_800()`. That number is the fastest rio-owned time trial in the anchor window, or the Profile mark when the window is empty. The Profile mark on the paper goal is `current_mark` in `rio/v0.1/goal.yml`. The target time is not the reference. The season builder does not read `docs/goal.md`. `show_season()` prints only the four values the caller passes. Start leaves the times blank. Editing `docs/goal.md` does not change classification or a generated season.

Activity data labels distance, elapsed time, and pace in code. There is no separate field-map file.

`docs/phase0_log.md` is a note from 2026-09-30. No code reads it.

`tests/labeled_sessions.yml` says the exam file is empty. The season and accept tests read it only to assert those paths did not change it. The engines do not read it. The season file says it does not write the exam file.

## Templates

`rio/templates/800m/` holds 92 YAML recipes. `load_menu()` reads every `*.yml` in that folder. The id inside the file must match the file name. Each recipe has `id`, `name`, `family`, `primary_stimulus`, `secondary_stimulus`, `default_structure`, and `constraints`. A ladder or pyramid also carries `distances`: the meters of each step, in order. Those meters are track marks this menu already uses for a rep. `load_menu()` refuses the file when that list is missing, does not match the id, the name, and the steps in `default_structure`, or contains a meter outside those marks, including 67, 93, 225, 233, and 317. The refusal reason is `bad_distance_list`. `distances` is not a recipe parameter, so a prescription does not copy it. Constraints, weights, and the stored ontology tag stay `v0.1`.

The season places a subset. Phases 1–7 are a six-day week: Sunday, Monday, and Wednesday are `aer_5000_r0_x1`, Tuesday and Thursday are quality, Saturday is one long run, Friday is off. With no usual long run saved, the first training week uses `aer_9500_r0_x1`. A saved usual can start on any rung from `aer_5000_r0_x1` through `aer_20000_r0_x1`. Each later training week steps up 500 m, holds at `aer_20000_r0_x1`, or steps back one rung on an easier week. The 10% distance cap counts every planned work meter. It does not go below 5 km. The easy days stay `aer_5000_r0_x1` even when Saturday is that same distance. Phase 8 keeps those easy days and replaces the long run with a short weekend run. The first taper week is about 42% under the last training week. The race week is about 60% under it. Quality reps stay at the same intensity. `sequence()` places `rr_800_r0_x1` on the goal date and leaves out every day after it. Saturday is the race day when the goal date is a Saturday. A Sunday or Monday goal keeps the taper that falls before that date. The phase lists name the quality ids the week is allowed to use, plus a few aerobic ids.

Ladder and step ids (`*_up_*`, `*_py_*`, `*_dn_*`) and several other recipes stay on the menu for prescribe and the Library. They are not in those phase lists, so a generated season does not place them.

The four practice fixtures in `tests/fixtures/` are separate from the menu. Each is one repeated lap: `easy.yml` (aerobic), `se_400.yml` (speed endurance), `vo2_800.yml` (aerobic power), `race_800.yml` (race readiness). The note on each says it is a practice sample. `expected_family` is on the file for tests. `normalize()` drops that field before classification.

`tests/fixtures/planned/aer_4000_r0_x1.yml` is the one accepted planned row. Source is `fixture`. Placeholder date is 2026-10-17.

## Engines

### `engines/pace.py`

Builds rep times from the current 800, the goal 800, and the logs. Rules only.

Reads the current mark, the goal mark, the start date, the goal date, the day, and optional logs. A continuous easy run can also read a saved easy pace. Family fractions, the tolerance, the weekly log share, the race-rep floor, and the plausible 800 range are read from `rio/v0.3/pace.yml`.

Writes today's 800, the log-corrected 800, and one time per rep. Today's 800 is the start point in week 1 and the goal from the Sunday that opens phase 7. A short race-pace rep is on the goal before that Sunday. Anaerobic 600 stays on today's 800. Speed and max velocity stay on the goal from the first day. Each ISO week of logs can move the factor by at most 1 percent. The easy fraction is the fallback when no easy pace is saved. A ladder or pyramid on the menu prints the stored `distances` list. An id that is not on the menu still steps evenly from the first meter to the last. `an_400_r45_x4` and `an_400_r45_x6` stay those ids. Each prints sets of (400 + 400), with the 45 s piece rest and a 3 min set rest in the block, and each piece uses the race-pace path. The reason code is `pace_broken_800_race`.

`reference_800(athlete, on)` is the 800 the bands multiply. It is the fastest rio-owned time trial in the 56-day window, else the Profile mark on the athlete. A Strava-derived time, a typed rep, and an uncommitted race are left out. A committed 800 can make that anchor at most 1% faster in each ISO week that has one. The reason code is `race_anchor_1pct` when the cap holds the time back. A shorter race is not a personal best. A support session does not supply the anchor. The goal time is not read. The result carries `pace_anchor_rio_800` or `pace_anchor_profile_mark`, plus `pace_strava_excluded`, `progress_typed_rep_excluded`, or `progress_race_reanchor_off` when a faster row of that kind was left out, and `ontology_version` `rio/v0.3`.

Does not classify a session, build the season, or call a model. Does not store a score. The v0.3 contract in `docs/pace-bands.md` names the anchor, the ceiling, the flat hold, the shared lines, the race-rep floor, steady (MB1), and the support domain (PA8). Those numbers are in `rio/v0.3/pace.yml`. This file spends the weekly log share and reads today's 800 from `engines/progress.py`. A race-rep multiplier slower than the floor is raised to the floor. An 800 is read by `engines/time_parse.py`. Outside 1:30–4:10 the refusal is `An 800 is between 1:30 and 4:10.`

### `engines/time_parse.py`

One clock parser for an 800 and for a leading rep structure. Rules only.

Reads a string. A clock is minutes, seconds from 00 to 59, and an optional fraction. The result is the text that was written, not a rewritten clock. `1:75` is refused with `time_seconds_invalid`. An 800 outside the pace file's range, 1:30 through 4:10, is refused with `An 800 is between 1:30 and 4:10.` and `time_800_out_of_range`. A leading `3 × 800` is structure (`time_read_as_structure`): three reps of 800 m, and not a time. Start, a pace mark, a profile goal, and `goal_seconds()` use it for an 800. A result line uses it for that prefix and for each clock.

`web/lib/time-parse.ts` is those same rules. `StartForm` reads each 800 through it before a season is saved. A field that is not an 800 clock still shows `Enter a time like 2:02.00.` An 800 outside the pace file's range shows the plain sentence. `tests/fixtures/time_parse.json` is the shared fixture. `tests/test_time_parse.py` and `web/lib/time-parse.test.ts` both read that file.

`read_paste` reads a pasted list of splits. A clock uses this reader. A bare number is seconds. `3 × 800` is structure and is not a split. An integer before `x` or `×` that is not structure is a rep count and is not a split. A lap, rep, or split index is not a split. An integer with only spaces, commas, or semicolons between it and a later clock on the same line is that row's index. A distance with a unit is not a split. `1:75` is refused with `time_seconds_invalid`. No split is `paste_empty`. One or more is `paste_splits`, and each split is `paste_split`. The text on a split is what was written. `web/lib/time-parse.ts` `readPaste` is the same rule. `tests/fixtures/paste_splits.json` is the shared fixture. `tests/test_paste_splits.py` and `web/lib/paste-splits.test.ts` both read that file. The reading is not saved.

Does not call a model. Does not write `score`, `probability`, or `readiness`. Does not change `ontology_version`.

### `engines/progress.py`

Today's 800, the anchor, and the pace in use. Rules only. No page calls it.

Reads the Profile mark, the goal mark, the start date, the goal date, the day, and optional efforts the caller already stored. The anchor window, the weekly ceiling, and the flat-hold length come from `rio/v0.3/pace.yml` through `engines/pace_config.py`. Plan weeks are the Sunday–Saturday weeks from `engines/season.py`. Week 1 contains the start date. Phases come from `phase_lengths`.

Writes `ontology_version` `rio/v0.3`, the plan week, the phase, today's 800, the anchor, the pace in use, the proof date, and reason codes. Week 1 uses the Profile mark when phase 7 opens later. Today's 800 moves by plan week and equals the goal on the Sunday that opens phase 7, then stays there. A season with no phase 7 holds the goal from week 1. The anchor is the fastest rio-owned time trial in the pace file's window, counting the day itself. The same time keeps the later day. With no qualifying 800 the anchor is the Profile mark. A race counts when the caller turns race re-anchoring on. That switch stays off. A committed 800 from `commit_race_time` counts while the switch is off, and it can make the anchor at most 1% faster in each ISO week that has one (`race_anchor_1pct`). A shorter race does not. A Strava-derived 800 and a typed rep never count. The first day of the plan adopts the anchor in full and starts the flat hold. After that the pace in use gets faster by at most the weekly ceiling, measured against the pace from seven days earlier. A slower anchor does not slow it. Once the hold ends, a gap of that same length with no rio workout skips the next nudge. Each proven 800 the pace takes up resets that chase. A support session does not supply the anchor, spend the ceiling, or start the hold. It does count as a workout for the gap.

Reason codes, in the order they are stored: `progress_before_plan`, `progress_week_1_start_point`, `progress_path_to_goal`, `progress_held_at_goal`, `pace_anchor_rio_800`, `pace_anchor_profile_mark`, `pace_strava_excluded`, `progress_typed_rep_excluded`, `progress_race_reanchor_off`, `race_anchor_1pct`, `progress_reset_proven_800`, `pace_ceiling_0_5pct`, `pace_flat_hold_21d`, `progress_no_workout_hold`, `progress_no_decay`, `pace_support_domain`.

Does not place a rep target, build the season, classify a session, or call a model. Does not store a score, a probability, or a readiness value. Does not read Strava or the network.

### `engines/heart_targets.py`

The heart-rate zone for one workout, or none when the day stays on pace. Rules only. Depends on the pace order: aerobic power is faster than threshold for every 800 from 90 to 250 seconds.

Easy and long continuous runs use Zone 2. Threshold uses Zone 4. Aerobic power has no heart-rate zone. The table before that rule still lists aerobic power at Zone 3. The rule drops it, because Zone 3 is a lower zone than threshold on a faster family. No faster family is given a lower zone than a slower family. Short reps and race-pace work stay on pace. A heart-rate day still shows a pace range. Pace on that day does not move later workouts.

Withholding the zone emits `hr_zone_not_below_slower_family`. Aerobic power also emits `hr_aerobic_power_no_zone`. Those codes are `heart_zone_reasons` on the workout card and on `GET /sessions/{day}`. A time-in-zone report for that day has no target zone and copies the same codes. This file does not call a model. It does not write `score`, `probability`, or `readiness`. It does not change `ontology_version`.

### `engines/season.py`

Builds and adapts the 800 m season. Rules only.

Reads the current 800 time, start date, goal 800 time, and goal date passed in by the caller. Reads `event_weights.yml` and checks it against the locked weights. Reads the template menu through `load_menu()`. Reads the taper keep percents through `plan_taper_volume()`. Reads `ONTOLOGY_VERSION` from the ledger module.

Writes a dict: `ontology_version`, `season_length_weeks`, `start_date`, `goal_date`, and `sessions`. Each session has `week_number`, `day_of_week`, `date`, `template_id`, `reason_codes`, and `target_outcome`. `adapt()` returns a new dict. The caller's plan is copied, not edited. `show_season()` prints one line per week to stdout. Running the file as a script does that for the default dates.

Week 1 is the Sunday–Saturday week that contains the start date. Days before the start date are left out. The length is the Sunday–Saturday weeks from that week through the week that contains the goal date. Days after the goal date are left out. The race is the only session on the goal date and carries `race_on_goal_date`. Phase 8 is the last two weeks, or one week when the season is one week or eight weeks. From eight weeks up, phases 1–7 each get a week, then leftover weeks fill caps and rotate through phases 1–4. A shorter season fills the taper, then phases 7, 6, and 5, and compresses phases 1–4.

`season_start_sundays()` takes a race date and returns three Sunday start dates, for 24, 16, and 8 weeks. Each Sunday opens that many Sunday–Saturday weeks through the week that contains the race, so `season_length_weeks` is that count and `phase_lengths` of the count is the phase table. The reason code is `season_start_sunday`. The page is `/when-to-start`. A date that cannot hold those Sundays raises ValueError and the page does not invent a start. This does not build a plan, change a template, a constraint, or a weight, or store `score`, `probability`, or `readiness`.

Quality days take the higher primary-capacity weight when more than one template is eligible. A tie is not recorded as `capacity_weight`. Same-weight templates rotate by week index. Total weekly distance and the hard-session count may not rise more than 10 percent from the previous week (`new * 10 <= previous * 11`). Total weekly distance is every planned work meter, including quality reps. Hard distance, the work meters on anaerobic and neuromuscular sessions (`mv`, `spd`, `rr`, `se`, `an`), may rise by at most about 20 percent (`new * 5 <= previous * 6`) or by 400 m from a low week. Threshold and aerobic power do not count toward that meter cap. That rise is refused when it would break the 10 percent total. The tests are separate. A cut of the hard meters emits `hard_session_cap`. The weight-chosen pair stays when it already fits. Week 1 has no previous week unless Start stored `weekly_km`. That number, in kilometers, is the week-1 baseline, and week 1 may rise by at most 10 percent from it. A cut emits `weekly_distance_cap` and keeps `ten_percent_easier_template`. Week 1 with a stored baseline also emits `week_1_current_volume`. The hold set on each built week is empty, so `ten_percent_hold` is never written. Phase 8 keeps the easy days. The first taper week keeps about 58% of the last training week's total work. The race week keeps about 40%. Quality templates are not scaled. A non-race Saturday is a short aerobic run. `docs/load-caps.md` is the contract for the total-distance cap, the separate hard-session cap, the Saturday hold, and these phase 8 volumes. Season rows this file writes store `ontology_version: rio/v0.3`. The current time and the goal time do not pick the template. Both are read by `engines/time_parse.py`, and the goal text written into a target outcome is the text that was read. The goal time is written into target outcomes that mention goal pace.

`adapt()` takes `on_track`, `not_hitting`, or `smashing`. A list uses the same order: not hitting wins, then smashing, otherwise on track. On track leaves the plan. Not hitting calls `_slide_back`: one phase boundary moves one week later, and only when the phase that gives up that week still has another week. `SLIDE_CAP_WEEKS` is 3. A further not-hitting mark stores no extra slide. Smashing is the mirror, `_skip_ahead`: one boundary moves one week earlier, with the same cap of 3. The changed week carries `moved_back_one_week` or `skipped_ahead_one_week`. Only that week is rebuilt. Every other week, including the taper, stays as written. `adapt_log` stores the judged week, that code, and `moved_week`, the week whose phase moved. The plan names the judged week on that moved week. The same week does not slide a second time. Phase 8 stays the taper: those weeks do not change phase, and the taper does not gain or lose a week. The judged week stays as written. The 10 percent rule still applies. A plan that stores `goal_date` keeps `rr_800_r0_x1` on that date. The race week is taper, so the slide does not rebuild it. A valid outcome in any week of a plan that already checks out does not raise. A slide that cannot be checked is left unapplied, so a result in the last weeks still saves. The coach mode impact note adds a further rule for the weeks that are rebuilt: a locked day, a race day, and a day with a typed result stay as written. A rebuilt week keeps those days. A locked day carries `coach_session_locked`. A race day is `rr_800_r0_x1`, or a date on `coach_race_dates`. A typed result is a time or a distance the athlete saved. The kept session carries `adapt_locked_day`, `adapt_race_day`, or `adapt_typed_result`. A race-readiness workout that is not the race stays eligible. The 10 percent rule still applies to the days that change. `replay_stored_season` and `keep_replay_fields` keep a coach lock, `rio_picks`, and the locked session.

`POST /seasons/current/ignore` replays from `sequence()` and the stored marks, leaving the named week out. That week is `ignored_weeks` on the plan, and its sessions include `mark_ignored`. The mark stays stored. A stored season that still has `moved_back_one_phase` is collapsed. An open season with no marks is replayed on the first read. A season with any mark stays as stored until "Fix my race date", and that tap also runs this replay. `collapse_replayed_on` stops a second replay. A different goal time does not replay.

Does not call `prescribe()`, classify, explain, or Intervals. Does not write a file, the exam file, the ledger, or SQLite. Does not read `docs/goal.md`, `goal.yml`, `events.yml`, or `adaptations.yml`. Does not place a score on the plan.

### `engines/injury.py`

Easy, medium, and hard for one rebuilding area. Rules only.

Reads a stored level 0, 1, or 2 and the anchor date. `level_index` returns that stored level. A date does not raise it. A future anchor stays at the stored level. `level_due` is true when 14 days have passed and the level is below hard. `POST /injury/areas/{area_id}/check-in` stores one level higher, sets the anchor to that day, and emits `injury_level_check_in`. A check-in before that day, or at hard, is refused and the stored level stays. Until the check-in is stored, a due read emits `injury_level_waiting` and the doses keep the stored level. Step back stores one level below the stored level, anchors today, and emits `injury_step_back`. It does not add the 14-day count before that subtraction. Easy refuses a step back. Selecting an area stores easy and anchors today. `web/lib/injury-content.ts` `levelOn` returns the stored level. `levelDue` uses the same 14-day cut. Block days and the general-prevention four live in that web module. Rebuild and plyo blocks stay off the plan's hard days and the long run. The 14 days before the 800 use the easy dose and leave plyometrics out. A sore-spot check-in does not move an injury level.

Does not build a season, call a model, or store a score.

### `engines/prescribe.py`

Picks the next one to three days from the ledger. Rules only.

Reads `constraints.yml`, every template in `rio/templates/800m/`, a `Ledger` (its goal, its capacities, and its entries), and `rio/v0.3/pace.yml`. The start day is the `on` argument, or today when that is omitted. `load_menu()` applies the distance-list rule in the Templates section before it returns a recipe. The dict it returns still has the seven parameter fields. `print_ontology_version()` prints the pace file's version. The prescription rows still store the constraints version, `v0.1`. A ledger entry tagged `v0.1` or `rio/v0.3` is read and is not rewritten. A support-domain entry is not a recovery deposit and is not a decaying capacity.

Writes a dict with `ontology_version`, the union of reason codes, and `rows`. Each row has `template_id`, the recipe `parameters`, `ontology_version`, `prescribed_on`, and `reason_codes`. A scratch copy of the ledger records the chosen family so the next day can see it. The caller's ledger is left as it was. `show_fixture_prescriptions()` prints ids for the four fixture files. Running the file does that.

Absolute rules run first. Preferences only rank templates those rules already allowed. `closed_menu_only` rejects an id that is not on the menu. The day after a high recovery cost may only be easy. The day after a moderate or high recovery cost may not be another hard day (dose 1.0). Supporting dose 0.4 is named in the constraint text. No capacity in `capacities.yml` has dose 0.4, so that branch does not match a current capacity row. Speed endurance cannot follow speed endurance until the gap in the rule has passed. `prefer_gap` prefers a limiting capacity the ledger shows as low or decaying. With `goal.yml` as written, limiting capacities are unknown, so that preference does not fire on the stock goal. `prefer_variety` prefers a capacity not deposited in the last three days. A remaining tie uses the day-after-hard recipe when yesterday was moderate or high, then the ledger's capacity order, then a recipe that calls itself the default or the reference, then the lowest template id.

`allowed_workouts()` takes a day and a list of candidate ids and returns the ones that pass those absolute rules. Preferences are not applied. The reason code is `workout_allowed`. It does not pick the one id `prescribe()` would choose.

Does not build a season, call `adapt()`, classify a workout, call a model, call Intervals, or write a planned file. Does not invent a template id.

### `engines/classify.py`

Labels one normalized session. If-then rules. No model.

Reads the laps `normalize()` returns, the reference 800 from `reference_800()`, and the bands in `rio/v0.3/pace.yml`. Those bands meet: every pace ratio sits in one of them. It does not read `docs/goal.md`. When the caller passes no athlete, the Profile mark is `current_mark` in `rio/v0.1/goal.yml`. The session date is the `on` argument when the caller passes one. Near the reference 800 is within 5 percent of the race band. Aerobic power on 600–1000 m reps is at or slower than the aerobic-power line at that reference 800, and not slower than 1.40 times the reference. A pace faster than that line is not aerobic power. A ratio within the rep tolerance share of the anaerobic band is anaerobic capacity when the work is 500–600 m or a broken 800. The threshold line is the line at the reference 800. A ratio within the rep tolerance share of that line is threshold when the work is a cruise longer than 800 m. Talkable is at least 1.90 times the reference. A continuous run at or slower than the easy cutoff is easy, including the fallback easy pace, which is the easy band times the reference. A continuous run that no earlier rule claimed takes the band that contains its pace. The v0.3 contract in `docs/pace-bands.md` is the shared bands. This file still uses `1.40` and `1.90` for the two private labels. It prints the pace file's ontology version. The stored classification version stays `v0.1`.

Writes `family`, `reason_codes`, `confidence`, and `ontology_version`. Confidence is `high` when one rule matches and `unsure` when the family is `unsure`.

The rules, in the order they are tested:

- Most work steps 60–150 m and rest longer than 2 minutes: max velocity.
- All work steps 200–300 m, rest longer than 2 minutes, pace near the reference 800: speed.
- All work steps 300–500 m, rest 60–120 seconds, pace near the reference 800: speed endurance.
- All work steps 500–600 m at the anaerobic band, or a broken 800 (an 800, or steps from 400 m through 800 m that reach 800 m) at that band: anaerobic capacity. Straight 400 m reps are not this family. Reason codes are `work_500_600m` or `broken_800`, plus `pace_band_anaerobic`.
- All work steps 600–1000 m, pace at or slower than the aerobic-power line and not slower than 1.40 times the reference: aerobic power. The reason codes are `work_600_1000m`, `pace_strong_slower_than_reference_800`, and `pace_line_aerobic_power`. A session the anaerobic-capacity rule or the threshold rule already claimed is not aerobic power.
- Every step at least 800 m and one step longer than 800 m, pace on the threshold line: threshold. A straight set of 800s is not a cruise. Reason codes are `cruise_longer_than_800` and `pace_line_threshold`.
- One lap, rest 0, pace at or slower than the easy cutoff: aerobic.
- One 800 m at or faster than the near band around the race band: race readiness.
- One lap, rest 0, when no earlier rule matched: the band that contains the pace. The reason code is `continuous_pace`. Steady adds `pace_band_steady` and the family is `steady`. Aerobic power adds `pace_line_aerobic_power`. Threshold adds `pace_line_threshold`. Anaerobic adds `pace_band_anaerobic`. Easy adds `pace_easy_cutoff_1_55`. The rules above still win when they match, including a cruise on the threshold line and a run at or slower than the easy cutoff.

Empty laps are `unsure` / `no_pattern`. Missing rest is `unsure` / `rest_missing`. Two rules at once is `unsure` / `conflicting_rules`. A continuous run with a pace is not `unsure` because of that pace. Anything else is `unsure` / `no_pattern`.

Anaerobic capacity and threshold are the rows already named in `capacities.yml`. Steady has no capacity row. A 600 at the anaerobic band is anaerobic capacity, not aerobic power. A rep faster than the aerobic-power line that is not on the anaerobic band stays `unsure`. A continuous run at that pace takes the band that contains it. Does not read the ledger, the season, or Intervals. Does not write a file. Does not turn `confidence` into a readiness score. Does not store `score`, `probability`, or `readiness`.

### `engines/normalize.py`

Turns an adapter payload into work laps.

Reads a dict or a list. Lap lists may be named `laps`, `intervals`, `steps`, or `workout_steps`. Distance may be meters, kilometers, or miles. Time may be seconds or `h:mm:ss`. Pace may fill seconds when distance is known. Warm-up and cool-down roles are skipped. Rest and recovery roles, and a following zero-distance step, attach rest to the previous work lap. A repeated `laps` count expands one lap that many times. One blank lap can inherit activity-level distance, time, rest, and pace.

Writes `{"laps": [...]}`. Each lap has only `distance_m`, `seconds`, and `rest_s`. A missing rest stays `None`. Zero is a real rest.

Does not copy label fields (`family`, `expected_family`, `classification`, stimuli, `ontology_version`, and the other names in `LABEL_KEYS`). Does not classify. Does not call the network. Does not write a file.

### `engines/support_rules.py`

Classifies one support session and returns the constants for that session. Rules only.

Reads `rio/v0.3/support.yml`. ACSM rest and the Behm stretch bounds are in that file. The support-domain flags are read from `rio/v0.3/pace.yml`. A bad support file fails at load. `print_ontology_version()` prints the pace file's version. A classification stores `ontology_version` `rio/v0.3`.

`classify_support` reads one session: the part, the exercises, an optional rest between sets, and an optional stretch block. It writes one family (`strength`, `hypertrophy`, `power`, `endurance`, or `stretch`), reason codes, confidence (`high` or `unsure`), and the isometric tag. A hold, logged as seconds rather than reps, sets the tag. Reps that all sit in 1–6 are strength, including a session of six reps. Reps that sit in 6–12 and are not all inside 1–6 are hypertrophy. Reps past 15 are endurance. A plyo or power part is power. A stretch block, or a stretch part, with no rep-counted work is stretch. The part `strength` is the resistance block from the support log. It does not by itself pick the heavy-load family. Two families is `unsure` / `support_conflicting_rules`. A list of sessions, a week, or a frequency is `unsure` / `support_programme_refused`.

`prescribe_support` returns the constants for that one family. Strength, hypertrophy, and power copy the rest window. Endurance copies the rep bound and the rest bound. Stretch copies the three Behm seconds. The row has `session_count` 1, `programme` false, `running_meters` 0, and `hard_sessions` 0. It does not return a week, a frequency, or a second session.

Does not call a model. Does not write `score`, `probability`, or `readiness`. Does not place a running template. Does not read Strava. Does not write the support log.

### `engines/ledger.py`

Holds classifications in a Python list on the `Ledger` object.

Reads `capacities.yml` and `goal.yml` through `load_paper()`. `record_fixture()` reads one YAML fixture with `parse_fixture()`, classifies it on the `on` date against that ledger's profile mark, and stores one entry. The session date is `on`, because fixture files have no date. Source is the `source` on the fixture. `record_fixtures()` does that for every `*.yml` directly in `tests/fixtures/` (not the planned, intervals, or shares subfolders).

Writes entries in memory. A capacity family copies dose, expression window, decay, and recovery cost from that row, plus ontology version, source, date, and reason codes. Every family `classify()` returns is stored, including `unsure`, which has no capacity row and no dose. The support domain from `rio/v0.3/pace.yml` is stored the same way: no dose, no windows, `domain` `support`, the three flags from that file, and reason code `pace_support_domain`. A support family from `classify_support` is stored the same way, plus the isometric tag, `running_meters` 0, and `hard_sessions` 0. A family with no capacity row also carries `ledger_family_stored`. A `rio/v0.3` entry carries `ledger_version_kept`. `deposits_on()` returns which capacity deposits are still inside the expression window and which are inside the decay window. Day 0 is the entry date. The spans are inclusive. The support domain, a support family, and `unsure` are left out of both lists. `load_paper()` is also what the season uses to read the weights file.

Does not write SQLite, even though `db/schema.sql` has `classifications` and `ledger_entries` tables. Does not accept a family the classifier, the capacity paper, the support domain, and the support families do not name. Does not call Intervals. Does not change `goal.yml`. The Goal page and prescribe see `unknown` for target date and limiting capacities because that is what the file says. Each `record()` reads `rio/v0.3/pace.yml` and `rio/v0.3/support.yml`. The stored version is the one on the classification, `v0.1` or `rio/v0.3`. Recording another entry does not change an older entry's version. `print_ontology_version()` prints the pace file's version. A classification that carries `score`, `probability`, or `readiness` is rejected. `reject_score` is unchanged.

### `engines/explain.py`

Writes one paragraph. This is the only file that may call a model.

Reads a classification (`explain`), or a template id plus prescription reason codes plus the four `goal.yml` fields (`explain_prescription`), or a template id plus reason codes (`explain_decision`). Reads environment variables `RIO_EXPLAIN_API_KEY`, `RIO_EXPLAIN_MODEL`, and `RIO_EXPLAIN_BASE_URL`. Optional price variables are `RIO_EXPLAIN_INPUT_USD_PER_MILLION` and `RIO_EXPLAIN_OUTPUT_USD_PER_MILLION`. Optional `RIO_EXPLAIN_SPEND_PATH` pins the spend file. Otherwise, when the service role is configured and migration 011 is present, spend is the `explain_spend` row. Before that SQL, or when the path is set, spend is `data/explain_spend.json`.

Writes one paragraph under 60 words. When the API settings are missing, the call fails, the paragraph fails its checks, or the spend cap would break, the original restatement is returned. A successful call reserves a worst-case cost, then replaces it with the call's cost. The cap is $25, stored as microdollars. Default prices are $150 and $600 per million tokens so the record reaches $25 before a typical invoice does.

The classification paragraph must keep the family and every reason. The prescription and decision paragraphs must keep the template id and must not add reps, distances, rest, or interval math. A different template id is dropped.

Does not choose a template, classify a session, or adapt a plan. Does not run on Dashboard, Calendar, Library, Activity data, Progress, Weekly, Season, Session, Settings, Ledger, or Goal. Session says it does not call a model.

### `engines/accept.py`

Records a yes for a template prescribe already chose.

Reads a template id, recipe parameters, reason codes, and a placeholder date. Checks the id and the parameters against the menu. `accept_fixture_prescription()` builds a ledger from `race_800.yml` recorded on 2026-10-16, prescribes on 2026-10-17, and accepts the first row.

Writes `tests/fixtures/planned/<template_id>.yml`. The row fields are `template_id`, `parameters`, `placeholder_date`, `ontology_version`, `source` (`fixture` only), and `reason_codes`. The placeholder date cannot be today. Running the file prints that YAML.

Does not choose the workout. Does not write the ledger. Does not call Intervals. Does not read or write the season plan. The Streamlit Decisions page only reads the file. It does not call `accept()`.

## Adapters

### `adapters/__init__.py`

The package no longer contains an activity client. Strava is the activity source in the running app. The activity-sources impact note names Intervals.icu as the hub behind a flag and keeps Strava demoted. This package still has no client.

### Local workout files

`ui/last_session.py` `to_normalize_input()` builds `{"intervals": [...]}` from `icu_intervals` in a JSON file already on disk. Distance stays meters on `distance_m`. `elapsed_time` becomes `seconds`. `moving_time` is not a fallback. `RECOVERY` becomes role `rest`. `WORK` becomes `work`. Other types are lowercased so warm-up and cool-down still match the skip roles in normalize. Missing and null fields stay off the step. Label fields are not copied. Laps are not dropped, merged, or filled in. Nothing is requested from the network. Does not call prescribe, the season, explain, or the UI.

## Database

### `db/schema.sql`

SQLite tables and no seed rows: `ontology_versions`, `athletes`, `goals`, `workouts`, `workout_steps`, `classifications`, `ledger_entries`, `prescriptions`. `workouts.source` may be `fixture` or `intervals`. Foreign keys are on.

### `db/load.py`

Apply the schema and load fixture workouts.

Reads `db/schema.sql` and every `*.yml` or `*.yaml` directly in `tests/fixtures/`. Parses flat key-value lines. Counts files in `data/seed` that are not hidden and not `.gitkeep`. That folder is not in the tree, so the count is zero.

Writes `data/rio.sqlite`. The file is deleted and recreated on each run, including journal sidecars. Inserts one athlete named Athlete, then one `workouts` row per fixture (`source` `fixture`, title from the file stem, note from `note` and `detail`) and one `workout_steps` row per lap. Elapsed time includes rest between reps and not a rest after the last rep. Prints the seed count, the athlete name, the workout count, the step count, and the database path.

Does not classify, does not call a model, and does not insert goals, ontology versions, classifications, ledger entries, or prescriptions. Does not read Intervals. The UI imports only `parse_fixture` and `fixture_paths` from this file. It never opens the database. `*.db`, `db.sqlite3`, and `data/rio.sqlite` are gitignored.

## UI shell

`ui/streamlit_app.py` is the app. `st.navigation` runs the pages below. The nav is hidden and the app draws its own links. Every page is wrapped so that a visit with the four URL inputs rebuilds the plan through `sequence()`, restores this browser's record, pulls activities when that page should, and writes the record back.

URL fields for a plan are `current_time`, `start_date`, `goal_time`, and `goal_date`. Session links add `date`. An extra activity link adds `activity`.

Browser key is `rio.plan.v1` plus those four strings. The payload is JSON: `marks` by week number, `actuals` by date, and `activities` when any were stored. Another browser opening the same URL rebuilds the plan and finds no record of its own.

Pull rules inside the wrapper:

- Dashboard, Weekly, Session, Progress, and Activity data restore stored Strava rows.
- When Strava is not connected, the page sets the notice `Strava is not configured.` and does not fetch runs.
- A connected account does not fetch again inside this wrapper. Marks are applied by the Strava sync.
- Opening one of those pages again in the same session does not repeat the check.

Marks the user taps on Season or Weekly call `adapt()` for that week. A result on Session calls `judge()` and then the same adapt. Settings can require a confirm step before either of those. Auto-adapt does not use that confirm step.

Display preferences live in the Streamlit session: units (`km` or `miles`), show template ids, compact CSS, date format (`iso` or short), confirm before adapt, and a notifications toggle. Notifications are stored and the page says nothing is sent. Preferences are not written onto the plan and are not passed into `adapt()`.

The page banner `SYNTHETIC / DEMO` is on the season pages. Last Session and Activity data use `SYNTHETIC / FIXTURE` when the file or the stored name says synthetic.

Does not classify inside the season pages. Does not call explain except on Last Session, Next, and Decisions. Does not write SQLite or a plan file.

### Pages

**Start** (`page_start`, default). Four inputs. Generate season calls `sequence()` and opens Season with those inputs in the URL. A bad input stays on the page with the error. `1:75` is refused. An 800 outside 1:30–4:10 shows `An 800 is between 1:30 and 4:10.` Does not adapt. Does not read `docs/goal.md`.

**Dashboard** (`/dashboard`). From the stored plan: the next session on or after today, days until the goal, the current phase, the last week mark, and one focus line from this week's primary templates. Extra activities in the last 14 days are listed. Opening the page reads those 14 days and can store a mark for an unmarked quality day before the page draws. Does not call explain.

**Calendar** (`/calendar`). One month of the stored plan, Sunday–Saturday. Opens on the month that contains today. A session day gets a short label and links to Session. Race is only `rr_800_r0_x1`. Does not call explain or `adapt()`.

**Library** (`/library`). Every template `load_menu()` returns. Search matches name, id, or capacity. Capacity and phase narrow the same list. Phase membership comes from the season's phase lists, plus the easy day in every phase and the long runs in phases 1–7. A row opens a focus card over the list (`GET /library/{id}`): name, description, sets and reps, Steps when the recipe is a ladder or pyramid, then purpose and pace. On a phone the card is a sheet. On a wide screen it is a centred card. It opens in 250 ms. A same-origin clip sits under the name: a poster and a Play control, and `media-src` is `'self'`. Close, back, Escape, and a backdrop press dismiss it. There is no Add to today. Does not add templates. Does not call explain.

**Last Session** (`/last-session`). The Next page reads one fixture YAML file, then `normalize`, `classify`, and `explain`. The parked Streamlit page can also read a JSON file from `tests/fixtures/intervals`. That JSON path runs `to_normalize_input`, then the same three. The shared API does not serve those JSON files. Explain spend stays capped at $25.

**Activity data** (`/activity`). After the 14-day pull, or a full pull from Refresh: one row per matched session with a date, a template or label, WORK meters, and average heart rate. A line is weekly completed WORK meters. A dot is each matched row that has an average heart rate. A second table lists every stored activity that has an activity distance or an average heart rate. An unmatched row is labeled extra. Warm-up and cool-down stay out of WORK meters. Template meters are not used. A local JSON file can fill a planned day that has a result ref and no matched work meters. A Strava-derived distance, heart rate, or zone second stays off the completed-work total, the volume line, and the heart-rate chart. The run stays in the list. Detail groups for distance, elapsed time, the interval table, max heart rate, zones, decoupling, and stream samples say `not pulled.` because those samples are not in the stored row. Does not call explain. A confirmed or rio-owned match can call `adapt()` through auto-adapt. An unconfirmed Strava match does not.

**Next** (`/next`). One fixture, recorded yesterday on a fresh ledger, then `prescribe()` as of today. Shows the template id, the day, the recipe parameters, the reason codes, and `explain_prescription`. Does not write a planned file and does not touch the season.

**Decisions** (`/decisions`). Reads one planned YAML file. Shows the stored acceptance fields and `explain_decision`. Does not call `accept()` and does not call prescribe on that visit.

**Ledger** (`/ledger`). Records all four fixtures as of today and shows deposits, emerging, and decaying. Banner `FIXTURE` when any source is fixture. The list disappears when the process stops. Does not call explain.

**Goal** (`/goal`). The four fields of `rio/v0.1/goal.yml`. Does not show `docs/goal.md`.

**Progress** (`/progress`). One row per plan week: phase, status, days remaining, and completed WORK distance. The week that contains today is current even if it has a mark. Another marked week is done. An unmarked week after today is upcoming. A past week with no mark has a blank status. Volume is loaded file distance overridden by a matched activity's WORK meters. A Strava-derived WORK distance is not that volume, and a Strava-derived heart rate is not a dot. A day with neither is 0. A line plots that weekly distance. Dots are matched activities that have an average heart rate, clipped to the season. Opening the page reads the last 14 days. An unconfirmed Strava match does not store a mark. A confirmed row can. Does not call explain.

**Weekly** (`/weekly`). One week of the plan, defaulting to the week that contains today. Recap shows sessions with a stored result, the marks, this week's WORK volume beside the week before, and one sentence if the next week already carries an adapt reason code. Recap volume leaves out a Strava-derived distance. The matched run stays listed. Day cards link to Session. A matched day shows that activity's rep times, WORK distance, and heart rate. Extra activities in the week are listed. Opening the page reads the last 14 days. The stored week mark is read-only. The recap itself does not call `adapt()` or explain.

Went well and to watch are rules in `ui/week_review.py`, on `week_reviews` from `plan_view`. A finished week is included. The current week is included once today is after Thursday. A split within 2% of its target went well. The 2% line stays went well. A split more than 5% off its target is to watch. The 5% line itself is not to watch. A line counts a typed result, a Done tap, a rio manual run, a bike swap, or a confirmed row. A matched Strava run does not, and an unconfirmed fill does not. Removing those rows changes no line. The same inputs give the same lines. Missing data is the word Unknown. Easy days add one line. All of them done says `Easy days done (3 of 3).` under went well. Skipping one says `2 of 3 easy days done.` under to watch. The same words use the week's own counts when that count is not three. The line is hidden in a taper week and when an easy day in that week is still ahead. A matched Strava run does not finish an easy day, and an unconfirmed fill does not. A Done tap, a rio manual run, a bike swap, a typed result, or a confirmed row does. The long run and a race day are not easy days. The review does not carry a grade, a score, a probability, or a readiness value. Reason codes are `week_review_closed`, `week_review_open`, `week_review_unknown`, `week_review_within_2`, `week_review_beyond_5`, `week_review_between`, `week_review_done`, `week_review_logged`, `week_review_bike`, and `week_review_easy_days`.

**Season** (`/season`). The plan grouped by week, Sunday through Saturday, with the calendar date. A row opens Session. Reason codes are in an expander. The stored week mark is read-only. Does not record workouts by itself.

**Session** (`/session`). One planned day, or an extra activity opened by id. Shows the plain workout text, the recipe structure, the target outcome, then the warm-up notes. Those notes are not stored on the session, so `adapt()` never reads them. The parked Streamlit page reads them from `engines/warmup.py`: an easy day is a short jog, a race day is the 45, 30, 20, 12, and 5 minute warm-up and the cool-down, and other days keep the pre-warm-up, the drills, the strides, and the core. The Next page keeps its own copy of the notes. Tuesday and Thursday quality, other than an `aer_` id, take one time per rep. A continuous session takes one time. The numbers stay editable. Filled times go through `judge()`. A pasted list of splits is read by `read_paste` and shown as chips. Nothing from that paste is saved until the athlete confirms the chips. A paste into a rep box uses that same confirm. Typed times still save as you type, and still ask first when confirm before adapt is on. Opening the page reads the last 14 days. A matched quality day's stored WORK times fill the boxes and stay editable. A matched activity shows those rep times, the completed WORK distance, and the average heart rate beside the template, under Logged run. The Next page does not offer a local JSON file. The parked Streamlit page still can. Does not call explain.

**Settings** (`/settings`). The display preferences above. Confirm sits in front of a hand-entered result and a timed Done. It does not confirm a week mark, because that write is gone. Nothing here is written onto the plan.

## Supporting UI modules

### `ui/plan_store.py`

Share a plan by its four inputs. Marks, actuals, and activity matches stay in the browser.

Reads query params or a dict with `current_time`, `start_date`, `goal_time`, `goal_date`. Dates must be real `YYYY-MM-DD`. Each field is at most 40 characters. Reads a JSON string from localStorage.

Writes the storage key, the URL dict, and a stable JSON object. Marks must be `on_track`, `not_hitting`, or `smashing`. An actual must have a template id, one of those marks, a non-empty numbers list, and text. Optional `slots` and an Intervals id or filename (`intervals`, at most 120 characters). An activity row must have a date, an id, a matched flag, and a name. Optional start, template id (only when matched), heart rate, activity distance, WORK meters, and rep times. Unknown fields, scores, and junk are left out. An empty activity list is omitted so an older record still loads.

Does not write a file, an account, or the network. Does not call a model. The JavaScript bridge that talks to `localStorage` lives in `streamlit_app.py`, not in this file.

### `ui/activities.py`

Match stored activities by date. Strava is the only source in the running app. The activity-sources impact note is the later rule: only a rio record or a runner-confirmed row counts. This module still matches stored Strava rows.

Reads the plan's sessions, today's date, and optional stored rows. Uses `work_elapsed`, `work_distance`, `activity_distance`, and `activity_heart_rate` from `last_session.py` on rows already in memory. It does not call an activity service.

Writes a list of reduced activity dicts from records already in memory. `merge_activities` replaces stored rows inside a date window and keeps rows outside it. The same id keeps one row.

Matching: group by the calendar date on `start_date_local` (then `start_date`, then `date`). The earliest activity whose type is `run` fills a planned date. A date with no run uses the earliest activity. Every other activity that day is extra (`matched` false). A date with no planned session is extra. A matched row copies the planned template id, WORK elapsed times (at most 32), WORK distance, activity distance, and average heart rate. Warm-up and cool-down stay out of WORK distance. A failed detail read keeps the listed summary. A failed list becomes `PullError` and the caller keeps the old record. The 14-day pull stops after 40 listed rows, newest first. The history pull reads every listed row.

Does not call engines, explain, or `adapt()`. Does not write a file. Does not fetch runs.

### `ui/auto_adapt.py`

Judge a matched quality day and adapt later weeks.

Reads the plan, stored activities, stored actuals, the goal time in seconds, and optional base plans. A quality day is Tuesday or Thursday and the template id does not start with `aer_`. The first matched activity on that date is the one that counts. If its template id is set and differs from the session, it is skipped. A day that already has a mark is left as stored. Empty and missing rep times are ignored. Rep times go through `fit_slots` and `judge()` with the same 3 percent band as a hand-entered result.

Writes a new plan, a new actuals dict, and the week marks just applied. The caller's plan and actuals are not changed. `bases` keeps the plan from before that week's results, so a later mark does not adapt an already adapted plan. Weeks are applied from earliest to latest. `not_hitting` wins, then `smashing`, otherwise `on_track`, which leaves later weeks as written. The actual stores the text, the numbers, the mark, the template id, the slots, and the activity id when it fits.

Does not call Intervals. Does not call a model. Does not mark recovery days, long runs, or extra activities. Does not change a day that already has a mark.

### `ui/result.py`

Turns one entered result into `on_track`, `not_hitting`, or `smashing`.

Reads a template id, a text result, and a goal 800 time. The id's trailing `_meters_rrest_xreps` supplies the rep length and the box count. Text may be times, one distance, or a distance with times. `goal_seconds()` reads an 800 through `engines/time_parse.py`. A leading `3 × 800` is structure and is not graded as a time.

Writes `{numbers, mark}` or `None`. `None` means empty or unreadable, and the caller ignores it. Times are compared with goal 800 pace over the rep, or over the distance written in the text. The average of the times is the actual. A distance alone is compared with the rep length. Within 3 percent is on track. The 3 percent line itself stays on track. Slower or shorter is not hitting. Faster or longer is smashing.

Does not call `adapt()`. The Session page does that after a successful judge. Does not read a file or the network. Does not produce a score.

### `ui/race_gap.py`

Compares four typed cumulative splits with `race_splits`.

Reads a goal 800 and four clocks. A clock is `m:ss.t` or a bare number of seconds. One pasted list uses `read_paste`. The four times have to increase. Each gap is the 200 m from the previous split, and the first gap starts at 0. The model gaps are the same differences on the `race_splits` clocks. Within 3% of that model gap is `on_track`. The 3% line itself stays on track. Slower is `not_hitting`. Faster is `smashing`. The family is the pace band of the typed gap against the 800 those splits used. The model gap's family is stored beside it. A 2:00.0 goal typed as 27.5 / 58.0 / 1:29.0 / 2:00.0 is on track at max velocity, race readiness, speed endurance, and speed endurance.

Writes that row, with `ontology_version` `rio/v0.3` and the race-split reason code. Each gap stores its mark code and `race_gap_family_<family>`. A lap dict, a Strava row, and a list of laps return no gaps and `race_gap_strava_refused`. The times on those laps are not read. Anything else that is not four typed splits returns no gaps and `race_gap_not_typed`. A goal `race_splits` refuses still raises.

Does not call a model. Does not read Strava, Intervals, or a file. Does not write a score, a probability, or a readiness value. Does not change the plan.

### `ui/last_session.py`

Open one local Intervals JSON file. Display input only.

Reads `tests/fixtures/intervals/*.json`, or a path the caller passes. `open_intervals()` returns the normalize payload plus a date when the activity has one, and a synthetic banner when the file says so. `quality_fill()` returns WORK elapsed times and the activity id, or the filename when there is no id. `loaded_distances()` and `activity_by_ref()` resolve a stored id or filename back to a file in that directory. The ref has to belong to that day's template.

Writes nothing. The read stays on disk. WORK distance sums WORK interval distances. Activity distance is the activity `distance` field and is not used as the volume. Average heart rate is `average_heartrate` on the activity. Lap heart rates stay on the laps. `moving_time` is not a stand-in for elapsed time. A WORK interval with no elapsed time is an empty slot.

Does not call the network. Does not classify. The page that calls it does.

### `ui/activity_data.py`

Matched Intervals workouts, for display.

Reads stored activity rows, plan sessions, optional file distances and file heart rates, and a date format. `activity_view()` builds four groups from one stored row using the field-map labels.

Writes session rows, an all-activities list, heart-rate points, and weekly WORK meter totals. Newest start first. A matched activity with no work meters and no heart rate is left off the session list. An activity with no distance and no heart rate is left off the all-activities list. Weekly totals are empty when no row has work meters, so the page draws no line. A date outside the season is left out of the weekly totals.

Does not call Intervals, a model, or `adapt()`. Does not treat template meters as completed work.

### `ui/dashboard.py`

Display fields for Dashboard.

Reads the stored plan, the marks, and today. Writes the next workout on or after today, days until the goal (zero once the goal date has passed), the phase of the week that contains today, the latest week mark, and one focus line. An easy week says so. Otherwise the line names primary templates in date order. A taper with no primary work says it stays fresh.

Does not pull activities, adapt, or call a model. Extra activities are rendered by the page, not by this module.

### `ui/race_week.py`

The goal-race checklist on Today (`/home`).

Reads today, the goal date, and the plan's `race_checklist`. Writes the card for D−7 through D0, and the next stored checklist when a tick or a start time is accepted. The card is hidden before D−7 and the day after the goal. A smaller race is not listed. Morning rows use 45, 30, 20, 12, and 5 minutes before the start, the same countdown as the race warm-up. Those rows say "45 min before" until a start time is stored, then they say the clock time. Ticks and the start time live on `race_checklist` and stay when `adapt()` rebuilds later weeks. A score, a probability, or a readiness value is refused and is not stored.

Reason codes: `race_checklist_goal`, `race_checklist_window`, `race_checklist_before`, `race_checklist_after`, `race_checklist_clock`, `race_checklist_clock_waiting`, `race_checklist_ticked`, `race_checklist_unticked`, `race_checklist_start`, `race_checklist_start_cleared`, `race_checklist_closed`, `race_checklist_unknown`, `race_checklist_refused`.

Does not call a model. Does not change a template, a constraint, or a weight, so the ontology version stays. Does not add a migration. `POST /seasons/current/race-checklist` is the tick route.

### `ui/races.py`

Smaller races on the stored plan.

Reads the plan and one day. Writes `races` and replaces that day's session. `add_race` stores the workout that was on the day and writes one race row. `delete_race` puts that workout back. `move_race` restores the old day and replaces the new day. Every other day stays. A smaller race is under 800 m. The goal date stays the 800. The race session is `rr_{meters}_r0_x1`, with reason code `smaller_race` and target `Hit: race {meters} m.` The season rules still measure the workout that day replaced, so the distance caps and the phase menu see that workout. `adapt()` leaves the race on its day. A coach lock on that same day leaves the race, and the reason is `adapt_race_day`. An NF-05 replay keeps `races` and puts the race back on that day. A smaller race day is not a quality day, so a rio-owned manual run on it does not mark the week. A score, a probability, or a readiness value is refused and is not stored.

Reason codes: `smaller_race`, `smaller_race_added`, `smaller_race_moved`, `smaller_race_deleted`, `smaller_race_bound`, `smaller_race_refused`, `smaller_race_unknown`, `smaller_race_goal`.

Does not call a model. Does not change a template, a constraint, or a weight, so the ontology version stays. Does not add a migration. `POST /seasons/current/races`, `PATCH /seasons/current/races/{id}`, and `DELETE /seasons/current/races/{id}` are the routes.

### `ui/calendar.py`

One month of the stored plan.

Reads sessions and a month. Writes month titles, the opening month, short labels, and Sunday–Saturday grids. Days outside the month stay in the grid and carry no session. Labels: Race for `rr_800_r0_x1` and for a day whose reason codes include `smaller_race`, Race readiness for other `rr_` ids, Long for the long-run ids or the long-run reason code, Easy for other `aer_` ids, Speed for `spd_` and `mv_`, and Threshold, Aerobic power, Speed endurance, or Anaerobic for the other prefixes.

Does not adapt, classify, or call the network.

### `ui/library.py`

The frozen menu as a searchable list.

Reads the menu dicts and the season's phase lists, long-run ids, and recovery id. Writes rows with id, name, capacity label, family, and phases, and a filtered copy of those rows.

Does not load the YAML itself. The page calls `load_menu()`. Does not change the menu.

### `ui/progress.py`

Week rows and two charts.

Reads the plan window, marks, today, and a date-to-meters map. Writes week rows (`done`, `current`, `upcoming`, or a blank status), a volume SVG, and a heart-rate SVG. Current wins when the week contains today. Volume is the meters it was given. Template meters are not read here. Heart-rate dots are the points it was given, limited to the season weeks.

Does not pull activities or call `adapt()`.

### `ui/recap.py`

One selected week: what was recorded, and what the next week already says.

Reads that week's sessions, actuals, marks, and distances. A session counts as completed when that day has a stored result for the same template. A week mark with no results still counts as marked. Volume is this week beside the week before, from the distances it was given. The next-week sentence is fixed words for the first matching adapt code already on the following week: easy week, harder session, moved back, or advanced. Otherwise the next week stays as written. The last week says so.

Does not call `adapt()`. Does not call a model.

### `ui/week_review.py`

Went well and to watch for one selected week.

Reads the week's sessions, stored results, rio manual runs, bike swaps, prescribed rep seconds, today, and the season start. A finished week is open. The current week opens after Thursday. A split within 2% of its target is went well. A split more than 5% off is to watch. A typed result, a Done tap, a rio manual run, a bike swap, and a confirmed row can supply a line. A matched Strava run and an unconfirmed fill cannot. Missing data is Unknown. The same inputs return the same lines. Easy days add one line: `Easy days done (N of N).` when every easy day is done, and `K of N easy days done.` under to watch when one or more are not. The line is hidden in a taper week and when an easy day is still ahead. A race day and the long run are not easy days.

Does not call `adapt()`. Does not call a model. Does not write a grade, a score, a probability, or a readiness value.

### `ui/settings.py`

Display preferences.

Reads a loose dict. Writes a complete preference dict, defaulting unknown values. Also formats dates and rewrites km or meter text for display in miles. The stored plan stays in meters. A statute mile is used only for that rounding.

Does not write the plan, call `adapt()`, or send notifications.

## Tests

Tests are plain Python assertions. They do not start Streamlit and they do not call Intervals unless a test patches the HTTP client. Several tests also assert that explain's spend cap constant is still $25. `tests/test_time_parse.py` and `web/lib/time-parse.test.ts` both read `tests/fixtures/time_parse.json`. `tests/test_paste_splits.py` and `web/lib/paste-splits.test.ts` both read `tests/fixtures/paste_splits.json`.

`tests/test_season.py` checks phase lengths, dates, the 10 percent rule, calendar dates, quality weights, a 17-week season, a short season, and adaptation.

`tests/test_prescribe.py` runs prescribe on the four fixture ledgers.

`tests/test_fixtures.py` classifies the four YAML fixtures and checks the expected family.

`tests/test_accept.py` accepts the race fixture prescription and checks the planned row.

`tests/test_explain.py` checks classification prose, prescription prose, and decision prose, including a wrong template id, invented structure, missing goal fields, and the spend cap. The cap tests use a temporary spend file.

`tests/test_intervals_adapter.py` checks the two synthetic JSON files, the lap converter, config and HTTP errors, and the CLI. Network calls are patched. The recovery fixture classifies as speed endurance. The autosplit fixture is `rest_missing`. `--file` does not use the network. `--save-json` writes the fetched body. `--save-json` without a fetch is rejected.

`tests/test_activities.py` checks the 14-day window, the history range, date matching, WORK times, volume, heart rate, the 40-activity cap, a failed detail, a failed list, `.env` aliasing, and that a pull does not spend.

`tests/test_activity_data.py` checks matched rows, the not-pulled detail groups, the all-activities table, weekly WORK meters, file fallback, heart-rate labels, and that the page path does not spend.

`tests/test_auto_adapt.py` checks that a matched quality day adapts later weeks, that not hitting wins, that a hand mark stays, that on track leaves later weeks, and that recovery, the long run, extras, and empty reps do not adapt.

`tests/test_last_session.py` checks the JSON directory, the synthetic banner, a bad file, WORK times, distance, heart rate, and that the page stays offline.

`tests/test_plan_store.py` checks the four URL inputs, the storage key, the marks and actuals round trip, the Intervals ref, pulled activities, and that the store does not leave the browser.

`tests/test_result.py` checks the 3 percent band, distance, ignored input, rep boxes, and that two results adapt once.

`tests/test_engine_progress.py` checks plan weeks, today's 800 at the start of phase 7, the anchor, the 0.5 percent ceiling, the 21-day hold, no decay, and the reset. `tests/test_progress.py` is the display module.

`tests/test_dashboard.py`, `tests/test_calendar.py`, `tests/test_library.py`, `tests/test_progress.py`, `tests/test_recap.py`, and `tests/test_settings.py` check those display modules against a plan from `sequence()` or against fixed rows.

There is no test module for `db/load.py`. There is no separate test module for `normalize.py`. Its behavior is covered through classify, the adapter tests, and Last Session.

## What is wired, and what is only on disk

Wired into the running app: the season builder and `adapt()`, the menu, the weights file, the browser store, the activity pull, matching, auto-adapt on Dashboard, Weekly, Session, Progress, and Activity data, hand-entered results, local Intervals JSON for Last Session and for Session boxes, classify and normalize on Last Session, prescribe on Next, the planned YAML file on Decisions, the in-memory ledger on Ledger, `goal.yml` on Goal, and explain on the three prose pages. F6a is wired: totals, counts, averages, trends, zone breakdowns, and learned values leave Strava-derived numbers out, and that response carries `activity_strava_excluded`. An unconfirmed Strava sync does not apply a mark. There is no manual-run table and no Intervals.icu client.

Present and used by a script, not by a page: `db/load.py`, `engines/accept.py` as a writer (the page only reads what it wrote), and the stdout helpers on season and prescribe.

Present and unused by the engines and the app: `rio/v0.1/events.yml`, `rio/v0.1/adaptations.yml`, and `docs/phase0_log.md`. `tests/labeled_sessions.yml` is read by two tests that check it stayed empty. The SQLite tables for goals, classifications, ledger entries, and prescriptions are never inserted. The schema allows an Intervals workout source. No loader inserts one.
