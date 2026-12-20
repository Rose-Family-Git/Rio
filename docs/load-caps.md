# Load caps and support training

Ontology `rio/v0.3` for the season rows this contract writes. `sequence()` and a rewritten `adapt()` store that tag. The ledger constant stays `v0.1`. LF1 taper placement is in the season engine. This note is the contract for taper volume (LF1), the 10% cap on total weekly distance (MB7), the separate hard-session cap (MB9), hold placement (MB4), the weekly strength set (E3), block spacing (MB5), and injury levels that change only after a check-in (MB6). The distance cap and the hard-session distance cap are in the season engine. The Saturday hold is still ahead of the code.

Source pages 26, 35–38, and 10–11 of the build PDF are not in the repo. The numbers below are the ones the season, injury, and support code already use, with the three changes the item names require: the distance cap counts every planned work meter, a refused step is marked on the day that held, and an injury level moves only when the athlete checks in.

The same inputs return the same week. Nothing here is a model, a score, a probability, or a readiness value. `reject_score` is unchanged.

```yaml
ontology_version: rio/v0.3

taper: # LF1
  phase: 8
  weeks: 2
  one_week_when_season_weeks: [1, 8]
  easy_days: stay
  weekend_run: short
  quality_intensity: unchanged
  keep_percent: # of the last training week's total work
    first: 58 # a 42% cut
    race: 40 # a 60% cut
  any_session_count: true
  banned_families: [speed_endurance, anaerobic_capacity]
  non_final:
    easy: [Sunday, Monday, Wednesday]
    tuesday: mv_60_r120_x10 # 600 m, intensity unchanged
    thursday: rr_300_r180_x3 # 900 m, intensity unchanged
    saturday: short_aerobic # under the previous long run
  final:
    easy: [Sunday, Monday, Wednesday]
    tuesday: mv_60_r120_x10 # 600 m
    saturday: rr_800_r0_x1 # 800 m
  drop_allowed: true

distance_cap: # MB7
  rise_max: 0.10
  test: "new * 10 <= previous * 11"
  meters: planned_work # reps times rep length, every session in the week
  week: sunday_saturday

hard_session_cap: # MB9
  separate_from: distance_cap
  meters: anaerobic_work # mv, spd, rr, se, an; thr and ap do not count
  rise_max: 0.20
  test: "new * 5 <= previous * 6"
  low_week_meters: 400
  low_week_test: "new <= previous + 400"
  never_breaks: distance_cap
  count_rise_max: 0.10
  count_test: "new * 10 <= previous * 11"
  quality_days: [Tuesday, Thursday]
  max_quality_days: 2

hold: # MB4
  day: Saturday
  keeps: previous_long_rung
  fallback_easy_day: aer_4000_r0_x1
  reason: ten_percent_hold

strength: # E3
  set: general_prevention_four
  dose: easy
  running_meters: 0
  hard_sessions: 0

blocks: # MB5
  week_start: Sunday
  strength_set: [Monday, Thursday] # E3. This spacing rule does not move it.
  rebuild_count: 3
  prefer_when_open: [Sunday, Wednesday, Friday]
  off: [hard_day, long_run]
  hard_day: plan_quality # not the weekday
  long_run: weekly_aerobic_long_run # any weekday; a Saturday long-ladder day too
  pre_race_days: 14 # the 14 days before rr_800_r0_x1, not the race day
  pre_race_dose: easy
  pre_race_plyo: false
  clear_template: rr_800_r0_x1 # that day and the day before

injury_level: # MB6
  levels: [easy, medium, hard]
  period_days: 14
  advances_on: check_in
```

## Taper volume (LF1)

Phase 8 is the taper. It is the last two weeks when the season has them. It is one week when the season is one week or eight weeks. A two-week season is two taper weeks.

The taper keeps the easy days and a short weekend run. It does not drop the week down to the two quality sessions. That drop was about 96% of a full training week (a 20 km Saturday week is 38300 m of work and the two quality sessions are 1500 m). The cut is about 42% in the first taper week and about 60% in the race week, both against the last training week's total work. The first week keeps 58%. The race week keeps 40%. A one-week taper is the race week, so it uses the 60% cut.

Quality intensity does not change. Tuesday stays `mv_60_r120_x10` (600 m). The non-final Thursday stays `rr_300_r180_x3` (900 m). The race week Saturday stays `rr_800_r0_x1` (800 m). Those templates are not shortened and not swapped for an easier family. The volume cut is on the easy days and the weekend run. Easy days stay at 5 km until the keep percent needs 4 km. The short weekend run is an aerobic run shorter than the previous long run. On race week the race is the Saturday session.

The same keep percents apply for any easy-day count. The rule does not assume six sessions and does not delete easy days to reach the percent. Distances are the legal menu rungs (4 km, then 5–20 km by 500 m) closest to the target. When the 4 km floor is already as close as the week can get, that floor is the cut.

Tuesday records `capacity_weight` because max velocity outweighs race readiness. Thursday does not. The weeks include no speed-endurance or anaerobic-capacity session. `rr_200_r180_x4` stays on the phase 8 menu. These weeks do not place it.

