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

function plan(withZones: boolean) {
  return {
    inputs,
    digest: "digest-1",
    marks: {},
    prefs: { ...athlete.prefs, today },
    months: ["2026-11-01"],
    month: "2026-11",
    month_title: "November 2026",
    calendar: [[]],
    weeks: [{ week: 1, phase: "4", status: "current", days_remaining: 11, meters: 2400, volume: "2,400 m" }],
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
      {
        date: "2026-11-12",
        shown_date: "2026-11-12",
        day_of_week: "Thursday",
        week_number: 1,
        template_id: "aer_8000_r0_x1",
        label: "8 km easy",
        reason_codes: ["extra_easy_day"],
      },
    ],
    actuals: { [today]: { template_id: "se_400_r90_x6", completed: true } },
    pace_status: "No runs yet",
    week_reviews: {
      "1": {
        shown: true,
        unknown: false,
        went_well: ["Tuesday splits were within 2%."],
        to_watch: ["Thursday splits were more than 5% off."],
      },
    },
    zone_weeks: withZones
      ? {
          "1": [
            { zone: 1, name: "Recovery", seconds: 30 },
            { zone: 2, name: "Easy / long", seconds: 600 },
            { zone: 3, name: "Tempo", seconds: 0 },
            { zone: 4, name: "Threshold", seconds: 90 },
            { zone: 5, name: "VO2max / race", seconds: 0 },
          ],
        }
      : undefined,
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

const recapReport = {
  block: {
    phase: 4,
    week_numbers: [1],
    lines: [
      "Phase 4.",
      "Week 1.",
      "1 of 2 sessions recorded.",
      "Volume 2,400 m.",
      "0 weeks marked.",
      "Strava 9,999 m.",
      "Readiness is 9.",
    ],
    numbers: { sessions_done: 1, sessions: 2, volume_m: 99999, weeks_marked: 0 },
    reason_codes: ["recap_block"],
  },
  season: {
    week_numbers: [1, 2],
    lines: [
      "Season.",
      "Weeks 1-2.",
      "3 of 10 sessions recorded.",
      "Volume 8,000 m.",
      "1 week marked.",
      "Race time 2:05.0 on 2026-11-21.",
      "A probability is not a line.",
    ],
    numbers: { sessions_done: 3, sessions: 10, volume_m: 99999, weeks_marked: 1 },
    reason_codes: ["recap_season"],
  },
  reason_codes: ["recap_block", "recap_season"],
};

async function install(
  page: Page,
  options: { zones?: boolean; tracked?: boolean; recap?: unknown; openInputs?: typeof inputs },
) {
  const recapUrls: string[] = [];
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
      return json(route, { today, inputs: options.openInputs ?? inputs, digest: "digest-1", actuals: {} });
    }
    if (path === "/seasons/current/recap") {
      recapUrls.push(`${url.pathname}${url.search}`);
      if (options.recap) return json(route, options.recap);
      return json(route, { detail: "Not mocked." }, 404);
    }
    if (path.startsWith("/plan")) return json(route, plan(options.zones === true));
    if (path === "/activities") return json(route, { rows: [{ date: today, meters: 2400 }], all: [], notice: null });
    if (path === "/injury/summary" || path === "/core/summary" || path === "/foam/summary") {
      if (!options.tracked) return json(route, { detail: "Not found." }, 404);
      const label = path.startsWith("/injury") ? "Injury prevention" : path.startsWith("/core") ? "Core" : "Foam rolling";
      const done = path.startsWith("/injury") ? 2 : path.startsWith("/core") ? 1 : 0;
      return json(route, { tracked: true, done, label });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
  return recapUrls;
}

test("the weekly recap shows distance, sessions, zones, tracked work, and the goal", async ({ page }) => {
  await install(page, { zones: true, tracked: true });
  await page.goto("/plan");
  await page.getByRole("radio", { name: "This week" }).click();
  const recap = page.locator(".rio-recap");
  await expect(recap.getByText("Sessions done")).toBeVisible();
  await expect(recap.getByText("1 of 2")).toBeVisible();
  await expect(recap.getByText("Went well")).toBeVisible();
  await expect(recap.getByText("Tuesday splits were within 2%.")).toBeVisible();
  await expect(recap.getByText("To watch")).toBeVisible();
  await expect(recap.getByText("Thursday splits were more than 5% off.")).toBeVisible();
  await expect(recap.getByText("Distance")).toBeVisible();
  await expect(recap.getByText("Time in zone")).toBeVisible();
  await expect(recap.getByText("Zone 2 Easy / long · 10m")).toBeVisible();
  await expect(recap.getByText("Injury prevention")).toBeVisible();
  await expect(recap.getByText("2 marked done")).toBeVisible();
  await expect(recap.getByText("1 marked done")).toBeVisible();
  await expect(recap.getByText("0 marked done")).toBeVisible();
  await expect(recap.getByText("2:05.0 now · 1:58.0 goal · 11 days left")).toBeVisible();
  await expect(recap.getByText(/probability|readiness/i)).toHaveCount(0);

  if (process.env.RIO_SHOTS) {
    await page.setViewportSize({ width: 1280, height: 1100 });
    await recap.scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/pr-d-recap-desktop.png` });
    await page.setViewportSize({ width: 390, height: 844 });
    await recap.evaluate((element) => element.scrollIntoView({ block: "start" }));
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/pr-d-recap-phone.png` });
  }
});

