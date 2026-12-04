import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { SKELETON_MAX_MS } from "./skeleton.ts";

test("skeletons must finish within 8 seconds", () => {
  assert.equal(SKELETON_MAX_MS, 8_000);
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
  assert.match(enter, /await homeWarm/);
  // Signed-in `/` holds the splash but does not paint the grey Home skeleton.
  assert.match(gate, /status === "loading" \|\| status === "in"/);
  const signedInCover = gate.indexOf('} else if (status === "in")');
  const signedInNull = gate.indexOf("cover = null", signedInCover);
  assert.ok(signedInCover !== -1 && signedInNull !== -1 && signedInNull - signedInCover < 200);
});
