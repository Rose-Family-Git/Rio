# Pace bands

Ontology `rio/v0.3`. The numbers live in `rio/v0.3/pace.yml`. That file is the only copy the engines read. `engines/pace_config.py` loads it, checks it, and caches it. A bad file fails at startup. `engines/pace.py`, `engines/classify.py`, and `engines/ledger.py` read it. `engines/progress.py` reads the anchor window, the ceiling, and the flat hold from it for plan weeks, the phase-7 path, and the pace in use. The prescriber, the classifier, and the ledger print the same ontology line from it.

This page explains the file. It is not a second table. Fractions are seconds relative to the anchor 800. Anchor pace is the race multiplier. A smaller fraction is faster. The same inputs always return the same pace. Nothing here is a model, a score, a probability, or a readiness value. `reject_score` is unchanged.

Rep targets in `engines/pace.py` use today's 800 from `engines/progress.py`: the start point in week 1, then a straight line by plan week, and the goal from the Sunday that opens phase 7. A log correction still spends the weekly log share in the file. `scheduled_seconds` is the older calendar line. Targets do not use it. A ledger entry stores `v0.1`, or `rio/v0.3` when the classification names it. An entry already stored as `v0.1` stays `v0.1`. Season rows from `sequence()` store `rio/v0.3`.

## Anchor

The anchor is the fastest rio-owned 800 in eight weeks. Eight weeks is 56 days: the day the pace is read, and the 55 days before it. An 800 on the first of those days still counts. Fastest means the smallest time. The same time on two days keeps the later day.

A rio-owned 800 is a time rio recorded for 800 m, or an 800 m row the runner confirmed. A time derived from Strava is neither, until the runner confirms that row. A longer run does not become an 800. The goal time stays on the season. The bands do not multiply the goal, and they do not multiply a straight line from the current mark to the goal date.

When that window has no qualifying 800, the anchor is the Profile mark. That mark is the current 800 time stored for the athlete, the Current 800 time on Profile. The first day with no pace already in use adopts the candidate in full, and the flat hold starts that day.

## Ceiling and the 21-day hold

The pace in use is what the bands multiply.

Across any seven days that pace may get faster by at most 0.5 percent of the earlier time. `0.005` is that share. A candidate faster than the pace from seven days earlier, times `0.995`, is cut to that product. A slower candidate is not pushed faster by this ceiling. The ceiling is what limits an improvement. It does not invent a second weekly cap.

The day the pace in use changes is the start of a flat hold. For 21 days after that day the pace in use stays that same time. A faster candidate does not move it, and the weekly ceiling does not step it. The next day it may move, and that move is still under the 0.5 percent ceiling measured against the pace from seven days earlier.

## Lines, the easy cutoff, and the race-rep floor

The aerobic-power line and the threshold line are the `lines` in the pace file. Each fraction is `intercept − per_second × s`, where `s` is the 800 time in seconds. Aerobic power is a smaller fraction than threshold for every whole second from the file's minimum through its maximum, so aerobic power is faster. Easy has one cutoff, the `easy_cutoff`, at every `s`. A ratio at the line carries that line's label. A ratio at the easy cutoff is easy. A ratio faster than the easy cutoff is not easy.

Prescription reads those lines and that cutoff from the pace file. Classification reads the race band, the aerobic-power line at the reference 800, the easy cutoff, the anaerobic band, and the threshold line from that file and multiplies them by the runner's reference 800 (`reference_800` in `engines/pace.py`), the same time trial anchor `engines/progress.py` uses. A 600–1000 m rep at or slower than that aerobic-power line, and not slower than the private cap, is aerobic power. A ratio faster than that line is not aerobic power. A ratio within the rep tolerance share of the anaerobic band is that band. The threshold line is the line at that 800. A ratio within the rep tolerance share of the threshold line is that line. A ratio at the easy cutoff is easy. The private limits `1.40` (the slow cap on that aerobic-power label) and `1.90` (talkable) still name those two labels. They are not in the pace file.

