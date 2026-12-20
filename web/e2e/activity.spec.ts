import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-09",
  next_session: "2026-11-10",
  prefs: {
    easy_pace: "7:45",
    easy_pace_unit: "mi",
    intro_seen: true,
    no_watch: false,
    confirm_adapt: false,
    timezone: "America/Los_Angeles",
    date_format: "iso",
    units: "miles",
    pace_units: "mi",
  },
};

const season = {
  today: "2026-11-09",
  inputs: {
    current_time: "2:02.9",
    start_date: "2026-04-19",
    goal_time: "1:55.0",
    goal_date: "2027-03-19",
  },
  plan: { season_length_weeks: 12, start_date: "2026-04-19" },
  digest: "digest-1",
};

function activities(options: { connected?: boolean; notice?: string | null; cards?: boolean; garmin?: string }) {
  const card: {
    id: string;
    date: string;
    shown_date: string;
    name: string;
    template_id: string;
    status: string;
    detail: string;
    laps: { rep: string; target: string; actual: string; rest: string }[];
    meters: number;
    heart_rate: number;
    counts?: boolean;
    attribution?: string;
  } = {
    id: "run-1",
    date: "2026-11-09",
    shown_date: "2026-11-09",
    name: "6 × 400 m",
    template_id: "se_400_r90_x6",
    status: "On track",
    detail: "Actual 71 s",
    laps: [{ rep: "1", target: "71 s", actual: "70 s", rest: "90 s" }],
    meters: 2400,
    heart_rate: 160,
  };
  if (options.garmin) {
    card.attribution = options.garmin;
    card.counts = true;
  }
  return {
    rows: options.cards ? [{ date: "2026-11-09", shown_date: "2026-11-09", label: "6 × 400 m", work: "2,400 m", hr: "160 bpm", meters: 2400 }] : [],
    all: options.cards ? [{ date: "2026-11-09", shown_date: "2026-11-09", name: "Morning", distance: "5,000 m", hr: "148 bpm", extra: true, meters: 5000 }] : [],
    cards: options.cards ? [card] : [],
    groups: [{ title: "Nov 8 – Nov 14", open: true, cards: options.cards ? [card] : [] }],
    summary: { title: "Nov 8 – Nov 14", distance: options.cards ? "1.5 mi" : "0.0 mi", runs: options.cards ? 1 : 0, counts: { "On track": options.cards ? 1 : 0, Ahead: 0, Behind: 0, Extra: 0 } },
    weekly_meters: options.cards ? [2400] : [],
    heart: options.cards ? [{ date: "2026-11-09", bpm: 160 }] : [],
    figures: { distance: options.cards ? "1.5 mi" : "0.0 mi", heart: options.cards ? "160 bpm" : "—" },
    length: 12,
    start_date: "2026-04-19",
    goal_date: "2027-03-19",
    notice: options.notice ?? (options.connected ? null : "Strava is not configured."),
    logged: [],
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(
  page: Page,
  options: {
    season?: "open" | "none" | "bad";
    connected?: boolean;
    notice?: string | null;
    cards?: boolean;
    garmin?: string;
    role?: string;
    configured?: boolean;
    lastSyncAt?: number | null;
    sync?: { status: number; body: unknown };
    delaySync?: Promise<void>;
    intervals?: boolean;
    heartSet?: boolean;
  },
) {
  let signed = false;
  const calls: string[] = [];
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    calls.push(`${route.request().method()} ${path}`);
    if (path === "/auth/me") {
      if (!signed) return json(route, { detail: "Sign in again." }, 401);
      return json(route, { ...athlete, role: options.role || "athlete" });
    }
    if (path === "/auth/google") return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
    }
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/home") return json(route, { today: athlete.today, athlete, hello: "Hey Ada", strava_offer: false, copy: "", season: null });
    if (path === "/seasons/current") {
      if (options.season === "none") return json(route, { detail: "No current season." }, 404);
      if (options.season === "bad") return json(route, { ...season, plan: { season_length_weeks: 0 } });
      return json(route, season);
    }
    if (path === "/intervals/status") {
      if (options.intervals) {
        return json(route, {
          connected: false,
          athlete_id: "",
          scope: "",
          status: "disconnected",
          access_token: "must-not-render",
          refresh_token: "must-not-render",
        });
      }
      return json(route, { detail: "Not Found" }, 404);
    }
    if (path === "/heart-rate") {
      return json(route, {
        no_monitor: false,
        resting_hr: options.heartSet ? 60 : null,
        max_hr: options.heartSet ? 180 : null,
        zones: [],
      });
    }
    if (path === "/activities/upload" && route.request().method() === "POST") {
      return json(route, {
        ok: true,
        source_label: "Upload",
        stored: 1,
        duplicate: 0,
        activities: [{ activity_id: "f0123456789abcdef", date: "2026-11-09" }],
      });
    }
    if (path === "/activities") {
      if (options.season === "none") return json(route, { detail: "No current season." }, 404);
      return json(route, activities({ connected: options.connected, notice: options.notice, cards: options.cards, garmin: options.garmin }));
    }
    if (path === "/fixtures") return json(route, { fixtures: ["race_800"] });
    if (path === "/fixtures/session") {
      return json(route, {
        name: "race_800",
        date: "2026-10-17",
        banner: "FIXTURE",
        distance_heading: "Distance (m)",
        rows: [{ Lap: 1, "Distance (m)": "800", Seconds: 120, "Rest (s)": 0 }],
        family: "race_readiness",
        confidence: "high",
        reason_codes: ["single_800m"],
        prose: "A race.",
      });
    }
    return json(route, { detail: "missing" }, 404);
  });
  return calls;
}

