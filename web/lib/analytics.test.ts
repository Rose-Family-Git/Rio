import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  ANALYTICS_PRIVACY_SENTENCE,
  ANALYTICS_STORAGE_KEY,
  gtagBoot,
  measurementId,
  readAnalyticsChoice,
  shouldLoadAnalytics,
  storeAnalyticsChoice,
} from "./analytics.ts";
import { legalPlainText, PRIVACY } from "./legal-copy.ts";

function memoryStorage() {
  const bag = new Map<string, string>();
  return {
    getItem: (key: string) => bag.get(key) ?? null,
    setItem: (key: string, value: string) => {
      bag.set(key, value);
    },
  };
}

test("the measurement id is a public G- id or nothing", () => {
  const previous = process.env.NEXT_PUBLIC_GA_ID;
  delete process.env.NEXT_PUBLIC_GA_ID;
  try {
    assert.equal(measurementId(), "");
    assert.equal(measurementId(undefined), "");
    assert.equal(measurementId(""), "");
    assert.equal(measurementId("  "), "");
    assert.equal(measurementId("g-riotest01"), "");
    assert.equal(measurementId("UA-123456"), "");
    assert.equal(measurementId("https://evil.example/gtag.js"), "");
    assert.equal(measurementId("G-ABC/../x"), "");
    assert.equal(measurementId("G-RIOTEST01?x=1"), "");
    assert.equal(measurementId(" G-RIOTEST01 "), "G-RIOTEST01");
  } finally {
    if (previous === undefined) delete process.env.NEXT_PUBLIC_GA_ID;
    else process.env.NEXT_PUBLIC_GA_ID = previous;
  }
});

test("decline stores the choice and loads nothing", () => {
  const storage = memoryStorage();
  const id = "G-RIOTEST01";
  assert.equal(readAnalyticsChoice(storage), null);
  assert.equal(shouldLoadAnalytics(null, id), false);
  assert.equal(storeAnalyticsChoice(storage, "declined"), true);
  assert.equal(storage.getItem(ANALYTICS_STORAGE_KEY), "declined");
  assert.equal(readAnalyticsChoice(storage), "declined");
  assert.equal(shouldLoadAnalytics(readAnalyticsChoice(storage), id), false);
  assert.equal(shouldLoadAnalytics("accepted", ""), false);
  assert.equal(shouldLoadAnalytics("accepted", "not-an-id"), false);
  assert.equal(shouldLoadAnalytics("accepted", id), true);
  storage.setItem(ANALYTICS_STORAGE_KEY, "maybe");
  assert.equal(readAnalyticsChoice(storage), null);
  assert.equal(shouldLoadAnalytics(readAnalyticsChoice(storage), id), false);
});

test("a blocked store does not count as a choice", () => {
  const blocked = {
    getItem() {
      throw new Error("blocked");
    },
    setItem() {
      throw new Error("blocked");
    },
  };
  assert.equal(readAnalyticsChoice(blocked), null);
  assert.equal(storeAnalyticsChoice(blocked, "accepted"), false);
  assert.equal(readAnalyticsChoice(null), null);
});

test("the Google tag URL is googletagmanager and ads stay off", () => {
  assert.equal(gtagBoot(""), null);
  assert.equal(gtagBoot("https://www.googletagmanager.com/gtag/js?id=G-EVIL"), null);
  const boot = gtagBoot("G-RIOTEST01");
  assert.ok(boot);
  assert.equal(boot.src, "https://www.googletagmanager.com/gtag/js?id=G-RIOTEST01");
  assert.equal(boot.src.startsWith("https://www.googletagmanager.com/gtag/js?id="), true);
  assert.equal(boot.queue[0]?.[0], "js");
  assert.ok(boot.queue[0]?.[1] instanceof Date);
  assert.deepEqual(boot.queue[1], [
    "consent",
    "default",
    {
      analytics_storage: "granted",
      ad_storage: "denied",
      ad_user_data: "denied",
      ad_personalization: "denied",
    },
  ]);
  assert.deepEqual(boot.queue[2], [
    "config",
    "G-RIOTEST01",
    { allow_google_signals: false, allow_ad_personalization_signals: false },
  ]);
  const packed = JSON.stringify(boot.queue);
  for (const hidden of ["user_id", "email", "score", "probability", "readiness", "heart_rate"]) {
    assert.equal(packed.includes(hidden), false, hidden);
  }
});

test("the privacy page describes the banner and drops the no-analytics line", () => {
  const text = legalPlainText(PRIVACY);
  assert.equal(text.includes(ANALYTICS_PRIVACY_SENTENCE), true);
  assert.equal(text.includes("does not load a third-party analytics script"), false);
  assert.match(text, /rio-analytics/);
  assert.match(text, /Decline stores that choice and loads no analytics script/);
  assert.match(text, /https:\/\/www\.googletagmanager\.com/);
  assert.equal(/\bdraft\b/i.test(ANALYTICS_PRIVACY_SENTENCE), false);
});

test("the banner buttons are 44px and the entrance is opacity and transform", () => {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  assert.match(css, /\.rio-analytics-actions button[\s\S]*?min-height:\s*44px/);
  assert.match(css, /@keyframes rio-rise \{\s*from \{ opacity: 0; transform: translate3d/);
  assert.match(css, /\.rio-analytics \{[\s\S]*?animation: rio-rise/);
});
