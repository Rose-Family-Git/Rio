import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-09",
  prefs: { easy_pace: "", easy_pace_unit: "mi", intro_seen: null, no_watch: false },
};

const AUTHORIZE =
  "https://intervals.icu/oauth/authorize?client_id=app&redirect_uri=" +
  encodeURIComponent("https://rio.example/intervals/callback") +
  "&response_type=code&state=abc&code_challenge=xyz&code_challenge_method=S256";

const BRANDS = ["Garmin", "COROS", "Polar", "Suunto", "Apple Watch", "Wahoo", "Pixel Watch", "Fitbit"];

const CHECKLIST: Record<string, string[]> = {
  Garmin: [
    "Connect Garmin to Intervals.icu.",
    "Connect Intervals.icu and your runs will show up here, matched to your plan.",
  ],
  COROS: [
    "Connect COROS to Intervals.icu.",
    "Connect Intervals.icu and your runs will show up here, matched to your plan.",
  ],
  Polar: [
    "Connect Polar to Intervals.icu.",
    "Connect Intervals.icu and your runs will show up here, matched to your plan.",
  ],
  Suunto: [
    "Connect Suunto to Intervals.icu.",
    "Connect Intervals.icu and your runs will show up here, matched to your plan.",
  ],
  "Apple Watch": [
    "Use Intervals Companion first. It sends Apple Watch runs to Intervals.icu.",
    "HealthFit can send them too.",
  ],
  Wahoo: [
    "Connect Wahoo to Intervals.icu.",
    "Connect Intervals.icu and your runs will show up here, matched to your plan.",
  ],
  "Pixel Watch": ["Pixel Watch is not confirmed yet.", "Upload the activity file."],
  Fitbit: ["Fitbit is not confirmed yet.", "Upload the activity file."],
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, options: { intervals: "open" | "closed" | "connected"; strava?: boolean; connect?: "ok" | "leak" }) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000" && url.hostname !== "intervals.icu") {
      await route.continue();
      return;
    }
    if (url.hostname === "intervals.icu") {
      await route.fulfill({ status: 200, contentType: "text/plain", body: "authorize" });
      return;
    }
    const path = url.pathname;
    if (path === "/auth/session" || path === "/auth/me") return json(route, athlete);
    if (path === "/intervals/status") {
      if (options.intervals === "closed") return json(route, { detail: "Not Found" }, 404);
      if (options.intervals === "connected") {
        return json(route, { connected: true, access_token: "must-not-render" });
      }
      return json(route, { connected: false, access_token: "must-not-render" });
    }
    if (path === "/strava/status") {
      return json(route, { configured: true, connected: options.strava === true, athlete_name: "", last_sync_at: null });
    }
    if (path === "/intervals/connect") {
      if (options.connect === "leak") return json(route, { detail: "access_token=secret" }, 500);
      return json(route, { url: AUTHORIZE, access_token: "must-not-render" });
    }
    if (path === "/seasons/current") return json(route, { detail: "No current season." }, 404);
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("the watch step fits at 375px and a tile starts the callback handoff", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 667 });
  await install(page, { intervals: "open", connect: "ok" });
  await page.goto("/watch");
  await expect(page.getByRole("heading", { name: "Which watch?" })).toBeVisible();
  const primary = page.locator(".rio-watch .rio-primary");
  await expect(primary).toHaveCount(1);
  await expect(primary).toHaveText("Skip");
  const fold = 667 - 56;
  for (const name of [...BRANDS, "No watch", "Skip"]) {
    const box = await page.getByRole("button", { name, exact: true }).boundingBox();
    expect(box, name).not.toBeNull();
    expect(box!.height).toBeGreaterThanOrEqual(44);
    expect(box!.y + box!.height).toBeLessThanOrEqual(fold);
  }
  await expect(page.getByText("access_token")).toHaveCount(0);
  await page.getByRole("button", { name: "Garmin", exact: true }).click();
  await expect(page).toHaveURL(/\/watch$/);
  await expect(page.getByRole("region", { name: "Garmin checklist" })).toBeVisible();
  await page.getByRole("button", { name: "Connect Intervals.icu" }).click();
  await page.waitForURL(/intervals\.icu\/oauth\/authorize/);
  const landed = new URL(page.url());
  expect(new URL(landed.searchParams.get("redirect_uri") || "").pathname).toBe("/intervals/callback");
  expect(page.url().includes("access_token")).toBe(false);
});

test("skip stores the seen flag and opens easy pace", async ({ page }) => {
  await install(page, { intervals: "open" });
  await page.goto("/watch");
  await page.getByRole("button", { name: "Skip" }).click();
  await expect(page).toHaveURL(/\/easy-pace$/);
  await expect(page.getByRole("heading", { name: "Your easy pace" })).toBeVisible();
  const seen = await page.evaluate(() => window.localStorage.getItem("rio_watch_seen:ada"));
  expect(seen).toBe("1");
  await page.goto("/watch");
  await expect(page).toHaveURL(/\/easy-pace$/);
});

