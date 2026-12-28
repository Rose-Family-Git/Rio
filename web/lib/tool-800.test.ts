import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { isPublicPath, PUBLIC_PATHS } from "./public-routes.ts";
import {
  RANGE_REASON,
  RACE_SPLIT_MILLI,
  ROUGH_RANGE_SECONDS,
  SPLIT_REASON,
  TOOL_800_MAX_S,
  TOOL_800_MIN_S,
  TOOL_800_PATH,
  TOOL_ONTOLOGY,
  isTool800Path,
  parseTool800Clock,
  tool800Row,
  tool800RowFromTenths,
  tool800Rows,
} from "./tool-800.ts";

const BANNED = ["score", "probability", "readiness", "readiness_score"];

function keysOf(value: unknown, found: string[] = []): string[] {
  if (!value || typeof value !== "object") return found;
  for (const [key, child] of Object.entries(value)) {
    found.push(key);
    keysOf(child, found);
  }
  return found;
}

test("the shares match the race model and the page is public", () => {
  assert.deepEqual(RACE_SPLIT_MILLI, [229, 483, 742]);
  assert.equal(ROUGH_RANGE_SECONDS, 1);
  assert.equal(TOOL_800_MIN_S, 90);
  assert.equal(TOOL_800_MAX_S, 250);
  assert.equal(PUBLIC_PATHS.includes(TOOL_800_PATH), true);
  assert.equal(isPublicPath("/tools/800"), true);
  assert.equal(isPublicPath("/tools/800/"), true);
  assert.equal(isTool800Path("/tools/800"), true);
  assert.equal(isTool800Path("/tools/800/"), true);
  assert.equal(isTool800Path("/tools"), false);
  assert.equal(isTool800Path("/home"), false);
});

test("a 2:00.0 goal is the N41 line and the rough ranges", () => {
  const row = tool800Row(120);
  assert.equal(row.clock, "2:00.0");
  assert.equal(row.line, "27.5 / 58.0 / 1:29.0 / 2:00.0");
  assert.deepEqual(row.splits, ["27.5", "58.0", "1:29.0", "2:00.0"]);
  assert.equal(row.call, "Go out in 58.0, close in 62.0.");
  assert.equal(row.rough400, "57.0 to 59.0");
  assert.equal(row.rough600, "1:28.0 to 1:30.0");
  assert.deepEqual(row.reasonCodes, [SPLIT_REASON, RANGE_REASON]);
  assert.equal(row.ontologyVersion, TOOL_ONTOLOGY);
  assert.equal(keysOf(row).some((key) => BANNED.includes(key)), false);
  assert.deepEqual(tool800Row(120), row);
});

test("1:50.0 rounds half up, and the ends of the table stay in order", () => {
  const fast = tool800Row(110);
  assert.equal(fast.line, "25.2 / 53.1 / 1:21.6 / 1:50.0");
  assert.equal(fast.call, "Go out in 53.1, close in 56.9.");
  assert.equal(fast.rough400, "52.1 to 54.1");
  assert.equal(fast.rough600, "1:20.6 to 1:22.6");

  const floor = tool800Row(90);
  assert.equal(floor.clock, "1:30.0");
  assert.equal(floor.splits[0], "20.6");
  assert.equal(floor.splits[1], "43.5");
  assert.equal(floor.rough400, "42.5 to 44.5");

  const top = tool800Row(250);
  assert.equal(top.clock, "4:10.0");
  assert.equal(top.splits[0], "57.3");
  assert.equal(top.splits[1], "2:00.8");
  assert.equal(top.splits[2], "3:05.5");
  assert.equal(top.call, "Go out in 120.8, close in 129.2.");
  assert.equal(top.rough400, "1:59.8 to 2:01.8");
  assert.equal(top.rough600, "3:04.5 to 3:06.5");
});

test("the static table is every whole second and refuses the rest", () => {
  const rows = tool800Rows();
  assert.equal(rows.length, 161);
  assert.equal(rows[0]?.seconds, 90);
  assert.equal(rows.at(-1)?.seconds, 250);
  assert.deepEqual(
    rows.map((row) => row.seconds),
    rows.map((_, index) => 90 + index),
  );
  for (const row of rows) {
    assert.equal(row.reasonCodes[0], SPLIT_REASON);
    assert.equal(row.reasonCodes[1], RANGE_REASON);
    assert.equal(keysOf(row).some((key) => BANNED.includes(key)), false);
  }
  assert.throws(() => tool800Row(89), /1:30\.0 through 4:10\.0/);
  assert.throws(() => tool800Row(251), /1:30\.0 through 4:10\.0/);
  assert.throws(() => tool800Row(120.5), /1:30\.0 through 4:10\.0/);
});

test("a custom clock with tenths uses the same split model", () => {
  assert.equal(parseTool800Clock("2:02.9"), 1229);
  assert.equal(parseTool800Clock("2:00.0"), 1200);
  assert.equal(parseTool800Clock("2:00"), 1200);
  assert.equal(parseTool800Clock("1:29.9"), null);
  assert.equal(parseTool800Clock("4:10.1"), null);
  assert.equal(parseTool800Clock("2:02.99"), null);
  const row = tool800RowFromTenths(1229);
  assert.equal(row.clock, "2:02.9");
  assert.equal(row.splits[3], "2:02.9");
  assert.equal(row.line, "28.1 / 59.4 / 1:31.2 / 2:02.9");
  assert.equal(tool800Row(120).line, tool800RowFromTenths(1200).line);
});

test("the page is static and the shell does not read a session there", () => {
  const page = readFileSync(new URL("../app/tools/800/page.tsx", import.meta.url), "utf8");
  assert.equal(page.includes("use client"), false);
  assert.equal(page.includes("fetch("), false);
  assert.equal(page.includes("searchParams"), false);
  assert.equal(page.includes("rough range"), false);
  assert.equal(page.includes("Tool800Lookup"), true);
  const lookup = readFileSync(new URL("../app/tools/800/Tool800Lookup.tsx", import.meta.url), "utf8");
  assert.equal(lookup.includes("Build a full 800m plan"), true);
  assert.equal(lookup.includes("/create-account"), true);
  assert.equal(lookup.includes("use client"), true);
  assert.equal(lookup.includes("fetch("), false);
  const auth = readFileSync(new URL("./auth.tsx", import.meta.url), "utf8");
  assert.equal(auth.includes("isTool800Path"), true);
  const lib = readFileSync(new URL("./tool-800.ts", import.meta.url), "utf8");
  assert.equal(lib.includes("fetch("), false);
});
