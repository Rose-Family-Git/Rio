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

type SeasonMode = "ok" | "missing" | "error";

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, seasonMode: { current: SeasonMode }) {
  let signed = false;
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
    if (path === "/home") {
      return json(route, { today: athlete.today, athlete, hello: "Hey Ada", strava_offer: false, copy: "", season: null });
    }
    if (path === "/seasons/current") {
      if (seasonMode.current === "missing") return json(route, { detail: "No current season." }, 404);
      if (seasonMode.current === "error") return json(route, { detail: "Season read failed." }, 500);
      return json(route, season);
    }
    if (path === "/heart-rate") return json(route, { no_monitor: true, resting_hr: null, max_hr: null, zones: [] });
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

test("a season 500 keeps the RIO logo on home", async ({ page }) => {
  const seasonMode = { current: "ok" as SeasonMode };
  await install(page, seasonMode);
  await sign(page);
  await page.goto("/home");
  await expect(page.locator(".rio-nav .rio-brand")).toHaveAttribute("href", "/home");
  expect(await page.evaluate(() => window.sessionStorage.getItem("rio_landing"))).toBe("/home");

  seasonMode.current = "error";
  await page.reload();
  await expect(page.locator(".rio-nav .rio-brand")).toHaveAttribute("href", "/home");
  expect(await page.evaluate(() => window.sessionStorage.getItem("rio_landing"))).toBe("/home");
  await page.locator(".rio-nav .rio-brand").click();
  await expect(page).toHaveURL(/\/home$/);
});

test("a missing season sends the RIO logo to start", async ({ page }) => {
  const seasonMode = { current: "missing" as SeasonMode };
  await install(page, seasonMode);
  await sign(page);
  await expect(page).toHaveURL(/\/start$/);
  await expect(page.locator(".rio-nav .rio-brand")).toHaveAttribute("href", "/start");
  expect(await page.evaluate(() => window.sessionStorage.getItem("rio_landing"))).toBe("/start");
  await page.locator(".rio-nav .rio-brand").click();
  await expect(page).toHaveURL(/\/start$/);
});
