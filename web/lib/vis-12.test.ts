import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const session = readFileSync(new URL("../components/SessionView.tsx", import.meta.url), "utf8");
const plan = readFileSync(new URL("../components/PlanView.tsx", import.meta.url), "utf8");
const css = readFileSync(new URL("../components/vis-12.css", import.meta.url), "utf8");

test("rep boxes are groups of four and each rep input is 44 by 44", () => {
  assert.match(session, /chunkIndexed\(values\)/);
  assert.match(session, /className=\{count === 1 \? "rio-rep-group is-single" : "rio-rep-group"\}/);
  assert.match(session, /aria-label=\{count > 1 \? `Rep \$\{index \+ 1\}` : "Time"\}/);
  assert.match(css, /grid-template-columns:\s*repeat\(4,\s*minmax\(44px,\s*1fr\)\)/);
  assert.match(css, /\.rio-rep-group:not\(\.is-single\) input \{[^}]*width:\s*44px;/);
  assert.match(css, /\.rio-rep-group:not\(\.is-single\) input \{[^}]*height:\s*44px;/);
  assert.match(css, /min-width:\s*44px;/);
  assert.match(css, /min-height:\s*44px;/);
});

test("the season list starts closed, and only the current week starts open", () => {
  assert.match(plan, /className="rio-weeks rio-season"/);
  assert.equal(plan.includes('className="rio-weeks rio-season" defaultOpen'), false);
  assert.match(plan, /const \[openPhase, setOpenPhase\] = useState\(""\)/);
  assert.match(plan, /useState<PlanViewName>\("Calendar"\)/);
  assert.match(plan, /className="rio-season-week"/);
  assert.match(plan, /defaultOpen=\{row\.status === "current"\}/);
  assert.match(plan, /<h3 className="rio-week-title">/);
  assert.match(plan, /className="rio-reasons-box"/);
});

test("Session and Plan keep the merged pages and the four type sizes", () => {
  for (const token of ["var(--fs-16)", "var(--fs-24)", "var(--fs-32)", "var(--fs-48)"]) {
    assert.match(css, new RegExp(token.replace(/[()]/g, "\\$&")));
  }
  assert.match(css, /margin-top:\s*16px/);
  assert.match(css, /gap:\s*16px/);
  assert.equal(css.includes("font-size: 13px"), false);
  assert.match(session, /<QuickCheck/);
  assert.match(session, /<SessionAdjust/);
  assert.match(session, /filledConfirmLine\(showIntervals\)/);
  assert.match(session, /aria-label="Before the race"/);
  assert.match(session, /aria-label="Race splits and cues"/);
  assert.match(session, /<CoachDayLabels/);
  assert.match(plan, /<RaceTimeForm/);
  assert.match(plan, /<RecapLines part="season"/);
  assert.match(plan, /<RecapLines part="block"/);
  assert.match(plan, /planConnectCard\(/);
  assert.match(plan, /<CoachDayLabels/);
  assert.equal(/\b(score|probability|readiness)\b/.test(session + plan + css), false);
});
