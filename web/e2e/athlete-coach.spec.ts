import { expect, test, type Page, type Route } from "@playwright/test";

const today = "2026-11-10";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today,
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, date_format: "iso", units: "miles", confirm_adapt: false },
};

const inputs = {
  current_time: "2:05.0",
  start_date: "2026-11-08",
  goal_time: "1:58.0",
  goal_date: "2026-11-21",
};

const races = [
  { id: "r-athlete", date: "2026-11-11", meters: 400, name: "Club 400" },
  { id: "r-coach", date: "2026-11-12", meters: 200, name: "Dual 200", coach_event_id: "evt-1" },
];

function sessionRow(
  date: string,
  week: number,
  weekday: string,
  templateId: string,
  label: string,
  codes: string[],
) {
  return {
    date,
    shown_date: date,
    day_of_week: weekday,
    week_number: week,
    template_id: templateId,
    label,
    target: "Hit the session.",
    reason_codes: codes,
    purpose: "build",
  };
}

function planBody() {
  return {
    inputs,
    digest: "digest-1",
    marks: { "1": "on_track" },
    prefs: { ...athlete.prefs, today },
    months: ["2026-11-01"],
    month: "2026-11",
    month_title: "November 2026",
    calendar: [[
      { date: "2026-11-10", in_month: true, day: 10, label: "Speed", template_id: "se_400_r90_x6", today: true },
      { date: "2026-11-11", in_month: true, day: 11, label: "Race", template_id: "rr_400_r0_x1", today: false },
      { date: "2026-11-12", in_month: true, day: 12, label: "Race", template_id: "rr_200_r0_x1", today: false },
      { date: "2026-11-21", in_month: true, day: 21, label: "Race", template_id: "rr_800_r0_x1", today: false },
    ]],
    weeks: [
      { week: 1, phase: "4", status: "current", days_remaining: 11, meters: 2400, volume: "2,400 m" },
      { week: 2, phase: "8", status: "upcoming", days_remaining: 4, meters: 800, volume: "800 m" },
    ],
    sessions: [
      sessionRow("2026-11-10", 1, "Tuesday", "se_400_r90_x6", "6 × 400 m", ["phase_4", "coach_session_locked"]),
      sessionRow("2026-11-11", 1, "Wednesday", "rr_400_r0_x1", "400 m race", ["phase_4", "smaller_race"]),
      sessionRow("2026-11-12", 1, "Thursday", "rr_200_r0_x1", "200 m race", ["phase_4", "smaller_race"]),
      sessionRow("2026-11-13", 1, "Friday", "aer_8000_r0_x1", "Easy 8 km", ["phase_4"]),
      sessionRow("2026-11-21", 2, "Saturday", "rr_800_r0_x1", "800 m race", ["phase_8"]),
    ],
    actuals: {},
    pace_status: "No runs yet",
  };
}

