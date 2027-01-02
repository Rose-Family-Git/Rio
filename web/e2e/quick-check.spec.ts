import { expect, test, type Page, type Route } from "@playwright/test";

const PACE = "The pace rule is today's race time, and the input is 1:58.0.";
const EASED = "eased: quick check";
const MEDICAL = "This is not a diagnosis. See a clinician if you are worried.";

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

type Kind = "quality" | "easy" | "other" | "locked" | "race";

function sessionBody(kind: Kind) {
  const other = kind === "other";
  const race = kind === "race";
  const quality = kind !== "easy";
  const day = other ? "2026-11-12" : "2026-11-10";
  const weekday = other ? "Thursday" : "Tuesday";
  const template = race ? "rr_800_r0_x1" : quality ? "se_400_r90_x6" : "aer_8000_r0_x1";
  const codes = kind === "locked" ? ["phase_4", "coach_session_locked"] : ["phase_4"];
  return {
    date: day,
    session: {
      date: day,
      day_of_week: weekday,
      template_id: template,
      week_number: 1,
      reason_codes: race ? ["phase_8", "smaller_race"] : codes,
    },
    actual: null,
    quality: quality,
    note: null,
    viewed: false,
    digest: "digest-1",
    label: quality ? "6 × 400 m near goal 800 pace, 90 s rest" : "Session",
    purpose: quality ? "build" : "recover",
    why_today: {
      line: quality ? "Today is speed endurance." : "This easy day protects the work.",
      reason_code: quality ? "why_family_speed_endurance" : "why_family_aerobic",
      family: quality ? "speed_endurance" : "aerobic",
    },
    pace_why: {
      line: PACE,
      reason_code: "pace_progress_today_800",
      rule: "today's race time",
      input: "1:58.0",
    },
    structure: quality ? "6 × 400 m, 90 s rest" : "One continuous easy run.",
    target: "Hit the session.",
    reasons: ["Phase 4"],
    shown_date: day,
    prescription: quality
      ? { line: "6 × 400 m @ 71.2 s, 90 s rest", tolerance: "68.0-74.4 s", block: "12:06.0" }
      : { line: "Run at 7:45 per mile", tolerance: "", block: "" },
    logging: "times",
    confirm_adapt: false,
    show_id: false,
    boxes: quality ? 6 : 0,
    targets: quality ? ["71.2", "71.2", "71.2", "71.2", "71.2", "71.2"] : [],
    seed: quality ? [null, null, null, null, null, null] : [],
    summary: "",
    match: null,
    heart_rate: "",
    undo: false,
    rest: false,
    ...(race ? { race: { line: "1:55.0" }, race_today: { line: "1:55.0" } } : {}),
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(
  page: Page,
  kind: Kind,
  calls: { path: string; body?: unknown }[],
  reply: "ease" | "sick" | "fine" | "refused" = "ease",
) {
  let signed = false;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me" || path === "/auth/session") {
      if (!signed && path === "/auth/me") return json(route, { detail: "Sign in again." }, 401);
      return json(route, { ...athlete, signed_in: true });
    }
    if (path === "/auth/google") return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
    }
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/home") {
      return json(route, {
        today: athlete.today,
        athlete,
        hello: "Hey Ada",
        strava_offer: false,
        copy: "",
        season: null,
        next_session: athlete.next_session,
      });
    }
    if (path === "/seasons/current") {
      return json(route, {
        today: athlete.today,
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
    if (path.startsWith("/sessions/")) return json(route, sessionBody(kind));
    if (path === "/activities") return json(route, { rows: [], all: [], logged: [] });
    if (path === "/bike") return json(route, { offer: false, swapped: false });
    if (path === "/quick-check") {
      const sent = route.request().postDataJSON() as { answer?: string };
      calls.push({ path, body: sent });
      if (reply === "sick") {
        return json(route, {
          ok: true,
          changed: true,
          reason_code: "quick_check_sick",
          date: athlete.today,
          template_id: "se_400_r90_x6",
          from_template: "se_400_r90_x6",
          offer: { reason_code: "missed_moved", to: "2026-11-11", day_of_week: "Wednesday" },
          pace_line: null,
        });
      }
      if (reply === "fine" || reply === "refused") {
        return json(route, {
          ok: true,
          changed: false,
          reason_code: reply === "fine" ? "quick_check_fine" : "quick_check_refused",
          date: athlete.today,
          template_id: reply === "fine" ? "se_400_r90_x6" : null,
          from_template: reply === "fine" ? "se_400_r90_x6" : null,
          offer: null,
          pace_line: null,
        });
      }
      const answer = sent.answer === "sleep" ? "sleep" : "legs";
      return json(route, {
        ok: true,
        changed: true,
        reason_code: `quick_check_${answer}`,
        date: athlete.today,
        template_id: "se_300_r75_x8",
        from_template: "se_400_r90_x6",
        offer: null,
        pace_line: EASED,
      });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

async function signIn(page: Page) {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill("ada@example.com");
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
  await page.waitForURL("**/home");
}

async function openSession(page: Page, day = "2026-11-10") {
  await page.goto(`/session?date=${day}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

test("legs and sleep ease today and the pace line says eased: quick check", async ({ page }) => {
  const calls: { path: string; body?: unknown }[] = [];
  await install(page, "quality", calls, "ease");
  await signIn(page);
  await openSession(page);
  await expect(page.getByRole("region", { name: "Quick check" })).toBeVisible();
  await expect(page.getByText(MEDICAL)).toHaveCount(0);
  await expect(page.getByText(PACE)).toBeVisible();
  await expect(page.getByText(EASED)).toHaveCount(0);

  await page.getByRole("button", { name: "Heavy legs" }).click();
  await expect(page.locator(".rio-pace-why")).toHaveText(EASED);
  expect(calls.map((item) => item.path)).toEqual(["/quick-check"]);
  expect(calls[0]?.body).toEqual({ answer: "legs" });
  expect(calls.some((item) => item.path === "/seasons/current/move")).toBe(false);

  await page.getByRole("button", { name: "Poor sleep" }).click();
  await expect(page.locator(".rio-pace-why")).toHaveText(EASED);
  expect(calls[1]?.body).toEqual({ answer: "sleep" });
});

test("sick shows the move offer and does not move the session", async ({ page }) => {
  const calls: { path: string; body?: unknown }[] = [];
  await install(page, "quality", calls, "sick");
  await signIn(page);
  await openSession(page);
  await page.getByRole("button", { name: "Feeling sick" }).click();
  await expect(page.getByText("You can move this session to Wednesday.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Move session to Wednesday" })).toBeVisible();
  await expect(page.getByText(MEDICAL)).toBeVisible();
  await expect(page.locator(".rio-pace-why")).toHaveText(PACE);
  await expect(page.getByText(EASED)).toHaveCount(0);
  expect(calls.map((item) => item.path)).toEqual(["/quick-check"]);
  expect(calls[0]?.body).toEqual({ answer: "sick" });
});

test("fine leaves the pace line as written", async ({ page }) => {
  const calls: { path: string; body?: unknown }[] = [];
  await install(page, "quality", calls, "fine");
  await signIn(page);
  await openSession(page);
  await page.getByRole("button", { name: "Ready to run" }).click();
  await expect(page.getByText("Today stays as written.")).toBeVisible();
  await expect(page.locator(".rio-pace-why")).toHaveText(PACE);
  expect(calls[0]?.body).toEqual({ answer: "fine" });
});

test("a refused check does not ease the pace line", async ({ page }) => {
  const calls: { path: string; body?: unknown }[] = [];
  await install(page, "quality", calls, "refused");
  await signIn(page);
  await openSession(page);
  await page.getByRole("button", { name: "Heavy legs" }).click();
  await expect(page.getByText("This session is already at its lightest version — staying as written.")).toBeVisible();
  await expect(page.locator(".rio-pace-why")).toHaveText(PACE);
  await expect(page.getByText(EASED)).toHaveCount(0);
});

test("a coach lock shows no eased change", async ({ page }) => {
  const calls: { path: string; body?: unknown }[] = [];
  await install(page, "locked", calls, "ease");
  await signIn(page);
  await openSession(page);
  await expect(page.getByText(PACE)).toBeVisible();
  await expect(page.getByRole("region", { name: "Quick check" })).toHaveCount(0);
  await expect(page.getByText(EASED)).toHaveCount(0);
});

test("a race day shows no eased change", async ({ page }) => {
  const calls: { path: string; body?: unknown }[] = [];
  await install(page, "race", calls, "ease");
  await signIn(page);
  await openSession(page);
  await expect(page.getByText(PACE)).toBeVisible();
  await expect(page.getByRole("region", { name: "Quick check" })).toHaveCount(0);
  await expect(page.getByText(EASED)).toHaveCount(0);
});

test("an easy day has no quick check", async ({ page }) => {
  const calls: { path: string; body?: unknown }[] = [];
  await install(page, "easy", calls);
  await signIn(page);
  await openSession(page);
  await expect(page.getByRole("region", { name: "Quick check" })).toHaveCount(0);
  await expect(page.getByText(MEDICAL)).toHaveCount(0);
});

test("a quality day that is not today has no quick check", async ({ page }) => {
  const calls: { path: string; body?: unknown }[] = [];
  await install(page, "other", calls);
  await signIn(page);
  await openSession(page, "2026-11-12");
  await expect(page.getByRole("heading", { name: "Thursday" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Quick check" })).toHaveCount(0);
});