test("time in zone and extra work stay hidden when they are not tracked", async ({ page }) => {
  await install(page, { zones: false, tracked: false });
  await page.goto("/plan");
  await page.getByRole("radio", { name: "This week" }).click();
  const recap = page.locator(".rio-recap");
  await expect(recap.getByText("Distance")).toBeVisible();
  await expect(recap.getByText("Time in zone")).toHaveCount(0);
  await expect(recap.getByText("Injury prevention")).toHaveCount(0);
  await expect(recap.getByText("Core")).toHaveCount(0);
  await expect(recap.getByText("2:05.0 now · 1:58.0 goal · 11 days left")).toBeVisible();
});

test("Plan, Full season, and Past seasons show the recap read", async ({ page }) => {
  const urls = await install(page, { recap: recapReport });
  await page.goto("/plan");
  await page.getByRole("tab", { name: "Phases" }).click();
  const block = page.getByTestId("block-recap");
  await expect(block.getByText("Phase 4.")).toBeVisible();
  await expect(block.getByText("1 of 2 sessions recorded.")).toBeVisible();
  await expect(block.getByText("Volume 2,400 m.")).toBeVisible();
  await expect(block.getByText("Strava 9,999 m.")).toHaveCount(0);
  await expect(block.getByText("Readiness is 9.")).toHaveCount(0);
  await expect(page.getByText("99999")).toHaveCount(0);
  await expect(page.getByText(/probability|readiness/i)).toHaveCount(0);
  await expect.poll(() => urls.some((item) => item.includes("phase=4"))).toBe(true);

  await page.getByRole("tab", { name: "Calendar" }).click();
  await page.getByRole("radio", { name: "This week" }).click();
  const week = page.locator(".rio-recap");
  await expect(week.getByText("Sessions done")).toBeVisible();
  await expect(week.getByText("1 of 2")).toBeVisible();
  await expect(page.getByTestId("season-recap")).toHaveCount(0);

  await page.getByRole("radio", { name: "Full season" }).click();
  const season = page.getByTestId("season-recap");
  await expect(season.getByText("Season.")).toBeVisible();
  await expect(season.getByText("3 of 10 sessions recorded.")).toBeVisible();
  await expect(season.getByText("Volume 8,000 m.")).toBeVisible();
  await expect(season.getByText("Race time 2:05.0 on 2026-11-21.")).toBeVisible();
  await expect(season.getByText("A probability is not a line.")).toHaveCount(0);
  await expect(page.getByText("99999")).toHaveCount(0);
  await expect(urls.some((item) => item === "/seasons/current/recap")).toBe(true);

  await page.unroute("**/*");
  await installPast(page);
  await page.goto("/past-seasons");
  const current = page.locator(".rio-past-feature");
  await expect(current.getByTestId("season-recap")).toHaveCount(0);
  await expect(current.getByText("Season.")).toHaveCount(0);
  await expect(current.getByText("Volume 8,000 m.")).toHaveCount(0);
  await current.getByRole("button", { name: "Season recap" }).click();
  await expect(current.getByTestId("season-recap").getByText("Season.")).toBeVisible();
  await expect(current.getByText("Volume 8,000 m.")).toBeVisible();
  await expect(current.getByText("Phase 4.")).toHaveCount(0);
  await expect(current.getByText("Strava 9,999 m.")).toHaveCount(0);
  await expect(page.locator(".rio-past-item").nth(1).getByTestId("season-recap")).toHaveCount(0);
  await expect(page.getByText(/probability|readiness|score/i)).toHaveCount(0);
});

test("a plan that is not the open season leaves the recap off", async ({ page }) => {
  const urls = await install(page, {
    recap: recapReport,
    openInputs: { ...inputs, goal_date: "2027-01-01" },
  });
  await page.goto("/plan?current_time=2:05.0&start_date=2026-11-08&goal_time=1:58.0&goal_date=2026-11-21");
  await expect(page.getByRole("radio", { name: "This week" })).toBeVisible();
  await expect(page.getByTestId("block-recap")).toHaveCount(0);
  await expect(urls).toEqual([]);
});

async function installPast(page: Page) {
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
        open: [
          {
            inputs,
            current: true,
            stats: [{ label: "Goal time", value: "1:58.0" }],
          },
        ],
      });
    }
    if (path === "/seasons/current/recap") return json(route, recapReport);
    if (path === "/home") return json(route, { today, season: null, hello: "Ada", strava_offer: false, copy: "" });
    return json(route, {});
  });
}
