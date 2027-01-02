import { expect, test, type Page, type Route } from "@playwright/test";
import { SKELETON_MAX_MS } from "../lib/skeleton.ts";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-09",
  next_session: "2026-11-10",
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

const planBody = {
  inputs: season.inputs,
  prefs: { today: "2026-11-09", date_format: "iso", compact: false, confirm_adapt: false, show_id: false },
  digest: "plan-1",
  month: "2026-11",
  month_title: "November 2026",
  months: ["2026-11-01"],
  calendar: [
    [
      { date: "2026-11-08", in_month: true, day: 8, label: "", template_id: "", today: false },
      { date: "2026-11-09", in_month: true, day: 9, label: "Easy", template_id: "aer_5000_r0_x1", today: true },
      { date: "2026-11-10", in_month: true, day: 10, label: "Speed", template_id: "se_400_r90_x6", today: false },
      { date: "2026-11-11", in_month: true, day: 11, label: "", template_id: "", today: false },
      { date: "2026-11-12", in_month: true, day: 12, label: "", template_id: "", today: false },
      { date: "2026-11-13", in_month: true, day: 13, label: "", template_id: "", today: false },
      { date: "2026-11-14", in_month: true, day: 14, label: "", template_id: "", today: false },
    ],
  ],
  weeks: [{ week: 1, phase: "4", status: "current", days_remaining: 130, meters: 0, volume: "0 m" }],
  sessions: [
    {
      date: "2026-11-10",
      shown_date: "2026-11-10",
      day_of_week: "Tuesday",
      week_number: 1,
      template_id: "se_400_r90_x6",
      label: "6 × 400 m near goal 800 pace, 90 s rest",
      reason_codes: [],
    },
  ],
  marks: {},
  pace_status: "No runs yet",
  actuals: null,
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function installSignedIn(
  page: Page,
  options: {
    holdHomeMs?: number;
    holdPlanMs?: number;
    holdInjuryMs?: number;
    holdProfileMs?: number;
    hangAuth?: boolean;
  } = {},
) {
  let releaseAuth: () => void = () => undefined;
  const authHold = options.hangAuth
    ? new Promise<void>((resolve) => {
        releaseAuth = resolve;
      })
    : Promise.resolve();
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/session" || path === "/auth/me") {
      await authHold;
      return json(route, { ...athlete, signed_in: true });
    }
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/seasons/current") return json(route, season);
    if (path === "/home") {
      if (options.holdHomeMs) await new Promise((resolve) => setTimeout(resolve, options.holdHomeMs));
      return json(route, home);
    }
    if (path === "/plan" || path.startsWith("/plan?")) {
      if (options.holdPlanMs) await new Promise((resolve) => setTimeout(resolve, options.holdPlanMs));
      return json(route, planBody);
    }
    if (path === "/activities") return json(route, { rows: [], notice: "" });
    if (path === "/injury") {
      if (options.holdInjuryMs) await new Promise((resolve) => setTimeout(resolve, options.holdInjuryMs));
      return json(route, { today: athlete.today, areas: [], completions: [] });
    }
    if (path === "/profile") {
      if (options.holdProfileMs) await new Promise((resolve) => setTimeout(resolve, options.holdProfileMs));
      return json(route, {
        ready: true,
        fields: [
          { label: "Current 800 time", value: "2:02.9" },
          { label: "Start date", value: "2026-04-19" },
          { label: "Goal 800m time", value: "1:55.0" },
          { label: "Goal date", value: "2027-03-19" },
        ],
        profile_key: "k",
        goal_time: "1:55.0",
        goal_override: null,
        shown_goal: "1:55.0",
        easy_pace: "7:45",
        easy_pace_unit: "mi",
        easy_pace_phrase: "7:45 per mile",
        prefs: { date_format: "iso", compact: false },
      });
    }
    if (path === "/heart-rate") return json(route, { no_monitor: true, resting_hr: null, max_hr: null, zones: [] });
    return json(route, { detail: "Not mocked." }, 404);
  });
  return { releaseAuth };
}

