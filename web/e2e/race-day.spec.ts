import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-12-12",
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false, confirm_adapt: false },
};

const goalSplits = {
  split_meters: [200, 400, 600, 800],
  seconds: ["27.5", "58.0", "89.0", "120.0"],
  clocks: ["27.5", "58.0", "1:29.0", "2:00.0"],
  line: "27.5 / 58.0 / 1:29.0 / 2:00.0",
  go_out_seconds: "58.0",
  close_seconds: "62.0",
  call: "Go out in 58.0, close in 62.0.",
  basis_seconds: "120.0",
  race_meters: 800,
  reason_codes: ["pace_race_split_goal"],
  ontology_version: "rio/v0.3",
};

function homeBody(race: boolean) {
  const next = race
    ? {
        date: "2026-12-12",
        shown_date: "2026-12-12",
        day_of_week: "Saturday",
        template_id: "rr_800_r0_x1",
        label: "800 m race",
        facts: { distance: "800 m", pace: "Race", rest: "—", reps: "1" },
        prescription: { line: "800 m race" },
        race: goalSplits,
        race_today: goalSplits,
      }
    : {
        date: "2026-12-12",
        shown_date: "2026-12-12",
        day_of_week: "Saturday",
        template_id: "aer_8000_r0_x1",
        label: "8 km easy",
        facts: { distance: "8 km", pace: "Easy", rest: "—", reps: "1" },
        prescription: { line: "Run at 7:45 per mile" },
      };
  return {
    today: "2026-12-12",
    athlete,
    hello: "Hey, Ada",
    strava_offer: false,
    copy: "",
    season: {
      inputs: {
        current_time: "2:10.0",
        start_date: "2026-04-19",
        goal_time: "2:00.0",
        goal_date: "2026-12-12",
      },
      digest: "abc",
      view: { days_remaining: race ? 0 : 12, phase: "8", mark: null, focus: race ? "Race week" : "Easy" },
      phase: null,
      pace_status: "No runs yet",
      next,
      upcoming: [],
      next_days: [],
      notes: [],
      logging: "times",
      ...(race ? { race: goalSplits, race_today: goalSplits } : {}),
    },
  };
}

function raceSession(logging: "times" | "done") {
  return {
    date: "2026-12-12",
    session: {
      date: "2026-12-12",
      day_of_week: "Saturday",
      template_id: "rr_800_r0_x1",
      week_number: 34,
      reason_codes: ["race_on_goal_date"],
    },
    actual: null,
    quality: false,
    note: { headline: "Race morning", body: "Stay loose until the gun.", carry_forward: "" },
    viewed: false,
    digest: "digest-1",
    label: "800 m race",
    structure: "800 m race",
    target: "Run the goal.",
    reasons: ["Race on the goal date"],
    shown_date: "2026-12-12",
    prescription: { line: "800 m race", tolerance: "", block: "", average: "" },
    logging,
    confirm_adapt: false,
    show_id: false,
    boxes: 4,
    targets: ["27.5", "58.0", "89.0", "120.0"],
    rest: false,
    seed: [null, null, null, null],
    summary: "",
    match: null,
    heart_rate: "",
    race: goalSplits,
    race_today: goalSplits,
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, race: boolean, logging: "times" | "done" = "times") {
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
      return json(route, { ...athlete, next_session: "2026-12-12" });
    }
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/auth/google") return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
    }
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/seasons/current") {
      return json(route, {
        today: athlete.today,
        inputs: {
          current_time: "2:10.0",
          start_date: "2026-04-19",
          goal_time: "2:00.0",
          goal_date: "2026-12-12",
        },
        digest: "abc",
      });
    }
    if (path === "/heart-rate") return json(route, { no_monitor: true, resting_hr: null, max_hr: null, zones: [] });
    if (path === "/home") return json(route, homeBody(race));
    if (path.startsWith("/sessions/")) return json(route, raceSession(logging));
    if (path === "/manual") return json(route, { activities: [] });
    if (path === "/bike") return json(route, { offer: false, swapped: false });
    return json(route, { detail: "Not mocked." }, 404);
  });
}

