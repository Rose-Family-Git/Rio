import { expect, test, type Page, type Route } from "@playwright/test";

const today = "2026-11-10";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today,
  prefs: {
    easy_pace: "7:45",
    easy_pace_unit: "mi",
    intro_seen: true,
    date_format: "iso",
    units: "miles",
    confirm_adapt: false,
  },
};

const coach = {
  id: "coach-1",
  email: "coach@example.com",
  display_name: "Coach Kim",
  role: "coach",
  kind: "local",
  today: "2026-12-05",
  prefs: { units: "miles", date_format: "iso", intro_seen: true, confirm_adapt: false },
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

function sessionRow(date: string, week: number, weekday: string, templateId: string, label: string, codes: string[]) {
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

function mine(member: boolean) {
  if (!member) {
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
    notices: [{ id: "note-1", body: "Your coach assigned an exercise." }],
    exercises: [
      { id: "ex-1", placed_on: "2026-11-10", exercise_id: "se_400_r90_x2", logged: false },
      { id: "ex-2", placed_on: "2026-11-09", exercise_id: "se_200_r60_x4", logged: false },
    ],
    reason_code: "teams_mine",
  };
}

const roster = {
  team_id: "team-1",
  strava_note: "Strava runs stay on the athlete's account.",
  reason_code: "coach_roster",
  athletes: [
    {
      athlete_id: "ada-1",
      display_name: "Ada",
      mark: "on_track",
      flags: { missed_hard: true, no_runs_7d: false },
      share: { plan: true, results: true, health: false },
    },
  ],
};

function coachDetail() {
  return {
    team_id: "team-1",
    athlete_id: "ada-1",
    display_name: "Ada",
    strava_note: roster.strava_note,
    mark: "on_track",
    flags: { missed_hard: true, no_runs_7d: false },
    share: { plan: true, results: true, health: false },
    reps: [],
    runs: [{ date: "2026-12-01", distance_m: 5000, elapsed_seconds: 1500 }],
    sessions: [
      {
        date: "2026-12-05",
        weekday: "Saturday",
        template_id: "se_400_r90_x6",
        reason_codes: ["phase_4"],
      },
    ],
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

function markPosts(posts: string[]) {
  return posts.filter((path) => /results|ignore|marks|watchless/.test(path));
}

async function install(
  page: Page,
  posts: { path: string; body: unknown }[],
  who: "athlete" | "coach" | "stranger",
) {
  const person = who === "coach" ? coach : athlete;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (method !== "GET" && method !== "HEAD") posts.push({ path, body: route.request().postDataJSON() });
    if (path === "/auth/session" || path === "/auth/me") return json(route, person);
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/home") {
      return json(route, { today: person.today, athlete: person, hello: "Hey", strava_offer: false, copy: "", season: null });
    }
    if (path === "/plan") return json(route, planBody());
    if (path === "/seasons/current" && method === "GET") {
      return json(route, { today, inputs, digest: "digest-1", marks: { "1": "on_track" }, actuals: {}, plan: { races, sessions: planBody().sessions } });
    }
    if (path === "/activities") return json(route, { rows: [], all: [], logged: [] });
    if (path === "/teams/mine" && method === "GET") {
      if (who === "coach") {
        return json(route, { teams: [{ team_id: "team-1" }], membership: null, notices: [{ id: "note-c", body: "An athlete missed a hard day." }], reason_code: "teams_mine" });
      }
      return json(route, mine(who === "athlete"));
    }
    if (path === "/teams/team-1/roster") return json(route, roster);
    if (path === "/teams/team-1/athletes/ada-1" && method === "GET") return json(route, coachDetail());
    if (path === "/teams/team-1/athletes/other-1") return json(route, { detail: "That athlete could not be loaded." }, 404);
    if (path === "/library") {
      return json(route, {
        count: 1,
        workouts: [{ id: "se_400_r90_x2", description: "400 m repeats", capacity: "Speed", family: "se", phases: [4] }],
        families: [],
      });
    }
    if (path.includes("/allowed-workouts")) {
      return json(route, { date: "2026-12-05", phase: 4, workouts: ["se_400_r90_x2"], reason_code: "workout_allowed", ontology_version: "rio/v0.3" });
    }
    if (path === "/teams/team-1/exercises" && method === "POST") {
      return json(route, { exercises: [], reason_code: "coach_exercise_placed" });
    }
    if (path.endsWith("/session") && method === "POST") {
      return json(route, { date: "2026-12-05", template_id: "se_400_r90_x2", locked: true, reason_code: "coach_session_locked" });
    }
    if (path === "/teams/mine/events/prop-1/accept" && method === "POST") {
      return json(route, { id: "prop-1", status: "accepted", reason_code: "coach_main_race_accepted" });
    }
    if (path === "/teams/mine/events/prop-1/decline" && method === "POST") {
      return json(route, { id: "prop-1", status: "declined", reason_code: "coach_main_race_declined" });
    }
    if (path === "/teams/mine/exercises/ex-1/complete" && method === "POST") {
      return json(route, { id: "log-1", assignment_id: "ex-1", reason_code: "coach_exercise_logged" });
    }
    if (path === "/teams/join" && method === "POST") {
      const body = route.request().postDataJSON() as { adult?: boolean };
      if (body.adult !== true) return json(route, { detail: "Confirm you are 18 or older.", reason_code: "team_adult_required" }, 422);
      return json(route, { team_id: "team-1", status: "active", share: { plan: true, results: true, health: false }, reason_code: "team_member_joined" });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

async function flagOff(page: Page) {
  const root = await page.request.get("/teams");
  return root.status() === 404;
}

test("with the public teams flag off, coach paths are missing", async ({ page }) => {
  test.skip(!(await flagOff(page)), "public teams flag is on");
  const teams = await page.goto("/teams");
  expect(teams?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Your team" })).toHaveCount(0);
  const home = await page.goto("/team");
  expect(home?.status()).toBe(404);
  await expect(page.getByTestId("team-roster")).toHaveCount(0);
});

test("a coach sees their athlete, places an exercise, and locks a menu workout", async ({ page }) => {
  test.skip(await flagOff(page), "public teams flag is off");
  const posts: { path: string; body: unknown }[] = [];
  await install(page, posts, "coach");
  await page.goto("/team");
  await expect(page.getByRole("heading", { name: "Team", exact: true })).toBeVisible();
  await expect(page.getByTestId("team-strava-note")).toHaveCount(0);
  await expect(page.getByText("Strava")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Ada/ })).toBeVisible();
  await expect(page.getByText("Missed a hard day").first()).toBeVisible();
  await expect(page.getByText("An athlete missed a hard day.")).toBeVisible();
  await expect(page.getByTestId("team-health")).toContainText("Heart rate is off.");
  await expect(page.getByText("act-strava")).toHaveCount(0);

  await page.getByRole("button", { name: "Assign exercise" }).click();
  await expect(page.getByText("Place an exercise from the frozen menu.")).toBeVisible();
  await expect(page.getByTestId("assign-exercises")).toContainText("Ada");
  await page.getByRole("button", { name: "Assign", exact: true }).click();
  await expect(page.getByTestId("team-write-note")).toHaveText("Placed an exercise.");
  const exercise = posts.find((item) => item.path === "/teams/team-1/exercises");
  expect(exercise?.body).toEqual({ placed_on: "2026-12-05", exercise_id: "se_400_r90_x2", athlete_id: "ada-1" });

  await page.getByRole("button", { name: "Pick workout" }).click();
  await expect(page.getByText("Rio sets the pace.")).toBeVisible();
  await expect(page.getByRole("radio", { name: "2 × 400 m" })).toBeVisible();
  await page.getByTestId("lock-session").click();
  await expect(page.getByTestId("team-write-note")).toHaveText("Locked a session.");
  const locked = posts.find((item) => item.path.endsWith("/session"));
  expect(locked?.body).toEqual({ template_id: "se_400_r90_x2" });
  expect(markPosts(posts.map((item) => item.path))).toEqual([]);

  const text = await page.locator("body").innerText();
  expect(text).not.toMatch(/\bscore\b/i);
  expect(text).not.toMatch(/\bprobability\b/i);
  expect(text).not.toMatch(/\breadiness\b/i);
});

test("an athlete uses Your team and does not get the coach home", async ({ page }) => {
  test.skip(await flagOff(page), "public teams flag is off");
  const posts: { path: string; body: unknown }[] = [];
  await install(page, posts, "athlete");
  await page.goto("/team");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByTestId("team-roster")).toHaveCount(0);

  await page.goto("/teams");
  await expect(page.getByRole("heading", { name: "Your team" })).toBeVisible();
  await expect(page.getByText("Coach: Coach Kim")).toBeVisible();
  await expect(page.getByText("Your coach assigned an exercise.")).toBeVisible();
  await expect(page.getByLabel("Heart rate")).not.toBeChecked();
  await expect(page.getByLabel("Injuries")).not.toBeChecked();
  await expect(page.getByLabel("Recovery routines")).not.toBeChecked();
  await expect(page.getByText("Main race Club Final on 2026-12-05.")).toBeVisible();
  await page.getByRole("button", { name: "Accept" }).click();
  await expect(page.getByText("You accepted the main-race change.")).toBeVisible();
  expect(posts.map((item) => item.path)).toContain("/teams/mine/events/prop-1/accept");
  expect(markPosts(posts.map((item) => item.path))).toEqual([]);
});

test("an athlete with no team sees join, and health starts off", async ({ page }) => {
  test.skip(await flagOff(page), "public teams flag is off");
  const posts: { path: string; body: unknown }[] = [];
  await install(page, posts, "stranger");
  await page.goto("/teams");
  await expect(page.getByRole("heading", { name: "Your team" })).toBeVisible();
  await expect(page.getByTestId("team-roster")).toHaveCount(0);
  await expect(page.getByLabel("Heart rate")).not.toBeChecked();
  await expect(page.getByRole("button", { name: "Join team" })).toBeDisabled();
  await page.getByLabel("I am 18 or older").check();
  await page.locator("#team-code").fill("JOIN2345");
  await page.getByRole("button", { name: "Join team" }).click();
  await expect.poll(() => posts.length).toBeGreaterThan(0);
  expect(posts[0]?.body).toMatchObject({
    code: "JOIN2345",
    adult: true,
    share: { plan: true, results: true, health: false },
  });
});

test("plan labels, the exercise tick, and Keep do not post a mark", async ({ page }) => {
  const posts: { path: string; body: unknown }[] = [];
  await install(page, posts, "athlete");
  await page.goto("/plan");
  await expect(page.getByRole("region", { name: "Main race proposal" })).toBeVisible();
  await expect(page.getByTestId("coach-share")).toHaveText("Shared with Coach Kim: plan, results.");
  await page.getByRole("radio", { name: "This week" }).click();
  await expect(page.getByTestId("coach-set-by")).toHaveText("Set by Coach Kim");
  await expect(page.getByTestId("coach-race-added")).toHaveText("Race day · added by Coach Kim");
  await expect(page.getByRole("region", { name: "From Coach Kim" })).toBeVisible();
  await expect(page.getByText("Not done")).toBeVisible();
  await expect(page.locator(".rio-week-mark .rio-week-meta")).toHaveText("On track");

  const box = page.getByRole("checkbox", { name: "2 × 400 m" });
  await box.check();
  await expect(box).toBeChecked();
  expect(posts.filter((item) => item.path.includes("/complete")).map((item) => item.path)).toEqual([
    "/teams/mine/exercises/ex-1/complete",
  ]);
  expect(markPosts(posts.map((item) => item.path))).toEqual([]);
  await expect(page.locator(".rio-week-mark .rio-week-meta")).toHaveText("On track");

  await page.getByRole("button", { name: "Keep" }).click();
  await expect(page.getByText("This plan's goal race stays.")).toBeVisible();
  expect(posts.map((item) => item.path)).toContain("/teams/mine/events/prop-1/decline");

  await page.getByLabel("Week", { exact: true }).selectOption("2");
  await expect(page.getByTestId("goal-race")).toHaveText("Goal race · 800 m race");
  const text = await page.locator("body").innerText();
  expect(text).not.toMatch(/\bscore\b/i);
  expect(text).not.toMatch(/\bprobability\b/i);
  expect(text).not.toMatch(/\breadiness\b/i);
});