function mine(withCoach: boolean) {
  if (!withCoach) {
    return { teams: [], membership: null, proposals: [], changes: [], notices: [], reason_code: "teams_mine" };
  }
  return {
    teams: [],
    membership: {
      team_id: "team-1",
      coach_id: "coach-1",
      coach_name: "Coach Kim",
      status: "active",
      share: { plan: true, results: true, health: false },
    },
    proposals: [
      {
        id: "prop-1",
        kind: "main_race",
        status: "pending",
        summary: "Main race Club Final on 2026-12-05.",
        reason_code: "coach_main_race_proposed",
      },
    ],
    changes: [],
    notices: [],
    exercises: [
      { id: "ex-1", placed_on: "2026-11-10", exercise_id: "se_400_r90_x2", logged: false },
      { id: "ex-2", placed_on: "2026-11-09", exercise_id: "se_200_r60_x4", logged: false },
    ],
    reason_code: "teams_mine",
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, posts: string[], withCoach: boolean) {
  let signed = false;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (method === "POST") posts.push(path);
    if (path === "/auth/me") {
      if (!signed) return json(route, { detail: "Sign in again." }, 401);
      return json(route, { ...athlete, prefs: { ...athlete.prefs, today } });
    }
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
    }
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/home") return json(route, { today, athlete, hello: "Hey Ada", strava_offer: false, copy: "", season: null });
    if (path === "/seasons/current" && method === "GET") {
      return json(route, { today, inputs, digest: "digest-1", marks: { "1": "on_track" }, actuals: {}, plan: { races, sessions: planBody().sessions } });
    }
    if (path === "/plan") return json(route, planBody());
    if (path === "/activities") return json(route, { rows: [], all: [], logged: [] });
    if (path === "/teams/mine" && method === "GET") return json(route, mine(withCoach));
    if (path === "/teams/mine/events/prop-1/accept" && method === "POST") {
      return json(route, { id: "prop-1", status: "accepted", reason_code: "coach_main_race_accepted" });
    }
    if (path === "/teams/mine/events/prop-1/decline" && method === "POST") {
      return json(route, { id: "prop-1", status: "declined", reason_code: "coach_main_race_declined" });
    }
    if (path === "/teams/mine/exercises/ex-1/complete" && method === "POST") {
      return json(route, { id: "log-1", assignment_id: "ex-1", reason_code: "coach_exercise_logged" });
    }
    if (path.startsWith("/sessions/")) {
      const date = path.slice("/sessions/".length);
      const row = planBody().sessions.find((item) => item.date === date);
      return json(route, {
        date,
        session: {
          date,
          day_of_week: row?.day_of_week || "Tuesday",
          template_id: row?.template_id || "se_400_r90_x6",
          week_number: row?.week_number || 1,
          reason_codes: row?.reason_codes || [],
        },
        actual: null,
        quality: (row?.template_id || "").startsWith("se_"),
        note: null,
        viewed: false,
        digest: "digest-1",
        label: row?.label || "Session",
        purpose: "build",
        why_today: { line: "Today is the session on the plan.", reason_code: "why_family_speed_endurance", family: "speed_endurance" },
        pace_why: { line: "The pace rule is today's race time, and the input is 1:58.0.", reason_code: "pace_progress_today_800", rule: "today's race time", input: "1:58.0" },
        structure: row?.label || "",
        target: "Hit the session.",
        reasons: [],
        shown_date: date,
        prescription: { line: "6 × 400 m @ 71.2 s, 90 s rest", tolerance: "", block: "" },
        logging: "times",
        confirm_adapt: false,
        show_id: false,
        boxes: 0,
        targets: [],
        seed: [],
        summary: "",
        match: null,
        heart_rate: "",
        rest: false,
      });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

async function signIn(page: Page) {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill("ada@example.com");
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
}

function markPosts(posts: string[]) {
  return posts.filter((path) => /results|ignore|marks|watchless/.test(path));
}

test("coach labels, race chips, and the share line use the coach who set them", async ({ page }) => {
  const posts: string[] = [];
  await install(page, posts, true);
  await signIn(page);
  await page.goto("/plan");
  await expect(page.getByRole("region", { name: "Main race proposal" })).toBeVisible();
  await expect(page.getByText("Main race Club Final on 2026-12-05.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Accept" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Keep" })).toBeVisible();
  await expect(page.getByTestId("coach-share")).toHaveText("Shared with Coach Kim: plan, results.");

  await page.getByRole("radio", { name: "This week" }).click();
  await expect(page.getByTestId("coach-set-by")).toHaveText("Set by Coach Kim");
  await expect(page.getByText("Set by Coach Kim")).toHaveCount(1);
  const chips = page.getByTestId("race-chip");
  await expect(chips).toHaveText(["Club 400", "Dual 200"]);
  await expect(page.getByTestId("coach-race-added")).toHaveText("Race day · added by Coach Kim");
  await expect(page.getByRole("region", { name: "From Coach Kim" })).toBeVisible();
  await expect(page.getByText("Not done")).toBeVisible();
  await expect(page.getByRole("checkbox", { name: "4 × 200 m" })).toBeDisabled();

  await page.getByLabel("Week", { exact: true }).selectOption("2");
  await expect(page.getByTestId("goal-race")).toHaveText("Goal race · 800 m race");
  await expect(page.getByTestId("race-chip")).toHaveText(["Goal race · 800 m race"]);
});

test("ticking an exercise logs it and leaves the week mark", async ({ page }) => {
  const posts: string[] = [];
  await install(page, posts, true);
  await signIn(page);
  await page.goto("/plan");
  await page.getByRole("radio", { name: "This week" }).click();
  await expect(page.locator(".rio-week-mark .rio-week-meta")).toHaveText("On track");
  const box = page.getByRole("checkbox", { name: "2 × 400 m" });
  await expect(box).toBeEnabled();
  await box.check();
  await expect(box).toBeChecked();
  expect(posts.filter((path) => path.includes("/complete"))).toEqual(["/teams/mine/exercises/ex-1/complete"]);
  expect(markPosts(posts)).toEqual([]);
  await expect(page.locator(".rio-week-mark .rio-week-meta")).toHaveText("On track");
  await expect(page.getByText(/\b(score|probability|readiness|grade)\b/i)).toHaveCount(0);
});

test("Keep posts the decline and Accept posts the accept", async ({ page }) => {
  const posts: string[] = [];
  await install(page, posts, true);
  await signIn(page);
  await page.goto("/plan");
  await page.getByRole("button", { name: "Keep" }).click();
  await expect(page.getByText("This plan's goal race stays.")).toBeVisible();
  expect(posts).toContain("/teams/mine/events/prop-1/decline");
  expect(markPosts(posts)).toEqual([]);

  await page.getByRole("button", { name: "Accept" }).click();
  await expect(page.getByText("You accepted the main-race change.")).toBeVisible();
  expect(posts).toContain("/teams/mine/events/prop-1/accept");
  expect(markPosts(posts)).toEqual([]);
});

test("a lock without a coach draws no coach label", async ({ page }) => {
  const posts: string[] = [];
  await install(page, posts, false);
  await signIn(page);
  await page.goto("/plan");
  await page.getByRole("radio", { name: "This week" }).click();
  await expect(page.getByTestId("coach-set-by")).toHaveCount(0);
  await expect(page.getByTestId("coach-race-added")).toHaveCount(0);
  await expect(page.getByTestId("coach-share")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "From Coach Kim" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Accept" })).toHaveCount(0);
  await expect(page.getByTestId("race-chip")).toHaveText(["Club 400", "Dual 200"]);
});

test("the session page shows the coach label and the exercise for that day", async ({ page }) => {
  const posts: string[] = [];
  await install(page, posts, true);
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  await expect(page.getByText("Quick check")).toHaveCount(0);
  await expect(page.getByTestId("coach-set-by")).toHaveText("Set by Coach Kim");
  await expect(page.getByRole("region", { name: "From Coach Kim" })).toBeVisible();
  await expect(page.getByRole("checkbox", { name: "2 × 400 m" })).toBeEnabled();
  await expect(page.getByTestId("coach-share")).toHaveText("Shared with Coach Kim: plan, results.");
  await page.getByRole("checkbox", { name: "2 × 400 m" }).check();
  await expect(page.getByRole("checkbox", { name: "2 × 400 m" })).toBeChecked();
  expect(posts.filter((path) => path.includes("/complete"))).toEqual(["/teams/mine/exercises/ex-1/complete"]);
  expect(markPosts(posts)).toEqual([]);
});