A drop against the previous week is allowed. Freshness wins, and the cap below is a ceiling on a rise. Each phase 8 session carries `phase_8`, `phase_8_freshness`, `phase_8_no_hard_se_or_an`, and `taper_volume`.

## Distance cap (MB7)

Total weekly distance is the sum of planned work meters for every session in the Sunday–Saturday week. Work meters are the rep length times the rep count in the template id. The sum includes quality reps. Easy days and the long run are part of the same sum.

From one week to the next that sum may rise by at most 10 percent. The test is integer: `new * 10 <= previous * 11`. A smaller new week passes. With no current weekly distance, the first week has no previous week, so the cap does not cut it.

Start can store `weekly_km`, the current weekly distance in kilometers. That number, converted to meters, is the previous volume for week 1. Week 1 may rise by at most 10 percent from it, on the same total. The week carries `week_1_current_volume`. A blank field leaves week 1 without that baseline.

Week 1 is judged as the full Sunday–Saturday week. Days before the start date are left off the emitted plan. Week 2 is compared with that full week, including the days that were not emitted.

`engines/season.py` sums every planned work meter. A phase change that lengthens quality reps can refuse the next long-run step even when the easy and long meters would have fit. `adapt()` rebuilds later weeks under the same cap. The judged week stays as written. A cut emits `weekly_distance_cap`. It also keeps `ten_percent_easier_template`, so the existing "Easier" label still matches.

## Hard-session cap (MB9)

The hard-session distance cap is its own test. Hard distance is the sum of planned work meters on anaerobic and neuromuscular sessions: max velocity, speed, race readiness, speed endurance, and anaerobic capacity. Threshold and aerobic power stay quality sessions. They do not count toward this meter cap. The two-session count and the 10 percent total still limit them. From one week to the next that anaerobic sum rises by at most about 20 percent, or by 400 m when the previous week is low. The 20 percent test is integer: `new * 5 <= previous * 6`. The low-week test is `new <= previous + 400`. A rise passes when either test passes. The ceiling is the larger of the two. A smaller new week passes. The first week has no previous hard distance, so this cap does not cut it. A week with no anaerobic meters leaves the next week without an anaerobic baseline, the same way the first week does. Current weekly kilometers are a total, not a hard-distance baseline.

The same week still has to pass the 10 percent total. A hard-distance rise that would push total planned work past `new * 10 <= previous * 11` is refused. A week can pass the total and fail the hard-distance cap. The cap then shortens the anaerobic quality pair. Threshold and aerobic power are not swapped out to satisfy this meter cap.

A training week still places at most two quality sessions, Tuesday then Thursday. The count uses `new * 10 <= previous * 11` on the count alone. A third hard session is not placed. With two hard sessions, the next week may stay at two (`20 <= 22`) and may not go to three (`30 > 22`).

When the weight-chosen pair would break the distance cap, the week takes another described pair under the ceiling. A pair that includes a primary family is preferred when one fits. Among those, a primary family the previous week did not run is preferred, so the phase's stimuli arrive as soon as the meters allow. Then the longer pair. Then the higher capacity weight. Otherwise a pair from the phase's primary and secondary families is preferred. The described menu fills the rest of the rise until a phase template fits. Secondary work is not kept ahead of primary work. The trim runs before the distance cap chooses the long run. A distance trim emits `hard_session_cap`. The weight choice is unchanged on a week the cap does not cut.

## Hold placement (MB4)

When the distance cap refuses the next 500 m Saturday step, Saturday stays on the previous rung. The step does not skip ahead. That Saturday carries `ten_percent_hold` together with `weekly_distance_cap`. Sunday, Monday, and Wednesday stay `aer_5000_r0_x1`. Tuesday and Thursday stay quality. The hard-session distance cap may shorten those days. The count cap is what drops an extra hard day.

If Saturday is already on the 5 km rung and the week still misses the distance cap, one easy day may become `aer_4000_r0_x1`. That easy day carries `ten_percent_hold`. A week of `aer_5000_r0_x1` is preferred whenever it fits. The hold is not moved onto Tuesday or Thursday.

The 20 km end of the ladder is `weekly_aerobic_long_run` without `ten_percent_hold`. The first week has no previous rung, so it carries no hold.

`_pack` today stores an empty hold set, so `ten_percent_hold` is defined and never written. The later code PR writes it on the Saturday that stayed, or on the `aer_4000_r0_x1` easy day when that day is what fit.

## Weekly strength set (E3)

The weekly strength set is the general-prevention four in `web/lib/injury-content.ts`: four ids from `GENERAL_IDS`, easy doses, the same four every week. The set is Monday and Thursday. A day that shows it carries `weekly_strength_set`.

A rebuilding area keeps its own easy, medium, and hard doses on rebuilding days. Bone stress is the walk-run message and is not this set. The daily core circuit in `web/lib/core-content.ts` and the three-round core note in `engines/warmup.py` stay as they are. They are not this set.

The set contributes 0 m to total weekly distance and 0 to the hard-session count. It does not move the 800 pace anchor. Exercise text stays in the app. A done mark, when a later PR stores one, is the athlete and the date, on the pattern of `core_completions`: row level security on, anon revoked. This note adds no table. A later migration takes the next free number after `ls supabase/migrations` and leaves 021–029 reserved.

