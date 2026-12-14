import { expect, test, type Page, type Route } from "@playwright/test";

const CODE = "fix-code-9f3a";
const STATE = "fix-state-9f3a";
const ATHLETE = "icu-fixture";

async function fulfill(route: Route, status: number, body: unknown) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, status: number, body: unknown) {
  const calls: string[] = [];
  await page.addInitScript(() => {
    const orig = window.fetch.bind(window);
    window.fetch = (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.includes("/intervals/callback")) {
        (window as Window & { __rioBar?: string }).__rioBar = `${location.pathname}${location.search}${location.hash}`;
      }
      return orig(input, init);
    };
  });
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000" || url.pathname !== "/intervals/callback") {
      await route.continue();
      return;
    }
    calls.push(`${route.request().method()} ${url.pathname}${url.search}`);
    const referer = route.request().headers().referer || "";
    if (referer.includes(CODE) || referer.includes(STATE)) {
      calls.push("referer-leaked");
    }
    await fulfill(route, status, body);
  });
  return calls;
}

async function stored(page: Page): Promise<string> {
  return page.evaluate(() => JSON.stringify(window.localStorage) + JSON.stringify(window.sessionStorage));
}

async function bar(page: Page): Promise<string> {
  return page.evaluate(() => (window as Window & { __rioBar?: string }).__rioBar || "");
}

test("the callback exchanges the code, cleans the URL, and shows Connected", async ({ page }) => {
  const calls = await install(page, 200, {
    connected: true,
    athlete_id: ATHLETE,
    scope: "ACTIVITY:READ",
    status: "connected",
  });
  const foreign: string[] = [];
  page.on("request", (req) => {
    if (req.url().includes("intervals.icu")) foreign.push(req.url());
  });
  await page.goto(`/intervals/callback?code=${CODE}&state=${STATE}#leftover`);
  await expect(page).toHaveURL("/intervals/callback");
  await expect(page.getByRole("heading", { name: "Connected." })).toBeVisible();
  expect(await bar(page)).toBe("/intervals/callback");
  expect(calls).toEqual([`GET /intervals/callback?code=${CODE}&state=${STATE}`]);
  expect(calls.some((call) => call === "referer-leaked")).toBe(false);
  const text = await page.locator("body").innerText();
  expect(text).not.toContain(CODE);
  expect(text).not.toContain(STATE);
  expect(text).not.toContain(ATHLETE);
  expect(text).not.toContain("ACTIVITY:READ");
  const saved = await stored(page);
  expect(saved).not.toContain(CODE);
  expect(saved).not.toContain(STATE);
  const main = page.locator("main");
  await expect(main.getByRole("link")).toHaveCount(0);
  await expect(main.getByRole("button")).toHaveCount(0);
  expect(foreign).toEqual([]);
});

test("each callback error is a fixed sentence and the query is gone", async ({ page }) => {
  const cases = [
    {
      search: `code=${CODE}&state=${STATE}&error=access_denied`,
      status: 400,
      detail: "Intervals.icu connect was cancelled.",
      sentence: "The connection was cancelled.",
      missing: false,
    },
    {
      search: `code=${CODE}&state=${STATE}`,
      status: 400,
      detail: "Intervals.icu connect expired.",
      sentence: "That connection expired.",
      missing: false,
    },
    {
      search: `code=${CODE}&state=${STATE}`,
      status: 400,
      detail: "Intervals.icu could not be connected.",
      sentence: "The connection could not be connected.",
      missing: false,
    },
    {
      search: `code=${CODE}&state=${STATE}`,
      status: 503,
      detail: "Intervals.icu could not be saved.",
      sentence: "The connection could not be saved.",
      missing: false,
    },
    {
      search: `code=${CODE}&state=${STATE}`,
      status: 409,
      detail: "Intervals.icu is already connected.",
      sentence: "This account is already connected.",
      missing: false,
    },
    {
      search: `code=${CODE}&state=${STATE}`,
      status: 404,
      detail: "Not Found",
      sentence: "Not Found",
      missing: true,
    },
    {
      search: `code=${CODE}&state=${STATE}`,
      status: 400,
      detail: `bad ${CODE}`,
      sentence: "The connection could not be connected.",
      missing: false,
    },
  ];
  for (const item of cases) {
    const calls = await install(page, item.status, { detail: item.detail });
    await page.goto(`/intervals/callback?${item.search}`);
    await expect(page).toHaveURL("/intervals/callback");
    const main = page.locator("main");
    if (item.missing) {
      await expect(main.getByRole("heading", { name: "Not Found" })).toBeVisible();
      const text = (await main.innerText()).toLowerCase();
      expect(text).not.toContain("interval");
    } else {
      await expect(main.getByRole("alert")).toContainText(item.sentence);
    }
    expect(calls.some((call) => call.startsWith("GET /intervals/callback?") && call.includes(CODE))).toBe(true);
    expect(calls.some((call) => call === "referer-leaked")).toBe(false);
    const text = await page.locator("body").innerText();
    expect(text).not.toContain(CODE);
    expect(text).not.toContain(STATE);
    const saved = await stored(page);
    expect(saved).not.toContain(CODE);
    expect(saved).not.toContain(STATE);
    await expect(page.locator("main").getByRole("button", { name: /Connect/ })).toHaveCount(0);
  }
});