The race-rep floor is `0.90`. A race-rep target (`rr`, the race band at `1.00`) is never written faster than `0.90` times the anchor. A correction that would go faster is raised to `0.90`. Max velocity and speed are the short-rep families. Their target is the goal 800 times the family multiplier, on every date, including the first. That is the short-rep goal-pace table. It does not wait for today's 800 to reach the goal. Speed 150 stays on that table.

A race-pace rep reaches the goal before phase 7. The share of the path is the rep length divided by 800, so 200 m is on the goal once a quarter of that path is done, 300 m at three eighths, and 400 m at half. The 800 follows today's 800 until phase 7. Anaerobic 600 is not in that table. It stays on today's 800 for the whole path.

A broken 800 (`an_400_r45_x4`, `an_400_r45_x6`) keeps those ids. It prints sets of (400 + 400), keeps the 45 s piece rest and the 3 min set rest, and times each piece on that same race-pace path. The block includes the set rests. The reason code is `pace_broken_800_race`. The race-rep floor still applies to those pieces.

## Race splits

`RACE_SPLIT_SHARE` in `engines/pace.py` is 0.229, 0.483, and 0.742. Those are the cumulative shares of the race time at 200 m, 400 m, and 600 m. The finish is the whole time. `race_splits` rounds each share to a tenth of a second, half up, the same tenth a rep time uses. Under a minute the clock is that tenth. A minute or more is `m:ss.t`.

A 2:00.0 goal is 27.5 / 58.0 / 1:29.0 / 2:00.0. The call is "Go out in 58.0, close in 62.0." Go out is the 400. Close is the finish minus that 400. Both stay in tenths.

A goal is that 800 time. A smaller race, under 800 m, with no goal uses today's 800. The shares multiply that time. The season goal is not used in its place. The row stores `ontology_version` `rio/v0.3`. It does not store a score, a probability, or a readiness value.

## Free 800 table

`/tools/800` is a public page. It is in the sitemap and it works signed out. The table is static HTML, so the rows are there with JavaScript off. Each whole second from 1:30.0 through 4:10.0 is one row. The 200, 400, 600, and finish are `race_splits` for that 800 as the goal. The reason code is `pace_race_split_goal`. A 2:00.0 row is 27.5 / 58.0 / 1:29.0 / 2:00.0, and the call is "Go out in 58.0, close in 62.0."

The 400 and the 600 are also a rough range: one second slower through one second faster than that split. The reason code is `tool_800_rough_range`. The range is a label on the split. It is not a separate 400 or 600 race, and it does not change the pace in use. The page has no form and does not send the 800 to the server. It does not store a score, a probability, or a readiness value. It does not change a template, a constraint, or a weight, so the ontology stays `rio/v0.3`.

## Race gaps

`ui/race_gap.py` is the pure comparison. It takes four typed cumulative splits and the goal those `race_splits` clocks came from. A gap is the 200 m between two of those splits. The first gap starts at 0. Within 3% of the model gap is on track. The 3% line itself stays on track. Slower than that is behind. Faster is ahead. The family is the band that typed 200 m ran, against the same 800. The model gap keeps its own family.

Typing the 2:00.0 line, 27.5 / 58.0 / 1:29.0 / 2:00.0, is on track on every gap. Those gaps are 27.5, 30.5, 31.0, and 31.0. The families are max velocity, race readiness, speed endurance, and speed endurance. 28.3 and 26.7 on the opening stay on track. 28.4 is behind. 26.6 is ahead. Exactly 3%, 28.325 and 26.675, stays on track.

A lap dict, a Strava row, and a list of laps are not splits. The times on them are not read. The row stores `ontology_version` `rio/v0.3`. It does not store a score, a probability, or a readiness value.

| Code | When it fires |
| --- | --- |
| `race_gap_typed` | The four splits were typed clocks |
| `race_gap_on_track` | That gap is within 3% of the model gap |
| `race_gap_behind` | That gap is slower than the model by more than 3% |
| `race_gap_ahead` | That gap is faster than the model by more than 3% |
| `race_gap_family_<family>` | The typed gap ran in that pace family |
| `race_gap_not_typed` | The input was not four increasing typed splits |
| `race_gap_strava_refused` | The input was a Strava row or a list of laps |