async function sign(page: Page) {
  await page.goto("/sign-in?skip=1");
  await page.getByLabel("Email").fill(athlete.email);
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
  await page.waitForURL(/\/(home|start|easy-pace|intro)/);
}

test("no season does not call Strava and offers Start", async ({ page }) => {
  const calls = await install(page, { season: "none" });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByRole("heading", { name: "Activity" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Generate season plan" })).toHaveAttribute("href", "/start");
  await expect(page.getByText("SYNTHETIC")).toHaveCount(0);
  expect(calls.some((call) => call.includes("/strava"))).toBe(false);
});

test("a bad plan is an em dash", async ({ page }) => {
  await install(page, { season: "bad" });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByText("—", { exact: true })).toBeVisible();
});

test("the title band spans the viewport and the title stays on the content column", async ({ page }) => {
  await install(page, { notice: "Strava is not configured." });
  await sign(page);
  for (const width of [375, 768, 1280, 1600]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/activity");
    await expect(page.getByText("2026-04-19 — 2027-03-19")).toBeVisible();
    const band = await page.evaluate(() => {
      const el = document.querySelector(".page-activity .rio-hero");
      if (!el) return null;
      const hero = el.getBoundingClientRect();
      const title = el.querySelector("h1")!.getBoundingClientRect();
      const column = document.querySelector(".page-activity .rio-refresh");
      const columnBox = column?.getBoundingClientRect();
      return {
        heroLeft: hero.left,
        heroRight: hero.right,
        heroWidth: hero.width,
        titleLeft: title.left,
        columnLeft: columnBox?.left ?? null,
        columnWidth: columnBox?.width ?? null,
        clientWidth: document.documentElement.clientWidth,
        scrollWidth: document.documentElement.scrollWidth,
      };
    });
    if (!band) throw new Error(`missing band at ${width}`);
    expect(band.heroLeft, `left at ${width}`).toBeGreaterThanOrEqual(-1);
    expect(band.heroLeft, `left at ${width}`).toBeLessThan(1);
    expect(Math.abs(band.heroRight - band.clientWidth), `right at ${width}`).toBeLessThan(1);
    expect(band.scrollWidth, `scroll at ${width}`).toBeLessThanOrEqual(band.clientWidth + 1);
    expect(band.columnLeft, `column at ${width}`).not.toBeNull();
    expect(Math.abs((band.columnLeft ?? 0) - band.titleLeft), `align at ${width}`).toBeLessThan(1);
    if (width >= 1280) expect(band.columnWidth ?? 0).toBeLessThanOrEqual(1200 + 1);
  }
});

test("a Garmin run shows the device next to the title and on the charts", async ({ page }) => {
  await install(page, { connected: true, cards: true, garmin: "Garmin Forerunner 265" });
  await sign(page);
  await page.goto("/activity");
  const run = page.locator(".rio-run");
  await expect(run.getByRole("heading", { name: "6 × 400 m" })).toBeVisible();
  await expect(run.locator(".rio-run-attribution")).toHaveText("Garmin Forerunner 265");
  await expect(page.locator(".rio-volume .rio-run-attribution")).toHaveText("Garmin Forerunner 265");
  await expect(page.locator(".rio-heart .rio-run-attribution")).toHaveText("Garmin Forerunner 265");
  await expect(run.locator(".rio-run-attribution")).toHaveCSS("font-size", "13px");
});

test("an open Intervals guard points the empty week at Intervals", async ({ page }) => {
  await install(page, { notice: "Strava is not configured.", intervals: true });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByText("Intervals.icu isn't connected")).toBeVisible();
  await expect(page.getByRole("link", { name: "Connect Intervals.icu in Settings" })).toHaveAttribute("href", "/settings");
  await expect(page.getByText("Connect Strava", { exact: false })).toHaveCount(0);
  await expect(page.getByText("Strava isn't connected")).toHaveCount(0);
  await expect(page.getByText("must-not-render")).toHaveCount(0);
  await expect(page.getByText("No runs yet.")).toBeVisible();
  await page.getByRole("button", { name: "What this page means" }).click();
  await expect(page.getByText("Activity is the runs Intervals.icu brought in for this season. Opening the page syncs newer ones.")).toBeVisible();
  await expect(page.getByText("Activity is the runs Strava brought in for this season. Opening the page syncs newer ones.")).toHaveCount(0);
});

