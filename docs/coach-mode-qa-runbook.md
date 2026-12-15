# Coach mode QA, rollout, and rollback

Use this on a test Supabase project and a test deploy. Do not run it against production, and do not paste athlete rows, tokens, heart-rate samples, or health notes into a ticket or into git. Accounts in the steps below are ones you create for the test. The automated fixtures use example.com addresses and fixed UUIDs. They are not people.

Coach mode stays off until the flags in the rollout section are set. Signup stays athlete. The coach role is set by hand in Admin. Admin is a separate gate from that role.

## What the automated checks cover

`tests/test_team_rls.py` applies the migrations, including `023_teams.sql`, `024_coach_writes.sql`, `033_coach_read_runs.sql`, `034_coach_write_routes.sql`, and `041_team_notices.sql`, on a local database named `rio_team_rls` when `psql` can open Postgres. It stubs `auth.uid()` and the `anon`, `authenticated`, and `service_role` roles, then `SET ROLE authenticated` so the policies apply.

- The two-user case is the coach and that coach's athlete: reads, denied direct writes, an exercise that does not change the plan or the marks, the athlete's log, a share change, an invite, notices, and removal.
- The three-user case adds the athlete on the other team, that team's coach, and a stranger with no team. Each read and each write is checked.
- `RIO_STAGING_DATABASE_URL` unset skips the staging test with `staging database env is not set`. When it is set, that test only reads the policy catalog on that database. It does not insert rows and does not replace `auth.uid()`. Do not put a production URL in that variable.

`web/e2e/team.spec.ts` mocks the API. With the public flag off, `/team` and `/teams` are 404. With the flag on, the coach roster and the athlete team page run. The plan labels run in either case. The flagged server is:

```bash
cd web && npx playwright test -c playwright.coa16.config.ts
```

No new migration is part of this change.

## 1. Test project first

1. Open the Supabase project that is for this test, not the live project. Confirm the project ref in the SQL editor before pasting a file.
2. Run `supabase/migrations/023_teams.sql` in that editor. It is safe to run again. It creates teams, membership, invites, consent, and join attempts. Row level security is on. `anon` is revoked. There is no coach policy on `plans` or `season_state`.
3. Run `supabase/migrations/024_coach_writes.sql` next. It is safe to run again. It creates the exercise, event, lock, and edit-log tables. Authenticated has select only. Writes go through the functions.
4. Run the later coach files the pilot needs, in number order, after any missing file with a lower number that this test project does not have yet: `033_coach_read_runs.sql`, `034_coach_write_routes.sql`, `036_athlete_coach_name.sql`, `040_coach_session_pick.sql`, `041_team_notices.sql`. `041` sets `rio.coach_write` itself before it updates existing notice rows. Do not invent `046`. `045_intervals_backfill.sql` is not a coach-mode file.
5. In the table list, confirm row level security is on for `teams`, `team_members`, `team_invites`, `team_consent_log`, `team_join_attempts`, `coach_exercises`, `coach_exercise_logs`, `team_events`, `coach_session_locks`, `coach_edit_log`, and `team_notices`. Confirm `anon` has no grant on those tables.

Stop here if any file errors. Do not turn the flags on.

## 2. QA before the pilot

Create two athlete accounts and one extra account in the test project. In Admin, set one account's role to coach. Leave the others as athlete. Confirm you are 18 or older on both sides of any link you create. Use no real health data. The checks below are the manual boxes. A box that the automated test already covers is named in the table at the end.

1. Sign up a new account. The role stays athlete. The sign-up screen does not offer coach. Admin can set coach and can set it back to athlete. Admin does not edit membership.
2. With `RIO_FEATURE_TEAMS` unset, `GET /teams/mine` is 404 and the body is `Not Found`. The same is true for a coach path. No coach fields are added to an athlete payload while the gate is closed.
3. Turn the server flag on for this test deploy only, and set `NEXT_PUBLIC_RIO_TEAMS_ENABLED` to `true` so `/team` and `/teams` render. Leave `RIO_FEATURE_TEAMS_USERS` empty for this pass, or set it to the test accounts only.
4. As the coach, open a team only after checking the 18 or older box. As an athlete, join only with an 8-character code and the same box. Health, injuries, and recovery start off and are one share. Plan and results start on. The plan share stays on while the athlete is a member.
5. The coach home shows the roster, the rules mark, rep tables, and runs the athlete owns. The Strava note is on the page. A Strava activity id, token, stream, or imported name is not on the coach page. Heart rate, injuries, and recovery stay off while that share is off.
6. Place an exercise from the menu. The plan jsonb and the week mark are unchanged. The athlete ticks it. The post is `POST /teams/mine/exercises/{id}/complete` and not a mark or a result. The week mark stays the rules mark.
7. Place a main race. It stays pending. The athlete can Accept or Keep. Keep declines. A smaller race or a meet, practice, or travel entry is stored when the coach places it and does not replace the 800 goal.
8. Pick a workout that is on that day's menu. Rio sets the pace. A workout that is not on the list is refused. Unlock restores the session rio had stored.
9. The athlete plan shows `Set by {coach}` on a locked day, `Race day · added by {coach}` on a coach race, `Goal race · {name}` on the 800, the race chips, `From {coach}`, `Not done` on a passed exercise, and the share line. The page does not show a score, a probability, or a readiness value.
10. Notes are the fixed sentences, in the app, one per trigger. Mail is not sent. The athlete sees notes addressed to the athlete. The coach sees notes addressed to the coach. An update of `team_notices` fails unless `rio.coach_write` is on for that transaction.
11. Remove the athlete from the team, or have the athlete leave. The link drops. The account and the plan stay. A future exercise, event, or lock from that link is cleared. The coach no longer reads that athlete. The other team's athlete, and an account with no team, never saw those rows.
12. A locked day, a race day, and a day with a typed result stay as written when the plan adapts. A day that is both locked and a race day stays the race, with reason `adapt_race_day`.