## Bands

One list, fast to slow. Constant families keep one multiplier. Aerobic power and threshold are the lines, one fraction for each `s`. Short reps use the goal 800. This contract does not add a second fraction for the same family.

| Band | Fraction of the anchor | Role |
| --- | --- | --- |
| Max velocity | 0.82 of the goal 800 | Short fast reps, from the first day |
| Speed | 0.96 of the goal 800 | Faster than goal pace, from the first day |
| Race | 1.00 | Race reps, floor 0.90 |
| Speed endurance | 1.03 | Near anchor pace |
| Anaerobic | 1.06 | Hard, a little slower than race pace |
| Aerobic power | the aerobic-power line | `intercept − per_second × s` |
| Threshold | the threshold line | `intercept − per_second × s` |
| Steady (MB1) | slower than the threshold line and faster than the easy cutoff | The span between those lines |
| Easy | the easy cutoff | The single easy cutoff, at every `s` |

Steady is band MB1. It has no target fraction of its own. A ratio strictly slower than the threshold line and strictly faster than the easy cutoff is steady. A steady session is prescribed inside that span. It is one row of this table, not a private mechanics table.

The bands meet. Fast to slow, every pace ratio sits in one band. Everything faster than the speed fraction is max velocity. Speed, race, speed endurance, and anaerobic each run from their own fraction up to the next fraction. Aerobic power runs from its line up to the threshold line. The threshold band is that one ratio. Steady is the open span after it. Easy is the cutoff and every slower ratio. `engines/pace_config.py` checks this cover when it loads the file, for every whole second from the file's minimum through its maximum. A file that leaves a gap fails at startup. The same check is `tests/test_band_contiguity.py`. A continuous run that no rep rule claimed takes the one band its pace falls in, with reason code `continuous_pace`. The run is not unsure because of its pace. Steady also emits `pace_band_steady`.

## Support domain (PA8)

Support sessions are the support domain. They are outside the 800 bands. A support session does not supply an anchor time, does not spend the 0.5 percent ceiling, and does not start or end the 21-day hold. The ledger stores that domain in memory, with `pace_support_domain`, and the entry is not a capacity deposit. The table is `support_sessions` (migration 027). A row is the day, the part, the exercise ids, and a result that logs sets, reps or seconds, and load for each exercise. `GET /support` and `POST /support` are that log. A missing table reads as empty. The log does not supply an anchor time, spend the ceiling, or start the hold. The runner enters it in `web/components/SupportLog.tsx`, one line per exercise, on the stretch routine, the core circuit, and the injury block. A dynamic sore-spot move is logged with the warm-up, and a hold is logged after the run.

Classification of one support session, and the constants for that session, live in `rio/v0.3/support.yml`. `engines/support_rules.py` is the only reader. The families are strength, hypertrophy, power, endurance, and stretch. A hold is the isometric tag. ACSM rest is the rest between the sets of that one session. Behm stretch is the per-muscle seconds. The file does not set a weekly frequency, a phase length, or a second session. A support family on the ledger is still not a capacity deposit. It adds no running meters and no hard session.

