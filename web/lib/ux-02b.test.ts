import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { emptyRecapValue, recapSummaryLines, recapWeekRows } from "./recap-lines.ts";
import { isPlanSection, planSectionFromQuery } from "./plan.ts";

const plan = readFileSync(new URL("../components/PlanView.tsx", import.meta.url), "utf8");
const recap = readFileSync(new URL("../components/RecapLines.tsx", import.meta.url), "utf8");
const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");

test("UX-02b /plan sections default to Calendar unless ?view= is set", () => {
  assert.match(plan, /PLAN_SECTIONS/);
  assert.match(plan, /useState<PlanSectionName>\("Calendar"\)/);
  assert.match(plan, /asked \?\? "Calendar"/);
  assert.equal(plan.includes("rio_plan_section"), false);
  assert.match(plan, /role="tablist"/);
  assert.equal(plan.includes('className="rio-plan-gap"'), false);
  assert.equal(isPlanSection("Phases"), true);
  assert.equal(planSectionFromQuery("weeks"), "Weeks");
  assert.equal(planSectionFromQuery("nope"), null);
});

test("UX-02b desktop phase tiles are a 4 by 2 grid and mobile keeps the strip", () => {
  assert.match(css, /\.rio-phase-bar \{[\s\S]*?grid-template-columns:\s*repeat\(4,\s*minmax\(0,\s*1fr\)\)/);
  assert.match(enhance, /\.rio-v3 \.rio-phase-bar \{[\s\S]*?grid-template-columns:\s*repeat\(4,\s*minmax\(0,\s*1fr\)\)/);
  assert.match(enhance, /@media \(max-width: 767px\)[\s\S]*?\.rio-v3 \.rio-phase-bar \{[\s\S]*?display: flex;/);
  assert.match(enhance, /\.rio-v3 \.rio-phase-bar::\-webkit-scrollbar \{ display: none; \}/);
});

test("UX-02b recap rows hide empty volume and never dump bullets", () => {
  assert.equal(recap.includes("<ul>"), false);
  assert.equal(recap.includes("<li"), false);
  assert.match(recap, /rio-recap-week/);
  assert.equal(emptyRecapValue("0 m · 0 m the week before"), true);
  assert.equal(emptyRecapValue("2,400 m"), false);
  const summary = recapSummaryLines({
    lines: ["Phase 4.", "1 of 2 sessions recorded.", "Week 1: 1 of 2.", "Strava 9 m."],
  });
  assert.deepEqual(summary, ["Phase 4.", "1 of 2 sessions recorded."]);
  const rows = recapWeekRows({
    lines: ["Week 1: 1 of 2.", "Week 1 volume: 0 m · 0 m the week before.", "Week 1: Next week stays as written."],
    entries: [
      {
        week: 1,
        recap: {
          completed: "1 of 2",
          marks: "—",
          volume: "0 m · 0 m the week before",
          next: "Next week stays as written.",
        },
        review: { shown: true, unknown: false, went_well: ["Tuesday splits were within 2%."], to_watch: [] },
      },
    ],
  });
  assert.equal(rows.length, 1);
  assert.equal(rows[0]?.volume, "");
  assert.equal(rows[0]?.completed, "1 of 2");
});

test("recap week rows keep every season week in order", () => {
  const rows = recapWeekRows({
    lines: ["Week 1: 1 of 2.", "Week 3: 2 of 2."],
    entries: [
      { week: 1, recap: { completed: "1 of 2", marks: "", volume: "", next: "" }, review: { unknown: false } },
      { week: 3, recap: { completed: "2 of 2", marks: "", volume: "", next: "" }, review: { unknown: false } },
    ],
  }, true);
  assert.deepEqual(
    rows.map((row) => row.week),
    [1, 2, 3],
  );
  assert.equal(rows[1]?.unknown, true);
});
