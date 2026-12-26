import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

test("RequireUser keeps the wake screen when the session is unreachable", () => {
  const source = readFileSync(new URL("../components/RequireUser.tsx", import.meta.url), "utf8");
  const block = source.slice(source.indexOf('if (status !== "in" && status !== "out")'));
  const unreachable = block.indexOf('status === "unreachable"');
  const timedOut = block.indexOf("if (timedOut)");
  assert.ok(unreachable !== -1 && timedOut !== -1 && unreachable < timedOut);
  assert.match(block, /Starting the server/);
});

test("SessionProbe clears the shared Terms flag when legal_accepted is true", () => {
  const source = readFileSync(new URL("./auth.tsx", import.meta.url), "utf8");
  assert.match(source, /applySession\(next\.athlete, next\.status\)/);
  assert.match(source, /if \(nextAthlete\?\.legal_accepted === true\) clearTermsRequired\(\)/);
  assert.equal(source.includes("setAthlete(next.athlete)"), false);
});

test("Settings timeout shows retry and does not claim there is no season", () => {
  const source = readFileSync(new URL("../components/SettingsView.tsx", import.meta.url), "utf8");
  const expire = source.slice(source.indexOf("const expireSeason"), source.indexOf("useLoadDeadline(hasSeason"));
  assert.equal(expire.includes("setHasSeason(false)"), false);
  assert.match(expire, /setSeasonTimedOut\(true\)/);
  assert.match(source, /seasonTimedOut \?/);
  assert.match(source, /<LoadError message="This account could not be opened\." onRetry=\{retrySeason\} \/>/);
  assert.match(source, /seasonTimedOut \? null : hasSeason === false/);
});

test("GoogleCallback refreshes the session before warming destination reads", () => {
  const source = readFileSync(new URL("../components/GoogleCallback.tsx", import.meta.url), "utf8");
  const refreshed = source.indexOf("const signedIn = await refresh()");
  const warmed = source.indexOf("warmDestinationReads(signedIn)");
  assert.ok(refreshed !== -1 && warmed !== -1 && refreshed < warmed);
  assert.equal(source.includes("warmDestinationReads()"), false);
});
