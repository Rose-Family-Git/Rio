# Pace bands

Ontology `rio/v0.3`. The numbers live in `rio/v0.3/pace.yml`. That file is the only copy the engines read. `engines/pace_config.py` loads it, checks it, and caches it. A bad file fails at startup. `engines/pace.py`, `engines/classify.py`, and `engines/ledger.py` read it. `engines/progress.py` reads the anchor window, the ceiling, and the flat hold from it for plan weeks, the phase-7 path, and the pace in use. The prescriber, the classifier, and the ledger print the same ontology line from it.

This page explains the file. It is not a second table. Fractions are seconds relative to the anchor 800. Anchor pace is the race multiplier. A smaller fraction is faster. The same inputs always return the same pace. Nothing here is a model, a score, a probability, or a readiness value. `reject_score` is unchanged.

The rep schedule in `engines/pace.py` still draws a straight line from the current 800 to the goal 800. A log correction still spends the weekly log share in the file. The ceiling, the 21-day hold, and the anchor window are in the file for the replacement of that line. Season rows still store `v0.1`. A ledger entry stores `v0.1`, or `rio/v0.3` when the classification names it. An entry already stored as `v0.1` stays `v0.1`.

## Anchor

The anchor is the fastest rio-owned 800 in eight weeks. Eight weeks is 56 days: the day the pace is read, and the 55 days before it. An 800 on the first of those days still counts. Fastest means the smallest time. The same time on two days keeps the later day.

A rio-owned 800 is a time rio recorded for 800 m, or an 800 m row the runner confirmed. A time derived from Strava is neither, until the runner confirms that row. A longer run does not become an 800. The goal time stays on the season. The bands do not multiply the goal, and they do not multiply a straight line from the current mark to the goal date.

When that window has no qualifying 800, the anchor is the Profile mark. That mark is the current 800 time stored for the athlete, the Current 800 time on Profile. The first day with no pace already in use adopts the candidate in full, and the flat hold starts that day.

## Ceiling and the 21-day hold

The pace in use is what the bands multiply.

Across any seven days that pace may get faster by at most 0.5 percent of the earlier time. `0.005` is that share. A candidate faster than the pace from seven days earlier, times `0.995`, is cut to that product. A slower candidate is not pushed faster by this ceiling. The ceiling is what limits an improvement. It does not invent a second weekly cap.

The day the pace in use changes is the start of a flat hold. For 21 days after that day the pace in use stays that same time. A faster candidate does not move it, and the weekly ceiling does not step it. The next day it may move, and that move is still under the 0.5 percent ceiling measured against the pace from seven days earlier.

## Lines, the easy cutoff, and the race-rep floor

The aerobic-power line is `1.12`. The threshold line is `1.18`. Easy has one cutoff, `1.55`. A ratio at the line carries that line's label. A ratio at `1.55` is easy. A ratio faster than `1.55` is not easy.

Those three numbers are the pace boundaries for aerobic power, threshold, and easy. Prescription reads them from the pace file. Classification reads the race band, the easy cutoff, the anaerobic band, and the threshold line from that file and multiplies them by the runner's reference 800 (`reference_800` in `engines/pace.py`), the same time trial anchor `engines/progress.py` uses. A ratio within the rep tolerance share of the anaerobic band is that band. A ratio within the rep tolerance share of the threshold line is that line. A ratio at the easy cutoff is easy. The private limits `1.40` (strong but slower) and `1.90` (talkable) still name those two labels. They are not in the pace file.

The race-rep floor is `0.90`. A race-rep target (`rr`, the race band at `1.00`) is never written faster than `0.90` times the anchor. A correction that would go faster is raised to `0.90`. Max velocity at `0.82` and speed at `0.96` stay on their own bands. The floor is the race-rep rule.

## Bands

One list, fast to slow. The eight family targets are the fractions `engines/pace.py` already prescribes. This contract keeps them and does not add a second fraction for the same family.

