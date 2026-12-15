import assert from "node:assert/strict";
import test from "node:test";
import {
  ACTIVITY_PAGE_INTERVALS,
  ACTIVITY_PAGE_STRAVA,
  FILLED_CHECK_INTERVALS,
  FILLED_CHECK_STRAVA,
  FILLED_CONFIRM_INTERVALS,
  FILLED_CONFIRM_STRAVA,
  GUIDE_CONNECT_INTERVALS,
  GUIDE_CONNECT_STRAVA,
  INTERVALS_CONNECT,
  INTERVALS_CONNECTED,
  INTERVALS_EMPTY,
  INTRO_INTERVALS,
  INTRO_STRAVA,
  MARK_LAPS_INTERVALS,
  MARK_LAPS_STRAVA,
  PLAN_CONNECT_INTERVALS,
  PLAN_CONNECT_STRAVA,
  STRAVA_EMPTY,
  THIN_INTERVALS,
  THIN_STRAVA,
  activitySource,
  filledCheckLine,
  filledConfirmLine,
  introStep,
  namedSyncLine,
  planConnectCard,
  sourceSentence,
  withoutStravaPrompt,
} from "./activity-source.ts";

test("a closed guard keeps Strava and does not show Intervals", () => {
  assert.deepEqual(activitySource({ configured: false }), {
    primary: "strava",
    showIntervals: false,
    offerStravaConnect: true,
  });
  assert.equal(introStep(false)[0], INTRO_STRAVA[0]);
  assert.equal(introStep(false)[1], INTRO_STRAVA[1]);
  const lines = withoutStravaPrompt(
    ["Connect Strava on Home or in Settings.", "Strava runs stay listed to you."],
    false,
  );
  assert.deepEqual(lines, ["Connect Strava on Home or in Settings.", "Strava runs stay listed to you."]);
  assert.equal(STRAVA_EMPTY.link, "Connect Strava in Settings");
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
    ["Connect Strava on Home or in Settings.", "Strava runs stay listed to you."],
    true,
  );
  assert.deepEqual(lines, ["Strava runs stay listed to you."]);
  assert.equal(INTERVALS_EMPTY.label, "Intervals.icu isn't connected");
  assert.equal(INTERVALS_EMPTY.link, "Connect Intervals.icu in Settings");
  assert.equal(INTERVALS_CONNECTED, "Connected.");
  const packed = JSON.stringify(activitySource({ configured: true, connected: true, problem: "" }));
  for (const banned of ["access_token", "refresh_token", "score", "probability", "readiness"]) {
    assert.equal(packed.includes(banned), false);
  }
});

test("a closed guard keeps today's sentences", () => {
  assert.deepEqual(planConnectCard(false), PLAN_CONNECT_STRAVA);
  assert.equal(planConnectCard(false).note, "Connect Strava in Settings to see your runs here.");
  assert.equal(filledCheckLine(false), FILLED_CHECK_STRAVA);
  assert.equal(filledConfirmLine(false), FILLED_CONFIRM_STRAVA);
  assert.equal(sourceSentence(THIN_STRAVA, false), THIN_STRAVA);
  assert.equal(sourceSentence(ACTIVITY_PAGE_STRAVA, false), ACTIVITY_PAGE_STRAVA);
  assert.equal(sourceSentence(GUIDE_CONNECT_STRAVA, false), GUIDE_CONNECT_STRAVA);
  assert.equal(sourceSentence("Strava runs stay listed to you.", false), "Strava runs stay listed to you.");
  assert.equal(namedSyncLine("Last synced Nov 9, 1 runs imported", false), "Last synced Nov 9, 1 runs imported");
});

test("an open guard names Intervals and does not call Strava the only source", () => {
  assert.deepEqual(planConnectCard(true), PLAN_CONNECT_INTERVALS);
  assert.equal(planConnectCard(true).note, "Connect Intervals.icu in Settings to see your runs here.");
  assert.equal(filledCheckLine(true), FILLED_CHECK_INTERVALS);
  assert.equal(filledConfirmLine(true), FILLED_CONFIRM_INTERVALS);
  assert.equal(sourceSentence(THIN_STRAVA, true), THIN_INTERVALS);
  assert.equal(sourceSentence(ACTIVITY_PAGE_STRAVA, true), ACTIVITY_PAGE_INTERVALS);
  assert.equal(sourceSentence(GUIDE_CONNECT_STRAVA, true), GUIDE_CONNECT_INTERVALS);
  assert.equal(GUIDE_CONNECT_INTERVALS.includes("only place"), false);
  assert.equal(sourceSentence(MARK_LAPS_STRAVA, true), MARK_LAPS_INTERVALS);
  assert.equal(sourceSentence(MARK_LAPS_STRAVA, false), MARK_LAPS_STRAVA);
  assert.equal(sourceSentence("Strava runs stay listed to you.", true), "Strava runs stay listed to you.");
  assert.equal(sourceSentence("Strava data is only visible to you.", true), "Strava data is only visible to you.");
  assert.equal(namedSyncLine("Last synced Nov 9, 1 runs imported", true), "Last synced Nov 9, 1 runs imported from Strava");
  assert.equal(namedSyncLine("", true), "");
});
