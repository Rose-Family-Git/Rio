import { expect, test, type Page, type Route } from "@playwright/test";

const today = "2026-11-09";

function athlete(name: string, username = "") {
  return {
    id: "ada",
    email: "ada@example.com",
    display_name: name,
    username,
    role: "athlete",
    kind: "local",
    today,
    prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false, preferred: "" },
  };
}

const season = {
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
  next: null,
  upcoming: [],
  next_days: [],
  notes: [],
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function openHome(page: Page, name: string, withSeason: boolean, username = "") {
  let signed = false;
  const person = athlete(name, username);
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me") {
      if (!signed) return json(route, { detail: "Sign in again." }, 401);
      return json(route, person);
    }
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: person.email, display_name: person.display_name, kind: "local" });
    }
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/seasons/current") {
      if (!withSeason) return json(route, { detail: "No current season." }, 404);
      return json(route, { today, inputs: season.inputs });
    }
    if (path === "/home") {
      return json(route, {
        today,
        athlete: person,
        hello: "",
        strava_offer: false,
        copy: withSeason ? "" : "Generate a season on Start.",
        season: withSeason ? season : null,
      });
    }
    if (path === "/heart-rate") return json(route, { no_monitor: true, resting_hr: null, max_hr: null, zones: [] });
    return json(route, { detail: "Not mocked." }, 404);
  });
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill("ada@example.com");
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
  if (!withSeason) await page.goto("/home");
  await expect(page).toHaveURL(/\/home$/);
}

test("no name says Welcome back and Your plan", async ({ page }) => {
  await openHome(page, "", true);
  await expect(page.getByText("Welcome back", { exact: true })).toBeVisible();
  await expect(page.getByText("Your plan", { exact: true })).toBeVisible();
  await expect(page.getByText("Hey,", { exact: false })).toHaveCount(0);
});

test("a set name says Hey, Alex and Alex's plan", async ({ page }) => {
  await openHome(page, "Secret Name", true, "Alex");
  await expect(page.locator("main").getByText("Secret Name")).toHaveCount(0);
  await expect(page.getByText("Hey, Alex", { exact: true })).toBeVisible();
  await expect(page.getByText("Alex's plan", { exact: true })).toBeVisible();
  await expect(page.getByText("Welcome back")).toHaveCount(0);
  await expect(page.getByText("Your plan", { exact: true })).toHaveCount(0);
});

test("a set name still shows both lines when there is no season", async ({ page }) => {
  await openHome(page, "Secret Name", false, "Alex");
  await expect(page.locator("main").getByText("Secret Name")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Home" })).toBeVisible();
  await expect(page.getByText("Hey, Alex", { exact: true })).toBeVisible();
  await expect(page.getByText("Alex's plan", { exact: true })).toBeVisible();
});
