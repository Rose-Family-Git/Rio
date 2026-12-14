import assert from "node:assert/strict";
import test from "node:test";
import {
  INTERVALS_CONNECT,
  INTERVALS_CONNECTED,
  INTERVALS_EMPTY,
  INTRO_INTERVALS,
  INTRO_STRAVA,
  STRAVA_EMPTY,
  activitySource,
  introStep,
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
