import { expect, test, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-09",
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false },
};

const season = {
  today: "2026-11-09",
  inputs: {
    current_time: "2:02.9",
    start_date: "2026-04-19",
    goal_time: "1:55.0",
    goal_date: "2027-03-19",
  },
};

const home = {
  today: "2026-11-09",
  athlete,
  hello: "Hey, Ada",
  strava_offer: false,
  copy: "",
  season: {
    inputs: season.inputs,
    digest: "abc",
    view: { days_remaining: 130, phase: "4", mark: null, focus: "Speed endurance" },
    phase: {
      collapsed: "This week sits in phase 4, week 1 of 2, because the season still needs speed endurance.",
      panel: {
        headline: "Phase 4 — Speed endurance",
        focus: "Speed endurance takes the lead.",
        days: [{ short: "Tue", role: "hard" }],
        steps: [{ label: "This", text: "Phase 4, Speed endurance" }],
        marks: "Hard-day marks can ease or advance later weeks.",
        note: "",
      },
    },
    pace_status: "No runs yet",
    next: {
      date: "2026-11-10",
      shown_date: "2026-11-10",
      day_of_week: "Tuesday",
      template_id: "se_400_r90_x6",
      label: "6 × 400 m near goal 800 pace, 90 s rest",
      facts: { distance: "400 m", pace: "Near goal 800", rest: "90 s", reps: "6" },
      prescription: { line: "6 × 400 m @ 57.5 s, 90 s rest", tolerance: "55.0-60.0 s", block: "9:15.0" },
    },
    upcoming: [],
    next_days: [
      {
        date: "2026-11-10",
        shown_date: "2026-11-10",
        day_of_week: "Tuesday",
        template_id: "se_400_r90_x6",
        label: "6 × 400 m near goal 800 pace, 90 s rest",
        prescription: { line: "6 × 400 m @ 57.5 s, 90 s rest", tolerance: "", block: "9:15.0" },
      },
      { date: "2026-11-11", shown_date: "2026-11-11", day_of_week: "Wednesday", template_id: "", label: "—" },
      { date: "2026-11-12", shown_date: "2026-11-12", day_of_week: "Thursday", template_id: "", label: "—" },
    ],
    notes: [],
  },
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

test("home keeps CLS at or under 0.05 at 390px while the heart-rate card appears", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => {
    const record = window as Window & { __rioCls?: number; __rioShifts?: string[] };
    record.__rioCls = 0;
    record.__rioShifts = [];
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        const shift = entry as PerformanceEntry & {
          value?: number;
          hadRecentInput?: boolean;
          sources?: { node?: Node | null; previousRect: DOMRectReadOnly; currentRect: DOMRectReadOnly }[];
        };
        if (shift.hadRecentInput) continue;
        record.__rioCls = (record.__rioCls || 0) + (shift.value || 0);
        const bits = (shift.sources || []).slice(0, 4).map((source) => {
          const el = source.node instanceof Element ? source.node : null;
          const name = el ? `${el.tagName}.${[...el.classList].slice(0, 2).join(".")}` : "node";
          const dy = Math.round(source.currentRect.y - source.previousRect.y);
          return `${name}:${dy}`;
        });
        record.__rioShifts?.push(`${(shift.value || 0).toFixed(4)} ${bits.join(" ")}`);
      }
    }).observe({ type: "layout-shift", buffered: true });
  });

  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/session" || path === "/auth/me") return json(route, { ...athlete, signed_in: true });
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/seasons/current") return json(route, season);
    if (path === "/home") {
      await new Promise((resolve) => setTimeout(resolve, 40));
      return json(route, home);
    }
    if (path === "/heart-rate") {
      await new Promise((resolve) => setTimeout(resolve, 700));
      return json(route, { no_monitor: false, resting_hr: null, max_hr: null, zones: [] });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });

  await page.goto("/home");
  const prompt = page.getByRole("region", { name: "Heart rate" });
  await expect(prompt.getByRole("heading", { name: "Add your heart rate" })).toBeVisible();
  await expect(prompt.getByText("Resting and max heart rate set the zones on easy and threshold days.")).toBeVisible();
  await expect(prompt.getByRole("link", { name: "Add heart rate" })).toHaveAttribute("href", "/heart-rate");
  await expect(page.getByRole("heading", { name: /days to/ })).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(500);
  const hero = await page.locator(".rio-home-hero").boundingBox();
  const card = await prompt.boundingBox();
  const settled = await page.locator(".rio-home-pair").boundingBox();
  expect(hero && card && settled).toBeTruthy();
  expect(card!.y).toBeGreaterThanOrEqual(hero!.y + hero!.height - 1);
  expect(settled!.y).toBeGreaterThanOrEqual(card!.y + card!.height - 1);
  await page.waitForTimeout(300);
  const still = await page.locator(".rio-home-pair").boundingBox();
  const report = await page.evaluate(() => {
    const record = window as Window & { __rioCls?: number; __rioShifts?: string[] };
    return { cls: record.__rioCls || 0, shifts: record.__rioShifts || [] };
  });
  const moved = settled && still ? Math.abs(still.y - settled.y) : 999;
  expect(moved, report.shifts.join("\n")).toBeLessThanOrEqual(1);
  expect(report.cls, report.shifts.join("\n")).toBeLessThanOrEqual(0.05);
});
