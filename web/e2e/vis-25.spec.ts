import { expect, test, type Page, type Route } from "@playwright/test";

const today = "2026-11-10";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today,
  next_session: "2026-11-10",
  prefs: {
    easy_pace: "7:45",
    easy_pace_unit: "mi",
    intro_seen: true,
    no_watch: false,
    confirm_adapt: false,
    date_format: "iso",
    units: "miles",
    timezone: "America/Los_Angeles",
  },
};

const inputs = {
  current_time: "2:05.0",
  start_date: "2026-11-08",
  goal_time: "1:58.0",
  goal_date: "2026-11-21",
};

function planBody() {
  return {
    inputs,
    digest: "digest-1",
    marks: {},
    prefs: { ...athlete.prefs, today },
    months: ["2026-11-01", "2026-12-01"],
    month: "2026-11",
    month_title: "November 2026",
    calendar: [[
      { date: "2026-11-10", in_month: true, day: 10, label: "Speed", template_id: "se_400_r90_x6", today: true },
    ]],
    weeks: [
      { week: 1, phase: "4", status: "current", days_remaining: 11, meters: 0, volume: "0 m" },
    ],
    sessions: [
      {
        date: "2026-11-10",
        shown_date: "2026-11-10",
        day_of_week: "Tuesday",
        week_number: 1,
        template_id: "se_400_r90_x6",
        label: "6 × 400 m near goal 800 pace, 90 s rest",
        target: "Hit the session.",
        reason_codes: ["phase_4"],
        prescription: { line: "6 × 400 m @ 71.2 s, 90 s rest", tolerance: "68.0-74.4 s", block: "12:06.0" },
      },
    ],
  };
}

const sessionBody = {
  date: "2026-11-10",
  session: { date: "2026-11-10", day_of_week: "Tuesday", template_id: "se_400_r90_x6", week_number: 1 },
  actual: null,
  quality: true,
  note: null,
  viewed: true,
  digest: "digest-1",
  label: "6 × 400 m near goal 800 pace, 90 s rest",
  structure: "6 × 400 m, 90 s rest",
  target: "Hit the session.",
  reasons: ["Phase 4"],
  shown_date: "2026-11-10",
  prescription: { line: "6 × 400 m @ 71.2 s, 90 s rest", tolerance: "68.0-74.4 s", block: "12:06.0", average: "71.2 s" },
  logging: "times",
  confirm_adapt: false,
  show_id: false,
  boxes: 2,
  targets: ["71.2", "71.2"],
  rest: false,
  seed: [null, null],
  summary: "",
  match: null,
  heart_rate: "",
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function signIn(page: Page) {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill("ada@example.com");
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
}

async function install(page: Page, surface: "home" | "plan" | "session") {
  let signed = false;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me") {
      if (!signed) return json(route, { detail: "Sign in again." }, 401);
      return json(route, athlete);
    }
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
    }
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/auth/google") return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/home") {
      return json(route, {
        today,
        athlete,
        hello: "",
        strava_offer: false,
        copy: "",
        season: surface === "home" ? null : { inputs, digest: "digest-1", view: { days_remaining: 11, phase: "4", mark: null, focus: "Speed" }, phase: null, pace_status: "No runs yet", next: null, upcoming: [], next_days: [], notes: [] },
      });
    }
    if (path === "/seasons/current") {
      if (surface === "home") return json(route, { detail: "No current season." }, 404);
      return json(route, { today, inputs, digest: "digest-1", marks: {}, actuals: {}, plan: { sessions: planBody().sessions } });
    }
    if (path === "/plan") return json(route, { ...planBody(), month: url.searchParams.get("month") === "2026-12" ? "2026-12" : "2026-11", month_title: url.searchParams.get("month") === "2026-12" ? "December 2026" : "November 2026" });
    if (path === "/activities") return json(route, { rows: [], all: [] });
    if (path.startsWith("/sessions/")) return json(route, sessionBody);
    if (path === "/seasons/current/results") return json(route, { committed: true, digest: "digest-1", insight: { status: "skipped" }, inputs: {} });
    if (path === "/heart-rate") return json(route, { no_monitor: true, resting_hr: null, max_hr: null, zones: [] });
    return json(route, { detail: "Not mocked." }, 404);
  });
}

function durationMs(value: string): number {
  if (value.endsWith("ms")) return Number.parseFloat(value);
  if (value.endsWith("s")) return Number.parseFloat(value) * 1000;
  return Number.NaN;
}

