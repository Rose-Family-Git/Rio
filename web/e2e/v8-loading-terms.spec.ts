import { expect, test, type Page, type Route } from "@playwright/test";
import { AUTH_HARD_TIMEOUT_MS, SKELETON_MAX_MS } from "../lib/skeleton.ts";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-09",
  next_session: "2026-11-10",
  legal_accepted: true,
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false },
};

const season = {
  today: "2026-11-09",
  inputs: {
    current_time: "2:02.9",
    start_date: "2026-04-19",
    goal_time: "1:55.0",
    goal_date: "2027-03-19",
  },
  plan: { sessions: [{ date: "2026-11-10" }] },
};

const home = {
  today: "2026-11-09",
  athlete,
  hello: "Hey, Ada",
  strava_offer: false,
  copy: "",
  season: {
    inputs: season.inputs,
    digest: "abc",
    view: { days_remaining: 130, phase: "4", mark: null, focus: "Speed endurance" },
    phase: null,
    pace_status: "No runs yet",
    next: {
      date: "2026-11-10",
      shown_date: "2026-11-10",
      day_of_week: "Tuesday",
      template_id: "se_400_r90_x6",
      label: "6 × 400 m near goal 800 pace, 90 s rest",
      facts: { distance: "400 m", pace: "Near goal 800", rest: "90 s", reps: "6" },
      prescription: { line: "6 × 400 m @ 57.5 s, 90 s rest", tolerance: "55.0-60.0 s", block: "9:15.0" },
    },
    upcoming: [],
    next_days: [],
    notes: [],
  },
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function installSignedIn(page: Page, options: { legal?: boolean; hangAuth?: boolean; hangSeason?: boolean } = {}) {
  const user = { ...athlete, legal_accepted: options.legal !== false };
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (options.hangAuth && (path === "/auth/session" || path === "/auth/me")) return;
    if (path === "/auth/session" || path === "/auth/me") return json(route, { ...user, signed_in: true });
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/seasons/current") {
      if (options.hangSeason) return;
      return json(route, season);
    }
    if (path === "/home") return json(route, home);
    if (path === "/plan" || path.startsWith("/plan?")) {
      return json(route, {
        inputs: season.inputs,
        prefs: { today: athlete.today, date_format: "iso", compact: false },
        digest: "plan-1",
        month: "2026-11",
        month_title: "November 2026",
        months: ["2026-11-01"],
        calendar: [[{ date: "2026-11-09", in_month: true, day: 9, label: "Easy", template_id: "aer_5000_r0_x1", today: true }]],
        weeks: [{ week: 1, phase: "4", status: "current", days_remaining: 130, meters: 0, volume: "0 m" }],
        sessions: [],
        marks: {},
        pace_status: "No runs yet",
      });
    }
    if (path === "/activities") return json(route, { rows: [], notice: "" });
    if (path === "/library") return json(route, { families: [], workouts: [], count: 0 });
    if (path === "/stretch") return json(route, { today: athlete.today, spots: [], completions: [] });
    if (path === "/support") return json(route, { rows: [] });
    if (path === "/settings" || path === "/username") return json(route, { username: "ada", can_change: true });
    if (path === "/heart-rate") return json(route, { no_monitor: true, resting_hr: null, max_hr: null, zones: [] });
    if (path === "/reviews/prompt") return json(route, { ask: false });
    if (path === "/intervals/status") return json(route, { detail: "Not Found" }, 404);
    if (path === "/teams/mine") return json(route, { teams: [] });
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("signed-in /home at 1280 shows Home and requests /home within 8 s", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const hits: string[] = [];
  page.on("request", (req) => {
    const url = new URL(req.url());
    if (url.port === "8000") hits.push(url.pathname);
  });
  await installSignedIn(page);
  await page.goto("/home");
  await expect(page.getByRole("heading", { name: /days to|Home/ }).first()).toBeVisible({ timeout: 8_000 });
  expect(hits.some((path) => path === "/home")).toBeTruthy();
});

test("signed-in phone pages show content within 8 s", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await installSignedIn(page);
  for (const path of ["/home", "/plan", "/settings", "/stretch", "/library"]) {
    await page.goto(path);
    await expect(page.locator("h1").first()).toBeVisible({ timeout: 8_000 });
    await expect(page.locator(".rio-skel")).toHaveCount(0);
    await expect(page.getByText("Loading", { exact: true })).toHaveCount(0);
  }
});

test("a hung session ends with Try again", async ({ page }) => {
  test.setTimeout(60_000);
  await installSignedIn(page, { hangAuth: true });
  await page.goto("/home");
  await expect(page.getByText("Starting the server")).toBeVisible({ timeout: AUTH_HARD_TIMEOUT_MS + 4_000 });
  await expect(page.getByRole("button", { name: "Retry" })).toBeVisible();
  await expect(page.getByText("This page took too long to load.")).toHaveCount(0);
  await expect(page.locator(".rio-skel")).toHaveCount(0);
});

test("an account without Terms sees Before you start after sign-in", async ({ page }) => {
  const hits: string[] = [];
  page.on("request", (req) => {
    const url = new URL(req.url());
    if (url.port === "8000") hits.push(`${req.method()} ${url.pathname}`);
  });
  let signed = false;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
    }
    if (path === "/auth/session" || path === "/auth/me") {
      if (!signed) return json(route, { signed_in: false });
      return json(route, { ...athlete, signed_in: true, legal_accepted: false });
    }
    if (path === "/heart-rate" || path === "/seasons/current" || path === "/home") {
      return json(route, { detail: { code: "terms_required", legal_version: "2026-12-v1" } }, 403);
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill("ada@example.com");
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("heading", { name: "Before you start" })).toBeVisible({ timeout: 8_000 });
  await expect(page.getByText("This page took too long to load.")).toHaveCount(0);
  expect(hits.some((row) => row.includes("/heart-rate") || row.includes("/seasons/current"))).toBeFalsy();
});

test("an account without Terms opening /plan sees Before you start", async ({ page }) => {
  await installSignedIn(page, { legal: false });
  await page.goto("/plan");
  await expect(page.getByRole("heading", { name: "Before you start" })).toBeVisible({ timeout: 8_000 });
});

test("a hung Settings season read offers Try again instead of Start", async ({ page }) => {
  test.setTimeout(20_000);
  await installSignedIn(page, { hangSeason: true });
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible({ timeout: 8_000 });
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible({ timeout: SKELETON_MAX_MS + 2_000 });
  await expect(page.getByText("Generate a season on Start.")).toHaveCount(0);
  await page.getByRole("tab", { name: "Data & privacy" }).click();
  await expect(page.getByText("Generate a season on Start.")).toHaveCount(0);
});
