import { expect, test, type Page, type Route } from "@playwright/test";

const today = "2026-11-09";
const TOKEN = "must-not-render";
const WARNING = "Your watch sends runs to Strava, and Strava sends them to Intervals.icu. Rio does not get those runs.";
const GUIDE = "Connect Intervals.icu on Home or in Settings. Intervals.icu brings the runs in, and those runs are only visible to you.";
const DAY = 24 * 60 * 60 * 1000;

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today,
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false, preferred: "" },
};

type Mode = "closed" | "connect" | "strava" | "reconnect" | "expired" | "busy" | "race";

function season(race: boolean) {
  return {
    inputs: {
      current_time: "2:02.9",
      start_date: "2026-04-19",
      goal_time: "1:55.0",
      goal_date: "2027-03-19",
    },
    digest: "abc",
    view: { days_remaining: 130, phase: "4", mark: null, focus: "Speed endurance" },
    phase: null,
    pace_status: "No runs yet",
    next: race
      ? {
          date: today,
          day_of_week: "Monday",
          template_id: "rr_800_r0_x1",
          label: "800 m race",
          shown_date: "Mon 9 Nov",
        }
      : null,
    upcoming: [],
    next_days: [],
    notes: [],
  };
}

function statusBody(mode: Mode) {
  if (mode === "closed") return null;
  if (mode === "strava") {
    return {
      connected: true,
      athlete_id: "athlete-1",
      scope: "ACTIVITY:READ",
      status: "connected",
      strava_only: true,
      warning: `leak ${TOKEN}`,
      access_token: TOKEN,
      refresh_token: TOKEN,
    };
  }
  if (mode === "reconnect") {
    return {
      connected: true,
      athlete_id: "athlete-1",
      scope: "ACTIVITY:READ",
      status: "connected",
      detail: "The token is no longer valid.",
      access_token: TOKEN,
      refresh_token: TOKEN,
    };
  }
  return {
    connected: false,
    athlete_id: "",
    scope: "",
    status: "disconnected",
    access_token: TOKEN,
    refresh_token: TOKEN,
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, mode: Mode) {
  let signed = false;
  const calls: string[] = [];
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me") {
      if (!signed) return json(route, { detail: "Sign in again." }, 401);
      return json(route, athlete);
    }
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
    }
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/seasons/current") return json(route, { today, inputs: season(false).inputs });
    if (path === "/home") {
      return json(route, {
        today,
        athlete,
        hello: "Hey Ada",
        strava_offer: true,
        copy: "",
        season: season(mode === "race"),
      });
    }
    if (path === "/heart-rate") return json(route, { no_monitor: true, resting_hr: null, max_hr: null, zones: [] });
    if (path === "/reviews/prompt") return json(route, { ask: false, reason_code: "prompt_no_occasion", source: "", detail: "" });
    if (path === "/intervals/status") {
      if (mode === "closed") return json(route, { detail: "Not Found", access_token: TOKEN }, 404);
      return json(route, statusBody(mode));
    }
    if (path === "/intervals/connect") {
      calls.push(path);
      if (mode === "expired") return json(route, { detail: "Intervals.icu connect expired.", access_token: TOKEN }, 400);
      if (mode === "busy") return json(route, { detail: "Intervals.icu is busy.", wait: 8, access_token: TOKEN }, 429);
      return json(route, { url: "https://intervals.icu/oauth/authorize?state=test-state", access_token: TOKEN });
    }
    if (path === "/intervals/reconnect") {
      calls.push(path);
      return json(route, { url: "https://intervals.icu/oauth/authorize?state=reconnect-state", access_token: TOKEN });
    }
    if (path === "/strava/status") return json(route, { configured: true, connected: false });
    if (path === "/strava/connect") return json(route, { url: "https://www.strava.com/oauth/authorize?state=test" });
    return json(route, { detail: "Not mocked." }, 404);
  });
  return calls;
}

async function signIn(page: Page) {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill(athlete.email);
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/home$/);
  await expect(page.getByText("Welcome back", { exact: true })).toBeVisible();
}

async function settled(page: Page) {
  await page.waitForLoadState("networkidle");
}

test("a closed guard hides the Intervals card and does not offer Strava", async ({ page }) => {
  await install(page, "closed");
  await signIn(page);
  await settled(page);
  await expect(page.getByText("Connect Strava so your runs show up.")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Intervals.icu" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Connect Intervals.icu" })).toHaveCount(0);
  await expect(page.getByText(TOKEN)).toHaveCount(0);
});

test("an open guard offers Connect Intervals.icu as a secondary button", async ({ page }) => {
  await page.route("https://intervals.icu/**", async (route) => {
    await route.fulfill({ status: 200, contentType: "text/html", body: "<title>Intervals</title><p>Authorize</p>" });
  });
  const calls = await install(page, "connect");
  await signIn(page);
  const card = page.getByRole("region", { name: "Intervals.icu" });
  await expect(card.getByRole("heading", { name: "Your plan is ready." })).toBeVisible();
  await expect(card.getByText(GUIDE)).toBeVisible();
  await expect(page.getByText("Connect Strava so your runs show up.")).toHaveCount(0);
  const button = card.getByRole("button", { name: "Connect Intervals.icu" });
  await expect(button).toBeVisible();
  await expect(button).not.toHaveClass(/rio-primary/);
  await expect(page.locator("a.rio-primary, button.rio-primary")).toHaveCount(0);
  await expect(page.getByText(TOKEN)).toHaveCount(0);
  await button.click();
  await page.waitForURL(/intervals\.icu\/oauth\/authorize/);
  expect(page.url()).toContain("state=test-state");
  expect(page.url()).not.toContain("access_token");
  expect(calls).toContain("/intervals/connect");
});

