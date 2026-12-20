import assert from "node:assert/strict";
import test from "node:test";
import { acceptPostelKey, postelOutbound, postelSecondsToken, postelTime, postelWholeSeconds, secondsToClock } from "./postel-time.ts";

test("a clock, a unit phrase, and seconds are one time", () => {
  assert.equal(postelOutbound("1:12.4"), "1:12.4");
  assert.equal(postelOutbound("1:12"), "1:12");
  assert.equal(postelOutbound("1:2.5"), "1:02.5");
  assert.equal(postelOutbound("1m12.4"), "1:12.4");
  assert.equal(postelOutbound("1 min 12 sec"), "1:12");
  assert.equal(postelOutbound("2 minutes"), "2:00");
  assert.equal(postelOutbound("72.4s"), "72.4");
  assert.equal(postelOutbound("72 seconds"), "72");
  assert.equal(postelOutbound("71.2"), "71.2");
  assert.equal(postelOutbound("  70  "), "70");
  assert.equal(postelOutbound(""), "");
  assert.equal(postelOutbound("   "), "");
});

test("what is sent is canonical, and 1:75 is not a time", () => {
  assert.equal(postelOutbound("01:05.00"), "1:05");
  assert.equal(postelOutbound("1:12.40"), "1:12.4");
  assert.equal(postelSecondsToken("1:12.4"), "72.4");
  assert.equal(postelSecondsToken("1m12"), "72");
  assert.equal(postelSecondsToken("71.20"), "71.2");
  assert.equal(postelSecondsToken("70"), "70");
  assert.equal(postelTime("1:75"), null);
  assert.equal(postelOutbound("1:75"), null);
  assert.equal(postelOutbound("nope"), null);
  assert.equal(postelOutbound("0:00"), null);
  assert.equal(postelSecondsToken(""), null);
  assert.equal(secondsToClock(122), "2:02");
  assert.equal(secondsToClock(122.5), "2:02.5");
  assert.equal(secondsToClock(1500), null);
});

test("a log stores whole seconds, including a clock, and rounds a fraction", () => {
  assert.equal(postelWholeSeconds("1500"), 1500);
  assert.equal(postelWholeSeconds("25:00"), 1500);
  assert.equal(postelWholeSeconds("25:00.0"), 1500);
  assert.equal(postelWholeSeconds("1:30"), 90);
  assert.equal(postelWholeSeconds("1m30s"), 90);
  assert.equal(postelWholeSeconds("90s"), 90);
  assert.equal(postelWholeSeconds("1.5"), 2);
  assert.equal(postelWholeSeconds("25:00.5"), 1501);
  assert.equal(postelWholeSeconds("2:03.5"), 124);
  assert.equal(postelWholeSeconds("1:02:03"), 3723);
  assert.equal(postelOutbound("1:02:03"), "1:02:03");
  assert.equal(postelWholeSeconds("fast"), null);
  assert.equal(postelWholeSeconds(""), null);
});

test("a letter that is not part of a time is ignored, and a clock can be typed", () => {
  assert.equal(acceptPostelKey("71", "71a"), "71");
  assert.equal(acceptPostelKey("", "71.2"), "71.2");
  assert.equal(acceptPostelKey("", "1:12.4"), "1:12.4");
  assert.equal(acceptPostelKey("", " 1m12 "), "1m12");
  assert.equal(acceptPostelKey("1:", "1:"), "1:");
  assert.equal(acceptPostelKey("", "1:75"), "1:75");
  assert.equal(acceptPostelKey("71", ""), "");
});
