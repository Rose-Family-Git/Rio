import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { uploadResultLine } from "./upload-client.ts";

const client = readFileSync(new URL("./upload-client.ts", import.meta.url), "utf8");
const view = readFileSync(new URL("../components/UploadRuns.tsx", import.meta.url), "utf8");
const settings = readFileSync(new URL("../components/SettingsView.tsx", import.meta.url), "utf8");

test("the result line names Upload", () => {
  assert.equal(uploadResultLine(1, 0), "Saved 1 run. Source: Upload.");
  assert.equal(uploadResultLine(2, 0), "Saved 2 runs. Source: Upload.");
  assert.equal(uploadResultLine(0, 1), "Already saved. Source: Upload.");
  assert.equal(uploadResultLine(0, 0), "No run was in that file. Source: Upload.");
});

test("the upload control is one primary, with the error under the file field", () => {
  assert.match(view, /const ACCEPT = "\.fit,\.gpx,\.tcx,\.zip,\.gz"/);
  assert.match(view, /accept=\{ACCEPT\}/);
  assert.equal(view.match(/rio-primary/g)?.length, 1);
  const field = view.indexOf('htmlFor="upload-activity"');
  const error = view.indexOf("<ErrorText>");
  const button = view.indexOf('className="rio-primary"');
  const status = view.indexOf('role="status"');
  assert.ok(field >= 0 && field < error && error < button && button < status);
  assert.match(view, /uploadResultLine\(/);
  assert.equal(view.includes("Connect Strava"), false);
  assert.equal(view.includes("Connect Intervals"), false);
  assert.equal(view.includes("Intervals.icu"), false);
});

test("Settings mounts the upload inside Logging, not behind the Intervals guard", () => {
  const gate = settings.indexOf("{showIntervals && hub?.configured");
  const mount = settings.indexOf("<UploadRuns />");
  const logging = settings.indexOf('id="toc-logging"');
  assert.ok(logging >= 0 && mount > logging && gate > mount);
  assert.match(client, /X-RIO-Filename/);
  assert.match(client, /application\/octet-stream/);
  assert.equal(client.includes("intervals"), false);
});
