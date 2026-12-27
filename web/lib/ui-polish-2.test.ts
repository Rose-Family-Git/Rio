import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { currentPlanWeek, recapWeekStatus, type RecapWeekRow } from "./recap-lines.ts";

const recap = readFileSync(new URL("../components/RecapLines.tsx", import.meta.url), "utf8");
const plan = readFileSync(new URL("../components/PlanView.tsx", import.meta.url), "utf8");
const core = readFileSync(new URL("../components/CoreView.tsx", import.meta.url), "utf8");
const foam = readFileSync(new URL("../components/FoamView.tsx", import.meta.url), "utf8");
const past = readFileSync(new URL("../components/PastSeasonsView.tsx", import.meta.url), "utf8");
const session = readFileSync(new URL("../components/SessionView.tsx", import.meta.url), "utf8");

function row(partial: Partial<RecapWeekRow> & { week: number }): RecapWeekRow {
  return {
    completed: "",
    marks: "",
    volume: "",
    next: "",
    unknown: false,
    wentWell: [],
    toWatch: [],
    ...partial,
  };
}

test("compact week status uses Completed text or the unknown sentence", () => {
  assert.equal(recapWeekStatus(row({ week: 1, completed: "3 of 5 sessions" })), "3 of 5 sessions");
  assert.equal(recapWeekStatus(row({ week: 2, unknown: true })), "No results recorded yet");
  assert.equal(recapWeekStatus(row({ week: 3 })), "No results recorded yet");
});

test("default-open week is the plan week marked current", () => {
  assert.equal(
    currentPlanWeek([
      { week: 1, status: "done" },
      { week: 2, status: "current" },
      { week: 3, status: "upcoming" },
    ]),
    2,
  );
  assert.equal(currentPlanWeek([{ week: 1, status: "done" }]), null);
  assert.equal(currentPlanWeek(undefined), null);
});

test("UI polish batch 2 keeps libraries and recap behind toggles", () => {
  assert.match(plan, /weeksLayout="compact"/);
  assert.match(recap, /weeksLayout = "cards"/);
  assert.match(core, /Browse full core library/);
  assert.match(foam, /Browse full foam rolling library/);
  assert.match(past, /title="Season recap"/);
  assert.match(session, /Open page/);
  assert.match(session, /href="\/stretch"/);
  assert.match(session, /href="\/core"/);
  assert.match(session, /href="\/foam"/);
  assert.match(session, /href="\/recovery"/);
});