## 3. Allowlist pilot

Do this only after section 1 has succeeded on the test project and section 2 has been walked through there.

1. Chase writes the pilot list: one coach and one or two athletes, each 18 or older. The list is emails or user ids. It does not go in git.
2. On the test deploy, set `RIO_FEATURE_TEAMS` to `1`. Set `NEXT_PUBLIC_RIO_TEAMS_ENABLED` to `true`. Set `RIO_FEATURE_TEAMS_USERS` to that list, comma-separated.
3. An account that is not on the list gets the same 404 as a closed flag, including a coach path. An account on the list can open the team screens.
4. Repeat QA steps 4 through 11 with those accounts. Still use no health rows unless one athlete turns that share on for the test and you delete those rows afterward.
5. Leave production flags unset until that test deploy has passed this list.

## 4. Rollback

Turning the flags off is the rollback. Do not drop the coach tables as the first step. The rows stay. The screens and routes disappear.

1. Unset `RIO_FEATURE_TEAMS` on the API. A coach path is 404 `Not Found`.
2. Unset `NEXT_PUBLIC_RIO_TEAMS_ENABLED` on the web app, or set it to anything other than `true` or `1`. `/team` and `/teams` are 404. The Team link is hidden.
3. Clear `RIO_FEATURE_TEAMS_USERS` if it was set. An empty allowlist is not required once the feature flag is unset. Unset is off.
4. Confirm a signed-in athlete still opens Plan, and a signed-in coach no longer opens `/team`. Confirm `GET /teams/mine` is 404.
5. The team rows, exercises, events, locks, and notices remain in the test project until you delete that project or delete those test accounts. Production does not need a down migration for this rollback.
6. Signup still creates athletes. The coach role already stored on a profile stays until Admin sets it back to athlete. That role alone does not open coach mode while the flags are off.

## Acceptance boxes

The source PDF is not in the repo. These boxes are the coach-mode checks from the merged coach work and from migrations 023, 024, 033, 034, and 041.

| Box | Covered by |
| --- | --- |
| 18 or older on both sides before a team link | QA step 4. Local RLS fixture requires both adult timestamps. |
| Signup stays athlete. The coach role is set by hand. An athlete cannot set it. | QA step 1. `test_two_user_coach_and_own_athlete_rls` role update. |
| Closed flags are 404, with no coach fields. | QA step 2. `web/e2e/team.spec.ts` flag-off case. |
| Coach reads the linked athlete's plan, typed results, and rules marks. | `test_two_user_coach_and_own_athlete_rls`. QA step 5. |
| Coach does not read another team's athlete or a stranger. | `test_three_user_other_team_and_stranger_rls`. QA step 11. |
| The athlete reads their own rows. The other athlete and a stranger read none of them. | `test_three_user_other_team_and_stranger_rls`. |
| `anon` has no grant on the coach tables or the coach functions. | `test_two_user_coach_and_own_athlete_rls`. QA step 1 in the test-project section. |
| Direct inserts and notice updates are denied. Writes go through the functions. | `test_two_user_coach_and_own_athlete_rls`. |
| The coach places an exercise for their athlete. The other coach, the other athlete, and a stranger cannot. | Both RLS tests. `web/e2e/team.spec.ts` coach flow. QA step 6. |
| The athlete logs that exercise. The coach does not. The tick does not post a mark. | `test_two_user_coach_and_own_athlete_rls`. `web/e2e/team.spec.ts` plan flow. |
| An exercise does not change the stored plan or the marks. | `test_two_user_coach_and_own_athlete_rls`. QA step 6. |
| No score, probability, or readiness on the coach or athlete screens. | `web/e2e/team.spec.ts`. QA step 9. |
| No Strava row reaches the coach. Health stays off until the athlete turns that share on. | `test_two_user_coach_and_own_athlete_rls`. `web/e2e/team.spec.ts`. QA steps 4 and 5. |
| Notices are fixed sentences, in the app, and only the recipient can read one. An update needs `rio.coach_write`. | `test_two_user_coach_and_own_athlete_rls`. QA step 10. |
| Removal or leaving drops the link and future assignments. The account and the plan stay. | `test_two_user_coach_and_own_athlete_rls`. QA step 11. |
| A main race stays pending until the athlete accepts or keeps the plan. | `web/e2e/team.spec.ts`. QA step 7. |
| A picked workout is a menu id. Rio sets the pace. | `web/e2e/team.spec.ts`. QA step 8. |
| Plan labels: set by, race day added by, goal race, from the coach, not done, share line. | `web/e2e/team.spec.ts`. QA step 9. |
| A race day beats a coach lock. Locked, race, and typed-result days stay as written. | QA step 12. Already covered by `tests/test_races.py` and `tests/test_coach_locks.py`. |
| 023 and 024 run on a test project before the allowlist pilot. | Sections 1 and 3. |
| Rollback is the three flags off. Rows stay. Screens and routes are 404. | Section 4. |