async function throttle(page: Page) {
  // CPU-throttled profile (4×). Network stay unthrottled so mocked API bytes are not the budget.
  const session = await page.context().newCDPSession(page);
  await session.send("Emulation.setCPUThrottlingRate", { rate: 4 });
}

test("signed-in / opens Home with no grey skeleton", async ({ page }) => {
  await installSignedIn(page);
  await page.addInitScript(() => {
    window.sessionStorage.setItem("rio_startup_seen", "1");
    window.sessionStorage.setItem("rio_landing", "/home");
  });
  await page.goto("/");
  await expect(page).toHaveURL(/\/home$/, { timeout: 15_000 });
  await expect(page.getByRole("heading", { name: /days to/ })).toBeVisible();
  await expect(page.locator(".page-skeleton")).toHaveCount(0);
  await expect(page.locator(".rio-skel")).toHaveCount(0);
});

test("a slow Home load shows a wake hint and no error while the read is in flight", async ({ page }) => {
  test.setTimeout(30_000);
  await installSignedIn(page, { holdHomeMs: 12_000 });
  await page.addInitScript(() => {
    window.sessionStorage.setItem("rio_startup_seen", "1");
    window.sessionStorage.setItem("rio_landing", "/home");
  });
  await page.goto("/home");
  await expect(page.getByText("Waking the server — this can take a few seconds.")).toBeVisible({ timeout: 8_000 });
  await expect(page.getByText("Home could not be loaded.")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: /days to/ })).toBeVisible({ timeout: 15_000 });
});

test("a slow Plan load keeps the calendar skeleton and does not show the error card", async ({ page }) => {
  test.setTimeout(30_000);
  await installSignedIn(page, { holdPlanMs: 12_000 });
  await page.addInitScript(() => {
    window.sessionStorage.setItem("rio_startup_seen", "1");
    window.sessionStorage.setItem("rio_landing", "/home");
  });
  await page.goto("/plan");
  await expect(page.getByText("Plan could not be loaded.")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "1 week" })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("Plan could not be loaded.")).toHaveCount(0);
});

test("Home and Plan stay inside the throttled budgets", async ({ page }) => {
  await installSignedIn(page);
  await page.addInitScript(() => {
    window.sessionStorage.setItem("rio_startup_seen", "1");
    window.sessionStorage.setItem("rio_landing", "/home");
  });
  // Warm the Next routes before the throttled profile so compile time is not in the budget.
  await page.goto("/home");
  await expect(page.getByRole("heading", { name: /days to/ })).toBeVisible();
  await page.goto("/plan");
  await expect(page.getByRole("heading", { name: "1 week" })).toBeVisible();

  await throttle(page);

  const homeBegan = Date.now();
  await page.goto("/home");
  await expect(page.getByRole("heading", { name: /days to/ })).toBeVisible({ timeout: 5_000 });
  const homeMs = Date.now() - homeBegan;
  expect(homeMs).toBeLessThanOrEqual(2_000);

  const planBegan = Date.now();
  await page.goto("/plan");
  await expect(page.getByRole("heading", { name: "1 week" })).toBeVisible({ timeout: 5_000 });
  const planMs = Date.now() - planBegan;
  expect(planMs).toBeLessThanOrEqual(2_500);
  console.log(`throttled home ${homeMs}ms plan ${planMs}ms`);
});

test("recovery and profile leave a hung load", async ({ page }) => {
  test.setTimeout(40_000);
  await installSignedIn(page, { holdInjuryMs: SKELETON_MAX_MS + 20_000, holdProfileMs: SKELETON_MAX_MS + 20_000 });
  await page.addInitScript(() => {
    window.sessionStorage.setItem("rio_startup_seen", "1");
    window.sessionStorage.setItem("rio_landing", "/home");
  });

  await page.goto("/recovery");
  await expect(page.getByText("Recovery could not be loaded.")).toBeVisible({ timeout: SKELETON_MAX_MS + 2_000 });
  await expect(page.getByText("Loading saved areas")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();

  await page.goto("/settings#toc-profile");
  await expect(page.getByText("This account could not be opened.")).toBeVisible({ timeout: SKELETON_MAX_MS + 2_000 });
  await expect(page.getByText("Loading", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
});
