import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { isPublicPath, PRIVATE_PREFIXES, PUBLIC_PATHS } from "./public-routes.ts";
import {
  HEALTH_OFF,
  flagLabels,
  inviteExpiry,
  markText,
  repTables,
  runPace,
  runsThisWeek,
  weekBounds,
  weekTitle,
  withoutScores,
  workoutLabel,
} from "./team-home.ts";

const here = dirname(fileURLToPath(import.meta.url));

test("a nested banned key is dropped before display", () => {
  const clean = withoutScores({
    display_name: "Ada",
    mark: "on_track",
    nested: { note: "kept", score: 1, probability: 0.2, readiness: 3, readiness_score: 4 },
  });
  assert.equal(clean.display_name, "Ada");
  assert.equal(clean.mark, "on_track");
  assert.deepEqual(clean.nested, { note: "kept" });
});

test("only the three rules marks are shown", () => {
  assert.equal(markText("on_track"), "On track");
  assert.equal(markText("not_hitting"), "Not hitting");
  assert.equal(markText("smashing"), "Smashing");
  assert.equal(markText(0.91), "—");
  assert.equal(markText("grade"), "—");
  assert.equal(markText(null), "—");
});

test("roster flags use the two coach words", () => {
  assert.deepEqual(flagLabels({ missed_hard: true, no_runs_7d: true }), ["Missed a hard day", "No runs in 7 days"]);
  assert.deepEqual(flagLabels({ missed_hard: false, no_runs_7d: false }), []);
});

test("workout names stay in words", () => {
  assert.equal(workoutLabel("se_400_r90_x6"), "6 × 400 m");
  assert.equal(workoutLabel("aer_8000_r0_x1", ["extra_easy_day"]), "Easy 8 km");
  assert.equal(workoutLabel("aer_12000_r0_x1", ["weekly_aerobic_long_run"]), "Long 12 km");
  assert.equal(workoutLabel("rr_800_r0_x1"), "800 m race");
});

test("stored reps and a checked time keep a Target", () => {
  const stored = repTables(
    [
      {
        date: "2026-12-02",
        template_id: "se_400_r90_x2",
        numbers: [59.2, 59.4],
        kind: "stored",
        mark: "on_track",
        target: 59.2,
      },
    ],
    "miles",
    "iso",
  );
  assert.equal(stored[0]?.rows[0]?.target, "59.2 s");
  assert.notEqual(stored[0]?.rows[0]?.target, "—");
  const checked = repTables(
    [
      {
        date: "2026-12-03",
        template_id: "spd_150_r150_x8",
        numbers: [1328],
        kind: "check",
        target: 20.7,
        actual: 1328,
      },
    ],
    "miles",
    "iso",
  );
  assert.equal(checked[0]?.mark, "Check this time");
  assert.equal(checked[0]?.rows[0]?.actual, "Check this time");
  assert.notEqual(checked[0]?.rows[0]?.actual, "1328 s");
});

test("rep times of 60 seconds or more use m:ss", () => {
  const tables = repTables(
    [
      {
        date: "2026-12-02",
        template_id: "thr_1000_r60_x1",
        numbers: [192.4],
        kind: "pace",
        mark: "on_track",
        target: 192.4,
      },
      {
        date: "2026-12-03",
        template_id: "spd_150_r150_x1",
        numbers: [20.7],
        kind: "pace",
        mark: "on_track",
        target: 20.7,
      },
    ],
    "miles",
    "iso",
  );
  assert.equal(tables[0]?.rows[0]?.target, "3:12.4");
  assert.equal(tables[0]?.rows[0]?.actual, "3:12.4");
  assert.equal(tables[1]?.rows[0]?.actual, "20.7 s");
  assert.equal(tables[0]?.rows[0]?.rest, "1:00");
});