async function signIn(page: Page) {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill("ada@example.com");
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/home$/);
}

test("the home button is gold on race day and opens the race card", async ({ page }) => {
  await install(page, true);
  await signIn(page);
  const button = page.getByRole("link", { name: "Today's Race!" });
  await expect(button).toBeVisible();
  await expect(button).toHaveClass(/rio-race-button/);
  await expect(button).toHaveCSS("background-color", "rgb(217, 162, 27)");
  await expect(button).toHaveCSS("color", "rgb(18, 17, 16)");
  const card = page.getByRole("region", { name: "Race card" });
  await expect(card.getByText("27.5 / 58.0 / 1:29.0 / 2:00.0")).toHaveCount(0);
  await expect(card.getByText("27.5")).toBeVisible();
  await expect(card.getByText("Go out in 58.0, close in 62.0.")).toBeVisible();
  await expect(card.getByText("Finish")).toBeVisible();
  await button.click();
  await expect(page).toHaveURL(/\/session\?date=2026-12-12$/);
});

test("the home button stays orange on any other day", async ({ page }) => {
  await install(page, false);
  await signIn(page);
  const button = page.getByRole("link", { name: "Today's workout" });
  await expect(button).toBeVisible();
  await expect(button).not.toHaveClass(/rio-race-button/);
  await expect(button).toHaveCSS("background-color", "rgb(194, 70, 31)");
  await expect(button).toHaveCSS("color", "rgb(255, 255, 255)");
  await expect(page.getByRole("link", { name: "Today's Race!" })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Race card" })).toHaveCount(0);
});

test("race day lays out the session and leaves the race time form on Plan", async ({ page }) => {
  await install(page, true, "times");
  await signIn(page);
  await page.goto("/session?date=2026-12-12");
  await expect(page.getByRole("region", { name: "Before the race" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Race splits and cues" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Notes" })).toBeVisible();
  await expect(page.getByRole("region", { name: "After the race" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Before workout" })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Workout" })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "After workout" })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Quick check" })).toHaveCount(0);

  const before = page.getByRole("region", { name: "Before the race" });
  await expect(before.getByRole("button", { name: "45 min before" })).toBeVisible();
  await before.getByRole("button", { name: "45 min before" }).click();
  await expect(before.getByText("Easy jog, about 10–15 min. Stay relaxed.")).toBeVisible();
  await expect(before.getByText("1 × 800 m easy")).toHaveCount(0);

  const splits = page.getByRole("region", { name: "Race splits and cues" });
  await expect(splits.getByText("Go out in 58.0, close in 62.0.")).toBeVisible();
  await expect(splits.getByText("2:00.0")).toBeVisible();
  await expect(splits.getByText("Times save as you type.")).toHaveCount(0);
  await expect(splits.getByLabel("Rep 1")).toHaveCount(0);
  await expect(page.getByLabel("Time", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Add a time" })).toHaveCount(0);
  await expect(page.getByText("Your race vs plan")).toHaveCount(0);
  await expect(page.getByText("Result")).toHaveCount(0);

  await expect(page.getByRole("region", { name: "Notes" }).getByText("Stay loose until the gun.")).toBeVisible();
  const after = page.getByRole("region", { name: "After the race" });
  await after.getByRole("button", { name: "Cool-down" }).click();
  await expect(after.getByText("Seated forward fold")).toBeVisible();
  await expect(page.getByRole("button", { name: "Too hard" })).toBeVisible();
});

test("a no-watch race day still hides the session time form", async ({ page }) => {
  await install(page, true, "done");
  await signIn(page);
  await page.goto("/session?date=2026-12-12");
  await expect(page.getByRole("region", { name: "Race splits and cues" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Add a time" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Done" })).toHaveCount(0);
  await expect(page.getByLabel("Time", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Times save as you type.")).toHaveCount(0);
  await expect(page.getByText("Your race vs plan")).toHaveCount(0);
});