test("a closed guard shows the empty line and the log card", async ({ page }) => {
  await install(page, { notice: "Strava is not configured." });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByText("2026-04-19 — 2027-03-19")).toBeVisible();
  await expect(page.getByText("No runs yet.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Open Settings" })).toHaveAttribute("href", "/settings");
  await expect(page.getByText("Connect Strava in Settings")).toHaveCount(0);
  await page.getByRole("button", { name: "What this page means" }).click();
  await expect(page.getByText("Activity is the runs you logged, uploaded, or confirmed for this season.")).toBeVisible();
  await expect(page.getByText("Intervals.icu")).toHaveCount(0);
  await expect(page.getByText("Strava is not configured.")).toHaveCount(0);
  await expect(page.getByText("Refresh from Strava")).toHaveCount(0);
  await expect(page.locator(".rio-mark-label").first()).toHaveCSS("color", "rgb(95, 91, 85)");
});

test("a pull failure stays off the raw sentence and keeps the stored runs", async ({ page }) => {
  await install(page, { notice: "the activity service returned 429", cards: true });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByText("Runs could not be loaded. Try Refresh in a moment.")).toBeVisible();
  await expect(page.getByText("the activity service returned 429")).toHaveCount(0);
  await expect(page.getByText("Completed work")).toBeVisible();
  await expect(page.locator(".rio-stat-value", { hasText: "1.5 mi" })).toBeVisible();
  await expect(page.locator(".rio-stat-value", { hasText: "160 bpm" })).toBeVisible();
  await expect(page.getByText("This week", { exact: true })).toBeVisible();
  await expect(page.getByText("Heart rate · bpm")).toBeVisible();
});

test("an empty week offers log and upload, not Strava", async ({ page }) => {
  await install(page, { connected: true, notice: null, cards: false });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByText("Refresh from Strava")).toHaveCount(0);
  await expect(page.getByText("No runs yet", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open Settings" })).toHaveAttribute("href", "/settings");
  await expect(page.getByText("Connect Strava")).toHaveCount(0);
  await expect(page.getByText("TEST season")).toHaveCount(0);
});

test("an open guard does not name a Strava sync", async ({ page }) => {
  await install(page, { connected: true, notice: null, cards: false, intervals: true });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByText(/from Strava/)).toHaveCount(0);
  await expect(page.getByText("Intervals.icu isn't connected")).toBeVisible();
});

test("stored runs show without a Strava sync", async ({ page }) => {
  await install(page, { connected: true, notice: null, cards: true });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByRole("heading", { name: "6 × 400 m" })).toBeVisible();
  await expect(page.getByText("Syncing", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Refresh" })).toBeVisible();
});

test("opening Activity makes no Strava sync call", async ({ page }) => {
  const calls = await install(page, { connected: true, notice: null, cards: true });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByRole("heading", { name: "6 × 400 m" })).toBeVisible();
  expect(calls.filter((call) => call === "POST /strava/sync")).toEqual([]);
});

test("a manual-only athlete sees no syncing chrome", async ({ page }) => {
  const calls = await install(page, { connected: false, notice: "Strava is not configured." });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByText("No runs yet", { exact: true })).toBeVisible();
  await expect(page.getByText("Syncing", { exact: true })).toHaveCount(0);
  expect(calls.some((call) => call.includes("/strava/sync"))).toBe(false);
});

