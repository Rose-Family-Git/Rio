import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  assertPagespeedRecord,
  buildPagespeedRecord,
  enforcementMode,
  formatKb,
  jsViolations,
  lighthouseViolations,
  medianScores,
  readRouteBundleStats,
  runCheck,
} from "./check-weight.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const budget = JSON.parse(fs.readFileSync(path.join(here, "perf-budget.json"), "utf8"));
const script = path.join(here, "check-weight.mjs");

test("budget is 100 KB of JavaScript, 4 Lighthouse points, and 3 main runs", () => {
  assert.equal(budget.jsAddedBytes, 100 * 1024);
  assert.equal(formatKb(budget.jsAddedBytes), "100 KB");
  assert.equal(budget.lighthousePoints, 4);
  assert.equal(budget.mainRunsBeforeFail, 3);
});

test("a page that adds 100 KB of JavaScript fails, naming the page and the number", () => {
  const baseline = { "/about": 200000, "/": 180000 };
  const over = jsViolations({
    baseline,
    current: { "/about": 200000 + budget.jsAddedBytes, "/": 180000 + budget.jsAddedBytes - 1 },
    jsAddedBytes: budget.jsAddedBytes,
  });
  assert.equal(over.length, 1);
  assert.equal(over[0].page, "/about");
  assert.equal(over[0].number, 102400);
  assert.match(over[0].message, /\/about added 102400 bytes of JavaScript \(100 KB\)\./);

  const under = jsViolations({
    baseline,
    current: { "/about": 200000 + budget.jsAddedBytes - 1 },
    jsAddedBytes: budget.jsAddedBytes,
  });
  assert.equal(under.length, 0);
});

test("a new page 100 KB heavier than the heaviest page fails", () => {
  const violations = jsViolations({
    baseline: { "/": 180000, "/about": 200000 },
    current: { "/": 180000, "/about": 200000, "/plan": 200000 + budget.jsAddedBytes },
    jsAddedBytes: budget.jsAddedBytes,
  });
  assert.equal(violations.length, 1);
  assert.equal(violations[0].page, "/plan");
  assert.equal(violations[0].number, 102400);
});

test("a page that loses 4 Lighthouse points fails, naming the page and the number", () => {
  const lost = lighthouseViolations({
    baseline: { "/sign-in": 90, "/about": 88 },
    current: { "/sign-in": 86, "/about": 85 },
    lighthousePoints: budget.lighthousePoints,
  });
  assert.equal(lost.length, 1);
  assert.equal(lost[0].page, "/sign-in");
  assert.equal(lost[0].number, 4);
  assert.match(lost[0].message, /\/sign-in lost 4 Lighthouse points \(90 to 86\)\./);

  const kept = lighthouseViolations({
    baseline: { "/sign-in": 0.9 },
    current: { "/sign-in": 0.87 },
    lighthousePoints: 4,
  });
  assert.equal(kept.length, 0);
});

test("the first 3 main runs report and later main runs and pull requests fail", () => {
  const base = { ref: "refs/heads/main", mainRunsBeforeFail: 3 };
  assert.equal(enforcementMode({ ...base, eventName: "push", completedMainRuns: 0 }), "report");
  assert.equal(enforcementMode({ ...base, eventName: "push", completedMainRuns: 2 }), "report");
  assert.equal(enforcementMode({ ...base, eventName: "push", completedMainRuns: 3 }), "fail");
  assert.equal(
    enforcementMode({ eventName: "pull_request", ref: "refs/pull/1/merge", completedMainRuns: 0, mainRunsBeforeFail: 3 }),
    "fail",
  );
});

test("report-only still names the page and the number and exits 0", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "rio-weight-"));
  const build = path.join(dir, ".next");
  fs.mkdirSync(path.join(build, "diagnostics"), { recursive: true });
  fs.writeFileSync(
    path.join(build, "diagnostics", "route-bundle-stats.json"),
    JSON.stringify([{ route: "/about", firstLoadUncompressedJsBytes: 200000 + budget.jsAddedBytes }]),
  );
  fs.writeFileSync(path.join(dir, "baseline.json"), JSON.stringify({ jsBytes: { "/about": 200000 } }));
  const result = runCheck({
    budget: path.join(here, "perf-budget.json"),
    baseline: path.join(dir, "baseline.json"),
    build,
    check: "js",
    eventName: "push",
    ref: "refs/heads/main",
    completedMainRuns: "1",
  });
  assert.equal(result.status, 0);
  assert.match(result.text, /report-only: \/about added 102400 bytes of JavaScript \(100 KB\)\./);
});

