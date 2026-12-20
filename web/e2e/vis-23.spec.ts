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
  prefs: {
    timezone: "America/Los_Angeles",
    pace_units: "mi",
    units: "miles",
    no_watch: false,
    easy_pace: "7:25",
    easy_pace_unit: "mi",
    intro_seen: true,
    date_format: "iso",
    start_date: "today",
    confirm_adapt: false,
    show_ids: false,
    compact: false,
    preferred: "",
    weekly_email: false,
  },
};

const inputs = {
  current_time: "2:05.0",
  start_date: "2026-11-08",
  goal_time: "1:58.0",
  goal_date: "2026-11-21",
};

const home = {
  today,
  athlete,
  hello: "Hey Ada",
  strava_offer: false,
  copy: "",
  season: {
    inputs,
    digest: "digest-1",
    view: { days_remaining: 11, phase: "4", mark: null, focus: "Speed endurance" },
    phase: {
      collapsed: "Phase 4 — Speed endurance arrives",
      phase_line: "Phase 4 — Speed endurance arrives",
      phase_length: "Phase length 2 weeks",
      season_week: "Season week 1",
      panel: {
        headline: "Phase 4 — Speed endurance arrives",
        focus: "Speed endurance takes the lead.",
        days: [
          { short: "Mon", role: "easy" },
          { short: "Tue", role: "hard" },
          { short: "Wed", role: "easy" },
          { short: "Thu", role: "hard" },
          { short: "Fri", role: "off" },
          { short: "Sat", role: "long" },
          { short: "Sun", role: "easy" },
        ],
      },
    },
    pace_status: "No runs yet",
    next: null,
    upcoming: [],
    next_days: [],
    notes: [],
  },
};

const plan = {
  inputs,
  digest: "digest-1",
  marks: {},
  prefs: { ...athlete.prefs, today },
  months: ["2026-11-01"],
  month: "2026-11",
  month_title: "November 2026",
  pace_status: "No runs yet",
  calendar: [[
    { date: "2026-11-08", in_month: true, day: 8, label: "", template_id: "", today: false },
    { date: today, in_month: true, day: 10, label: "Speed", template_id: "se_400_r90_x6", today: true },
  ]],
  weeks: [
    { week: 1, phase: "4", status: "current", days_remaining: 11, meters: 0, volume: "0 m" },
    { week: 2, phase: "4", status: "upcoming", days_remaining: 4, meters: 0, volume: "0 m" },
  ],
  sessions: [],
};

const stretch = { today, spots: [], completions: [] };

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function signedIn(page: Page) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me" || path === "/auth/session") return json(route, { ...athlete, signed_in: true });
    if (path === "/auth/google") return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/home") return json(route, home);
    if (path === "/plan") return json(route, plan);
    if (path === "/seasons/current") return json(route, { today, inputs, digest: "digest-1", plan: { sessions: [] } });
    if (path === "/activities") return json(route, { connected: false, rows: [], all: [], weeks: [] });
    if (path === "/stretch" && route.request().method() === "GET") return json(route, stretch);
    if (path.startsWith("/bike")) return json(route, { tracked: false, dates: [], minutes: 0, distance_m: 0, zone2_seconds: 0, zone_seconds: 0 });
    if (path === "/heart-rate") {
      return json(route, {
        method: "karvonen",
        method_label: "Karvonen",
        method_sentence: "Zones use Karvonen.",
        safety: "Not medical advice.",
        no_monitor: true,
        resting_hr: null,
        max_hr: null,
        custom: false,
        zones: [],
        strava_prefill: { resting_hr: null, max_hr: null, available: false, note: "" },
      });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("SV11 the plan heading sits 16px above its range", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/plan");
  const hero = page.locator(".rio-plan-hero");
  await expect(hero.getByRole("heading", { name: "2 weeks" })).toBeVisible();
  const gap = await hero.evaluate((node) => {
    const title = node.querySelector("h1")?.getBoundingClientRect();
    const range = node.querySelector(".rio-range")?.getBoundingClientRect();
    return (range?.top ?? 0) - (title?.bottom ?? 0);
  });
  expect(Math.abs(gap - 16)).toBeLessThanOrEqual(1);
});

test("SV12 the Plan Weeks label is flush with the month heading", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/plan");
  await page.getByRole("tab", { name: "Weeks" }).click();
  const label = page.locator(".rio-weeks-label");
  await expect(label).toHaveText("Weeks");
  const summary = page.locator("details.rio-weeks summary");
  await expect(summary).toHaveCSS("font-size", "16px");
  await expect(summary).toHaveCSS("font-weight", "700");
  await expect(summary).toHaveCSS("padding-left", "0px");
  const edges = await page.evaluate(() => {
    const weeks = document.querySelector("details.rio-weeks summary")?.getBoundingClientRect().left ?? 0;
    const panel = document.querySelector("#rio-plan-panel-weeks")?.getBoundingClientRect().left ?? 0;
    return { weeks, panel };
  });
  expect(Math.abs(edges.weeks - edges.panel)).toBeLessThanOrEqual(1);
});