test("a phone hero eyebrow is 16px and white", async ({ page }) => {
  await install(page, "home");
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page);
  await page.goto("/home");
  const eyebrow = page.locator(".rio-hero .rio-hello-plan");
  await expect(eyebrow).toBeVisible();
  const phone = await eyebrow.evaluate((el) => {
    const style = getComputedStyle(el);
    return { size: style.fontSize, color: style.color };
  });
  expect(phone.size).toBe("16px");
  expect(phone.color).toBe("rgb(255, 255, 255)");

  await page.setViewportSize({ width: 1280, height: 900 });
  const desktop = await eyebrow.evaluate((el) => {
    const style = getComputedStyle(el);
    return { size: style.fontSize, color: style.color };
  });
  expect(desktop.size).toBe("13px");
  expect(desktop.color).not.toBe("rgb(255, 255, 255)");
});

test("privacy and terms show no draft banner", async ({ page }) => {
  for (const path of ["/privacy", "/terms"]) {
    await page.goto(path);
    await expect(page.locator(".rio-legal-draft")).toHaveCount(0);
    await expect(page.getByText("DRAFT")).toHaveCount(0);
    await expect(page.getByText("For review")).toHaveCount(0);
    await expect(page.getByText("Not in effect")).toHaveCount(0);
  }
});

test("a plan day card enters within the 250ms ceiling", async ({ page }) => {
  await install(page, "plan");
  await signIn(page);
  await page.goto("/plan");
  await expect(page.getByRole("heading", { name: "November 2026" })).toBeVisible();
  await page.locator("#plan-month").selectOption("2026-12");
  const section = page.locator(".rio-plan-view > section");
  await expect.poll(async () => section.evaluate((el) => el.classList.contains("is-next"))).toBe(true);
  const slide = await section.evaluate((el) => {
    const style = getComputedStyle(el);
    return { name: style.animationName, duration: style.animationDuration };
  });
  expect(slide.name).toBe("rio-slide-next");
  expect(durationMs(slide.duration)).toBeLessThanOrEqual(250);

  await page.getByRole("radio", { name: "This week" }).click();
  const card = page.locator(".rio-daycard").first();
  await expect(card).toBeVisible();
  const motion = await card.evaluate((el) => {
    const style = getComputedStyle(el);
    return { name: style.animationName, duration: style.animationDuration };
  });
  expect(motion.name).toBe("rio-daycard-in");
  expect(durationMs(motion.duration)).toBeLessThanOrEqual(250);
  await expect.poll(async () => card.evaluate((el) => getComputedStyle(el).opacity)).toBe("1");
});

test("reduced motion leaves the day card still", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await install(page, "plan");
  await signIn(page);
  await page.goto("/plan");
  await page.getByRole("radio", { name: "This week" }).click();
  const card = page.locator(".rio-daycard").first();
  await expect(card).toBeVisible();
  const motion = await card.evaluate((el) => {
    const style = getComputedStyle(el);
    return { name: style.animationName, opacity: style.opacity, transform: style.transform };
  });
  expect(motion.name).toBe("none");
  expect(Number(motion.opacity)).toBeGreaterThan(0.9);
  expect(motion.transform === "none" || motion.transform === "matrix(1, 0, 0, 1, 0, 0)").toBeTruthy();
});

test("a saved rep pulses a ring inside the 250ms ceiling", async ({ page }) => {
  await install(page, "session");
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  const rep = page.getByLabel("Rep 1");
  await expect(rep).toBeVisible();
  await rep.fill("71");
  const label = page.locator(".rio-result label", { has: page.getByLabel("Rep 1") });
  await expect(label).toHaveClass(/is-rep-saved/);
  await expect(page.locator(".rio-result label", { has: page.getByLabel("Rep 2") })).not.toHaveClass(/is-rep-saved/);
  const ring = await label.evaluate((el) => {
    const style = getComputedStyle(el, "::after");
    const probe = document.createElement("span");
    probe.style.color = "var(--accent)";
    document.body.appendChild(probe);
    const accent = getComputedStyle(probe).color;
    probe.remove();
    return {
      name: style.animationName,
      duration: style.animationDuration,
      border: style.borderTopWidth,
      color: style.borderTopColor,
      accent,
    };
  });
  expect(ring.name).toBe("rio-rep-ring");
  expect(durationMs(ring.duration)).toBeLessThanOrEqual(250);
  expect(ring.border).toBe("2px");
  expect(ring.color).toBe(ring.accent);
});