test("the command fails a pull request that adds 100 KB, naming the page and the number", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "rio-weight-cli-"));
  const build = path.join(dir, ".next");
  fs.mkdirSync(path.join(build, "diagnostics"), { recursive: true });
  const stats = [{ route: "/privacy", firstLoadUncompressedJsBytes: 150000 }, { route: "skip", firstLoadUncompressedJsBytes: 1 }];
  fs.writeFileSync(path.join(build, "diagnostics", "route-bundle-stats.json"), JSON.stringify(stats));
  assert.deepEqual(readRouteBundleStats(path.join(build, "diagnostics", "route-bundle-stats.json")), { "/privacy": 150000 });
  fs.writeFileSync(path.join(dir, "baseline.json"), JSON.stringify({ jsBytes: { "/privacy": 150000 - budget.jsAddedBytes } }));
  const run = spawnSync(
    process.execPath,
    [
      script,
      "--baseline",
      path.join(dir, "baseline.json"),
      "--build",
      build,
      "--check",
      "js",
      "--event",
      "pull_request",
      "--ref",
      "refs/pull/28/merge",
      "--completed-main-runs",
      "0",
    ],
    { encoding: "utf8" },
  );
  assert.equal(run.status, 1);
  assert.match(run.stdout, /\/privacy added 102400 bytes of JavaScript \(100 KB\)\./);
});

test("lighthouse history uses the median and a 4 point drop fails the command", () => {
  assert.deepEqual(
    medianScores([
      { scores: { "/terms": 92 } },
      { scores: { "/terms": 88 } },
      { scores: { "/terms": 90 } },
    ]),
    { "/terms": 90 },
  );
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "rio-lh-"));
  const lhr = {
    requestedUrl: "http://127.0.0.1:3000/terms",
    categories: { performance: { score: 0.86 } },
  };
  fs.writeFileSync(path.join(dir, "lhr-terms.json"), JSON.stringify(lhr));
  fs.writeFileSync(path.join(dir, "links.json"), JSON.stringify({ links: {} }));
  fs.writeFileSync(
    path.join(dir, "samples.json"),
    JSON.stringify({ runs: [{ scores: { "/terms": 91 } }, { scores: { "/terms": 89 } }] }),
  );
  const run = spawnSync(
    process.execPath,
    [
      script,
      "--lighthouse",
      dir,
      "--history",
      path.join(dir, "samples.json"),
      "--check",
      "lighthouse",
      "--event",
      "pull_request",
      "--ref",
      "refs/pull/28/merge",
      "--completed-main-runs",
      "9",
    ],
    { encoding: "utf8" },
  );
  assert.equal(run.status, 1);
  assert.match(run.stdout, /\/terms lost 4 Lighthouse points \(90 to 86\)\./);
});

test("lighthouserc collects every public page in the budget", () => {
  const source = fs.readFileSync(path.join(here, "lib", "public-routes.ts"), "utf8");
  const block = source.slice(source.indexOf("PUBLIC_PATHS"), source.indexOf("] as const"));
  const paths = [...block.matchAll(/"(\/[^"]*)"/g)].map((match) => match[1]);
  assert.deepEqual(budget.lighthousePaths, paths);
  const lhci = JSON.parse(fs.readFileSync(path.join(here, "lighthouserc.json"), "utf8"));
  assert.deepEqual(
    lhci.ci.collect.url.map((url) => new URL(url).pathname.replace(/\/$/, "") || "/"),
    paths,
  );
});

test("a PageSpeed record stores performance points and the LCP image", () => {
  const record = buildPagespeedRecord({
    recordedOn: "2026-12-04",
    lcpImage: "/photos/startup-track-1200.webp",
    scores: { "/sign-in": 0.91, "/": 88, "/missing": null },
  });
  assertPagespeedRecord(record);
  assert.deepEqual(record.pages, [
    { path: "/", performance: 88 },
    { path: "/sign-in", performance: 91 },
  ]);
  assert.equal(JSON.stringify(record).includes('"score"'), false);
  assert.throws(() => assertPagespeedRecord({ ...record, pages: [{ path: "/", score: 88 }] }));
});

test("the committed PageSpeed record covers every public page", () => {
  const source = fs.readFileSync(path.join(here, "lib", "public-routes.ts"), "utf8");
  const block = source.slice(source.indexOf("PUBLIC_PATHS"), source.indexOf("] as const"));
  const paths = [...block.matchAll(/"(\/[^"]*)"/g)].map((match) => match[1]);
  const record = JSON.parse(fs.readFileSync(path.join(here, "pagespeed-record.json"), "utf8"));
  assertPagespeedRecord(record);
  assert.equal(record.lcpImage, "/photos/startup-track-1200.webp");
  assert.equal(record.recordedOn, "2026-12-04");
  assert.deepEqual(
    record.pages.map((page) => page.path),
    [...paths].sort(),
  );
});
