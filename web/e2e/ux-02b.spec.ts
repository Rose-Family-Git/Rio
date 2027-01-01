import { expect, test, type Page, type Route } from "@playwright/test";

const today = "2026-11-10";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today,
  prefs: { timezone: "America/Los_Angeles", intro_seen: true, compact: false, units: "miles", date_format: "iso" },
};

const inputs = {
  current_time: "2:05.0",
  start_date: "2026-11-08",
  goal_time: "1:58.0",
  goal_date: "2027-07-08",
};

const weeks = ["1", "2", "3", "4", "5", "6", "7", "8"].map((phase, index) => ({
  week: index + 1,
  phase,
  status: phase === "4" ? "current" : Number(phase) < 4 ? "past" : "upcoming",
  days_remaining: 11,
  meters: 0,
  volume: "0 m",
}));

const plan = {
  inputs,
  digest: "digest-1",
  marks: {},
  prefs: { ...athlete.prefs, today },
  months: ["2026-11-01"],
  month: "2026-11",
  month_title: "November 2026",
  calendar: [[]],
  weeks,
  sessions: [
    {
      date: today,
      shown_date: today,
      day_of_week: "Tuesday",
      week_number: 4,
      template_id: "se_400_r90_x6",
      label: "6 × 400 m",
      reason_codes: ["phase_4"],
    },
  ],
  actuals: {},
  pace_status: "No runs yet",
};

const recapReport = {
  block: {
    phase: 4,
    week_numbers: [4],
    lines: [
      "Phase 4.",
      "Week 4.",
      "0 of 6 sessions recorded.",
      "Volume 0 m.",
      "0 weeks marked.",
      "Week 4: 0 of 6.",
      "Week 4 marks: —.",
      "Week 4 volume: 0 m · 0 m the week before.",
      "Week 4: Next week stays as written.",
      "Week 4: no results recorded yet.",
    ],
    entries: [
      {
        week: 4,
        recap: {
          completed: "0 of 6",
          marks: "—",
          volume: "0 m · 0 m the week before",
          next: "Next week stays as written.",
        },
        review: { shown: true, unknown: true, went_well: ["Unknown"], to_watch: ["Unknown"] },
      },
    ],
    numbers: { sessions_done: 0, sessions: 6, volume_m: 0, weeks_marked: 0 },
    reason_codes: ["recap_block"],
  },
  season: {
    week_numbers: [1, 2],
    lines: ["Season.", "Weeks 1-8.", "0 of 44 sessions recorded.", "Volume 0 m.", "0 weeks marked."],
    entries: [],
    numbers: { sessions_done: 0, sessions: 44, volume_m: 0, weeks_marked: 0 },
    reason_codes: ["recap_season"],
  },
  reason_codes: ["recap_block", "recap_season"],
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me") return json(route, athlete);
    if (path === "/home") return json(route, { today, athlete, hello: "Hey Ada", strava_offer: false, copy: "", season: null });
    if (path === "/seasons/current") return json(route, { today, inputs, digest: "digest-1", actuals: {} });
    if (path === "/seasons/current/recap") return json(route, recapReport);
    if (path.startsWith("/plan")) return json(route, plan);
    if (path === "/activities") return json(route, { rows: [], all: [], notice: null });
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("UX-02b /plan shows one section at a time and defaults back to Calendar", async ({ page }) => {
  await install(page);
  await page.goto("/plan");
  await expect(page.getByRole("tab", { name: "Calendar" })).toHaveAttribute("aria-selected", "true");
  await expect(page.locator(".rio-cal")).toBeVisible();
  await expect(page.getByRole("group", { name: "Season phases" })).toHaveCount(0);
  await expect(page.locator("details.rio-weeks")).toHaveCount(0);

  await page.getByRole("tab", { name: "Phases" }).click();
  await expect(page.getByRole("group", { name: "Season phases" })).toBeVisible();
  await expect(page.locator(".rio-cal")).toHaveCount(0);
  await expect(page.getByTestId("block-recap")).toBeVisible();
  await expect(page.getByText("Week 4: no results recorded yet.")).toBeVisible();
  await expect(page.getByText("Unknown")).toHaveCount(0);
  await expect(page.getByText("..")).toHaveCount(0);
  await expect(page.locator(".rio-block-recap ul")).toHaveCount(0);
  await expect(page.locator(".rio-recap-week")).toHaveCount(1);
  await expect(page.getByText("0 m · 0 m the week before")).toHaveCount(0);

  await page.getByRole("tab", { name: "Weeks" }).click();
  await expect(page.locator("details.rio-weeks")).toHaveCount(0);
  await expect(page.getByTestId("season-recap")).toBeVisible();
  await expect(page.locator(".rio-cal")).toHaveCount(0);
  await expect(page.getByRole("group", { name: "Season phases" })).toHaveCount(0);

  await page.goto("/home");
  await page.goto("/plan");
  await expect(page.getByRole("tab", { name: "Calendar" })).toHaveAttribute("aria-selected", "true");
  await expect(page.locator(".rio-cal")).toBeVisible();
  await page.goto("/plan?view=weeks");
  await expect(page.getByRole("tab", { name: "Weeks" })).toHaveAttribute("aria-selected", "true");
});

test("UX-02b desktop phase tiles sit in two rows of four with full titles", async ({ page }) => {
  await install(page);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/plan?view=phases");
  const tiles = page.locator(".rio-phase");
  await expect(tiles).toHaveCount(8);
  await expect(page.getByText("Phase 3 — Threshold meets power")).toBeVisible();
  const layout = await page.locator(".rio-phase-bar").evaluate((node) => {
    const style = getComputedStyle(node);
    const boxes = [...node.querySelectorAll(".rio-phase")].map((tile) => tile.getBoundingClientRect());
    const tops = [...new Set(boxes.map((box) => Math.round(box.top)))];
    const labels = [...node.querySelectorAll(".rio-phase-label")].map((label) => ({
      text: label.textContent || "",
      clipped: label.scrollWidth > label.clientWidth + 1 || label.scrollHeight > label.clientHeight + 1,
    }));
    return { columns: style.gridTemplateColumns.split(" ").length, rows: tops.length, labels };
  });
  expect(layout.columns).toBe(4);
  expect(layout.rows).toBe(2);
  expect(layout.labels.every((label) => label.clipped === false)).toBeTruthy();
  expect(layout.labels.some((label) => label.text.includes("Threshold meets power"))).toBeTruthy();
});