## Block spacing (MB5)

The week starts on Sunday. Rebuild blocks and the plyo block land on days the plan leaves open. A hard day is a quality session on the plan. A Tuesday or Thursday that the plan marks easy is not a hard day. A Wednesday the plan marks quality is a hard day. The long run is a session that carries `weekly_aerobic_long_run`, on any weekday, and a Saturday whose template is on the long ladder.

No rebuild block and no plyo block lands on a hard day or the long run. The week takes up to three of the days that remain. Sunday, Wednesday, and Friday are used first, and only when they are open. If one of those is hard, long, or a race, the next open day in the week fills the slot. A week with fewer than three open days keeps fewer blocks. The weekly strength set stays on Monday and Thursday. It is not a rebuild block and not a plyo block, and this rule does not move it. A general exercise whose area is being rebuilt that day is left off the general block.

The plyo block is the jumps, hops, bounds, skips, and pogos for the areas being rebuilt. It shares the rebuild days. Outside the pre-race window it is its own block.

The 14 days before the next `rr_800_r0_x1` are capped and plyo-free. The dose shown is easy, whatever level is stored. The plyo block is omitted. The race day itself is not one of those 14. A day in that window that is also a hard day or the long run still has no block.

A day is clear when that day’s template is `rr_800_r0_x1`, or the next day’s template is `rr_800_r0_x1`. Other race-readiness reps stay on the calendar. A clear day has no general set, no rebuild block, and no plyo block, and it carries `block_race_clear`. A day that shows a rebuild or plyo block carries `block_spacing`. A hard day with neither carries `block_off_hard`. The long run carries `block_off_long`. A capped day carries `block_pre_race_cap` and `block_plyo_free`.

The spacing does not move a run. It does not spend the distance cap or the hard-session cap.

## Injury levels (MB6)

Levels are easy, medium, and hard, stored as 0, 1, and 2. A newly selected area starts at easy, with the anchor on that day.

The stored level is the level the doses use. It changes when the athlete checks in.

A check-in may raise the level by one step when `(today - anchor).days >= 14` and the stored level is below hard. The anchor day is day 0. The first eligible day is the anchor plus 14 days (`2026-11-01` stays easy through `2026-11-14` and is eligible on `2026-11-15`). The check-in stores the new level and sets the anchor to that day. It emits `injury_level_check_in`. The route is `POST /injury/areas/{area_id}/check-in`. A check-in before that day, or at hard, is refused, and the stored level stays.

Until that check-in is stored, a due area stays at the stored level and the read emits `injury_level_waiting`.

Step back is the check-in that lowers the level. `POST /injury/areas/{area_id}/step-back` stores one level below the stored level and sets the anchor to today. It emits `injury_step_back`. It subtracts from the stored level. The 14-day count does not raise the level before that subtraction. Easy refuses a step back, as it does today.

`engines/injury.py` `level_index` and `web/lib/injury-content.ts` `levelOn` return the stored level. A date does not raise it. `level_due` and `levelDue` share the 14-day cut. The check-in route stores the new level. A sore-spot check-in on the stretch record is a different row. It does not move an injury level, and an injury check-in does not clear a sore spot.

## Reason codes

| Code | When it fires |
| --- | --- |
| `taper_volume` | A phase 8 session in the 42% then 60% taper cut (LF1) |
| `weekly_distance_cap` | The 10% total-distance cap cut the week (MB7) |
| `week_1_current_volume` | Week 1 used the current weekly distance from Start as its baseline (MB7) |
| `hard_session_cap` | The hard-session distance cap cut the week (MB9) |
| `ten_percent_hold` | Saturday kept the previous long-run rung, or an easy day became `aer_4000_r0_x1`, because of that distance cap (MB4) |
| `weekly_strength_set` | The general-prevention four are on this day (E3) |
| `block_spacing` | A rebuild or plyo block is on a day the plan left open (MB5) |
| `block_off_hard` | The plan's hard day has no rebuild block and no plyo block |
| `block_off_long` | The long run has no rebuild block and no plyo block |
| `block_race_clear` | The 800 race, or the day before it, cleared the blocks |
| `block_pre_race_cap` | One of the 14 days before the 800, and the dose is easy |
| `block_plyo_free` | One of the 14 days before the 800, and the plyo block is omitted |
| `injury_level_check_in` | A check-in raised the stored level by one step (MB6) |
| `injury_level_waiting` | 14 days have passed and the stored level is still the old one |
| `injury_step_back` | A step back stored one level lower and restarted the 14 days |

`phase_8_freshness`, `phase_8_no_hard_se_or_an`, and `ten_percent_easier_template` stay on the sessions that already carry them.

## Version tag

Season rows this contract writes store `ontology_version: rio/v0.3`. The tag is that string. `engines/ledger.py` still sets `ONTOLOGY_VERSION` from `rio/v0.1`. This note does not change that constant, a template, a constraint, or a weight.

The contract does not write `score`, `probability`, or `readiness`.