test("no watch opens Logging and does not connect", async ({ page }) => {
  let connect = 0;
  await install(page, { intervals: "open" });
  page.on("request", (request) => {
    if (request.url().includes("/intervals/connect")) connect += 1;
  });
  await page.goto("/watch");
  await page.getByRole("button", { name: "No watch" }).click();
  await expect(page).toHaveURL(/\/settings#toc-logging$/);
  expect(connect).toBe(0);
  const seen = await page.evaluate(() => window.localStorage.getItem("rio_watch_seen:ada"));
  expect(seen).toBe("1");
});

test("a closed guard has no watch page", async ({ page }) => {
  await install(page, { intervals: "closed" });
  await page.goto("/watch");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Which watch?" })).toHaveCount(0);
});

test("a connected source leaves the step for easy pace", async ({ page }) => {
  await install(page, { intervals: "connected" });
  await page.goto("/watch");
  await expect(page).toHaveURL(/\/easy-pace$/);
  await expect(page.getByRole("heading", { name: "Your easy pace" })).toBeVisible();
});

test("sign-in with no pace and no source opens the watch step", async ({ page }) => {
  let signed = false;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
    }
    if (path === "/auth/session" || path === "/auth/me") {
      if (!signed) return json(route, { signed_in: false });
      return json(route, athlete);
    }
    if (path === "/intervals/status") return json(route, { connected: false });
    if (path === "/strava/status") return json(route, { configured: true, connected: false, athlete_name: "", last_sync_at: null });
    if (path === "/seasons/current") return json(route, { detail: "No current season." }, 404);
    return json(route, { detail: "Not mocked." }, 404);
  });
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill("ada@example.com");
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/watch$/);
  await expect(page.getByRole("heading", { name: "Which watch?" })).toBeVisible();
});

test("T10 a connect failure stays a plain sentence", async ({ page }) => {
  await install(page, { intervals: "open", connect: "leak" });
  await page.goto("/watch");
  await page.getByRole("button", { name: "Garmin", exact: true }).click();
  await page.getByRole("button", { name: "Connect Intervals.icu" }).click();
  await expect(page.getByText("Intervals.icu could not be connected.")).toBeVisible();
  await expect(page.getByText("access_token")).toHaveCount(0);
  await expect(page).toHaveURL(/\/watch$/);
});

test("every brand shows its checklist", async ({ page }) => {
  await install(page, { intervals: "open" });
  await page.goto("/watch");
  for (const name of BRANDS) {
    await page.getByRole("button", { name, exact: true }).click();
    const list = page.getByRole("region", { name: `${name} checklist` });
    await expect(list).toBeVisible();
    for (const line of CHECKLIST[name]) await expect(list.getByText(line)).toBeVisible();
    await page.getByRole("button", { name: "All watches" }).click();
    await expect(page.getByRole("button", { name, exact: true })).toBeVisible();
  }
});

test("Apple Watch leads with Intervals Companion and HealthFit is one line", async ({ page }) => {
  await install(page, { intervals: "open", connect: "ok" });
  await page.goto("/watch");
  await page.getByRole("button", { name: "Apple Watch", exact: true }).click();
  const list = page.getByRole("region", { name: "Apple Watch checklist" }).locator("ol");
  await expect(list.locator("li")).toHaveText([
    "Use Intervals Companion first. It sends Apple Watch runs to Intervals.icu.",
    "HealthFit can send them too.",
  ]);
  await expect(page.getByText("HealthFit")).toHaveCount(1);
  await expect(page).toHaveURL(/\/watch$/);
  await page.getByRole("button", { name: "Connect Intervals.icu" }).click();
  await page.waitForURL(/intervals\.icu\/oauth\/authorize/);
  expect(new URL(new URL(page.url()).searchParams.get("redirect_uri") || "").pathname).toBe("/intervals/callback");
});

test("Pixel and Fitbit say not confirmed yet and upload without connecting", async ({ page }) => {
  let connect = 0;
  await install(page, { intervals: "open" });
  page.on("request", (request) => {
    if (request.url().includes("/intervals/connect")) connect += 1;
  });
  await page.goto("/watch");
  for (const name of ["Pixel Watch", "Fitbit"]) {
    await page.getByRole("button", { name, exact: true }).click();
    await expect(page.getByText(`${name} is not confirmed yet.`)).toBeVisible();
    await expect(page.getByRole("button", { name: "Connect Intervals.icu" })).toHaveCount(0);
    await page.getByRole("button", { name: "All watches" }).click();
  }
  await page.getByRole("button", { name: "Fitbit", exact: true }).click();
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(page).toHaveURL(/\/settings#toc-logging$/);
  expect(connect).toBe(0);
  const seen = await page.evaluate(() => window.localStorage.getItem("rio_watch_seen:ada"));
  expect(seen).toBe("1");
});
