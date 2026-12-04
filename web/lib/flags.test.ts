import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { teamsEnabled } from "./flags.ts";

const here = dirname(fileURLToPath(import.meta.url));

test("only true or 1 turns teams on", () => {
  assert.equal(teamsEnabled("true"), true);
  assert.equal(teamsEnabled("TRUE"), true);
  assert.equal(teamsEnabled(" true "), true);
  assert.equal(teamsEnabled("1"), true);
  assert.equal(teamsEnabled("false"), false);
  assert.equal(teamsEnabled("yes"), false);
  assert.equal(teamsEnabled("on"), false);
  assert.equal(teamsEnabled(""), false);
  assert.equal(teamsEnabled(null), false);
});

test("an unset teams variable stays off", () => {
  const previous = process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED;
  delete process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED;
  try {
    assert.equal(teamsEnabled(), false);
    process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED = "true";
    assert.equal(teamsEnabled(), true);
    process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED = "1";
    assert.equal(teamsEnabled(), true);
  } finally {
    if (previous === undefined) delete process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED;
    else process.env.NEXT_PUBLIC_RIO_TEAMS_ENABLED = previous;
  }
});

test("every /teams page calls notFound when the public flag is off", () => {
  const page = readFileSync(join(here, "../app/teams/[[...slug]]/page.tsx"), "utf8");
  assert.match(page, /teamsEnabled/);
  assert.match(page, /notFound\(\)/);
  assert.doesNotMatch(page, /\bscore\b|\bprobability\b|\breadiness\b/);
});