test("a rep table keeps Rep, Target, Actual, and Rest", () => {
  const tables = repTables(
    [
      {
        date: "2026-12-02",
        template_id: "se_400_r90_x2",
        numbers: [65.1, 66],
        kind: "pace",
        mark: "on_track",
        target: 64,
        actual: 65.55,
      },
    ],
    "miles",
    "iso",
  );
  assert.equal(tables.length, 1);
  assert.equal(tables[0]?.title, "2 × 400 m");
  assert.equal(tables[0]?.mark, "On track");
  assert.deepEqual(tables[0]?.rows, [
    { rep: "1", target: "1:04", actual: "1:05.1", rest: "1:30" },
    { rep: "2", target: "1:04", actual: "1:06", rest: "1:30" },
  ]);
});

test("the runs table is the Sunday week that contains today", () => {
  const bounds = weekBounds("2026-12-05");
  assert.deepEqual(bounds, { start: "2026-11-29", end: "2026-12-05" });
  assert.equal(weekTitle("2026-11-29", "2026-12-05", "iso"), "2026-11-29 – 2026-12-05");
  const rows = runsThisWeek(
    [
      { date: "2026-11-28", distance_m: 5000, elapsed_seconds: 1500 },
      { date: "2026-12-01", distance_m: 1609.344, elapsed_seconds: 480 },
      { date: "2026-12-05", distance_m: 8000, elapsed_seconds: 2400 },
    ],
    "2026-12-05",
    "miles",
    "iso",
  );
  assert.equal(rows.length, 2);
  assert.equal(rows[0]?.date, "2026-12-05");
  assert.equal(rows[1]?.date, "2026-12-01");
  assert.equal(rows[1]?.time, "8:00");
  assert.equal(rows[1]?.pace, "8:00 /mi");
  assert.equal(runPace(5000, 1200, "km"), "4:00 /km");
  assert.deepEqual(runsThisWeek([{ date: "2026-12-01", distance_m: 1000, elapsed_seconds: 300 }], "", "miles", "iso"), []);
});

test("health starts off as three lines", () => {
  assert.deepEqual(HEALTH_OFF, ["Heart rate is off.", "Injuries are off.", "Recovery routines are off."]);
});

test("an invite expiry is a date, not the code", () => {
  assert.equal(inviteExpiry("2026-12-19T15:04:00Z", "iso"), "2026-12-19 15:04 UTC");
});

test("/team is private and the page stays behind the teams flag", () => {
  assert.equal(isPublicPath("/team"), false);
  assert.equal(PUBLIC_PATHS.includes("/team" as (typeof PUBLIC_PATHS)[number]), false);
  assert.ok(PRIVATE_PREFIXES.includes("/team"));
  const page = readFileSync(join(here, "../app/team/page.tsx"), "utf8");
  assert.match(page, /teamsEnabled/);
  assert.match(page, /notFound\(\)/);
  assert.match(page, /index: false/);
  assert.doesNotMatch(page, /\bscore\b|\bprobability\b|\breadiness\b/);
  const teamView = readFileSync(join(here, "../components/TeamView.tsx"), "utf8");
  const teamAthlete = readFileSync(join(here, "../components/TeamAthlete.tsx"), "utf8");
  assert.match(teamView, /useLoadDeadline/);
  assert.match(teamAthlete, /Couldn(?:'|\&apos;)t load/);
  assert.match(teamAthlete, /Try again/);
  assert.match(teamAthlete, /No reps recorded yet\./);
  const nav = readFileSync(join(here, "../components/Nav.tsx"), "utf8");
  assert.match(nav, /teamsEnabled\(\)/);
  assert.match(nav, /role === "coach"/);
  assert.match(nav, /href: "\/team"/);
  for (const name of [
    "TeamView.tsx",
    "TeamAthlete.tsx",
    "InviteDialog.tsx",
    "AssignExercises.tsx",
    "AddEvent.tsx",
    "PickWorkout.tsx",
    "TeamSettings.tsx",
    "CoachDialog.tsx",
  ]) {
    const source = readFileSync(join(here, "../components", name), "utf8");
    assert.doesNotMatch(source, /\bscore\b|\bprobability\b|\breadiness\b/, name);
  }
});
