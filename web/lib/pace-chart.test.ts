import assert from "node:assert/strict";
import test from "node:test";
import {
  easySeries,
  marksFigure,
  mentionsBan,
  paceCopyText,
  paceVisible,
  repSeries,
  secondsFigure,
} from "./pace-chart.ts";
import type { PacePoint, PaceTarget } from "./types.ts";

const points: PacePoint[] = [
  { date: "2026-04-21", seconds: 20, week: 1, template_id: "spd_150_r150_x8", mark: "on_track" },
  { date: "2026-04-23", seconds: 31, week: 1, template_id: "se_200_r200_x6", mark: "smashing" },
  { date: "2026-04-24", seconds: 2400, week: 1, template_id: "aer_8000_r0_x1" },
];

const targets: PaceTarget[] = [
  { date: "2026-04-21", seconds: 19.5, week: 1, template_id: "spd_150_r150_x8" },
  { date: "2026-04-23", seconds: 30, week: 1, template_id: "se_200_r200_x6" },
  { date: "2026-04-24", seconds: 2520, week: 1, template_id: "aer_8000_r0_x1" },
];

test("rio_only points split into reps and easy, with no prescribed line", () => {
  const reps = repSeries(points, []);
  const easy = easySeries(points, []);
  assert.deepEqual(
    reps.actuals.map((row) => row.date),
    ["2026-04-21", "2026-04-23"],
  );
  assert.deepEqual(
    easy.actuals.map((row) => row.date),
    ["2026-04-24"],
  );
  assert.equal(reps.prescribed.length, 0);
  assert.equal(easy.prescribed.length, 0);
  const figure = secondsFigure(reps.actuals, reps.prescribed);
  assert.ok(figure);
  assert.equal(figure.targetLine, null);
  assert.equal(figure.targets.length, 0);
  assert.equal(figure.actuals.length, 2);
  assert.equal(mentionsBan(JSON.stringify(figure)), null);
});

test("all adds prescribed targets on the same split", () => {
  const reps = repSeries(points, targets);
  const easy = easySeries(points, targets);
  assert.equal(reps.prescribed.length, 2);
  assert.equal(easy.prescribed.length, 1);
  const repsFigure = secondsFigure(reps.actuals, reps.prescribed);
  const easyFigure = secondsFigure(easy.actuals, easy.prescribed);
  assert.ok(repsFigure?.targetLine);
  assert.equal(easyFigure?.targetLine, null);
  assert.equal(easyFigure?.targets.length, 1);
  assert.equal(repsFigure.targets[0]?.label.includes("Target"), true);
  assert.equal(mentionsBan(JSON.stringify(repsFigure)), null);
  assert.equal(mentionsBan(JSON.stringify(easyFigure)), null);
});

test("an empty chart and a bad mark draw nothing", () => {
  assert.equal(paceVisible({ points: [], weeks: [] }), false);
  assert.equal(paceVisible({ points: [], weeks: [], targets: [] }), false);
  assert.equal(paceVisible(null), false);
  assert.equal(marksFigure([{ week: 1, mark: "great" }]), null);
  assert.equal(marksFigure([{ week: 0, mark: "on_track" }]), null);
  assert.equal(repSeries([{ date: "nope", seconds: 20, template_id: "spd_150_r150_x8" }], []).some, false);
});

test("week marks use the stored words and skip a second copy of the week", () => {
  const figure = marksFigure([
    { week: 1, mark: "on_track" },
    { week: 1, mark: "smashing" },
    { week: 2, mark: "not_hitting" },
  ]);
  assert.ok(figure);
  assert.deepEqual(
    figure.dots.map((dot) => dot.label),
    ["Week 1 · On track", "Week 2 · Not hitting"],
  );
  assert.deepEqual(
    figure.yLabels.map((label) => label.text),
    ["On track", "Not hitting"],
  );
  assert.equal(mentionsBan(JSON.stringify(figure)), null);
  assert.equal(paceVisible({ points: [], weeks: [{ week: 1, mark: "on_track" }] }), true);
});

test("extra keys on a point are not copied onto the chart", () => {
  const dirty = [
    {
      date: "2026-04-21",
      seconds: 20,
      template_id: "spd_150_r150_x8",
      mark: "on_track",
      score: 3,
      grade: "A",
      percent: 10,
      probability: 0.4,
      readiness: 1,
    },
  ] as unknown as PacePoint[];
  const figure = secondsFigure(repSeries(dirty, []).actuals, []);
  const text = JSON.stringify(figure);
  assert.equal(mentionsBan(text), null);
  assert.equal(text.includes("spd_150"), false);
  assert.equal(mentionsBan(paceCopyText()), null);
});
