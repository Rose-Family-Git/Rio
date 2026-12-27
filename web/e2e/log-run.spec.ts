import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-11",
  prefs: { intro_seen: true, no_watch: false, confirm_adapt: false, date_format: "iso", units: "miles" },
};

const season = {
  today: "2026-11-11",
  inputs: { current_time: "2:02.9", start_date: "2026-04-19", goal_time: "1:55.0", goal_date: "2027-03-19" },
  plan: { season_length_weeks: 12, start_date: "2026-04-19" },
  digest: "digest-1",
};

function sessionBody() {
  return {
    date: "2026-11-10",
    session: { date: "2026-11-10", day_of_week: "Tuesday", template_id: "se_400_r90_x6", week_number: 1 },
    actual: null,
    quality: true,
    note: null,
    viewed: true,
    digest: "digest-1",
    label: "6 × 400 m",
    structure: "6 × 400 m, 90 s rest",
    target: "Hit the session.",
    reasons: ["Phase 4"],
    shown_date: "2026-11-10",
    prescription: { line: "6 × 400 m", tolerance: "", block: "", average: "" },
    logging: "times",
    confirm_adapt: false,
    show_id: false,
    boxes: 1,
    targets: ["71.2"],
    rest: false,
    seed: [null],
    summary: "",
    match: null,
    heart_rate: "",
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

type PostedRun = {
  date: string;
  distance_m: number;
  elapsed_seconds: number;
  average_hr?: number;
  rep_times?: number[];
};

async function install(page: Page, posted: PostedRun[]) {
  let signed = false;
  let rows: { id: string; date: string; distance_m: number; elapsed_seconds: number; average_hr: number | null; laps: { elapsed_seconds: number }[] }[] = [];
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
    if (path === "/auth/google") return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
    }
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/home") return json(route, { today: athlete.today, athlete, hello: "Hey Ada", strava_offer: false, copy: "", season: null });
    if (path === "/seasons/current") return json(route, season);
    if (path === "/activities") {
      return json(route, {
        rows: [],
        all: [],
        cards: [],
        groups: [],
        summary: { title: "This week", distance: "0.0 mi", runs: 0, counts: {} },
        weekly_meters: [],
        heart: [],
        figures: { distance: "0.0 mi", heart: "—" },
        length: 12,
        start_date: "2026-04-19",
        goal_date: "2027-03-19",
        notice: "Strava is not configured.",
        logged: [],
      });
    }
    if (path.startsWith("/sessions/")) return json(route, sessionBody());
    if (path === "/bike") return json(route, { date: "2026-11-10", offer: false, swapped: false, swaps_used: 0 });
    if (path === "/manual" && route.request().method() === "GET") {
      return json(route, { activities: rows, source: "rio", reason_code: "activity_manual_run" });
    }
    if (path === "/manual" && route.request().method() === "POST") {
      const body = route.request().postDataJSON() as PostedRun;
      posted.push(body);
      rows = [
        {
          id: "rio-1",
          date: body.date,
          distance_m: body.distance_m,
          elapsed_seconds: body.elapsed_seconds,
          average_hr: body.average_hr ?? null,
          laps: (body.rep_times || []).map((seconds) => ({ elapsed_seconds: seconds })),
        },
      ];
      return json(route, { activities: rows, source: "rio", reason_code: "activity_manual_run" });
    }
    if (path.startsWith("/manual/") && route.request().method() === "DELETE") {
      rows = [];
      return json(route, { activities: [], source: "rio", reason_code: "activity_manual_run" });
    }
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

test("activity log keeps heart rate optional and uses the manual-run sentences", async ({ page }) => {
  const posted: PostedRun[] = [];
  await install(page, posted);
  await sign(page);
  await page.goto("/activity");
  const form = page.getByRole("region", { name: "Log a run" });
  await expect(form.getByText("Log a run", { exact: true }).first()).toBeVisible();
  await expect(form.getByLabel("Avg HR")).toBeVisible();
  await expect(form.getByText("Optional.", { exact: true })).toBeVisible();
  await expect(form.getByText("This is not medical advice. Stop and seek help if your heart rate stays unusually high or you feel unwell.")).toBeVisible();
  await form.getByLabel("Distance in miles").fill("5000");
  await form.getByLabel("Time (mm:ss)").fill("1500");
  await form.getByLabel("Avg HR").fill("29");
  await form.getByRole("button", { name: "Log a run" }).click();
  await expect(form.getByText("Enter an average heart rate between 30 and 230.")).toBeVisible();
  expect(posted).toEqual([]);
  await form.getByLabel("Avg HR").fill("");
  await form.getByRole("button", { name: "Log a run" }).click();
  await expect.poll(() => posted.length).toBe(1);
  expect(posted[0]).toEqual({ date: "2026-11-11", distance_m: 5000, elapsed_seconds: 1500 });
  expect(posted[0]).not.toHaveProperty("average_hr");
  const logged = form.getByRole("article");
  await expect(logged.getByText("Distance in miles 5000 m")).toBeVisible();
  await expect(logged.getByText("Avg HR", { exact: true })).toHaveCount(0);
  await logged.getByRole("button", { name: "Delete" }).click();
  await expect(logged).toHaveCount(0);
});

test("a session log sends a typed heart rate and leaves a blank one off", async ({ page }) => {
  const posted: PostedRun[] = [];
  await install(page, posted);
  await sign(page);
  await page.goto("/session?date=2026-11-10");
  const form = page.getByRole("region", { name: "Log a run" });
  await expect(form.getByLabel("Date")).toHaveValue("2026-11-10");
  await form.getByLabel("Distance in miles").fill("2400");
  await form.getByLabel("Time (mm:ss)").fill("720");
  await form.getByLabel("Track reps").check();
  await form.getByLabel("Manual time 1").fill("90");
  await form.getByLabel("Manual time 2").fill("91");
  await form.getByRole("button", { name: "Log a run" }).click();
  await expect.poll(() => posted.length).toBe(1);
  expect(posted[0]).toEqual({ date: "2026-11-10", distance_m: 2400, elapsed_seconds: 720, rep_times: [90, 91] });
  expect(posted[0]).not.toHaveProperty("average_hr");
  await expect(form.getByRole("article").getByText("Distance in miles 2400 m")).toBeVisible();
  await expect(form.getByRole("article").getByText("Time (mm:ss) 12:00")).toBeVisible();
  await expect(form.getByLabel("Distance in miles")).toHaveValue("");
  await expect(form.getByLabel("Time (mm:ss)")).toHaveValue("");
  await form.getByLabel("Distance in miles").fill("2400");
  await form.getByLabel("Time (mm:ss)").fill("700");
  await form.getByLabel("Avg HR").fill("30");
  await form.getByRole("button", { name: "Log a run" }).click();
  await expect.poll(() => posted.length).toBe(2);
  expect(posted[1]).toMatchObject({ average_hr: 30 });
  await expect(form.getByRole("article").getByText("Avg HR 30")).toBeVisible();
});

test("session log accepts miles, clocks, and a track-reps toggle", async ({ page }) => {
  const posted: PostedRun[] = [];
  await install(page, posted);
  await sign(page);
  await page.goto("/session?date=2026-11-10");
  await expect(page.getByRole("tab", { name: "Workout" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("tab", { name: "Log a run" })).toHaveCount(0);
  const form = page.getByRole("region", { name: "Log a run" });
  await expect(form.getByLabel("Distance in miles")).toBeVisible();
  await expect(form.getByLabel("Time (mm:ss)")).toHaveAttribute("inputmode", "decimal");
  await expect(form.getByLabel("Manual time 1")).toBeVisible();
  await form.getByLabel("Track reps").uncheck();
  await expect(form.getByLabel("Manual time 1")).toHaveCount(0);
  await form.getByLabel("Track reps").check();
  await expect(form.getByLabel("Manual time 1")).toBeVisible();
  await form.getByLabel("Distance in miles").fill("3 mi");
  await form.getByLabel("Time (mm:ss)").fill("1:02:03");
  await form.getByLabel("Manual time 1").fill("2:03.5");
  await form.getByRole("button", { name: "Log a run" }).click();
  await expect.poll(() => posted.length).toBe(1);
  expect(posted[0]).toEqual({ date: "2026-11-10", distance_m: 4828, elapsed_seconds: 3723, rep_times: [124] });
});

test("a phone session shows one tab and reaches logging without the warm-up", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const posted: PostedRun[] = [];
  await install(page, posted);
  await sign(page);
  await page.goto("/session?date=2026-11-10");
  await expect(page.getByRole("tab", { name: "Workout" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Log a run" })).toBeHidden();
  await expect(page.getByRole("button", { name: "Warm-up", exact: true })).toBeHidden();
  await page.getByRole("tab", { name: "Log a run" }).click();
  await expect(page.getByRole("region", { name: "Log a run" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Workout" }).getByLabel("Rep 1")).toBeHidden();
});
