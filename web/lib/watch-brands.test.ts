import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { INTERVALS_CONNECT, INTERVALS_EMPTY } from "./activity-source.ts";
import { WATCH_BRANDS, checklistAction } from "./watch-brands.ts";

const TABLE = ["garmin", "coros", "polar", "suunto", "apple", "wahoo", "pixel", "fitbit"] as const;

test("every brand in the table has a checklist", () => {
  assert.deepEqual(
    WATCH_BRANDS.map((brand) => brand.id),
    [...TABLE],
  );
  const checklist = readFileSync(new URL("../components/WatchChecklist.tsx", import.meta.url), "utf8");
  const step = readFileSync(new URL("../components/WatchStep.tsx", import.meta.url), "utf8");
  const css = readFileSync(new URL("../components/watch-checklist.css", import.meta.url), "utf8");
  assert.match(checklist, /brand\.steps\.map/);
  assert.match(checklist, /watch-checklist\.css/);
  assert.match(step, /WatchChecklist/);
  assert.match(step, /onConnect=\{\(\) => void choose\(\)\}/);
  assert.match(step, /onUpload=\{\(\) => leave\(NO_WATCH_HREF\)\}/);
  assert.equal(/onClick=\{\(\) => void choose\(\)\}/.test(step), false);
  assert.match(step, /setBrandId\(brand\.id\)/);
  assert.equal(checklist.includes("beginWatchConnect"), false);
  assert.equal(checklist.includes("rio-primary"), false);
  assert.equal(checklist.includes("access_token"), false);
  assert.match(css, /min-height:\s*44px/);
  for (const brand of WATCH_BRANDS) {
    assert.ok(brand.steps.length >= 1, brand.id);
    assert.equal(new Set(brand.steps.map((line) => line.id)).size, brand.steps.length);
    for (const line of brand.steps) {
      assert.ok(line.text.trim().length > 0, brand.id);
      assert.equal(/\b(score|probability|readiness)\b/i.test(line.text), false, line.text);
    }
  }
});

test("Apple Watch lists Intervals Companion first and HealthFit on one line", () => {
  const apple = WATCH_BRANDS.find((brand) => brand.id === "apple");
  assert.ok(apple);
  assert.equal(apple.path, "bridge");
  assert.equal(checklistAction(apple), "connect");
  assert.match(apple.steps[0].text, /^Use Intervals Companion first\./);
  const health = apple.steps.filter((line) => line.text.includes("HealthFit"));
  assert.equal(health.length, 1);
  const companionAt = apple.steps.findIndex((line) => line.text.includes("Intervals Companion"));
  const healthAt = apple.steps.findIndex((line) => line.text.includes("HealthFit"));
  assert.ok(companionAt !== -1 && companionAt < healthAt);
  assert.equal(apple.steps.some((line) => line.text.includes(INTERVALS_CONNECT)), false);
});

test("Pixel and Fitbit are not confirmed yet and offer upload", () => {
  for (const id of ["pixel", "fitbit"]) {
    const brand = WATCH_BRANDS.find((item) => item.id === id);
    assert.ok(brand);
    assert.equal(brand.path, "upload");
    assert.equal(checklistAction(brand), "upload");
    assert.equal(
      brand.steps.filter((line) => line.text.includes("not confirmed yet")).length,
      1,
    );
    assert.equal(brand.steps.some((line) => line.text === "Upload the activity file."), true);
    assert.equal(brand.steps.some((line) => /Intervals Companion|HealthFit|Connect Intervals/.test(line.text)), false);
  }
});

test("a direct brand keeps the Intervals connect handoff after its checklist", () => {
  for (const id of ["garmin", "coros", "polar", "suunto", "wahoo"]) {
    const brand = WATCH_BRANDS.find((item) => item.id === id);
    assert.ok(brand);
    assert.equal(brand.path, "connect");
    assert.equal(checklistAction(brand), "connect");
    assert.equal(brand.steps[0].text, `Connect ${brand.label} to Intervals.icu.`);
    assert.equal(brand.steps[1].text, INTERVALS_EMPTY.rest);
  }
  const step = readFileSync(new URL("../components/WatchStep.tsx", import.meta.url), "utf8");
  assert.match(step, /beginWatchConnect\(\)/);
  assert.match(step, /window\.location\.assign\(result\.href\)/);
});
