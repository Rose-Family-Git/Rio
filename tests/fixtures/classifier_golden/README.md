# Classifier golden fixtures (CLASS-00)

Synthetic golden cases for the auto-lap merge, written before CLASS-01
changes `engines/normalize.py`. Every file here is labelled `synthetic`.
Nothing in this folder is a real runner, athlete, or health record.

Each case uses a made-up athlete with Profile mark `2:10.0` and easy pace
`6:00/km`, on `2026-06-03`. Laps are invented distances and times.

`tests/test_classifier_golden_fixtures.py` loads these files on main today.
It checks schema, that every case is synthetic, and that `classify()`
returns each case's `baseline_on_main`. The CLASS-01 contract check runs
only when `engines.normalize` defines `AUTOLAP_GAPS_VERSION`.

## Files

| File | What it holds |
|---|---|
| `manifest.json` | Case ids, required fields, fixture file names |
| `autolap_gaps.json` | Gaps G1–G9 from the CLASS-01 table |
| `structured_keep.json` | Structured workouts that must stay unmerged, plus G8 |

Each case has `id`, `spec`, `description`, `athlete`, `on`, `inputs`,
`expected`, `baseline_on_main`, `synthetic`, and `label`.

`inputs` is the payload passed to `classify()`. `expected` is the CLASS-01
contract: `merged`, `family`, whether `auto_laps_merged` is in
`reason_codes`, and `confidence`. `baseline_on_main` is what
`fcc8de14f67c373ebacca9d41401773622ef00d0` returns today.

## Gap cases (`autolap_gaps.json`)

| Id | Synthetic run | Today | CLASS-01 `expected` |
|---|---|---|---|
| G1 | 9 × 1000 m + 300 m partial, no trigger | unmerged, `unsure` | merged easy run, medium |
| G2 | 6 × 1609 m + 800 m partial, no trigger | unmerged, `unsure` | merged easy run, medium |
| G3 | 15 × 400 m, no trigger | unmerged, `unsure` | merged easy run, medium |
| G4 | Warm-up without trigger + 8 × 1000 m trigger 2 + cool-down without trigger | unmerged, `unsure` | merged easy run, medium |
| G5 | 9 × 1000 m trigger 2 + last lap trigger 7 | unmerged, `unsure` | merged easy run, medium |
| G6 | 8 × 1000 m trigger 4 | unmerged, `unsure` | merged easy run, medium |
| G7 | 8 × 1000 m trigger 2, one lap 19% slower | unmerged, `unsure` | merged easy run, medium |
| G8 | Warm-up + 8 × 1000 m even, no trigger + cool-down | already merged, `aerobic` | keep merged |
| G9 | 5 × 1000 m at 3:35/km, no trigger, no rest recorded | merged, `threshold` | stay unmerged |

G1–G7 `expected` family is `aerobic`, matching the same easy run recorded
as one continuous lap. Confidence is `medium` because a merge lowers a
high read. G9 unmerged, with no rest recorded, reads `unsure` today when
the merge is undone.

## Structured cases (`structured_keep.json`)

These stay unmerged, and CLASS-01 must keep today's family:

- `manual-5x1000-rest` — 5 × 1000 m manual (trigger 0) with rest laps
- `km-reps-positive-rest-s` — km reps with a positive `rest_s`
- `rest-lap-between-km` — a rest lap between km laps
- `progression-4x1000` — 4 × 1000 m getting faster (380/360/340/320 s)
- `fartlek-km-6-00-4-50` — km laps alternating 6:00 and 4:50
- `tempo-2easy-4tempo-1cooldown` — 2 km easy + 4 km tempo + 1 km cool-down by pace
- `float-cruise-1000-200` — 1000 m hard + 200 m jog alternating
- `easy-6km-strides-manual` — easy 6 km + strides, manual laps
- `G8` — the keep-merge case, repeated here so the structured file lists it

## How CLASS-01 should wire the contract

The baseline check stays green on main. After CLASS-01 adds
`AUTOLAP_GAPS_VERSION` to `engines/normalize.py`,
`test_expected_contract_when_autolap_gaps_land` compares `classify()` with
each case's `expected` block.
