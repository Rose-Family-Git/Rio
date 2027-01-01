import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { sectionFromHash, settingsTabs, tabFromHash, tabHash } from "./settings-tabs.ts";

const settings = readFileSync(new URL("../components/SettingsView.tsx", import.meta.url), "utf8");
const activity = readFileSync(new URL("../components/ActivityView.tsx", import.meta.url), "utf8");

test("Settings tabs hide Connections until Intervals is configured", () => {
  assert.deepEqual(
    settingsTabs(false).map((tab) => tab.label),
    ["Profile", "Account", "Training & logging", "Data & privacy"],
  );
  assert.deepEqual(
    settingsTabs(true).map((tab) => tab.label),
    ["Profile", "Account", "Training & logging", "Connections", "Data & privacy"],
  );
});

test("old Settings hashes open the matching tab", () => {
  assert.equal(tabFromHash("#toc-logging", false), "training");
  assert.equal(tabFromHash("toc-heart-rate", false), "training");
  assert.equal(tabFromHash("#toc-intervals", true), "connections");
  assert.equal(tabFromHash("#toc-intervals", false), "account");
  assert.equal(tabFromHash("#toc-danger-zone", false), "data");
  assert.equal(tabFromHash("", false), "account");
  assert.equal(tabFromHash("#toc-profile", false), "profile");
  assert.equal(sectionFromHash("#toc-logging"), "toc-logging");
  assert.equal(tabHash("training"), "toc-logging");
});

test("Settings uses tabs and Activity mounts upload, the status chip, and no preview boxes", () => {
  assert.match(settings, /role="tablist"/);
  assert.match(settings, /role="tab"/);
  assert.match(settings, /aria-current=\{/);
  assert.equal(settings.includes("SettingsIndex"), false);
  assert.match(activity, /<UploadRuns/);
  assert.match(activity, /rio-activity-status/);
  assert.equal(activity.includes("rio-activity-preview"), false);
});
