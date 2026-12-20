import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-09",
  next_session: "2026-11-10",
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false, confirm_adapt: true },
};

function sessionBody(kind: "quality" | "easy" | "done", confirmAdapt = true) {
  const quality = kind === "quality";
  const seed: (number | null)[] = quality ? [null, null, null, null, null, null] : [];
  return {
    date: quality || kind === "done" ? "2026-11-10" : "2026-11-12",
    session: {
      date: quality || kind === "done" ? "2026-11-10" : "2026-11-12",
      day_of_week: quality || kind === "done" ? "Tuesday" : "Thursday",
      template_id: quality || kind === "done" ? "se_400_r90_x6" : "aer_8000_r0_x1",
      week_number: 1,
    },
    actual: null,
    quality: quality || kind === "done",
    note: kind === "quality" ? { headline: "On track today", body: "Leave the next week as written.", carry_forward: "Same effort next time." } : null,
    viewed: false,
    digest: "digest-1",
    label: quality || kind === "done" ? "6 × 400 m near goal 800 pace, 90 s rest" : "8 km easy, Zone 2",
    purpose: quality || kind === "done" ? "build" : "recover",
    why_today:
      quality || kind === "done"
        ? {
            line: "Today is speed endurance because phase 4, Speed endurance arrives, trains speed endurance and aerobic power.",
            reason_code: "why_family_speed_endurance",
            family: "speed_endurance",
          }
        : {
            line: "This easy day protects the speed endurance and aerobic power work in phase 4, Speed endurance arrives.",
            reason_code: "why_family_aerobic",
            family: "aerobic",
          },
    pace_why:
      quality || kind === "done"
        ? {
            line: "The pace rule is today's race time, and the input is 1:58.0.",
            reason_code: "pace_progress_today_800",
            rule: "today's race time",
            input: "1:58.0",
          }
        : {
            line: "The pace rule is your easy pace, and the input is 7:45 per mile.",
            reason_code: "pace_why_easy",
            rule: "your easy pace",
            input: "7:45 per mile",
          },
    structure: quality || kind === "done" ? "6 × 400 m, 90 s rest" : "One continuous easy run, planned 8000 m.",
    target: "Hit the session.",
    reasons: ["Phase 4", "Primary work for this phase"],
    shown_date: quality || kind === "done" ? "2026-11-10" : "2026-11-12",
    prescription:
      quality || kind === "done"
        ? { line: "6 × 400 m @ 71.2 s, 90 s rest", tolerance: "68.0-74.4 s", block: "12:06.0", average: "71.2 s" }
        : { line: "Run at 7:45 per mile", tolerance: "", block: "", average: "" },
    logging: kind === "done" ? "done" : "times",
    confirm_adapt: confirmAdapt,
    show_id: false,
    boxes: quality ? 6 : 0,
    targets: quality ? ["71.2", "71.2", "71.2", "71.2", "71.2", "71.2"] : [],
    rest: false,
    seed,
    seed_from_strava: false,
    summary: "",
    match: quality ? { reps: "70, 71", work: "2,400 m", heart_rate: "150 bpm" } : null,
    heart_rate: "",
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(
  page: Page,
  options: {
    session?: "quality" | "easy" | "done" | "missing" | "bad" | "rest";
    role?: string;
    posted?: { count: number; texts?: string[] };
    confirmAdapt?: boolean;
    watchless?: { count: number };
    delay?: number;
    hold?: { go: boolean };
    summary?: string;
    stravaSeed?: boolean;
    intervals?: boolean;
    autoLaps?: boolean;
    classified?: boolean;
  },
) {
  let signed = false;
  let viewed = false;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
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
    if (path === "/home") {
      return json(route, { today: athlete.today, athlete, hello: "Hey Ada", strava_offer: false, copy: "", season: null, next_session: athlete.next_session });
    }
    if (path === "/seasons/current") {
      if (options.session === "missing") return json(route, { detail: "No current season." }, 404);
      return json(route, { today: athlete.today, inputs: {}, digest: "digest-1" });
    }
    if (path.endsWith("/auto-laps") && route.request().method() === "POST") {
      return json(route, {
        date: "2026-11-10",
        device_laps: [
          { role: "warmup" },
          { role: "work" },
          { role: "rest" },
          { role: "work" },
          { role: "cooldown" },
        ],
        auto_laps_merged: false,
        auto_laps_undo: true,
        classification: { family: "unsure", reason_codes: ["no_pattern"], confidence: "unsure", ontology_version: "v0.1" },
        original_laps: [],
      });
    }
    if (path.startsWith("/sessions/")) {
      if (options.hold) {
        while (!options.hold.go) await new Promise((resolve) => setTimeout(resolve, 20));
      }
      if (options.session === "missing") return json(route, { detail: "No current season." }, 404);
      if (options.session === "bad") return json(route, { detail: "That day is not in this season." }, 404);
      if (options.session === "rest") {
        return json(route, {
          date: "2026-11-13",
          rest: true,
          session: { date: "2026-11-13", day_of_week: "Friday", template_id: "" },
          actual: null,
          quality: false,
          note: null,
          viewed: false,
          digest: "digest-1",
          label: "Rest day",
          purpose: "recover",
          why_today: {
            line: "This day is off so the hard work can land.",
            reason_code: "why_family_off",
            family: "off",
          },
          pace_why: {
            line: "No pace target for this session.",
            reason_code: "pace_why_off",
            rule: "none",
            input: "none",
          },
          structure: "",
          target: "",
          reasons: [],
          shown_date: "2026-11-13",
          prescription: null,
          logging: "times",
          confirm_adapt: false,
          show_id: false,
          boxes: 0,
          targets: [],
          seed: [],
          summary: "",
          match: null,
          heart_rate: "",
        });
      }
      const body = sessionBody(options.session || "quality", options.confirmAdapt !== false);
      if (viewed) body.viewed = true;
      if (options.summary) body.summary = options.summary;
      if (options.stravaSeed) {
        body.seed = [70, 71, 72, 73, 74, 75];
        body.seed_from_strava = true;
        body.confirm_adapt = false;
      }
      if (options.autoLaps) {
        Object.assign(body, {
          device_laps: [
            { role: "warmup" },
            { role: "work" },
            { role: "rest" },
            { role: "work" },
            { role: "cooldown" },
          ],
          auto_laps_merged: true,
          auto_laps_undo: false,
        });
      }
      if (options.classified) {
        Object.assign(body, {
          device_activity_id: "reps1",
          read_classification: {
            family: "speed_endurance",
            reason_codes: ["pace_near_reference_800"],
            confidence: "high",
            ontology_version: "rio/v0.3",
          },
        });
      }
      return json(route, body);
    }
    if (path === "/intervals/status") {
      if (!options.intervals) return json(route, { detail: "Not Found" }, 404);
      return json(route, { connected: false, athlete_id: "", scope: "", status: "disconnected" });
    }
    if (path === "/activities") {
      return json(route, {
        rows: [],
        all: [],
        logged: [{ id: "extra-1", date: "2026-11-11", name: "Shakeout", matched: false, reps: "300", volume: "3 km", heart_rate: "140 bpm" }],
      });
    }
    if (path === "/seasons/current/results") {
      if (options.posted) {
        options.posted.count += 1;
        if (options.posted.texts) {
          const sent = route.request().postDataJSON() as { text?: string };
          options.posted.texts.push(typeof sent.text === "string" ? sent.text : "");
        }
      }
      return json(route, { committed: true, digest: "digest-2", insight: { status: "skipped" }, inputs: {} });
    }
    if (path === "/seasons/current/notes") {
      viewed = true;
      return json(route, { note_saved: true });
    }
    if (path === "/seasons/current/watchless") {
      if (options.watchless) options.watchless.count += 1;
      if (options.delay) await new Promise((resolve) => setTimeout(resolve, options.delay));
      return json(route, { committed: true, digest: "digest-2", insight: { status: "skipped" } });
    }
    if (path === "/fixtures/intervals" || path.startsWith("/fixtures/intervals/")) {
      return json(route, { detail: "Not Found" }, 404);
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

test("a session with no plan, no date, or a bad date has no result form", async ({ page }) => {
  await install(page, { session: "missing" });
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  await expect(page.getByText("Generate a season on Start.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Generate season plan" })).toBeVisible();
  await expect(page.getByLabel("Rep 1")).toHaveCount(0);

  await page.goto("/session");
  await expect(page.getByText("Generate a season on Start.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Generate season plan" })).toBeVisible();
  await expect(page.getByLabel("Rep 1")).toHaveCount(0);
});

test("the date heading is there before the session loads", async ({ page }) => {
  const hold = { go: false };
  await install(page, { session: "quality", hold });
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  await expect(page.getByRole("heading", { name: "Tuesday" })).toBeVisible();
  await expect(page.locator(".rio-range").first()).toHaveText("2026-11-10");
  await expect(page.getByText("6 × 400 m near goal 800 pace, 90 s rest")).toHaveCount(0);
  await expect(page.getByText("That session is not in this plan.")).toHaveCount(0);
  hold.go = true;
  await expect(page.getByText("6 × 400 m near goal 800 pace, 90 s rest")).toBeVisible();
  await expect(page.locator(".rio-range").first()).toHaveText("2026-11-10");
});

test("a rest day says Rest day", async ({ page }) => {
  await install(page, { session: "rest" });
  await signIn(page);
  await page.goto("/session?date=2026-11-13");
  await expect(page.getByRole("heading", { name: "Friday" })).toBeVisible();
  await expect(page.locator(".rio-range").first()).toHaveText("2026-11-13");
  await expect(page.getByText("Rest day")).toBeVisible();
  await expect(page.locator(".rio-why-today")).toHaveCount(1);
  await expect(page.locator(".rio-why-today")).toHaveText("This day is off so the hard work can land.");
  await expect(page.locator(".rio-pace-why")).toHaveText("No pace target for this session.");
  await expect(page.getByText("The pace rule is none, and the input is none.")).toHaveCount(0);
  await expect(page.locator(".rio-purpose")).toHaveCount(0);
  await expect(page.getByText("not in this plan")).toHaveCount(0);
  await expect(page.getByText("404")).toHaveCount(0);
  await expect(page.getByText("Result")).toHaveCount(0);
  await expect(page.getByLabel("Rep 1")).toHaveCount(0);
});

test("a bad date does not open the result form", async ({ page }) => {
  await install(page, { session: "bad" });
  await signIn(page);
  await page.goto("/session?date=1999-01-01");
  await expect(page.getByText("That session is not in this plan.")).toBeVisible();
  await expect(page.getByText("Result")).toHaveCount(0);
});

test("a quality day states the rep time, the average, and asks before it saves", async ({ page }) => {
  const posted = { count: 0 };
  await install(page, { session: "quality", posted });
  await signIn(page);
  await page.goto("/session");
  await expect(page.getByText("Open a workout from Home or Plan.")).toBeVisible();
  await page.goto("/session?date=2026-11-10");
  await expect(page.getByRole("heading", { name: "Tuesday" })).toBeVisible();
  await expect(page.locator(".rio-purpose")).toHaveText("Build");
  await expect(page.locator(".rio-why-today")).toHaveCount(1);
  await expect(page.locator(".rio-why-today")).toHaveText(
    "Today is speed endurance because phase 4, Speed endurance arrives, trains speed endurance and aerobic power.",
  );
  await expect(page.locator(".rio-pace-why")).toHaveCount(1);
  await expect(page.locator(".rio-pace-why")).toHaveText("The pace rule is today's race time, and the input is 1:58.0.");
  await expect(page.locator(".rio-purpose")).not.toContainText("pace rule");
  await expect(page.getByText("The pace rule is none, and the input is none.")).toHaveCount(0);
  await expect(page.getByText("The higher capacity weight won.")).toHaveCount(0);
  await expect(page.getByText("6 × 400 m near goal 800 pace, 90 s rest")).toBeVisible();
  await expect(page.getByText("6 × 400 m @ 71.2 s, 90 s rest")).toBeVisible();
  await expect(page.getByText(/^Average /)).toHaveCount(0);
  await expect(page.getByText("Target range 68.0-74.4 s")).toBeVisible();
  await expect(page.getByText("Block 12:06.0")).toBeVisible();
  await expect(page.getByRole("tab", { name: "Workout" })).toHaveAttribute("aria-selected", "true");
  await page.getByRole("tab", { name: "Warm-up & details" }).click();
  await expect(page.getByText("Pre-warm-up")).toBeVisible();
  await page.getByRole("button", { name: "Pre-warm-up", exact: true }).click();
  await expect(page.getByText("1 × 800 m easy")).toBeVisible();
  await expect(page.getByText("Warm-up", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Warm-up", exact: true }).click();
  await expect(page.getByText("4 × 100 m strides with walk-back")).toBeVisible();
  await expect(page.getByText("A-skips")).toBeVisible();
  await expect(page.getByText("Cool-down", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Cool-down", exact: true }).click();
  await expect(page.getByText("Seated forward fold")).toBeVisible();
  await expect(page.locator(".rio-disclosure", { hasText: "Seated forward fold" }).locator("ul.rio-chunk")).toHaveCount(2);
  await expect(page.getByText("Core", { exact: true })).toBeVisible();
  await page.getByRole("tab", { name: "Workout" }).click();
  await expect(page.getByText("Logged run")).toBeVisible();
  await expect(page.getByText("Primary work for this phase")).toBeVisible();
  await expect(page.getByText("phase_4")).toHaveCount(0);
  await expect(page.getByLabel("Intervals file")).toHaveCount(0);
  await expect(page.getByText("On track today")).toBeVisible();
  await page.getByRole("button", { name: "Got it" }).click();
  await expect(page.getByText("On track today")).toHaveCount(0);
  await expect(page.getByText("Times save as you type.")).toBeVisible();
  await expect(page.getByText("Seconds, like 71.2.")).toBeVisible();
  const reps = page.getByRole("region", { name: "Workout" });
  await expect(reps.getByLabel("Rep 1")).toHaveAttribute("placeholder", "71.2");
  await expect(reps.getByLabel("Rep 6")).toHaveAttribute("placeholder", "71.2");
  await expect(page.getByText("Saved", { exact: true })).toBeHidden();
  await expect(page.locator(".rio-session-log")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Workout" }).getByLabel("Rep 1")).toBeVisible();
  await page.getByLabel("Rep 1").fill("70");
  await expect(page.getByText("Confirm this result before the plan changes.")).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect.poll(() => posted.count).toBe(0);
  await page.getByLabel("Rep 1").fill("71");
  await expect(page.getByText("Confirm this result before the plan changes.")).toBeVisible();
  await page.getByRole("button", { name: "Confirm", exact: true }).click();
  await expect.poll(() => posted.count).toBe(1);
});

test("strava-filled reps do not save until the runner confirms them", async ({ page }) => {
  const posted = { count: 0, texts: [] as string[] };
  await install(page, { session: "quality", posted, stravaSeed: true });
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  await expect(page.getByLabel("Rep 1")).toHaveValue("70");
  await expect(page.getByText("Filled from a stored run. Confirm these reps before they set a mark.")).toBeVisible();
  await expect.poll(() => posted.count).toBe(0);
  await page.getByRole("button", { name: "Confirm reps" }).click();
  await expect.poll(() => posted.count).toBe(1);
  expect(posted.texts?.[0]).toContain("70");
});

test("an open Intervals guard names Intervals on a filled rep", async ({ page }) => {
  const posted = { count: 0, texts: [] as string[] };
  await install(page, { session: "quality", posted, stravaSeed: true, intervals: true });
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  await expect(page.getByText("Filled from Intervals.icu. Confirm these reps before they set a mark.")).toBeVisible();
  await expect(page.getByText("Filled from a stored run. Confirm these reps before they set a mark.")).toHaveCount(0);
  await expect.poll(() => posted.count).toBe(0);
  await page.getByRole("button", { name: "Confirm reps" }).click();
  await expect.poll(() => posted.count).toBe(1);
});

test("an easy run uses the saved pace and does not ask for a rep time", async ({ page }) => {
  await install(page, { session: "easy" });
  await signIn(page);
  await page.goto("/session?date=2026-11-12");
  await expect(page.getByText("Run at 7:45 per mile")).toBeVisible();
  await page.getByRole("tab", { name: "Warm-up & details" }).click();
  await page.getByRole("button", { name: "Warm-up", exact: true }).click();
  await expect(page.getByText("3–5 min easy jog")).toBeVisible();
  await expect(page.getByText("Then leg swings and a few light stretches:")).toBeVisible();
  await expect(page.getByText("Lateral leg swings")).toBeVisible();
  await expect(page.getByText("Easy calf stretch each side")).toBeVisible();
  await expect(page.getByText("A-skips")).toHaveCount(0);
  await expect(page.getByText("4 × 100 m strides with walk-back")).toHaveCount(0);
  await expect(page.getByText("Active drills")).toHaveCount(0);
  await expect(page.getByText("Pre-warm-up")).toHaveCount(0);
  await expect(page.getByText("1.55")).toHaveCount(0);
  if (process.env.RIO_SHOTS) {
    await page.setViewportSize({ width: 1280, height: 1000 });
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/easy-warmup-desktop.png` });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/easy-warmup-phone.png` });
  }
  await expect(page.locator(".rio-session-log")).toHaveCount(0);
  await expect(page.getByText("Log", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Behind" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Done" })).toHaveCount(0);
  await expect(page.getByText("Times save as you type.")).toHaveCount(0);
  await expect(page.getByLabel("Rep 1")).toHaveCount(0);
  await expect(page.getByLabel("Time", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Result")).toHaveCount(0);
  await page.reload();
  await expect(page).toHaveURL(/\/session\?date=2026-11-12$/);
  await expect(page.getByText("Run at 7:45 per mile")).toBeVisible();
  await expect(page.getByRole("button", { name: "Done" })).toHaveCount(0);
});

test("no-watch shows Done and the confirm dialog only when a time is entered", async ({ page }) => {
  await install(page, { session: "done" });
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  await expect(page.getByRole("region", { name: "Workout" }).getByRole("button", { name: "Done" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Couldn't finish" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Add a time" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Behind" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "On track" })).toHaveCount(0);
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByText("Choose behind, on target, or ahead.")).toHaveCount(0);
  await page.getByRole("button", { name: "Add a time" }).click();
  await page.getByLabel("Time", { exact: true }).fill("1:12.4");
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByText("Confirm this workout before the plan changes.")).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByText("Confirm this workout before the plan changes.")).toHaveCount(0);
});

test("double-clicking Couldn't finish saves once and does not show a stale-season error", async ({ page }) => {
  const watchless = { count: 0 };
  await install(page, { session: "done", watchless, delay: 400 });
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  const missed = page.getByRole("button", { name: "Couldn't finish" });
  await missed.dblclick();
  await expect.poll(() => watchless.count).toBe(1);
  await expect(page.getByText("another tab")).toHaveCount(0);
  await expect.poll(() => watchless.count).toBe(1);
});

test("a rare win springs once and every other result number is instant", async ({ page }) => {
  await install(page, { session: "quality", summary: "70.4, 71.0 · smashing" });
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  const figure = page.locator(".rio-result-figure");
  await expect(figure).toHaveText("70.4, 71.0 · smashing");
  await expect(page.locator(".rio-result-num")).toHaveClass(/is-rare/);
  await expect(page.locator(".rio-win-burst i")).toHaveCount(5);
  const name = await figure.evaluate((el) => getComputedStyle(el).animationName);
  expect(name).toContain("rio-win-spring");

  await page.reload();
  await expect(page.locator(".rio-result-figure")).toHaveText("70.4, 71.0 · smashing");
  await expect(page.locator(".rio-win-burst")).toHaveCount(0);
  await expect(page.locator(".rio-result-num")).not.toHaveClass(/is-rare/);
});

test("an on-track result does not spring or burst", async ({ page }) => {
  await install(page, { session: "quality", summary: "74.0 · on_track" });
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  await expect(page.locator(".rio-result-figure")).toHaveText("74.0 · on_track");
  await expect(page.locator(".rio-win-burst")).toHaveCount(0);
  await expect(page.locator(".rio-result-num")).not.toHaveClass(/is-rare/);
});

test("reduced motion shows the rare-win number with no spring", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await install(page, { session: "quality", summary: "70.4, 71.0 · smashing" });
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  const figure = page.locator(".rio-result-figure");
  await expect(figure).toHaveText("70.4, 71.0 · smashing");
  await expect(page.locator(".rio-win-burst")).toHaveCount(0);
  const transform = await figure.evaluate((el) => getComputedStyle(el).transform);
  expect(transform === "none" || transform === "matrix(1, 0, 0, 1, 0, 0)").toBeTruthy();
});

test("pasted splits show as chips and do not save until they are confirmed", async ({ page }) => {
  const posted = { count: 0, texts: [] as string[] };
  await install(page, { session: "quality", posted, confirmAdapt: false });
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  await page.getByRole("button", { name: "Got it" }).click();
  await page.getByLabel("Rep 1").fill("70");
  await expect.poll(() => posted.count).toBe(1);

  await page.getByLabel("Paste splits").fill("70.5, 71.0, 72");
  const chips = page.getByRole("list", { name: "Pasted splits" });
  await expect(chips.getByRole("listitem")).toHaveText(["70.5", "71.0", "72"]);
  await expect(page.getByText("Paste the rep times. Nothing is saved until you confirm.")).toBeVisible();
  await page.waitForTimeout(500);
  await expect.poll(() => posted.count).toBe(1);
  await page.getByRole("button", { name: "Confirm splits" }).click();
  await expect.poll(() => posted.count).toBe(2);
  await expect.poll(() => posted.texts[1]).toBe("70.5, 71, 72");
  await expect(page.getByLabel("Rep 1")).toHaveValue("70.5");
  await expect(page.getByLabel("Rep 2")).toHaveValue("71");
  await expect(page.getByLabel("Rep 3")).toHaveValue("72");
  await expect(chips).toHaveCount(0);

  await page.getByLabel("Rep 1").focus();
  await page.getByLabel("Rep 1").evaluate((el, text) => {
    const data = new DataTransfer();
    data.setData("text/plain", text);
    const event = new ClipboardEvent("paste", { bubbles: true, cancelable: true });
    Object.defineProperty(event, "clipboardData", { value: data });
    el.dispatchEvent(event);
  }, "1:12.4, 1:13.0");
  await expect(page.getByLabel("Rep 1")).toHaveValue("70.5");
  await expect(page.getByRole("list", { name: "Pasted splits" }).getByRole("listitem").first()).toContainText("1:12.4");
  await expect.poll(() => posted.count).toBe(2);
  await page.locator(".rio-result").getByRole("button", { name: "Clear" }).click();
  await expect(page.getByRole("list", { name: "Pasted splits" })).toHaveCount(0);
  await expect.poll(() => posted.count).toBe(2);

  await page.getByLabel("Paste splits").fill("1:12, 1:75");
  await expect(page.getByText("That is not a time.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm splits" })).toBeDisabled();
  await expect.poll(() => posted.count).toBe(2);

  await page.getByLabel("Paste splits").fill("71 72 73 74 75 76 77");
  await expect(page.getByText("This workout has 6 reps.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm splits" })).toBeDisabled();
  await expect.poll(() => posted.count).toBe(2);
});

test("confirm reps shows lap roles and undo restores the original laps", async ({ page }) => {
  await install(page, { session: "quality", autoLaps: true });
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  await expect(page.getByText("Lap 1 · warm-up")).toBeVisible();
  await expect(page.getByText("Lap 2 · work")).toBeVisible();
  await expect(page.getByText("Lap 3 · rest")).toBeVisible();
  await expect(page.getByText("Lap 5 · cool-down")).toBeVisible();
  await expect(page.getByText("Auto-laps combined into one run")).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByText("Auto-laps combined into one run")).toHaveCount(0);
  await expect(page.getByText("Lap 1 · warm-up")).toBeVisible();
});

test("a filled session shows the classification check without blocking the result form", async ({ page }) => {
  await install(page, { session: "quality", autoLaps: true, classified: true });
  await signIn(page);
  await page.goto("/session?date=2026-11-10");
  await expect(page.getByText("Read as: Speed endurance")).toBeVisible();
  await expect(page.getByRole("button", { name: "Looks right" })).toBeVisible();
  await page.getByRole("button", { name: "Fix laps" }).click();
  await expect(page.getByLabel("Lap 1 role")).toBeVisible();
  await expect(page.getByLabel("Paste splits")).toBeVisible();
  await page.getByLabel("Paste splits").fill("70 71 72 73 74 75");
  await expect(page.getByRole("button", { name: "Confirm splits" })).toBeEnabled();
});

test("an extra activity has no Done form", async ({ page }) => {
  await install(page, { session: "quality" });
  await signIn(page);
  await page.goto("/session?activity=extra-1");
  await expect(page.getByRole("heading", { name: "Wednesday" })).toBeVisible();
  await expect(page.getByRole("main").getByText("Activity", { exact: true })).toBeVisible();
  await expect(page.getByText("Shakeout")).toBeVisible();
  await expect(page.getByRole("button", { name: "Done" })).toHaveCount(0);
  await expect(page.getByText("Result")).toHaveCount(0);
});
