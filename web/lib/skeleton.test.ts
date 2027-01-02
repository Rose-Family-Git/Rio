import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { AUTH_HARD_TIMEOUT_MS, AUTH_WAKE_HINT_MS, DOHERTY_MS, SKELETON_MAX_MS } from "./skeleton.ts";

test("skeletons must finish within 8 seconds and shimmer inside the Doherty line", () => {
  assert.equal(DOHERTY_MS, 400);
  assert.equal(SKELETON_MAX_MS, 8_000);
  assert.equal(AUTH_WAKE_HINT_MS, 4_000);
  assert.equal(AUTH_HARD_TIMEOUT_MS, 45_000);
  assert.ok(DOHERTY_MS < SKELETON_MAX_MS);
  const globals = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const enhance = readFileSync(new URL("../app/enhance.css", import.meta.url), "utf8");
  assert.match(globals, /--rio-doherty:\s*400ms/);
  assert.equal(globals.includes("1400ms"), false);
  assert.equal(enhance.includes("1400ms"), false);
  assert.match(globals, /\.rio-skel \{[\s\S]*?animation: rio-shimmer var\(--rio-doherty\)/);
  assert.match(enhance, /animation: rio-digit var\(--rio-doherty\)/);
  const gate = readFileSync(new URL("../components/Gate.tsx", import.meta.url), "utf8");
  const requireUser = readFileSync(new URL("../components/RequireUser.tsx", import.meta.url), "utf8");
  const home = readFileSync(new URL("../components/HomeView.tsx", import.meta.url), "utf8");
  const plan = readFileSync(new URL("../components/PlanView.tsx", import.meta.url), "utf8");
  const recovery = readFileSync(new URL("../components/RecoveryView.tsx", import.meta.url), "utf8");
  const profile = readFileSync(new URL("../components/ProfileView.tsx", import.meta.url), "utf8");
  const enter = readFileSync(new URL("./enter.ts", import.meta.url), "utf8");
  assert.match(gate, /useLoadDeadline/);
  assert.match(requireUser, /useLoadDeadline/);
  assert.match(home, /useLoadDeadline/);
  assert.match(home, /peekHome/);
  assert.match(plan, /useLoadDeadline/);
  assert.match(recovery, /useLoadDeadline/);
  assert.match(profile, /useLoadDeadline/);
  assert.match(enter, /homeWarm/);
  assert.match(enter, /2_000/);
  // Signed-in `/` holds the splash. It does not paint the grey Home skeleton.
  assert.equal(gate.includes("PageSkeleton"), false);
  assert.match(gate, /gateCover/);
  assert.match(gate, /rio-opening-screen/);
});
