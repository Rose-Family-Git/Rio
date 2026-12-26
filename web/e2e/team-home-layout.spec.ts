import { expect, test, type Page, type Route } from "@playwright/test";

const coach = {
  id: "coach-1",
  email: "coach@example.com",
  display_name: "Coach",
  role: "coach",
  kind: "local",
  today: "2026-12-05",
  prefs: { units: "miles", date_format: "iso" },
};

const athlete = {
  ...coach,
  id: "athlete-1",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
};

const roster = {
  team_id: "team-1",
  strava_note: "Strava runs stay on the athlete's account.",
  reason_code: "coach_roster",
  athletes: [
    {
      athlete_id: "ada-1",
      display_name: "Ada",
      mark: "not_hitting",
      flags: { missed_hard: true, no_runs_7d: false },
      share: { plan: true, results: true, health: false },
    },
    {
      athlete_id: "bo-1",
      display_name: "Bo",
      mark: "on_track",
      flags: { missed_hard: false, no_runs_7d: false },
      share: { plan: true, results: true, health: true },
    },
  ],
};

function detail(id: string) {
  if (id === "bo-1") {
    return {
      team_id: "team-1",
      athlete_id: "bo-1",
      display_name: "Bo",
      strava_note: roster.strava_note,
      mark: "on_track",
      flags: { missed_hard: false, no_runs_7d: false },
      share: { plan: true, results: true, health: true },
      reps: [],
      runs: [],
      health: {
        heart_rate: { resting_hr: null, max_hr: null, no_monitor: true, zones: [] },
        injury_areas: [],
        injury_completions: [],
        sore_spots: [],
      },
    };
  }
  return {
    team_id: "team-1",
    athlete_id: "ada-1",
    display_name: "Ada",
    strava_note: roster.strava_note,
    mark: "not_hitting",
    flags: { missed_hard: true, no_runs_7d: false },
    share: { plan: true, results: true, health: false },
    reps: [
      {
        date: "2026-12-02",
        template_id: "se_400_r90_x2",
        numbers: [65.1, 66],
        kind: "pace",
        mark: "not_hitting",
        target: 64,
        actual: 65.55,
      },
    ],
    runs: [
      { date: "2026-11-28", distance_m: 5000, elapsed_seconds: 1500 },
      { date: "2026-12-01", distance_m: 8000, elapsed_seconds: 2400 },
    ],
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

async function stubCoach(page: Page, who: typeof coach = coach) {
  await page.route("**/auth/session", (route) => json(route, who));
  await page.route("**/auth/me", (route) => json(route, who));
  await page.route("**/seasons/current", (route) =>
    json(route, {
      today: "2026-12-05",
      inputs: { current_time: "2:10", start_date: "2026-11-01", goal_time: "2:05", goal_date: "2027-02-01" },
      plan: { sessions: [] },
    }),
  );
  await page.route("**/teams/mine", (route) => json(route, { teams: [{ team_id: "team-1" }], membership: null, reason_code: "teams_mine" }));
  await page.route("**/teams/team-1/roster", (route) => json(route, roster));
  await page.route("**/teams/team-1/athletes/*", (route) => {
    const id = route.request().url().split("/").pop() || "";
    return json(route, detail(id));
  });
  await page.route("**/teams/team-1/invites", (route) =>
    json(route, { team_id: "team-1", code: "JOIN2345", expires_at: "2026-12-19T15:04:00Z", reason_code: "team_invite_issued" }),
  );
}

test("layout C shows the roster, rep table, this week's runs, and health off", async ({ page }) => {
  await stubCoach(page);
  await page.goto("/team");
  await expect(page.getByRole("heading", { name: "Team", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Team" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByTestId("team-strava-note")).toHaveCount(0);
  await expect(page.getByText("Strava")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Ada/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /Bo/ })).toBeVisible();
  const roster = page.getByTestId("team-roster");
  const detail = page.getByTestId("team-athlete");
  const rosterBox = await roster.boundingBox();
  const detailBox = await detail.boundingBox();
  expect(rosterBox && detailBox && rosterBox.x < detailBox.x).toBeTruthy();

  await expect(page.getByRole("columnheader", { name: "Rep" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Target" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Actual" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Rest" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "1:05.1" })).toBeVisible();
  const tables = page.locator('[data-testid="team-reps"] table');
  await expect(tables.first()).toBeVisible();
  const named = await tables.evaluateAll((nodes) =>
    nodes.every((node) => Boolean(node.querySelector("caption") || node.getAttribute("aria-labelledby"))),
  );
  expect(named).toBeTruthy();
  await expect(page.getByRole("heading", { name: "Runs this week" })).toBeVisible();
  await expect(page.getByText("No runs this week.")).toHaveCount(0);
  await expect(page.getByRole("cell", { name: "2026-12-01" })).toBeVisible();
  await expect(page.getByText("2026-11-28")).toHaveCount(0);
  await expect(page.getByTestId("team-health")).toContainText("Heart rate is off.");
  await expect(page.getByTestId("team-health")).toContainText("Injuries are off.");
  await expect(page.getByTestId("team-health")).toContainText("Recovery routines are off.");

  const text = await page.locator("body").innerText();
  expect(text).not.toMatch(/\bscore\b/i);
  expect(text).not.toMatch(/\bprobability\b/i);
  expect(text).not.toMatch(/\breadiness\b/i);

  await page.getByRole("button", { name: /Bo/ }).click();
  await expect(page.getByRole("heading", { name: "Bo" })).toBeVisible();
  await expect(page.getByText("No heart-rate monitor.")).toBeVisible();
  await expect(page.getByText("Heart rate is off.")).toHaveCount(0);

  await page.getByRole("button", { name: "Invite" }).click();
  await expect(page.getByTestId("invite-dialog")).toBeVisible();
  await page.getByRole("button", { name: "Create invite code" }).click();
  await expect(page.getByTestId("invite-code")).toHaveText("JOIN2345");
  await page.getByRole("button", { name: "Close" }).click();
  await expect(page.getByTestId("invite-dialog")).toHaveCount(0);
});

test("an athlete does not get the coach home", async ({ page }) => {
  await stubCoach(page, athlete);
  await page.goto("/team");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByTestId("team-roster")).toHaveCount(0);
});

test("a workout that is not on the allowed list cannot be saved", async ({ page }) => {
  await stubCoach(page);
  await page.route("**/teams/team-1/athletes/ada-1", (route) =>
    json(route, {
      ...detail("ada-1"),
      share: { plan: true, results: true, health: false },
      sessions: [
        {
          date: "2026-12-05",
          weekday: "Saturday",
          template_id: "se_400_r90_x6",
          reason_codes: ["phase_4"],
        },
      ],
    }),
  );
  await page.route("**/allowed-workouts", (route) =>
    json(route, {
      date: "2026-12-05",
      phase: 4,
      workouts: ["se_400_r90_x2", "se_400_r90_x4"],
      reason_code: "workout_allowed",
      ontology_version: "rio/v0.3",
    }),
  );
  const posted: string[] = [];
  await page.route("**/days/*/session", async (route) => {
    const body = route.request().postDataJSON() as { template_id?: string };
    posted.push(String(body?.template_id || ""));
    return json(
      route,
      { detail: "That workout is not on the list for that day.", reason_code: "workout_not_allowed" },
      422,
    );
  });

  await page.goto("/team");
  await page.getByRole("button", { name: "Pick workout" }).click();
  await expect(page.getByTestId("pick-workout")).toBeVisible();
  await expect(page.getByText("Rio sets the pace.")).toBeVisible();
  await expect(page.getByRole("radio", { name: "2 × 400 m" })).toBeVisible();
  await expect(page.getByRole("radio", { name: "4 × 400 m" })).toBeVisible();
  await expect(page.getByRole("radio", { name: "6 × 400 m" })).toHaveCount(0);
  await page.getByTestId("lock-session").click();
  await expect(page.getByText("That workout is not on the list for that day.")).toBeVisible();
  await expect(page.getByText("Locked a session.")).toHaveCount(0);
  await expect(page.getByTestId("pick-workout")).toBeVisible();
  expect(posted).toEqual(["se_400_r90_x2"]);
  const text = await page.locator("body").innerText();
  expect(text).not.toMatch(/\bscore\b/i);
  expect(text).not.toMatch(/\bprobability\b/i);
  expect(text).not.toMatch(/\breadiness\b/i);
});

test("coach dialogs place an exercise and a main race, and team-wide omits the athlete", async ({ page }) => {
  await stubCoach(page);
  const library = {
    count: 1,
    workouts: [{ id: "se_400_r90_x2", description: "400 m repeats", capacity: "Speed", family: "se", phases: [4] }],
    families: [],
  };
  await page.route("**/library", (route) => json(route, library));
  await page.route("**/library?*", (route) => json(route, library));
  const exercises: { placed_on?: string; exercise_id?: string; athlete_id?: string }[] = [];
  await page.route("**/teams/team-1/exercises", async (route) => {
    exercises.push(route.request().postDataJSON());
    return json(route, { exercises: [], reason_code: "coach_exercise_placed" });
  });
  const events: { athlete_id?: string; kind?: string; name?: string; main?: boolean; event_on?: string }[] = [];
  await page.route("**/teams/team-1/events", async (route) => {
    events.push(route.request().postDataJSON());
    return json(route, { event: { id: "ev-1", status: "pending" }, reason_code: "coach_main_race_proposed" });
  });

  await page.goto("/team");
  await page.getByRole("button", { name: "Assign exercise" }).click();
  await expect(page.getByText("Place an exercise from the frozen menu.")).toBeVisible();
  await expect(page.getByText("The athlete logs that exercise.")).toBeVisible();
  await expect(page.getByTestId("assign-exercises")).toContainText("Ada");
  await page.getByRole("button", { name: "Assign", exact: true }).click();
  await expect(page.getByTestId("team-write-note")).toHaveText("Placed an exercise.");
  expect(exercises[0]).toEqual({ placed_on: "2026-12-05", exercise_id: "se_400_r90_x2", athlete_id: "ada-1" });

  await page.getByRole("button", { name: "Add event" }).click();
  await expect(page.getByText("A main race stays pending until the athlete accepts.")).toBeVisible();
  await expect(page.getByText("A smaller race or a calendar event is stored immediately.")).toBeVisible();
  await page.getByLabel("Name").fill("Club 800");
  await page.getByRole("radio", { name: "Race" }).check();
  await page.getByRole("checkbox", { name: "Main race" }).check();
  await page.getByRole("button", { name: "Place" }).click();
  await expect(page.getByTestId("team-write-note")).toHaveText("Proposed a main-race change.");
  expect(events[0]).toEqual({
    athlete_id: "ada-1",
    event_on: "2026-12-05",
    kind: "race",
    name: "Club 800",
    main: true,
  });

  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByLabel("Team name")).toHaveValue("Team");
  await expect(page.getByText("A new code replaces the last one.")).toBeVisible();
  await page.getByRole("button", { name: "Create invite code" }).click();
  await expect(page.getByTestId("invite-dialog")).toBeVisible();
  await page.getByRole("button", { name: "Close" }).click();

  await page.getByRole("button", { name: "Settings" }).click();
  await page.getByRole("button", { name: "Assign for the team" }).click();
  await expect(page.getByTestId("assign-exercises")).toContainText("Everyone on the team");
  await page.getByRole("button", { name: "Assign", exact: true }).click();
  await expect(page.getByTestId("team-write-note")).toHaveText("Placed an exercise.");
  expect(exercises[1]).toEqual({ placed_on: "2026-12-05", exercise_id: "se_400_r90_x2" });
  expect(exercises[1]?.athlete_id).toBeUndefined();
});

test("unlock restores rio's session", async ({ page }) => {
  await stubCoach(page);
  await page.route("**/teams/team-1/athletes/ada-1", (route) =>
    json(route, {
      ...detail("ada-1"),
      share: { plan: true, results: true, health: false },
      sessions: [
        {
          date: "2026-12-05",
          weekday: "Saturday",
          template_id: "se_400_r90_x2",
          reason_codes: ["phase_4", "coach_session_locked"],
        },
      ],
    }),
  );
  await page.route("**/allowed-workouts", (route) =>
    json(route, {
      date: "2026-12-05",
      phase: 4,
      workouts: ["se_400_r90_x2"],
      reason_code: "workout_allowed",
    }),
  );
  let deleted = false;
  await page.route("**/days/*/session", async (route) => {
    if (route.request().method() === "DELETE") deleted = true;
    return json(route, {
      date: "2026-12-05",
      template_id: "se_400_r90_x2",
      locked: false,
      reason_code: "coach_session_unlocked",
    });
  });
  await page.goto("/team");
  await page.getByRole("button", { name: "Pick workout" }).click();
  await page.getByRole("button", { name: "Restore rio's session" }).click();
  await expect(page.getByTestId("team-write-note")).toHaveText("Restored rio's session.");
  expect(deleted).toBe(true);
});

test("a stalled athlete detail ends on Couldn't load with Try again", async ({ page }) => {
  await stubCoach(page);
  await page.route("**/teams/team-1/athletes/*", async () => {
    await new Promise(() => undefined);
  });
  await page.goto("/team");
  await expect(page.getByTestId("team-reps").getByText("Loading")).toBeVisible();
  await expect(page.getByTestId("team-reps").getByText("Couldn't load")).toBeVisible({ timeout: 12_000 });
  await expect(page.getByTestId("team-runs").getByText("Couldn't load")).toBeVisible();
  await expect(page.getByTestId("team-health").getByText("Couldn't load")).toBeVisible();
  await expect(page.getByTestId("team-reps").getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.getByTestId("team-reps").getByText("Loading")).toHaveCount(0);
});

test("the roster stacks under the athlete on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await stubCoach(page);
  await page.goto("/team");
  const roster = await page.getByTestId("team-roster").boundingBox();
  const detail = await page.getByTestId("team-athlete").boundingBox();
  expect(roster && detail && roster.y < detail.y).toBeTruthy();
  expect(roster && detail && Math.abs(roster.x - detail.x) < 8).toBeTruthy();
});
