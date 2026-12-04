import assert from "node:assert/strict";
import test from "node:test";
import { chartAttribution } from "./garmin-chart.ts";

test("one Garmin model stays, and two collapse to Garmin", () => {
  assert.equal(chartAttribution([]), "");
  assert.equal(chartAttribution([undefined, ""]), "");
  assert.equal(chartAttribution(["Garmin Forerunner 265"]), "Garmin Forerunner 265");
  assert.equal(chartAttribution(["Garmin Forerunner 265", "Garmin Forerunner 265"]), "Garmin Forerunner 265");
  assert.equal(chartAttribution(["Garmin Forerunner 265", "Garmin fenix 7"]), "Garmin");
});
