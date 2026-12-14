import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-10",
  next_session: "2026-11-10",
  prefs: {
    easy_pace: "7:45",
    easy_pace_unit: "mi",
    intro_seen: true,
    no_watch: false,
    confirm_adapt: true,
  },
};

function sessionBody(skipped = false) {
  return {
    date: "2026-11-10",
    session: {
      date: "2026-11-10",
      day_of_week: "Tuesday",
      template_id: "se_400_r90_x6",
      week_number: 1,
      reason_codes: skipped ? ["phase_4", "missed_moved"] : ["phase_4"],
    },
    actual: skipped
      ? {
          template_id: "se_400_r90_x6",
          missed: true,
          skipped: true,
          numbers: [],
          text: "",
        }
      : null,
    quality: true,
    note: null,
    viewed: false,
    digest: "digest-1",
    label: "6 × 400 m near goal 800 pace, 90 s rest",
    purpose: "build",
    why_today: {
      line: "Today is speed endurance.",
      reason_code: "why_family_speed_endurance",
      family: "speed_endurance",
    },
    pace_why: {
      line: "The pace rule is today's race time, and the input is 1:58.0.",
      reason_code: "pace_progress_today_800",
      rule: "today's race time",
      input: "1:58.0",
    },
    structure: "6 × 400 m, 90 s rest",
    target: "Hit the session.",
    reasons: ["Phase 4"],
    shown_date: "2026-11-10",
    prescription: {
      line: "6 × 400 m @ 71.2 s, 90 s rest",
      tolerance: "68.0-74.4 s",
      block: "12:06.0",
    },
    logging: "times",
    confirm_adapt: false,
    show_id: false,
    boxes: 6,
    targets: ["71.2", "71.2", "71.2", "71.2", "71.2", "71.2"],
    seed: [null, null, null, null, null, null],
    summary: "",
    match: null,
    heart_rate: "",
    undo: false,
    rest: false,
  };
}

const home = {
  today: "2026-11-10",
  athlete,
  hello: "Hey Ada",
  strava_offer: false,
  copy: "",
  season: {
    inputs: {
      current_time: "2:02.9",
      start_date: "2026-04-19",
      goal_time: "1:55.0",
      goal_date: "2027-03-19",
    },
    digest: "abc",
    view: {
      days_remaining: 130,
      phase: "4",
      mark: null,
      focus: "Speed endurance",
    },
    phase: null,
    logging: "times",
    undo: false,
    next: {
      date: "2026-11-10",
      shown_date: "2026-11-10",
      day_of_week: "Tuesday",
      template_id: "se_400_r90_x6",
      label: "6 × 400 m near goal 800 pace, 90 s rest",
      reason_codes: ["phase_4"],
      actual: {
        template_id: "se_400_r90_x6",
        missed: true,
        skipped: true,
        numbers: [],
        text: "",
      },
      facts: {
        distance: "400 m",
        pace: "Near goal 800",
        rest: "90 s",
        reps: "6",
      },
      prescription: {
        line: "6 × 400 m @ 71.2 s, 90 s rest",
        tolerance: "68.0-74.4 s",
        block: "12:06.0",
      },
    },
    upcoming: [],
    next_days: [],
    notes: [],
  },
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

async function install(page: Page, calls: { path: string }[], skipped = false) {
  let signed = false;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me" || path === "/auth/session") {
      if (!signed && path === "/auth/me")
        return json(route, { detail: "Sign in again." }, 401);
      return json(route, { ...athlete, signed_in: true });
    }
    if (path === "/auth/google")
      return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, {
        email: athlete.email,
        display_name: athlete.display_name,
        kind: "local",
      });
    }
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/home") return json(route, home);
    if (path === "/heart-rate")
      return json(route, {
        no_monitor: true,
        resting_hr: null,
        max_hr: null,
        zones: [],
      });
    if (path === "/activities")
      return json(route, { connected: false, rows: [], all: [], logged: [] });
    if (path.startsWith("/sessions/")) return json(route, sessionBody(skipped));
    if (path === "/seasons/current") {
      return json(route, {
        today: "2026-11-10",
        inputs: {
          current_time: "2:02.9",
          start_date: "2026-04-19",
          goal_time: "1:55.0",
          goal_date: "2027-03-19",
        },
        digest: "digest-1",
        plan: { sessions: [] },
      });
    }
    if (path === "/bike") return json(route, { offer: false, swapped: false });
    if (
      path === "/seasons/current/too-hard" ||
      path === "/seasons/current/move" ||
      path === "/seasons/current/skip"
    ) {
      calls.push({ path });
      return json(route, {
        committed: true,
        reason_code: path.endsWith("too-hard")
          ? "eased_one_step"
          : path.endsWith("move")
            ? "missed_moved"
            : "session_skipped",
      });
    }
    if (path === "/seasons/current/undo") {
      calls.push({ path });
      return json(route, { committed: true, reason_code: "undo_restored" });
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

test.describe("too hard, move, skip, and undo", () => {
  test.setTimeout(60_000);

  test("session too hard, move, skip, and undo call their routes", async ({
    page,
  }) => {
    const calls: { path: string }[] = [];
    await install(page, calls);
    await signIn(page);
    await page.goto("/session?date=2026-11-10");
    await expect(page.getByRole("button", { name: "Too hard" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Move" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Skip" })).toBeVisible();
    await page.getByRole("button", { name: "Too hard" }).click();
    await expect(
      page.getByText("The next session of this kind is one step easier."),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "Undo" })).toBeVisible();
    await page.getByRole("button", { name: "Move" }).click();
    await expect(
      page.getByText("This hard day moved within the week."),
    ).toBeVisible();
    await page.getByRole("button", { name: "Skip" }).click();
    await expect(page.getByText("Skipped. No mark was saved.")).toBeVisible();
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(
      page.getByText("The plan is back to how it was."),
    ).toBeVisible();
    expect(calls.map((item) => item.path)).toEqual([
      "/seasons/current/too-hard",
      "/seasons/current/move",
      "/seasons/current/skip",
      "/seasons/current/undo",
    ]);
  });

  test("a skipped session shows the missed-session card", async ({ page }) => {
    await install(page, [], true);
    await signIn(page);
    await page.goto("/session?date=2026-11-10");
    await expect(page.getByRole("heading", { name: "Tuesday" })).toBeVisible();
    await expect(
      page.getByRole("region", { name: "Missed session" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Missed session" }),
    ).toBeVisible();
    await expect(page.getByText("Skipped. No mark was saved.")).toBeVisible();
  });

  test("home shows the missed-session card and the same actions", async ({
    page,
  }) => {
    const calls: { path: string }[] = [];
    await install(page, calls);
    await signIn(page);
    await page.goto("/home");
    await expect(
      page.getByRole("region", { name: "Missed session" }),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "Too hard" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Move" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Skip" })).toBeVisible();
    await page.getByRole("button", { name: "Skip" }).click();
    await expect
      .poll(() => calls.some((item) => item.path === "/seasons/current/skip"))
      .toBe(true);
  });
});
