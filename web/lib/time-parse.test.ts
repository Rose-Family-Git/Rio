import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  PLAUSIBLE_800_MAX,
  PLAUSIBLE_800_MIN,
  START_TIME_HINT,
  TIME_800_OUT_OF_RANGE,
  TimeParseError,
  parseLine,
  plainRangeMessage,
  readStartTime,
  require800,
} from "./time-parse.ts";

type Clock = {
  text: string;
  minutes: number;
  seconds: number;
  fraction: string;
  total: string;
  reason: string;
};

type Line = {
  text: string;
  reason: string;
  structure: { text: string; count: number; meters: number; reason: string } | null;
  clocks: Clock[];
};

type Case = {
  id: string;
  op: "parse_line" | "require_800";
  input: string | null;
  invalid_message?: string;
  error?: { reason: string; message: string };
  line?: Line;
  clock?: Clock;
};

type Fixture = {
  plausible_800_s: { min: number; max: number };
  range_message: string;
  cases: Case[];
};

const fixture = JSON.parse(readFileSync(new URL("../../tests/fixtures/time_parse.json", import.meta.url), "utf8")) as Fixture;

test("the pace file, the fixture, and this parser share one 800 range", () => {
  const pace = readFileSync(new URL("../../rio/v0.3/pace.yml", import.meta.url), "utf8");
  const block = pace.split("plausible_800_s:")[1] ?? "";
  const min = /min:\s*(\d+)/.exec(block);
  const max = /max:\s*(\d+)/.exec(block);
  assert.ok(min && max);
  assert.equal(Number(min[1]), fixture.plausible_800_s.min);
  assert.equal(Number(max[1]), fixture.plausible_800_s.max);
  assert.equal(PLAUSIBLE_800_MIN, fixture.plausible_800_s.min);
  assert.equal(PLAUSIBLE_800_MAX, fixture.plausible_800_s.max);
  assert.equal(plainRangeMessage(), fixture.range_message);
});

test("Python and TypeScript read the same time-parse fixture", () => {
  for (const item of fixture.cases) {
    let got: Clock | Line | undefined;
    try {
      if (item.op === "parse_line") got = parseLine(item.input);
      else got = require800(item.input, item.invalid_message ?? "");
    } catch (caught) {
      assert.ok(caught instanceof TimeParseError, item.id);
      assert.deepEqual({ reason: caught.reason, message: caught.message }, item.error, item.id);
      continue;
    }
    assert.equal(item.error, undefined, item.id);
    assert.deepEqual(got, item.op === "parse_line" ? item.line : item.clock, item.id);
  }
});

test("Start keeps the written 800, refuses 1:75, a structure, and a time outside 1:30–4:10", () => {
  assert.deepEqual(readStartTime("1:55", "current_time"), { text: "1:55" });
  assert.deepEqual(readStartTime(" 4:10 ", "goal_time"), { text: "4:10" });
  assert.deepEqual(readStartTime("2:02.50", "current_time"), { text: "2:02.50" });
  assert.deepEqual(readStartTime("1:75", "current_time"), { error: START_TIME_HINT });
  assert.deepEqual(readStartTime("3 × 800", "current_time"), { error: START_TIME_HINT });
  assert.deepEqual(readStartTime("nope", "goal_time"), { error: START_TIME_HINT });
  assert.deepEqual(readStartTime("9:00.00", "current_time"), { error: plainRangeMessage() });
  assert.equal(plainRangeMessage(), "An 800 is between 1:30 and 4:10.");
  assert.equal(TIME_800_OUT_OF_RANGE, "time_800_out_of_range");
});

test("StartForm reads each 800 through the shared parser", () => {
  const form = readFileSync(new URL("../components/StartForm.tsx", import.meta.url), "utf8");
  assert.match(form, /readStartTime\(current, "current_time"\)/);
  assert.match(form, /readStartTime\(goal, "goal_time"\)/);
  assert.match(form, /readStartTime\(link\.current_time, "current_time"\)/);
  assert.match(form, /readStartTime\(link\.goal_time, "goal_time"\)/);
  assert.equal(form.includes("raceTimeError"), false);
});