test("Not now hides the card for 7 days in local storage", async ({ page }) => {
  await install(page, "connect");
  await signIn(page);
  const card = page.getByRole("region", { name: "Intervals.icu" });
  await card.getByRole("button", { name: "Not now" }).click();
  await expect(card).toHaveCount(0);
  const stored = await page.evaluate(() => window.localStorage.getItem("rio-intervals-home-not-now:ada"));
  expect(stored).toMatch(/^\d+$/);
  expect(await page.evaluate(() => JSON.stringify(window.localStorage))).not.toContain(TOKEN);
  await page.reload();
  await expect(page.getByText("Welcome back", { exact: true })).toBeVisible();
  await settled(page);
  await expect(page.getByRole("region", { name: "Intervals.icu" })).toHaveCount(0);
});

test("a dismissal from 6 days ago stays hidden and one from 8 days ago returns", async ({ page }) => {
  await page.addInitScript((stamp) => {
    window.localStorage.setItem("rio-intervals-home-not-now:ada", String(stamp));
  }, Date.now() - 6 * DAY);
  await install(page, "connect");
  await signIn(page);
  await settled(page);
  await expect(page.getByRole("region", { name: "Intervals.icu" })).toHaveCount(0);

  await page.addInitScript((stamp) => {
    window.localStorage.setItem("rio-intervals-home-not-now:ada", String(stamp));
  }, Date.now() - 8 * DAY);
  await page.reload();
  await expect(page.getByRole("region", { name: "Intervals.icu" })).toBeVisible();
});

test("a Strava-only connection explains the card with the existing warning", async ({ page }) => {
  await install(page, "strava");
  await signIn(page);
  const card = page.getByRole("region", { name: "Intervals.icu" });
  await expect(card.getByText(WARNING)).toBeVisible();
  await expect(card.getByRole("button", { name: "Connect Intervals.icu" })).toHaveCount(0);
  await expect(page.getByText(TOKEN)).toHaveCount(0);
  await expect(page.getByText("leak")).toHaveCount(0);
});

test("a token that is no longer valid offers Reconnect", async ({ page }) => {
  await page.route("https://intervals.icu/**", async (route) => {
    await route.fulfill({ status: 200, contentType: "text/html", body: "<title>Intervals</title><p>Authorize</p>" });
  });
  const calls = await install(page, "reconnect");
  await signIn(page);
  const card = page.getByRole("region", { name: "Intervals.icu" });
  await expect(card.getByText("The token is no longer valid.")).toBeVisible();
  await expect(card.getByRole("button", { name: "Not now" })).toHaveCount(0);
  await expect(page.getByText(TOKEN)).toHaveCount(0);
  await card.getByRole("button", { name: "Reconnect" }).click();
  await page.waitForURL(/intervals\.icu\/oauth\/authorize/);
  expect(page.url()).toContain("state=reconnect-state");
  expect(page.url()).not.toContain("access_token");
  expect(calls).toContain("/intervals/reconnect");
  expect(calls).not.toContain("/intervals/connect");
});

test("a known connect error stays plain and stays on Home", async ({ page }) => {
  await install(page, "expired");
  await signIn(page);
  const card = page.getByRole("region", { name: "Intervals.icu" });
  await card.getByRole("button", { name: "Connect Intervals.icu" }).click();
  await expect(card.getByText("Intervals.icu connect expired.")).toBeVisible();
  await expect(page.getByText(TOKEN)).toHaveCount(0);
  await expect(page).toHaveURL(/\/home$/);
});

test("a busy connect shows the wait on the button", async ({ page }) => {
  await install(page, "busy");
  await signIn(page);
  const card = page.getByRole("region", { name: "Intervals.icu" });
  await card.getByRole("button", { name: "Connect Intervals.icu" }).click();
  await expect(card.getByText("Intervals.icu is busy.")).toBeVisible();
  await expect(card.getByRole("button", { name: /Try again in \d+s/ })).toBeDisabled();
  await expect(page.getByText(TOKEN)).toHaveCount(0);
});

test("race day keeps the gold button as the only primary", async ({ page }) => {
  await install(page, "race");
  await signIn(page);
  const race = page.getByRole("link", { name: "Today's Race!" });
  await expect(race).toHaveClass(/rio-primary/);
  await expect(race).toHaveClass(/rio-race-button/);
  const connect = page.getByRole("button", { name: "Connect Intervals.icu" });
  await expect(connect).toBeVisible();
  await expect(connect).not.toHaveClass(/rio-primary/);
  await expect(page.locator("a.rio-primary, button.rio-primary")).toHaveCount(1);
});
