import assert from "node:assert/strict";
import test from "node:test";
import {
  ACTIVITY_PAGE_INTERVALS,
  ACTIVITY_PAGE_LOG,
  FILLED_CHECK_INTERVALS,
  FILLED_CHECK_LOG,
  FILLED_CONFIRM_INTERVALS,
  FILLED_CONFIRM_LOG,
  GUIDE_CONNECT_INTERVALS,
  GUIDE_CONNECT_LOG,
  INTERVALS_CONNECT,
  INTERVALS_CONNECTED,
  INTERVALS_EMPTY,
  INTRO_INTERVALS,
  INTRO_LOG,
  MARK_LAPS_INTERVALS,
  MARK_LAPS_LOG,
  PLAN_CONNECT_INTERVALS,
  PLAN_CONNECT_LOG,
  LOG_EMPTY,
  THIN_INTERVALS,
  THIN_LOG,
  activitySource,
  filledCheckLine,
  filledConfirmLine,
  introStep,
  namedSyncLine,
  planConnectCard,
  sourceSentence,
  withoutStravaPrompt,
} from "./activity-source.ts";

test("a closed guard shows no hub and does not offer Strava", () => {
  assert.deepEqual(activitySource({ configured: false }), {
    primary: "none",
    showIntervals: false,
    offerStravaConnect: false,
  });
  assert.equal(introStep(false)[0], INTRO_LOG[0]);
  assert.equal(introStep(false)[1], INTRO_LOG[1]);
  const lines = withoutStravaPrompt(
    ["Connect Strava on Home or in Settings.", "Imported runs stay listed to you."],
    false,
  );
  assert.deepEqual(lines, ["Imported runs stay listed to you."]);
  assert.equal(LOG_EMPTY.link, "Open Settings");
});

test("an open guard leads with Intervals and does not offer Strava", () => {
  assert.deepEqual(activitySource({ configured: true, connected: false, problem: "" }), {
    primary: "intervals",
    showIntervals: true,
    offerStravaConnect: false,
  });
  assert.deepEqual(activitySource({ configured: true, connected: true, problem: "" }).offerStravaConnect, false);
  assert.deepEqual(introStep(true), INTRO_INTERVALS);
  assert.equal(INTRO_INTERVALS[0], INTERVALS_CONNECT);
  const lines = withoutStravaPrompt(
    ["Connect Strava on Home or in Settings.", "Imported runs stay listed to you."],
    true,
  );
  assert.deepEqual(lines, ["Imported runs stay listed to you."]);
  assert.equal(INTERVALS_EMPTY.label, "Intervals.icu isn't connected");
  assert.equal(INTERVALS_EMPTY.link, "Connect Intervals.icu in Settings");
  assert.equal(INTERVALS_CONNECTED, "Connected.");
  const packed = JSON.stringify(activitySource({ configured: true, connected: true, problem: "" }));
  for (const banned of ["access_token", "refresh_token", "score", "probability", "readiness"]) {
    assert.equal(packed.includes(banned), false);
  }
});

test("a closed guard uses log and upload sentences", () => {
  assert.deepEqual(planConnectCard(false), PLAN_CONNECT_LOG);
  assert.equal(planConnectCard(false).note, "Log a run on Activity, or upload a file in Settings, to see your runs here.");
  assert.equal(filledCheckLine(false), FILLED_CHECK_LOG);
  assert.equal(filledConfirmLine(false), FILLED_CONFIRM_LOG);
  assert.equal(sourceSentence(THIN_LOG, false), THIN_LOG);
  assert.equal(sourceSentence(ACTIVITY_PAGE_LOG, false), ACTIVITY_PAGE_LOG);
  assert.equal(sourceSentence(GUIDE_CONNECT_LOG, false), GUIDE_CONNECT_LOG);
  assert.equal(sourceSentence("Imported runs stay listed to you.", false), "Imported runs stay listed to you.");
  assert.equal(namedSyncLine("Last synced Nov 9, 1 runs imported", false), "Last synced Nov 9, 1 runs imported");
});

test("an open guard names Intervals and does not call Strava the only source", () => {
  assert.deepEqual(planConnectCard(true), PLAN_CONNECT_INTERVALS);
  assert.equal(planConnectCard(true).note, "Connect Intervals.icu in Settings to see your runs here.");
  assert.equal(filledCheckLine(true), FILLED_CHECK_INTERVALS);
  assert.equal(filledConfirmLine(true), FILLED_CONFIRM_INTERVALS);
  assert.equal(sourceSentence(THIN_LOG, true), THIN_INTERVALS);
  assert.equal(sourceSentence(ACTIVITY_PAGE_LOG, true), ACTIVITY_PAGE_INTERVALS);
  assert.equal(sourceSentence(GUIDE_CONNECT_LOG, true), GUIDE_CONNECT_INTERVALS);
  assert.equal(GUIDE_CONNECT_INTERVALS.includes("only place"), false);
  assert.equal(sourceSentence(MARK_LAPS_LOG, true), MARK_LAPS_INTERVALS);
  assert.equal(sourceSentence(MARK_LAPS_LOG, false), MARK_LAPS_LOG);
  assert.equal(sourceSentence("Imported runs stay listed to you.", true), "Imported runs stay listed to you.");
  assert.equal(namedSyncLine("Last synced Nov 9, 1 runs imported", true), "Last synced Nov 9, 1 runs imported");
  assert.equal(namedSyncLine("", true), "");
});
