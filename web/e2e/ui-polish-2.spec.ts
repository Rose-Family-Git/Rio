import { expect, test, type Page, type Route } from "@playwright/test";

const today = "2026-11-10";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today,
  next_session: today,
  prefs: { timezone: "America/Los_Angeles", intro_seen: true, compact: false, units: "miles", date_format: "iso" },
};

const inputs = {
  current_time: "2:05.0",
  start_date: "2026-11-08",
  goal_time: "1:58.0",
  goal_date: "2026-11-21",
};

const quality = {
  date: today,
  day_of_week: "Tuesday",
  template_id: "se_400_r90_x6",
  reason_codes: ["phase_4"],
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

function planBody() {
  return {
    inputs,
    digest: "digest-1",
    marks: {},
    prefs: { ...athlete.prefs, today },
    months: ["2026-11-01"],
    month: "2026-11",
    month_title: "November 2026",
    calendar: [[]],
    weeks: [
      { week: 1, phase: "4", status: "done", days_remaining: 11, meters: 2400, volume: "2,400 m" },
      { week: 2, phase: "4", status: "current", days_remaining: 4, meters: 0, volume: "0 m" },
    ],
    sessions: [
      {
        date: today,
        shown_date: today,
        day_of_week: "Tuesday",
        week_number: 1,
        template_id: "se_400_r90_x6",
        label: "6 × 400 m",
        reason_codes: ["phase_4"],
      },
    ],
    actuals: {},
    pace_status: "No runs yet",
  };
}

const recapReport = {
  block: { phase: 4, week_numbers: [1], lines: ["Phase 4."], entries: [] },
  season: {
    week_numbers: [1, 2],
    lines: ["Season.", "Weeks 1-2.", "3 of 10 sessions recorded.", "Volume 8,000 m."],
    entries: [
      {
        week: 1,
        recap: { completed: "3 of 5 sessions", marks: "On track", volume: "2,400 m", next: "Next week stays as written." },
        review: { unknown: false, went_well: ["Tuesday splits were within 2%."], to_watch: [] },
      },
      {
        week: 2,
        recap: { completed: "0 of 4 sessions", marks: "", volume: "", next: "This is the last week." },
        review: { unknown: false, went_well: [], to_watch: [] },
      },
    ],
  },
};

async function installPlan(page: Page, recap: unknown = recapReport) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me") return json(route, athlete);
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/seasons/current") {
      return json(route, { today, inputs, digest: "digest-1", actuals: {}, plan: { sessions: planBody().sessions } });
    }
    if (path === "/seasons/current/recap") return json(route, recap);
    if (path.startsWith("/plan")) return json(route, planBody());
    if (path === "/activities") return json(route, { rows: [], all: [], notice: null });
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("UI2-01 Weeks tab shows compact rows with only the current week open", async ({ page }) => {
  await installPlan(page);
  await page.goto("/plan");
  await page.getByRole("tab", { name: "Weeks" }).click();
  const current = page.locator('.rio-week-compact[data-week="2"]');
  const done = page.locator('.rio-week-compact[data-week="1"]');
  await expect(current.getByRole("button")).toHaveAttribute("aria-expanded", "true");
  await expect(done.getByRole("button")).toHaveAttribute("aria-expanded", "false");
  await expect(current.getByText("Now")).toBeVisible();
  await expect(done.getByText("3 of 5 sessions")).toBeVisible();
  await expect(page.getByText("On track")).toHaveCount(0);
  await done.getByRole("button").click();
  await expect(done.getByRole("button")).toHaveAttribute("aria-expanded", "true");
  await expect(done.getByText("On track")).toBeVisible();
  await expect(done.getByText("Completed")).toBeVisible();
  await expect(current.getByRole("button")).toHaveAttribute("aria-expanded", "true");
});

