import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-09",
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false, preferred: "" },
};

const THIN = "Log the hard day so next week's note can talk about trending.";
const THIN_OPEN = "Connect Intervals.icu, or log the hard day, so next week's note can talk about trending.";

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function signIn(page: Page) {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill(athlete.email);
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
}

async function install(page: Page, options: { intervals?: boolean; page?: "guide" | "heart" | "home" | "intro" }) {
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
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/intervals/status") {
      if (!options.intervals) return json(route, { detail: "Not Found" }, 404);
      return json(route, { connected: false, athlete_id: "", scope: "", status: "disconnected" });
    }
    if (path === "/heart-rate") {
      return json(route, {
        no_monitor: false,
        resting_hr: null,
        max_hr: null,
        custom: false,
        zones: [],
        method: "karvonen",
        method_label: "Karvonen",
        method_sentence: "Zones use the Karvonen (heart rate reserve) method.",
        safety: "This is not medical advice.",
      });
    }
    if (path === "/home") {
      return json(route, {
        today: athlete.today,
        athlete,
        hello: "Hey Ada",
        strava_offer: true,
        copy: "",
        season: {
          inputs: {
            current_time: "2:02.9",
            start_date: "2026-04-19",
            goal_time: "1:55.0",
            goal_date: "2027-03-19",
          },
          digest: "abc",
          view: { days_remaining: 130, phase: "4", mark: null, focus: "Speed endurance" },
          phase: {
            collapsed: "Phase 4 — Speed endurance arrives",
            phase_line: "Phase 4 — Speed endurance arrives",
            panel: { note: THIN, marks: "Hard-day marks can ease or advance later weeks." },
          },
          pace_status: "No runs yet",
          next: null,
          upcoming: [],
          next_days: [],
          notes: [],
        },
      });
    }
    if (path === "/seasons/current") return json(route, { today: athlete.today, inputs: {} });
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("a closed guard uses log and upload sentences on guide, heart rate, and home", async ({ page }) => {
  await install(page, {});
  await signIn(page);
  await page.goto("/guide");
  await expect(page.getByText("Log a run on Activity, or upload a file in Settings.")).toBeVisible();
  await expect(page.getByText("Settings holds your name, time zone, and pace units.")).toBeVisible();
  await expect(page.getByText("Activity shows logged, uploaded, and confirmed runs, distance, and heart rate.")).toBeVisible();
  await expect(page.getByText("Intervals.icu brings the runs in")).toHaveCount(0);
  await expect(page.getByText("Connect Strava")).toHaveCount(0);

  await page.goto("/heart-rate");
  await expect(page.getByRole("heading", { name: "Heart rate" })).toBeVisible();
  await expect(page.getByText("Filled from a stored run. Check it before you save.")).toHaveCount(0);
  await expect(page.getByText("Filled from Intervals.icu. Check it before you save.")).toHaveCount(0);
  await expect(page.getByText("Strava")).toHaveCount(0);

  await page.goto("/home");
  await expect(page.getByText(THIN)).toBeVisible();
  await expect(page.getByText("Connect Strava so your runs show up.")).toHaveCount(0);
  await expect(page.getByText(THIN_OPEN)).toHaveCount(0);

  await page.goto("/intro");
  await expect(page.getByText("On Activity, log a run, or upload a file in Settings.")).toBeVisible();
  await page.getByRole("button", { name: "What this page means" }).click();
  await expect(page.getByText("The intro points you to Start, logging, and Plan.")).toBeVisible();
});

test("an open guard names Intervals and keeps a Strava line that is still about Strava", async ({ page }) => {
  await install(page, { intervals: true });
  await signIn(page);
  await page.goto("/guide");
  await expect(page.getByText("Intervals.icu brings the runs in, and those runs are only visible to you.")).toBeVisible();
  await expect(page.getByText("Strava is the only place runs are imported from")).toHaveCount(0);
  await expect(page.getByText("Imported runs stay listed to you.")).toBeVisible();
  await expect(page.getByText("Activity shows Intervals.icu runs, distance, and heart rate.")).toBeVisible();
  await expect(page.getByText("Settings holds your name, time zone, pace units, and Intervals.icu.")).toBeVisible();
  await page.getByText("How a mark is stored").click();
  await expect(page.getByText("Unconfirmed Intervals.icu laps do not.")).toBeVisible();
  await expect(page.getByText("Unconfirmed Strava laps do not.")).toHaveCount(0);

  await page.goto("/heart-rate");
  await expect(page.getByRole("heading", { name: "Heart rate" })).toBeVisible();
  await expect(page.getByText("Filled from Intervals.icu. Check it before you save.")).toHaveCount(0);
  await expect(page.getByText("Filled from a stored run. Check it before you save.")).toHaveCount(0);
  await expect(page.getByText("Strava")).toHaveCount(0);

  await page.goto("/home");
  await expect(page.getByText(THIN_OPEN)).toBeVisible();
  await expect(page.getByText("Connect Strava so your runs show up.")).toHaveCount(0);
  await expect(page.getByText(THIN)).toHaveCount(0);

  await page.goto("/intro");
  await expect(page.getByText("In Settings, connect Intervals.icu so your runs show up.")).toBeVisible();
  await expect(page.getByText("In Settings, connect Strava so your runs show up.")).toHaveCount(0);
  await page.getByRole("button", { name: "What this page means" }).click();
  await expect(page.getByText("The intro points you to Start, Intervals.icu, and Plan.")).toBeVisible();
});