test("SV13 About leaves 16px under the title and 24px before the first section", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/about");
  await expect(page.getByRole("heading", { name: "About", exact: true })).toBeVisible();
  const gaps = await page.evaluate(() => {
    const title = document.querySelector(".rio-about-title h1")?.getBoundingClientRect();
    const credit = document.querySelector(".page-about .rio-photo-credit")?.getBoundingClientRect();
    const card = document.querySelector(".page-about .rio-card");
    const section = document.querySelector(".page-about .rio-mark-label")?.getBoundingClientRect();
    const cardTop = card?.getBoundingClientRect().top ?? 0;
    const border = card ? parseFloat(getComputedStyle(card).borderTopWidth) : 0;
    return {
      underTitle: (credit?.top ?? 0) - (title?.bottom ?? 0),
      beforeSection: (section?.top ?? 0) - (cardTop + border),
    };
  });
  expect(Math.abs(gaps.underTitle - 16)).toBeLessThanOrEqual(1);
  expect(Math.abs(gaps.beforeSection - 24)).toBeLessThanOrEqual(1);

  await page.setViewportSize({ width: 390, height: 844 });
  const phone = await page.evaluate(() => {
    const title = document.querySelector(".rio-about-title") as HTMLElement | null;
    return title ? parseFloat(getComputedStyle(title).paddingBottom) : -1;
  });
  expect(phone).toBe(0);
});

test("SV14 the week chips are equal bars", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/home");
  const chips = page.locator(".rio-week-chip");
  await expect(chips).toHaveCount(7);
  const bars = await chips.evaluateAll((nodes) => {
    const widths = nodes.map((node) => Math.round(node.getBoundingClientRect().width));
    const heights = nodes.map((node) => Math.round(node.getBoundingClientRect().height));
    const bar = nodes.map((node) => {
      const style = getComputedStyle(node, "::after");
      return { height: style.height, content: style.content };
    });
    return { widths, heights, bar };
  });
  expect(Math.max(...bars.widths) - Math.min(...bars.widths)).toBeLessThanOrEqual(1);
  expect(Math.max(...bars.heights) - Math.min(...bars.heights)).toBeLessThanOrEqual(1);
  expect(bars.heights[0]).toBeGreaterThanOrEqual(64);
  expect(bars.bar.every((item) => item.height === "4px" && item.content !== "none")).toBe(true);
});

test("SV15 stretch diagram labels stay inside the frame", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/stretch");
  await expect(page.getByTestId("body-front")).toBeVisible();
  const fit = await page.evaluate(() => {
    const frames = [...document.querySelectorAll<SVGSVGElement>(".rio-body")];
    const clipped: string[] = [];
    for (const svg of frames) {
      const box = svg.viewBox.baseVal;
      const right = box.x + box.width;
      const bottom = box.y + box.height;
      for (const text of svg.querySelectorAll("text")) {
        const label = text.getBBox();
        if (label.x < box.x - 1 || label.y < box.y - 1 || label.x + label.width > right + 1 || label.y + label.height > bottom + 1) {
          clipped.push(text.textContent || "");
        }
      }
    }
    return {
      clipped,
      scroll: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      columns: getComputedStyle(document.querySelector(".rio-bodies") as Element).gridTemplateColumns,
    };
  });
  expect(fit.clipped).toEqual([]);
  expect(fit.scroll).toBeLessThanOrEqual(1);
  expect(fit.columns.split(" ").length).toBe(2);
});

test("SV16 a collapsed settings card hugs the title and an open card keeps 24px", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/settings");
  const account = page.locator("#toc-account");
  await expect(account).toBeVisible();
  await expect(account).toHaveAttribute("open", "");
  const accountPad = await page.evaluate(() => {
    const card = document.getElementById("toc-account");
    const summary = card?.querySelector("summary");
    if (!card || !summary) return { pad: -1, extra: -1 };
    const cardBox = card.getBoundingClientRect();
    const summaryBox = summary.getBoundingClientRect();
    return {
      pad: parseFloat(getComputedStyle(card).paddingBottom),
      extra: Math.round(cardBox.bottom - summaryBox.bottom),
    };
  });
  expect(accountPad.pad).toBe(24);
  expect(accountPad.extra).toBeGreaterThan(24);
  await page.getByRole("tab", { name: "Training & logging" }).click();
  const logging = page.locator("#toc-logging");
  await expect(logging).toBeVisible();
  await expect(logging).toHaveAttribute("open", "");
  await page.locator("#toc-logging > summary").click();
  await expect(logging).not.toHaveAttribute("open", "");
  const loggingPad = await page.evaluate(() => {
    const card = document.getElementById("toc-logging");
    const summary = card?.querySelector("summary");
    if (!card || !summary) return { pad: -1, extra: -1 };
    const cardBox = card.getBoundingClientRect();
    const summaryBox = summary.getBoundingClientRect();
    return {
      pad: parseFloat(getComputedStyle(card).paddingBottom),
      extra: Math.round(cardBox.bottom - summaryBox.bottom),
    };
  });
  expect(loggingPad.pad).toBe(0);
  expect(loggingPad.extra).toBeLessThanOrEqual(1);
});