| Code | When it fires |
| --- | --- |
| `support_one_session` | The rules labelled one session |
| `support_programme_refused` | The body was a second session, a week, or a frequency |
| `support_family_strength` | Reps sat in the heavy strength band, or the work was a hold |
| `support_family_hypertrophy` | Reps sat in the hypertrophy band and not all in the heavy band |
| `support_family_power` | The part was plyo or power |
| `support_family_endurance` | Reps sat past the endurance bound |
| `support_family_stretch` | The session was a stretch and had no rep-counted work |
| `support_isometric` | An exercise was a hold |
| `support_acsm_rest_strength` | Strength rest is the heavy-load window in the support file |
| `support_acsm_rest_hypertrophy` | Hypertrophy rest is the shorter window in the support file |
| `support_acsm_rest_power` | Power rest is the same window as heavy strength |
| `support_acsm_rest_endurance` | Endurance rest is under the bound in the support file |
| `support_acsm_rest_outside` | A logged rest sat outside that window |
| `support_behm_static_under_60s` | Static stretch before power stayed at the file's bound |
| `support_behm_static_over_60s` | Static stretch before power was over that bound |
| `support_behm_dynamic` | Dynamic work met the file's per-muscle minimum |
| `support_behm_dynamic_short` | Dynamic work was shorter than that minimum |
| `support_behm_static_separate` | The stretch was its own session, not before power |
| `support_no_pattern` | The session matched no support family |
| `support_conflicting_rules` | Two support families matched |

## Reason codes

Each rule emits a reason code when it decides the pace. A row can carry more than one. The codes are:

| Code | When it fires |
| --- | --- |
| `pace_anchor_rio_800` | The anchor is the fastest rio-owned 800 in the 56-day window |
| `pace_anchor_profile_mark` | That window has no qualifying 800, so the Profile mark is the anchor |
| `pace_strava_excluded` | A faster Strava-derived 800 was in the window and was not used |
| `pace_ceiling_0_5pct` | The 0.5 percent weekly ceiling cut a faster candidate |
| `pace_flat_hold_21d` | The 21-day flat hold kept the pace in use unchanged |
| `pace_line_aerobic_power` | The aerobic-power line labeled or set the pace |
| `pace_line_threshold` | The threshold line labeled or set the pace |
| `pace_band_anaerobic` | The anaerobic band labeled the pace |
| `pace_easy_cutoff_1_55` | The easy cutoff labeled or set the pace |
| `pace_race_rep_floor_0_90` | A race-rep target was held at 0.90 times the anchor |
| `pace_band_steady` | The ratio fell in the steady band (MB1) |
| `pace_support_domain` | The session is support (PA8) and left the anchor, the ceiling, and the hold alone |
| `pace_short_rep_goal` | A short rep used the goal-pace table |
| `pace_race_goal_early` | A race-pace rep was on the goal before today's 800 |
| `pace_progress_today_800` | The rep used today's 800 |
| `pace_broken_800_race` | A broken 800 kept its set rest and timed each piece at race pace |
| `pace_race_split_goal` | Race splits used the race goal |
| `pace_race_split_today_800` | A smaller race had no goal, so the splits used today's 800 |

`engines/progress.py` also emits these when the progression rule is the one that decided the day. They sit in one closed list with the codes above.

| Code | When it fires |
| --- | --- |
| `progress_before_plan` | The date is before the Sunday that opens week 1. Today's 800 is the start point |
| `progress_week_1_start_point` | Week 1, and phase 7 opens later. Today's 800 is the start point |
| `progress_path_to_goal` | A later plan week, before phase 7. Today's 800 is on the weekly path |
| `progress_held_at_goal` | Phase 7 has opened, or the season has no phase 7. Today's 800 is the goal |
| `progress_typed_rep_excluded` | A faster typed rep was in the window and was not proof |
| `progress_race_reanchor_off` | A faster race was in the window and race re-anchoring is off |
| `race_anchor_1pct` | A committed 800 was faster than the 1% weekly anchor cap, so the anchor moved by that cap |
| `progress_reset_proven_800` | A new proven 800 is the pace the day took up |
| `progress_no_workout_hold` | The 21-day hold had ended, and 21 days with no rio workout skipped the nudge |
| `progress_no_decay` | A slower anchor did not slow the pace in use |

## Version tag

The prescriber, the classifier, and the ledger print `ontology_version` from `rio/v0.3/pace.yml`. That line is the same in all three. `engines/progress.py` stores that same tag on each progress result. A classification result carries the version it names. The ledger stores that version, and it also stores `rio/v0.3` when the classification names it. An entry already stored keeps its version. Season rows from `sequence()` store `rio/v0.3`.

The contract does not write `score`, `probability`, or `readiness`.
