import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-04-24",
  next_session: "2026-04-25",
  prefs: {
    easy_pace: "8:00",
    easy_pace_unit: "mi",
    intro_seen: true,
    no_watch: false,
    confirm_adapt: false,
    timezone: "America/Los_Angeles",
    date_format: "iso",
    units: "miles",
    pace_units: "mi",
  },
};

const season = {
  today: "2026-04-24",
  inputs: {
    current_time: "2:05.0",
    start_date: "2026-04-19",
    goal_time: "1:58.0",
    goal_date: "2027-03-19",
  },
  plan: { season_length_weeks: 12, start_date: "2026-04-19" },
  digest: "digest-1",
};

const points = [
  { date: "2026-04-21", seconds: 20, week: 1, template_id: "spd_150_r150_x8", mark: "on_track" },
  { date: "2026-04-23", seconds: 31, week: 1, template_id: "se_200_r200_x6", mark: "smashing" },
  { date: "2026-04-24", seconds: 2400, week: 1, template_id: "aer_8000_r0_x1" },
];

const targets = [
  { date: "2026-04-21", seconds: 19.5, week: 1, template_id: "spd_150_r150_x8" },
  { date: "2026-04-23", seconds: 30, week: 1, template_id: "se_200_r200_x6" },
  { date: "2026-04-24", seconds: 2520, week: 1, template_id: "aer_8000_r0_x1" },
];

const weeks = [
  { week: 1, mark: "on_track" },
  { week: 2, mark: "not_hitting" },
];

type PaceMode = "off" | "empty" | "rio_only" | "all";

function paceBody(mode: PaceMode): { status: number; body: unknown } {
  if (mode === "off") return { status: 404, body: { detail: "Not Found" } };
  if (mode === "empty") {
    return { status: 200, body: { mode: "rio_only", ontology_version: "rio/v0.3", points: [], weeks: [] } };
  }
  const body: Record<string, unknown> = {
    mode: mode === "all" ? "all" : "rio_only",
    ontology_version: "rio/v0.3",
    points,
    weeks,
    reason_codes: ["activity_strava_excluded"],
  };
  if (mode === "all") body.targets = targets;
  return { status: 200, body };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, mode: PaceMode) {
  let signed = false;
  const pace = paceBody(mode);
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
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/home") return json(route, { today: athlete.today, athlete, hello: "Hey Ada", strava_offer: false, copy: "", season: null });
    if (path === "/seasons/current") return json(route, season);
    if (path === "/strava/status") {
      return json(route, { configured: true, connected: false, athlete_name: "", last_sync_at: null, redirect_uri: "http://localhost:3000/strava/callback" });
    }
    if (path === "/activities") {
      return json(route, {
        rows: [],
        all: [],
        cards: [],
        groups: [],
        summary: { title: "Apr 19 – Apr 25", distance: "0.0 mi", runs: 0, counts: {} },
        weekly_meters: [],
        heart: [],
        figures: { distance: "0.0 mi", heart: "—" },
        length: 12,
        start_date: "2026-04-19",
        goal_date: "2027-03-19",
        notice: "Strava is not configured.",
        strava: { configured: true, connected: false, athlete_name: "", last_sync_at: null },
        logged: [],
      });
    }
    if (path === "/pace-charts") return json(route, pace.body, pace.status);
    return json(route, { detail: "missing" }, 404);
  });
}

async function sign(page: Page) {
  await page.goto("/sign-in?skip=1");
  await page.getByLabel("Email").fill(athlete.email);
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
  await page.waitForURL(/\/(home|start|easy-pace|intro)/);
}

async function openActivity(page: Page) {
  const pace = page.waitForResponse((response) => response.url().includes("/pace-charts"));
  await page.goto("/activity");
  await pace;
  await expect(page.getByRole("heading", { name: "Activity" })).toBeVisible();
}

const BANNED = ["score", "grade", "percent", "probability", "readiness"];

test("a 404 leaves the pace section out", async ({ page }) => {
  await install(page, "off");
  await sign(page);
  await openActivity(page);
  await expect(page.locator(".rio-pace")).toHaveCount(0);
  await expect(page.getByText("Not Found")).toHaveCount(0);
  await expect(page.getByText("Rep targets")).toHaveCount(0);
  await expect(page.getByText("Easy pace")).toHaveCount(0);
  await expect(page.getByText("Marks", { exact: true })).toHaveCount(0);
});

test("an empty chart is not an empty section", async ({ page }) => {
  await install(page, "empty");
  await sign(page);
  await openActivity(page);
  await expect(page.locator(".rio-pace")).toHaveCount(0);
  await expect(page.getByText("Not Found")).toHaveCount(0);
});

test("rio_only draws marks, reps, and easy seconds without a target line", async ({ page }) => {
  await install(page, "rio_only");
  await sign(page);
  await openActivity(page);
  const section = page.locator(".rio-pace");
  await expect(section).toBeVisible();
  await expect(section.getByText("Pace", { exact: true })).toBeVisible();
  await expect(page.locator(".rio-pace-marks")).toContainText("On track");
  await expect(page.locator(".rio-pace-marks")).toContainText("Not hitting");
  const reps = await page.locator(".rio-pace-reps").evaluate((node) => node.textContent || "");
  const easy = await page.locator(".rio-pace-easy").evaluate((node) => node.textContent || "");
  expect(reps).toContain("20.0");
  expect(reps).toContain("31.0");
  expect(reps).not.toContain("Target");
  expect(easy).toContain("2400.0");
  expect(easy).not.toContain("Target");
  await expect(page.locator(".rio-pace-target, .rio-pace-target-dot")).toHaveCount(0);
  await expect(page.getByText("Actual")).toHaveCount(0);
  const text = await section.evaluate((node) => node.textContent || "");
  for (const word of BANNED) expect(text.toLowerCase().includes(word), word).toBe(false);
  expect(text).not.toContain("rio/v0.3");
  expect(text).not.toContain("activity_strava_excluded");
  expect(text).not.toContain("rio_only");
  expect(text).not.toContain("spd_150");
  expect(text).not.toContain("aer_8000");
});

test("all draws the same charts plus prescribed targets", async ({ page }) => {
  await install(page, "all");
  await sign(page);
  for (const width of [1280, 375]) {
    await page.setViewportSize({ width, height: width === 375 ? 812 : 900 });
    await openActivity(page);
    const reps = page.locator(".rio-pace-reps");
    const easy = page.locator(".rio-pace-easy");
    await expect(reps.getByText("Target", { exact: true })).toBeVisible();
    await expect(reps.getByText("Actual", { exact: true })).toBeVisible();
    await expect(easy.getByText("Target", { exact: true })).toBeVisible();
    const repText = await reps.evaluate((node) => node.textContent || "");
    const easyText = await easy.evaluate((node) => node.textContent || "");
    expect(repText).toContain("19.5");
    expect(repText).toContain("20.0");
    expect(easyText).toContain("2520.0");
    expect(easyText).toContain("2400.0");
    await expect(reps.locator(".rio-pace-target")).toHaveCount(1);
    await expect(easy.locator(".rio-pace-target-dot")).toHaveCount(1);
    const text = await page.locator(".rio-pace").evaluate((node) => node.textContent || "");
    for (const word of BANNED) expect(text.toLowerCase().includes(word), word).toBe(false);
    const fit = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }));
    expect(fit.scroll, `overflow at ${width}`).toBeLessThanOrEqual(fit.client + 1);
  }
});
