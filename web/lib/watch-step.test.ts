import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { ApiError, apiBase, forgetReads } from "./api.ts";
import { CONNECT_FAIL } from "./intervals-status.ts";
import { WATCH_BRANDS } from "./watch-brands.ts";
import {
  EASY_PACE_HREF,
  NO_WATCH_HREF,
  WATCH_CALLBACK_PATH,
  WATCH_FOLD,
  WATCH_SEEN_PREFIX,
  beginWatchConnect,
  callbackPath,
  loadWatchGate,
  offerWatchStep,
  plainConnectError,
  watchContentHeight,
  watchFitsFold,
  watchSeen,
  writeWatchSeen,
  type WatchStore,
} from "./watch-step.ts";

const AUTHORIZE =
  "https://intervals.icu/oauth/authorize?client_id=app&redirect_uri=" +
  encodeURIComponent("https://rio.example/intervals/callback") +
  "&response_type=code&state=abc&code_challenge=xyz&code_challenge_method=S256";

function memoryStore(): WatchStore & { dump(): Record<string, string> } {
  const rows = new Map<string, string>();
  return {
    getItem(key) {
      return rows.get(key) ?? null;
    },
    setItem(key, value) {
      rows.set(key, value);
    },
    dump() {
      return Object.fromEntries(rows);
    },
  };
}

function json(status: number, body: unknown): Response {
  return new Response(body == null ? "" : JSON.stringify(body), { status });
}

async function withFetch(fetchImpl: typeof fetch, run: () => Promise<void>): Promise<void> {
  const previous = globalThis.fetch;
  globalThis.fetch = fetchImpl;
  try {
    await run();
  } finally {
    globalThis.fetch = previous;
  }
}

test("T2 connect start from the watch step reaches the INT-04 callback", async () => {
  let asked = "";
  await withFetch(async (url) => {
    asked = String(url);
    return json(200, { url: AUTHORIZE, access_token: "must-not-render" });
  }, async () => {
    const result = await beginWatchConnect();
    assert.equal(asked, `${apiBase()}/intervals/connect`);
    assert.deepEqual(result, { href: AUTHORIZE });
    assert.equal(callbackPath(AUTHORIZE), WATCH_CALLBACK_PATH);
  });
  const leaked = await (async () => {
    let result: { href: string } | { message: string } = { message: "" };
    await withFetch(async () => json(200, { url: `${AUTHORIZE}&access_token=secret` }), async () => {
      result = await beginWatchConnect();
    });
    return result;
  })();
  assert.equal("href" in leaked, false);
  const callback = readFileSync(new URL("../app/intervals/callback/page.tsx", import.meta.url), "utf8");
  const step = readFileSync(new URL("../components/WatchStep.tsx", import.meta.url), "utf8");
  assert.match(callback, /IntervalsCallback/);
  assert.match(step, /beginWatchConnect\(\)/);
  assert.match(step, /window\.location\.assign\(result\.href\)/);
  assert.equal(step.includes("access_token"), false);
  assert.equal(step.includes("refresh_token"), false);
  assert.equal(step.includes("client_secret"), false);
});

test("T10 plain errors stay the known sentences", () => {
  assert.equal(plainConnectError(0, "access_token=secret"), "The server could not be reached.");
  assert.equal(plainConnectError(400, "access_token=secret"), CONNECT_FAIL);
  assert.equal(plainConnectError(400, CONNECT_FAIL), CONNECT_FAIL);
  assert.equal(plainConnectError(503, "Intervals.icu could not be saved."), "Intervals.icu could not be saved.");
  assert.equal(plainConnectError(400, "score 99"), CONNECT_FAIL);
  const leaked = plainConnectError(500, "refresh_token eyJhbGci");
  assert.equal(leaked, CONNECT_FAIL);
  assert.equal(leaked.includes("refresh_token"), false);
  assert.equal(leaked.includes("eyJ"), false);
  assert.equal(/\b(score|probability|readiness)\b/.test(leaked), false);
});

test("T10 a failed connect shows the plain sentence and not the body", async () => {
  await withFetch(async () => json(500, { detail: "access_token=secret", score: 1 }), async () => {
    const result = await beginWatchConnect();
    assert.deepEqual(result, { message: CONNECT_FAIL });
  });
  await withFetch(async () => json(200, { url: "https://intervals.icu/oauth/authorize?redirect_uri=https%3A%2F%2Fevil.example%2Fsteal" }), async () => {
    const result = await beginWatchConnect();
    assert.deepEqual(result, { message: CONNECT_FAIL });
  });
});

