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
  goal_date: "2027-10-31",
};

const weeks = Array.from({ length: 47 }, (_, index) => {
  const week = index + 1;
  const phase = week <= 11 ? "1" : week <= 18 ? "2" : week <= 25 ? "3" : week <= 32 ? "4" : week <= 37 ? "5" : week <= 42 ? "6" : week <= 45 ? "7" : "8";
  return {
    week,
    phase,
    status: week === 1 ? "current" : "upcoming",
    days_remaining: 11,
    meters: 0,
    volume: "0 m",
  };
});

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
      week_number: 1,
      template_id: "aer_5000_r0_x1",
      label: "Easy 5 km",
      reason_codes: ["phase_1"],
    },
  ],
  actuals: {},
  pace_status: "No runs yet",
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
    if (path === "/seasons/current") return json(route, { today, inputs, digest: "digest-1", actuals: {} });
    if (path === "/seasons/current/recap") {
      const phase = Number(url.searchParams.get("phase") || "1");
      const span = weeks.filter((row) => row.phase === String(phase)).map((row) => row.week);
      const range = span.length === 1 ? `Weeks ${span[0]}.` : `Weeks ${span[0]}-${span[span.length - 1]}.`;
      return json(route, {
        block: {
          phase,
          week_numbers: span,
          lines: [`Phase ${phase}.`, range, "0 of 6 sessions recorded.", "Volume 0 m.", "0 weeks marked."],
          entries: [],
          numbers: { sessions_done: 0, sessions: 6, volume_m: 0, weeks_marked: 0 },
          reason_codes: ["recap_block"],
        },
        season: {
          week_numbers: weeks.map((row) => row.week),
          lines: ["Season.", "Weeks 1-47.", "0 of 44 sessions recorded.", "Volume 0 m.", "0 weeks marked."],
          entries: [],
          numbers: { sessions_done: 0, sessions: 44, volume_m: 0, weeks_marked: 0 },
          reason_codes: ["recap_season"],
        },
        reason_codes: ["recap_block", "recap_season"],
      });
    }
    if (path.startsWith("/plan")) return json(route, plan);
    if (path === "/activities") return json(route, { rows: [], all: [], notice: null });
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("UI-04 Phases bar lists phases 1 through 8 and Phase 1 matches the recap weeks", async ({ page }) => {
  await install(page);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/plan?view=phases");
  const tiles = page.locator(".rio-phase");
  await expect(tiles).toHaveCount(8);
  await expect(tiles.nth(0)).toHaveAttribute("data-phase", "1");
  await expect(tiles.nth(7)).toHaveAttribute("data-phase", "8");
  for (let index = 0; index < 8; index += 1) {
    await expect(tiles.nth(index)).toHaveAttribute("data-phase", String(index + 1));
  }
  await tiles.nth(0).click();
  await expect(page.locator(".rio-phase-detail")).toContainText("Phase length 11 weeks");
  await expect(page.locator(".rio-phase-detail")).toContainText("Weeks 1–11");
  await expect(page.getByText("Weeks 1-11.")).toBeVisible();

  await page.setViewportSize({ width: 360, height: 800 });
  const labels = await page.locator(".rio-phase-label").evaluateAll((nodes) =>
    nodes.map((label) => ({
      text: label.textContent || "",
      clipped: label.scrollWidth > label.clientWidth + 1 || label.scrollHeight > label.clientHeight + 1,
    })),
  );
  expect(labels).toHaveLength(8);
  expect(labels.every((label) => label.clipped === false)).toBeTruthy();
});
