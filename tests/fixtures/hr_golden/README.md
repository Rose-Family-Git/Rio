# HR golden fixtures (PRE-C)

Synthetic golden cases for HR-03, HR-04, and HR-05, written before those
modules exist. Every file here is labelled `synthetic`. Nothing in this
folder is a real runner, athlete, or health record.

`tests/test_hr_golden_fixtures.py` loads these files on main today. It
checks schema and spec invariants with local math. It does not import
`engines.hr_quality`, `engines.hr_config`, or `engines.hr_hints`.

## Files

| File | Spec | What it holds |
|---|---|---|
| `manifest.json` | PRE-C | Case ids, required fields, contract module names |
| `hr03_quality.json` | HR-03 | Bounds, spikes, gaps, cadence lock, no-cadence fallback, true threshold/tempo, clean-share, lower confidence, stored samples |
| `hr04_lthr.json` | HR-04 | Contiguous LTHR edges, LTHR-only save, Karvonen default, suggestion floor, 42-day cooldown |
| `hr05_hints.json` | HR-05 | Easy-run 2-of-3, drift bands, fatigue, resting `max(6 bpm, 10%)`, opt-in off |

Each case has `id`, `spec`, `description`, `inputs`, `expected`, `synthetic`, and `label`.

## How HR-03, HR-04, and HR-05 should wire the contract

The self-test stays green while the modules are absent. After a module
lands, point the matching contract helper at the real entry point and
compare its output with `expected`.

Helpers in the test file are named `contract_*` so pytest does not collect
them. Collected checks `test_hr03_contract_when_present`,
`test_hr04_contract_when_present`, and `test_hr05_contract_when_present`
return immediately while the module or symbol is missing.

### HR-03 — `engines/hr_quality.py`

Suggested entry point: `flag_samples(time_s, hr_bpm, cadence_spm=None, speed_mps=None, cadence_unit="spm")`.

Return one flag per sample, from `{clean, out_of_range, spike, cadence_lock, gap}`.
Do not rewrite stored samples. Then compare:

- `hr03-bounds-20-250` flags 20 and 250 as `out_of_range`
- `hr03-single-point-spike` marks the +20 sample
- `hr03-sprint-start-kept` keeps the rise that stays
- `hr03-gap-45s` counts 30 s
- cadence-lock and no-cadence cases mark the listed stretch
- threshold and tempo cases stay unflagged
- clean-share 60 / 75 / 85 match the 70% and 85% trust rules

### HR-04 — `engines.heart_rate.lthr_zones_for`

The spec names `lthr_zones_for(lthr, bounds)`. Until that symbol exists,
the contract check returns. After it exists, compare zones for LTHR
150, 160, 165, 170, 175, and 180 with the fixture edges. LTHR 170 is
Z1 30–144, Z2 145–152, Z3 153–161, Z4 162–169, Z5 170–230. LTHR 165 is
Z1 30–139, Z2 140–148, Z3 149–156, Z4 157–164, Z5 165–230.

Suggestion and cooldown cases stay golden inputs for the later card
storage work (`hr_zone_suggestions`, +5 bpm floor, 42 days).

### HR-05 — `engines/hr_hints.py`

Suggested entry points: easy-run 2-of-3, drift eligibility and bands,
fatigue (+5 bpm and +3%), resting `max(6 bpm, 10%)` with two consecutive
evaluations, and opt-in off refusing a history write. Compare each
`hr05-*` case `expected` block.

Thresholds later live in `engines/hr_config.py`. These fixtures do not
import that module.