| Band | Fraction of the anchor | Role |
| --- | --- | --- |
| Max velocity | 0.82 | Short fast reps |
| Speed | 0.96 | Faster than anchor pace |
| Race | 1.00 | Race reps, floor 0.90 |
| Speed endurance | 1.03 | Near anchor pace |
| Anaerobic | 1.06 | Hard, a little slower than race pace |
| Aerobic power | 1.12 | The aerobic-power line |
| Threshold | 1.18 | The threshold line |
| Steady (MB1) | slower than 1.18 and faster than 1.55 | The span between those lines |
| Easy | 1.55 | The single easy cutoff |

Steady is band MB1. It has no target fraction of its own. A ratio strictly slower than the threshold line and strictly faster than the easy cutoff is steady. A steady session is prescribed inside that span. It is one row of this table, not a private mechanics table.

## Support domain (PA8)

Support sessions are the support domain. They are outside the 800 bands. A support session does not supply an anchor time, does not spend the 0.5 percent ceiling, and does not start or end the 21-day hold. The ledger stores that domain in memory, with `pace_support_domain`, and the entry is not a capacity deposit. The reserved table for that domain is `support_sessions` (migration 027). This note does not add the migration.

## Reason codes

Each rule emits a reason code when it decides the pace. A row can carry more than one. The codes are:

| Code | When it fires |
| --- | --- |
| `pace_anchor_rio_800` | The anchor is the fastest rio-owned 800 in the 56-day window |
| `pace_anchor_profile_mark` | That window has no qualifying 800, so the Profile mark is the anchor |
| `pace_strava_excluded` | A faster Strava-derived 800 was in the window and was not used |
| `pace_ceiling_0_5pct` | The 0.5 percent weekly ceiling cut a faster candidate |
| `pace_flat_hold_21d` | The 21-day flat hold kept the pace in use unchanged |
| `pace_line_aerobic_power` | The aerobic-power line, 1.12, labeled or set the pace |
| `pace_line_threshold` | The threshold line, 1.18, labeled or set the pace |
| `pace_band_anaerobic` | The anaerobic band, 1.06, labeled the pace |
| `pace_easy_cutoff_1_55` | The easy cutoff, 1.55, labeled or set the pace |
| `pace_race_rep_floor_0_90` | A race-rep target was held at 0.90 |
| `pace_band_steady` | The ratio fell in the steady band (MB1) |
| `pace_support_domain` | The session is support (PA8) and left the anchor, the ceiling, and the hold alone |

`engines/progress.py` also emits these when the progression rule is the one that decided the day. They sit in one closed list with the codes above.

| Code | When it fires |
| --- | --- |
| `progress_before_plan` | The date is before the Sunday that opens week 1. Today's 800 is the start point |
| `progress_week_1_start_point` | Week 1, and phase 7 opens later. Today's 800 is the start point |
| `progress_path_to_goal` | A later plan week, before phase 7. Today's 800 is on the weekly path |
| `progress_held_at_goal` | Phase 7 has opened, or the season has no phase 7. Today's 800 is the goal |
| `progress_typed_rep_excluded` | A faster typed rep was in the window and was not proof |
| `progress_race_reanchor_off` | A faster race was in the window and race re-anchoring is off |
| `progress_reset_proven_800` | A new proven 800 is the pace the day took up |
| `progress_no_workout_hold` | The 21-day hold had ended, and 21 days with no rio workout skipped the nudge |
| `progress_no_decay` | A slower anchor did not slow the pace in use |

## Version tag

The prescriber, the classifier, and the ledger print `ontology_version` from `rio/v0.3/pace.yml`. That line is the same in all three. `engines/progress.py` stores that same tag on each progress result. Season rows and a classification result still carry `v0.1` from `rio/v0.1`. The ledger stores that version, and it also stores `rio/v0.3` when the classification names it. An entry already stored keeps its version.

The contract does not write `score`, `probability`, or `readiness`.
