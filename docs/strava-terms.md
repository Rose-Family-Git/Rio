# Strava terms for coach mode (historical)

This note is historical. RIO no longer connects to Strava. The coach rule below still holds for any stored Strava row: no Strava row reaches a coach.

Checked on 2026-12-04 against the public Strava API Agreement and the public Strava API Policy, both effective June 1, 2026:

- Agreement: <https://www.strava.com/legal/api>
- Policy: <https://www.strava.com/legal/api_policy>

The Policy is part of the Agreement. Where they conflict, the Agreement controls. This note records the points that bear on a coach seeing an athlete's Strava data. It is a paraphrase, with section numbers, so a later change to those pages can be checked again.

The product rule is D1 option a: no Strava row reaches a coach, and nothing built from a Strava row does either. That rule is in `docs/architecture.md`. It does not wait on the unsettled points below.

## Verified

These sentences are on the pages above.

1. A user's Strava Data is displayed or disclosed in the application only to that user. The same limit covers data about other users, including data that is public on Strava. Agreement highlights, and Policy 2.3.
2. Strava Data is the data collected from the API materials, including a user's personal data, activity data, and segment and leaderboard data. Agreement 2.3.
3. The application authenticates the Strava user and gets that user's consent before it reads their data. Policy 2.1 and 7.2. Without that user's credentials, their data is not displayed. Policy 7.1.
4. Sharing a user's data with other users, with other end users of the application, or with third parties requires explicit consent. Agreement highlights. Policy 5.13 says the application does not give anyone other than the developer or that Strava user the right to see that user's data without prior express consent.
5. Sale, license, or other exchange of Strava Data for value is forbidden even when the user consents. Policy 5.10. Public Strava Data is included.
6. Unless the application has an athlete capacity of 9,999 or less, an end user is shown only the Strava Data that is about that end user. Policy 6.1.
7. Past a cache of seven days, Strava Data is not stored for, or displayed to, any third party other than the Strava user who is using the application. Policy 6.2.
8. Strava Data, and data derived from it, is not used to develop, train, evaluate, or operate an AI application. Policy 5.3. Derived, aggregated, and de-identified forms are included. Policy 5.4 also restricts derived data used for analytics or product improvement.
9. On disconnect, deletion, or a user's request, Strava Data and personal data derived from it are deleted. Policy 7.4. A deletion on Strava itself is reflected within 48 hours. Policy 6.3.
10. The API token is not shared. Agreement 1.2.
11. The privacy policy states that Strava may monitor and use API usage data. Policy 6.5. The privacy page already carries that statement.
12. Strava's child rule on the Policy is under 13 (Policy 5.15). The Agreement's 18-year sentence is the developer's age (Agreement 11.1). Neither sentence is RIO's coach-mode age rule. Coach mode's 18+ rule is a RIO rule, stated in `docs/architecture.md`.

RIO's own code, separate from those pages: the connect scope is `activity:read_all`, and the app does not upload activities. That is already what Settings and the privacy page say.

## Unverified

These points are not settled by the two pages fetched above. Coach mode does not rely on them.

1. The Agreement highlight limits display to that user, and a different highlight allows sharing with explicit consent. Policy 5.13 also speaks of prior express consent, while Policy 2.3 and 6.2 do not offer consent as an exception. No Strava clarification fetched for this note says which sentence wins. An athlete's consent is not a way to put a Strava row on a coach view.
2. Policy 6.1's 9,999-athlete sentence says what a larger application must do. It does not say what a smaller one may show to a second person. The November 2024 text called a small group app a Community Application and left that label to Strava. Those words are not in the June 1, 2026 pages fetched here. Coach mode does not depend on that label or on staying under 9,999 athletes.
3. The pages do not say whether a coach is "that user", another end user, or a third party. The product treats the coach as someone other than the athlete who connected Strava.
4. Policy 5.3 and 5.4 restrict data derived from Strava Data for AI and for analytics. They do not say a coach may see a mark, a completion, a recap, a chart, or a total computed from a Strava row. Those views stay off the coach payload with the row itself.
5. Policy 6.2 limits cache to seven days and limits storage offered to a third party. RIO already stores an athlete's imported activities for that athlete. This note does not change that storage. It is unsettled whether a coach copy of a stored row would also violate 6.2. The coach receives no copy, so the coach rule does not depend on that reading.
6. It is unsettled whether a template id, a matched flag, or a mark that a sync wrote from a Strava activity is still Strava Data once it sits on the plan. The coach payload does not include a match, an activity id, or a mark that the import produced. A mark `judge()` made from a time the athlete typed is a rules mark and may be shown.