test("runs, the heart chart, and the hidden tables", async ({ page }) => {
  await install(page, { connected: true, notice: null, cards: true });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByRole("heading", { name: "6 × 400 m" })).toBeVisible();
  await expect(page.getByRole("article").getByText("On track")).toBeVisible();
  await expect(page.getByText("This week", { exact: true })).toBeVisible();
  await expect(page.getByText("Heart rate · bpm")).toBeVisible();
  await expect(page.getByRole("img", { name: "Average heart rate" })).toBeVisible();
  await expect(page.getByText("Completed work")).toBeVisible();
  const legacy = page.locator(".rio-legacy-activity");
  await expect(legacy).toBeHidden();
  await expect(legacy.getByText("No matched activities.")).toHaveCount(0);
  await expect(legacy.getByText("Sessions")).toBeHidden();
});

test("an imported run shows the classification check and a legacy row does not", async ({ page }) => {
  await install(page, { cards: true });
  await page.route("**/activities", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const body = activities({ cards: true });
    const cards = body.cards || [];
    if (cards[0]) {
      Object.assign(cards[0], {
        activity_id: "reps1",
        classification: { family: "threshold", reason_codes: ["continuous_pace"], confidence: "high", ontology_version: "rio/v0.3" },
      });
    }
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByText("Read as: Threshold cruise")).toBeVisible();
  await expect(page.getByRole("button", { name: "Looks right" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Fix laps" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Looks right" })).toBeEnabled();
});

test("activity uploads a watch file and shows the connection chip", async ({ page }) => {
  await install(page, { cards: false, intervals: true, heartSet: false });
  await sign(page);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/activity");
  await expect(page.getByRole("link", { name: "Intervals.icu not connected" })).toHaveAttribute("href", "/settings#toc-intervals");
  await expect(page.getByRole("link", { name: "Heart rate not set" })).toHaveAttribute("href", "/settings#toc-heart-rate");
  await expect(page.locator(".rio-activity-preview")).toHaveCount(0);
  const input = page.locator("#upload-activity");
  await expect(input).toBeVisible();
  await expect(input).toHaveAttribute("accept", ".fit,.gpx,.tcx,.zip,.gz");
  await input.setInputFiles({
    name: "run.gpx",
    mimeType: "application/gpx+xml",
    buffer: Buffer.from("<gpx></gpx>"),
  });
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(page.getByText("Saved 1 run. Source: Upload.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Open the uploaded run" })).toHaveAttribute("href", "/session?date=2026-11-09");
});

test("a closed guard keeps Intervals off the activity chip and still has no gray preview", async ({ page }) => {
  await install(page, { cards: false });
  await sign(page);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/activity");
  await expect(page.getByRole("link", { name: "Heart rate not set" })).toBeVisible();
  await expect(page.getByText("Intervals.icu")).toHaveCount(0);
  await expect(page.locator(".rio-activity-preview")).toHaveCount(0);
  await expect(page.locator("#upload-activity")).toBeVisible();
});

test("a stored row with no classification shows no read line", async ({ page }) => {
  await install(page, { cards: true });
  await sign(page);
  await page.goto("/activity");
  await expect(page.getByRole("heading", { name: "6 × 400 m" })).toBeVisible();
  await expect(page.getByText("Read as:")).toHaveCount(0);
  await expect(page.getByText("Not sure yet — check laps")).toHaveCount(0);
});

test("the Strava callback page is missing", async ({ page }) => {
  await install(page, { connected: true });
  await sign(page);
  const response = await page.goto("/strava/callback?code=test-code&state=strava:ada");
  expect(response?.status()).toBe(404);
});

test("a non-admin is sent home from Last Session", async ({ page }) => {
  await install(page, { role: "athlete" });
  await sign(page);
  await page.goto("/last-session");
  await page.waitForURL(/\/home/);
});

test("an admin sees the lap table and not the synthetic banner", async ({ page }) => {
  await install(page, { role: "admin" });
  await sign(page);
  await page.goto("/last-session");
  await expect(page.getByRole("heading", { name: "Last Session" })).toBeVisible();
  await expect(page.getByLabel("Session")).toBeVisible();
  await expect(page.getByLabel("Intervals file")).toHaveCount(0);
  await expect(page.getByRole("columnheader", { name: "Seconds" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "120" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "800" })).toBeVisible();
  await expect(page.locator(".rio-synthetic")).toHaveText("FIXTURE");
  await expect(page.getByText("A race.")).toBeVisible();
  await expect(page.locator(".rio-mark-label", { hasText: "Laps" })).toHaveCSS("color", "rgb(60, 58, 54)");
});
