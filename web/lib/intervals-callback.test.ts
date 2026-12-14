import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { PRIVATE_CACHE, privateNoStoreRoutes } from "./private-cache.ts";
import { PRIVATE_PREFIXES, isPublicPath } from "./public-routes.ts";
import {
  CALLBACK_PATH,
  COPY,
  callbackRequestPath,
  presentFailure,
  presentSuccess,
  readCallbackSearch,
  releaseCallbackQuery,
  takeCallbackQuery,
} from "./intervals-callback.ts";

const CODE = "fix-code-9f3a";
const STATE = "fix-state-9f3a";

test("the callback query is read from the search string only", () => {
  assert.deepEqual(readCallbackSearch(`?code=${CODE}&state=${STATE}&error=access_denied`), {
    code: CODE,
    state: STATE,
    error: "access_denied",
  });
  assert.deepEqual(readCallbackSearch(""), { code: "", state: "", error: "" });
  assert.equal(readCallbackSearch("?score=1").code, "");
});

test("a cleared address bar still has the query for one remount", async () => {
  try {
    const first = takeCallbackQuery(`?code=${CODE}&state=${STATE}`);
    const second = takeCallbackQuery("");
    assert.deepEqual(first, { code: CODE, state: STATE, error: "" });
    assert.deepEqual(second, first);
    await new Promise((resolve) => setTimeout(resolve, 0));
    assert.deepEqual(takeCallbackQuery(""), { code: "", state: "", error: "" });
  } finally {
    releaseCallbackQuery();
  }
});

test("the callback request carries code, state, and error, and nothing else", () => {
  const path = callbackRequestPath({ code: "a&b", state: "c=d", error: "access_denied" });
  const url = new URL(path, "http://127.0.0.1");
  assert.equal(url.pathname, CALLBACK_PATH);
  assert.equal(url.searchParams.get("code"), "a&b");
  assert.equal(url.searchParams.get("state"), "c=d");
  assert.equal(url.searchParams.get("error"), "access_denied");
  assert.equal([...url.searchParams.keys()].join(","), "code,state,error");
  assert.equal(callbackRequestPath({ code: "", state: "", error: "" }), CALLBACK_PATH);
});

test("known callback failures become fixed sentences and a secret in the detail is dropped", () => {
  assert.deepEqual(presentFailure(400, "Intervals.icu connect was cancelled."), {
    kind: "error",
    message: COPY.cancelled,
  });
  assert.deepEqual(presentFailure(400, "Intervals.icu connect expired."), {
    kind: "error",
    message: COPY.expired,
  });
  assert.deepEqual(presentFailure(400, "Intervals.icu could not be connected."), {
    kind: "error",
    message: COPY.failed,
  });
  assert.deepEqual(presentFailure(503, "Intervals.icu could not be saved."), {
    kind: "error",
    message: COPY.unsaved,
  });
  assert.deepEqual(presentFailure(409, "Intervals.icu is already connected."), {
    kind: "error",
    message: COPY.already,
  });
  assert.deepEqual(presentFailure(404, "Not Found"), { kind: "missing" });
  assert.deepEqual(presentFailure(404, `bad ${CODE}`), { kind: "missing" });
  assert.deepEqual(presentFailure(401, "Sign in again."), { kind: "error", message: COPY.signIn });
  assert.deepEqual(presentFailure(0, ""), { kind: "error", message: COPY.offline });
  const leaked = presentFailure(400, `bad ${CODE}`);
  assert.deepEqual(leaked, { kind: "error", message: COPY.failed });
  assert.equal(JSON.stringify(leaked).includes(CODE), false);
});

test("a connected response shows no athlete id and no token", () => {
  const view = presentSuccess({
    connected: true,
    athlete_id: "icu-fixture",
    scope: "ACTIVITY:READ",
    status: "connected",
    access_token: "secret-token",
  });
  assert.deepEqual(view, { kind: "connected" });
  assert.equal(JSON.stringify(view).includes("icu-fixture"), false);
  assert.equal(JSON.stringify(view).includes("secret-token"), false);
  assert.deepEqual(presentSuccess({ connected: false }), { kind: "error", message: COPY.failed });
  assert.deepEqual(presentSuccess(null), { kind: "error", message: COPY.failed });
});

test("the sentences on the page do not name the hub, and the page is private", () => {
  for (const sentence of Object.values(COPY)) {
    assert.equal(/interval/i.test(sentence), false, sentence);
  }
  assert.equal(COPY.missing, "Not Found");
  assert.ok(PRIVATE_PREFIXES.includes("/intervals"));
  assert.equal(isPublicPath("/intervals/callback"), false);
  assert.equal(isPublicPath("/intervals"), false);
  const stored = privateNoStoreRoutes();
  assert.ok(stored.some((item) => item.source === "/intervals" && item.headers[0]?.value === PRIVATE_CACHE));
  assert.ok(stored.some((item) => item.source === "/intervals/:path*"));
});

test("the page strips the query before the API call and does not store it", () => {
  const page = readFileSync(new URL("../app/intervals/callback/page.tsx", import.meta.url), "utf8");
  const component = readFileSync(new URL("../components/IntervalsCallback.tsx", import.meta.url), "utf8");
  const api = readFileSync(new URL("./api.ts", import.meta.url), "utf8");
  assert.match(page, /IntervalsCallback/);
  assert.equal(page.includes("localStorage"), false);
  assert.equal(page.includes("href="), false);
  assert.equal(component.includes("localStorage"), false);
  assert.equal(component.includes("sessionStorage"), false);
  assert.equal(component.includes("console."), false);
  assert.equal(component.includes("href="), false);
  assert.equal(component.includes("/settings"), false);
  const strip = component.indexOf("history.replaceState");
  const call = component.indexOf("intervalsCallback");
  assert.ok(strip !== -1 && call !== -1 && strip < call);
  assert.match(api, /intervalsCallback:/);
  assert.match(api, /referrerPolicy: "no-referrer"/);
  assert.match(api, /cache: "no-store"/);
});
