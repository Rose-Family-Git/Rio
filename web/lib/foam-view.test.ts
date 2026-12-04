import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

test("foam rolling paints without a skeleton and still sends a signed-out visit away", () => {
  const view = readFileSync(new URL("../components/FoamView.tsx", import.meta.url), "utf8");
  assert.equal(view.includes("PageSkeleton"), false);
  assert.equal(view.includes("RequireUser"), false);
  assert.equal(view.includes("rio-skel"), false);
  assert.match(view, /if \(status === "out"\) router\.replace\("\/sign-in"\)/);
  assert.match(view, /if \(status === "out"\) return null/);
  assert.match(view, /status === "in" && athlete\?\.prefs\.compact === true/);
  assert.equal(view.includes("api."), false);
});