test("skip stores only the seen flag and no watch opens Logging", () => {
  const store = memoryStore();
  assert.equal(watchSeen("ada", store), false);
  writeWatchSeen("ada", store);
  assert.equal(watchSeen("ada", store), true);
  assert.deepEqual(store.dump(), { [`${WATCH_SEEN_PREFIX}ada`]: "1" });
  writeWatchSeen("ada", store);
  assert.deepEqual(store.dump(), { [`${WATCH_SEEN_PREFIX}ada`]: "1" });
  assert.equal(EASY_PACE_HREF, "/easy-pace");
  assert.equal(NO_WATCH_HREF, "/settings#toc-logging");
  const step = readFileSync(new URL("../components/WatchStep.tsx", import.meta.url), "utf8");
  const chooser = step.slice(step.indexOf("function WatchChooser"));
  assert.match(chooser, /writeWatchSeen\(athleteId\)/);
  assert.match(chooser, /No watch/);
  assert.match(chooser, /Skip/);
  assert.equal(chooser.includes("patchSettings"), false);
  assert.equal(chooser.includes("no_watch"), false);
  assert.equal(chooser.includes("UploadRuns"), false);
  assert.equal(chooser.match(/rio-primary/g)?.length, 1);
});

test("a closed guard is missing and a connected source skips the step", async () => {
  const step = readFileSync(new URL("../components/WatchStep.tsx", import.meta.url), "utf8");
  const page = readFileSync(new URL("../app/watch/page.tsx", import.meta.url), "utf8");
  assert.match(step, /notFound\(\)/);
  assert.match(page, /WatchStep/);
  assert.equal(step.includes('replace("/watch")'), false);

  await withFetch(async (url) => {
    const path = String(url);
    if (path.endsWith("/intervals/status")) return json(404, { detail: "Not Found" });
    return json(500, { detail: "no" });
  }, async () => {
    forgetReads();
    assert.equal(await loadWatchGate("ada", true, memoryStore()), "missing");
    assert.equal(await offerWatchStep("ada"), false);
  });

  await withFetch(async (url) => {
    const path = String(url);
    if (path.endsWith("/intervals/status")) return json(200, { connected: true, access_token: "secret" });
    throw new ApiError(500, "strava should not be read");
  }, async () => {
    forgetReads();
    assert.equal(await loadWatchGate("ada", true, memoryStore()), "easy");
  });

  await withFetch(async (url) => {
    const path = String(url);
    if (path.endsWith("/intervals/status")) return json(200, { connected: false });
    if (path.endsWith("/strava/status")) return json(200, { configured: true, connected: true, athlete_name: "" });
    return json(404, { detail: "Not Found" });
  }, async () => {
    forgetReads();
    assert.equal(await loadWatchGate("ada", true, memoryStore()), "easy");
  });

  await withFetch(async (url) => {
    const path = String(url);
    if (path.endsWith("/intervals/status")) return json(200, { connected: false });
    if (path.endsWith("/strava/status")) return json(200, { configured: true, connected: false, athlete_name: "" });
    return json(404, { detail: "Not Found" });
  }, async () => {
    forgetReads();
    const seen = memoryStore();
    assert.equal(await loadWatchGate("ada", true, seen), "show");
    writeWatchSeen("ada", seen);
    assert.equal(await loadWatchGate("ada", true, seen), "easy");
    assert.equal(await loadWatchGate("ada", false, memoryStore()), "sign-in");
    assert.equal(await offerWatchStep("ada"), true);
  });

  forgetReads();
  await withFetch(async () => {
    throw new Error("offline");
  }, async () => {
    assert.equal(await loadWatchGate("ada", true, memoryStore()), "easy");
  });
});

test("the first tiles fit above the fold at 375px", () => {
  assert.ok(WATCH_BRANDS.length >= 4 && WATCH_BRANDS.length <= 6);
  assert.equal(new Set(WATCH_BRANDS.map((brand) => brand.id)).size, WATCH_BRANDS.length);
  assert.equal(watchContentHeight() + WATCH_FOLD.topNav + WATCH_FOLD.bottomBar <= 375, true);
  assert.equal(watchFitsFold({ width: 375, height: 375 }), true);
  assert.equal(watchFitsFold({ width: 375, height: 667 }), true);
  const css = readFileSync(new URL("../components/watch-step.css", import.meta.url), "utf8");
  assert.match(css, /grid-template-columns:\s*1fr 1fr/);
  assert.match(css, /height:\s*44px/);
  assert.match(css, /gap:\s*8px/);
  assert.match(css, /line-height:\s*32px/);
  assert.match(css, /padding-top:\s*8px/);
  const enter = readFileSync(new URL("./enter.ts", import.meta.url), "utf8");
  const season = enter.indexOf("const seasonPromise");
  const watch = enter.indexOf("offerWatchStep(athlete.id)");
  const easy = enter.indexOf('return "/easy-pace"');
  assert.ok(season !== -1 && watch !== -1 && easy !== -1 && season < watch && watch < easy);
  assert.equal(enter.includes('return "/heart-rate"'), false);
});
