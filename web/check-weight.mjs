/**
 * Page-speed budget. A page fails when its first-load JavaScript grows by
 * perf-budget.json jsAddedBytes (100 KB = 102400 bytes) or its Lighthouse
 * performance score drops by lighthousePoints (4). Main stays report-only
 * until mainRunsBeforeFail completed runs, then the same check fails.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));

export function formatKb(bytes) {
  const kb = bytes / 1024;
  const text = Number.isInteger(kb) ? String(kb) : kb.toFixed(1);
  return `${text} KB`;
}

export function toLighthousePoints(score) {
  if (!Number.isFinite(score)) return null;
  const raw = score >= 0 && score <= 1 ? score * 100 : score;
  return Math.round(raw);
}

export function enforcementMode({ eventName, ref, completedMainRuns, mainRunsBeforeFail }) {
  const onMain = eventName === "push" && ref === "refs/heads/main";
  if (onMain && Number(completedMainRuns) < Number(mainRunsBeforeFail)) return "report";
  return "fail";
}

export function readRouteBundleStats(file) {
  const rows = JSON.parse(fs.readFileSync(file, "utf8"));
  const jsBytes = {};
  for (const row of rows) {
    if (!row || typeof row.route !== "string" || !row.route.startsWith("/")) continue;
    if (!Number.isFinite(row.firstLoadUncompressedJsBytes)) continue;
    jsBytes[row.route] = row.firstLoadUncompressedJsBytes;
  }
  return jsBytes;
}

export function jsViolations({ baseline, current, jsAddedBytes }) {
  const base = baseline || {};
  const known = Object.values(base).filter((n) => Number.isFinite(n));
  const reference = known.length ? Math.max(...known) : null;
  const pages = new Set([...Object.keys(base), ...Object.keys(current || {})]);
  const violations = [];
  for (const page of [...pages].sort()) {
    const next = current?.[page];
    if (!Number.isFinite(next)) continue;
    const previous = Object.prototype.hasOwnProperty.call(base, page) ? base[page] : reference;
    if (!Number.isFinite(previous)) continue;
    const added = next - previous;
    if (added >= jsAddedBytes) {
      violations.push({
        page,
        kind: "js",
        number: added,
        message: `${page} added ${added} bytes of JavaScript (${formatKb(added)}).`,
      });
    }
  }
  return violations;
}

export function lighthouseViolations({ baseline, current, lighthousePoints }) {
  const pages = new Set([...Object.keys(baseline || {}), ...Object.keys(current || {})]);
  const violations = [];
  for (const page of [...pages].sort()) {
    const before = toLighthousePoints(baseline?.[page]);
    if (before == null) continue;
    const after = toLighthousePoints(current?.[page]);
    if (after == null) {
      violations.push({
        page,
        kind: "lighthouse",
        number: before,
        message: `${page} has no Lighthouse score (baseline ${before}).`,
      });
      continue;
    }
    const lost = before - after;
    if (lost >= lighthousePoints) {
      violations.push({
        page,
        kind: "lighthouse",
        number: lost,
        message: `${page} lost ${lost} Lighthouse points (${before} to ${after}).`,
      });
    }
  }
  return violations;
}

export function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  if (sorted.length % 2 === 1) return sorted[mid];
  return Math.round((sorted[mid - 1] + sorted[mid]) / 2);
}

export function medianScores(runs) {
  const buckets = new Map();
  for (const run of runs || []) {
    for (const [page, score] of Object.entries(run?.scores || {})) {
      const points = toLighthousePoints(score);
      if (points == null) continue;
      if (!buckets.has(page)) buckets.set(page, []);
      buckets.get(page).push(points);
    }
  }
  const scores = {};
  for (const [page, values] of buckets) scores[page] = median(values);
  return scores;
}

export function rememberRun(history, scores, limit = 3) {
  const runs = Array.isArray(history?.runs) ? history.runs.slice() : [];
  runs.push({ scores });
  return { runs: runs.slice(-limit) };
}

export function pagePathFromUrl(url) {
  const pathname = new URL(url).pathname;
  return pathname.length > 1 && pathname.endsWith("/") ? pathname.slice(0, -1) : pathname || "/";
}

const BANNED_RECORD_KEYS = ["score", "probability", "readiness"];

export function buildPagespeedRecord({ recordedOn, lcpImage, scores }) {
  const pages = [];
  for (const [path, value] of Object.entries(scores || {})) {
    const performance = toLighthousePoints(value);
    if (!path.startsWith("/") || performance == null) continue;
    pages.push({ path, performance });
  }
  pages.sort((a, b) => a.path.localeCompare(b.path));
  return {
    recordedOn,
    tool: "lighthouse",
    formFactor: "desktop",
    throttling: "provided",
    lcpImage,
    pages,
  };
}

export function assertPagespeedRecord(record) {
  const text = JSON.stringify(record);
  for (const key of BANNED_RECORD_KEYS) {
    if (text.includes(`"${key}"`)) throw new Error(`PageSpeed record must not include ${key}`);
  }
  if (!record || record.tool !== "lighthouse") throw new Error("PageSpeed record is missing the lighthouse tool");
  if (record.formFactor !== "desktop" || record.throttling !== "provided") {
    throw new Error("PageSpeed record must use desktop and provided throttling");
  }
  if (typeof record.lcpImage !== "string" || !record.lcpImage.endsWith(".webp")) {
    throw new Error("PageSpeed record is missing the LCP image");
  }
  if (!Array.isArray(record.pages) || record.pages.length === 0) throw new Error("PageSpeed record has no pages");
  for (const page of record.pages) {
    if (typeof page.path !== "string" || !page.path.startsWith("/")) throw new Error("PageSpeed record has a bad path");
    if (!Number.isInteger(page.performance) || page.performance < 0 || page.performance > 100) {
      throw new Error(`PageSpeed record has a bad performance value for ${page.path}`);
    }
  }
}

export function scoresFromLighthouseDir(dir) {
  const grouped = new Map();
  if (!dir || !fs.existsSync(dir)) return {};
  for (const name of fs.readdirSync(dir)) {
    if (!name.endsWith(".json")) continue;
    let json;
    try {
      json = JSON.parse(fs.readFileSync(path.join(dir, name), "utf8"));
    } catch {
      continue;
    }
    const url = json.requestedUrl || json.finalDisplayedUrl || json.finalUrl;
    const score = json.categories?.performance?.score;
    if (typeof url !== "string" || !Number.isFinite(score)) continue;
    let page;
    try {
      page = pagePathFromUrl(url);
    } catch {
      continue;
    }
    if (!grouped.has(page)) grouped.set(page, []);
    grouped.get(page).push(score);
  }
  const scores = {};
  for (const [page, values] of grouped) scores[page] = median(values.map(toLighthousePoints));
  return scores;
}

export function renderResult({ mode, violations }) {
  if (violations.length === 0) return { status: 0, text: "page-speed budget ok\n" };
  const lines = violations.map((item) => (mode === "report" ? `report-only: ${item.message}` : item.message));
  const head = mode === "report" ? "page-speed budget report-only" : "page-speed budget failed";
  return { status: mode === "report" ? 0 : 1, text: `${head}\n${lines.join("\n")}\n` };
}

function readJson(file) {
  return JSON.parse(fs.readFileSync(file, "utf8"));
}

function parseArgs(argv) {
  const args = {
    budget: path.join(here, "perf-budget.json"),
    check: "all",
    eventName: process.env.GITHUB_EVENT_NAME || "pull_request",
    ref: process.env.GITHUB_REF || "",
    completedMainRuns: process.env.PAGE_SPEED_MAIN_RUNS || "0",
  };
  for (let i = 0; i < argv.length; i += 1) {
    const key = argv[i];
    const value = argv[i + 1];
    if (!key.startsWith("--")) throw new Error(`Unknown argument ${key}`);
    if (value == null || value.startsWith("--")) throw new Error(`Missing value for ${key}`);
    i += 1;
    if (key === "--budget") args.budget = value;
    else if (key === "--baseline") args.baseline = value;
    else if (key === "--build") args.build = value;
    else if (key === "--lighthouse") args.lighthouse = value;
    else if (key === "--history") args.history = value;
    else if (key === "--record-history") args.recordHistory = value;
    else if (key === "--write-record") args.writeRecord = value;
    else if (key === "--recorded-on") args.recordedOn = value;
    else if (key === "--lcp-image") args.lcpImage = value;
    else if (key === "--write-baseline") args.writeBaseline = value;
    else if (key === "--event") args.eventName = value;
    else if (key === "--ref") args.ref = value;
    else if (key === "--completed-main-runs") args.completedMainRuns = value;
    else if (key === "--check") args.check = value;
    else throw new Error(`Unknown argument ${key}`);
  }
  return args;
}

function loadHistory(file) {
  if (!file || !fs.existsSync(file)) return { runs: [] };
  return readJson(file);
}

export function runCheck(options) {
  const budget = readJson(options.budget);
  const mode = enforcementMode({
    eventName: options.eventName,
    ref: options.ref,
    completedMainRuns: options.completedMainRuns,
    mainRunsBeforeFail: budget.mainRunsBeforeFail,
  });
  const violations = [];
  const notes = [];
  if (options.check !== "lighthouse") {
    if (!options.baseline) throw new Error("Missing --baseline");
    if (!options.build) throw new Error("Missing --build");
    const statsFile = path.join(options.build, "diagnostics", "route-bundle-stats.json");
    const current = readRouteBundleStats(statsFile);
    const baseline = readJson(options.baseline).jsBytes || {};
    violations.push(...jsViolations({ baseline, current, jsAddedBytes: budget.jsAddedBytes }));
  }
  if (options.check !== "js") {
    if (options.lighthouse && !fs.existsSync(options.lighthouse)) {
      throw new Error(`Missing lighthouse directory ${options.lighthouse}`);
    }
    const history = loadHistory(options.history);
    const measured = options.lighthouse ? scoresFromLighthouseDir(options.lighthouse) : {};
    const paths = budget.lighthousePaths || [];
    const baselineScores = {};
    const currentScores = {};
    const medians = medianScores(history.runs);
    for (const page of paths) {
      if (Number.isFinite(medians[page])) baselineScores[page] = medians[page];
      if (Number.isFinite(measured[page])) currentScores[page] = measured[page];
      else if (options.lighthouse && Number.isFinite(medians[page])) currentScores[page] = undefined;
    }
    if (options.lighthouse && Object.keys(baselineScores).length === 0) {
      for (const page of paths) {
        if (Number.isFinite(measured[page])) notes.push(`${page} Lighthouse ${measured[page]} (no baseline yet)`);
      }
    }
    if (options.recordHistory) {
      const recorded = {};
      for (const page of paths) {
        if (Number.isFinite(measured[page])) recorded[page] = measured[page];
      }
      const next = rememberRun(history, recorded, budget.mainRunsBeforeFail);
      fs.mkdirSync(path.dirname(path.resolve(options.recordHistory)), { recursive: true });
      fs.writeFileSync(options.recordHistory, `${JSON.stringify(next, null, 2)}\n`);
    }
    if (options.writeRecord) {
      const record = buildPagespeedRecord({
        recordedOn: options.recordedOn || new Date().toISOString().slice(0, 10),
        lcpImage: options.lcpImage || "/photos/startup-track-1200.webp",
        scores: measured,
      });
      assertPagespeedRecord(record);
      fs.mkdirSync(path.dirname(path.resolve(options.writeRecord)), { recursive: true });
      fs.writeFileSync(options.writeRecord, `${JSON.stringify(record, null, 2)}\n`);
    }
    if (Object.keys(baselineScores).length > 0) {
      violations.push(
        ...lighthouseViolations({
          baseline: baselineScores,
          current: currentScores,
          lighthousePoints: budget.lighthousePoints,
        }),
      );
    }
  }
  const rendered = renderResult({ mode, violations });
  if (notes.length > 0) rendered.text = `${notes.join("\n")}\n${rendered.text}`;
  return rendered;
}

function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.writeBaseline) {
    if (!args.build) throw new Error("Missing --build");
    const statsFile = path.join(args.build, "diagnostics", "route-bundle-stats.json");
    const jsBytes = readRouteBundleStats(statsFile);
    const sorted = {};
    for (const page of Object.keys(jsBytes).sort()) sorted[page] = jsBytes[page];
    fs.writeFileSync(args.writeBaseline, `${JSON.stringify({ jsBytes: sorted }, null, 2)}\n`);
    process.stdout.write(`wrote ${args.writeBaseline}\n`);
    return;
  }
  const result = runCheck(args);
  process.stdout.write(result.text);
  process.exitCode = result.status;
}

const invoked = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (invoked) main();