test("UI2-04 past seasons keeps the recap closed until Season recap is opened", async ({ page }) => {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me") return json(route, athlete);
    if (path === "/seasons/past") {
      return json(route, {
        today,
        seasons: [
          {
            inputs: { ...inputs, start_date: "2020-01-06", goal_date: "2020-04-06" },
            current: false,
            stats: [{ label: "Goal time", value: "1:58.0" }],
          },
        ],
        open: [{ inputs, current: true, stats: [{ label: "Goal time", value: "1:58.0" }] }],
      });
    }
    if (path === "/seasons/current/recap") {
      await new Promise((resolve) => setTimeout(resolve, 1500));
      return json(route, recapReport);
    }
    if (path === "/home") return json(route, { today, season: null, hello: "Ada", strava_offer: false, copy: "" });
    return json(route, {});
  });
  await page.goto("/past-seasons");
  const current = page.locator(".rio-past-feature");
  await expect(current.getByRole("button", { name: "Season recap" })).toBeVisible();
  await expect(current.getByTestId("season-recap")).toHaveCount(0);
  await page.waitForTimeout(2000);
  await expect(current.getByTestId("season-recap")).toHaveCount(0);
  await current.getByRole("button", { name: "Season recap" }).click();
  await expect(current.getByTestId("season-recap").getByText("Season.")).toBeVisible();
  await expect(page.locator(".rio-past-item").nth(1).getByTestId("season-recap")).toHaveCount(0);
});

test("UI2-05 session detail rows link to the matching page without toggling", async ({ page }) => {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me") return json(route, athlete);
    if (path === "/seasons/current") {
      return json(route, {
        today,
        inputs,
        plan: { sessions: [quality] },
      });
    }
    if (path === `/sessions/${today}`) {
      return json(route, {
        date: today,
        session: { ...quality, week_number: 1 },
        actual: null,
        quality: true,
        note: null,
        viewed: true,
        digest: "digest-1",
        label: "6 × 400 m",
        structure: "6 × 400 m, 90 s rest",
        target: "Hit the session.",
        reasons: ["Hard day"],
        shown_date: today,
        prescription: { line: "6 × 400 m", tolerance: "", block: "", average: "" },
        logging: "times",
        confirm_adapt: false,
        show_id: false,
        boxes: 0,
        seed: [],
        summary: "",
        match: null,
        heart_rate: "",
        prep: [
          { title: "Pre-warm-up", lines: ["1 × 800 m easy"] },
          { title: "Warm-up", lines: ["4 × 100 m strides"] },
          { title: "Cool-down", lines: ["Easy jog"] },
          { title: "Core", lines: ["Plank"] },
        ],
      });
    }
    if (path === "/core") return json(route, { today, completions: [] });
    if (path === "/foam") return json(route, { today, completions: [] });
    if (path === "/injury") return json(route, { today, areas: [], completions: [] });
    return json(route, { detail: "Not mocked." }, 404);
  });

  await page.goto(`/session?date=${today}`);
  await page.getByRole("tab", { name: "Warm-up & details" }).click();
  const rows: { title: string; href: string; name: string }[] = [
    { title: "Pre-warm-up", href: "/stretch", name: "Open Stretching page" },
    { title: "Warm-up", href: "/stretch", name: "Open Stretching page" },
    { title: "Cool-down", href: "/stretch", name: "Open Stretching page" },
    { title: "Core", href: "/core", name: "Open Core page" },
    { title: "Foam rolling", href: "/foam", name: "Open Foam rolling page" },
    { title: "Stretching", href: "/stretch", name: "Open Stretching page" },
    { title: "Injury prevention", href: "/recovery", name: "Open Recovery page" },
  ];
  for (const row of rows) {
    const toggle = page.getByRole("button", { name: row.title, exact: true });
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    const link = page.getByRole("link", { name: row.name }).first();
    await expect(link).toHaveAttribute("href", row.href);
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
  }
  await page.getByRole("link", { name: "Open Core page" }).click();
  await expect(page).toHaveURL(/\/core$/);
});
