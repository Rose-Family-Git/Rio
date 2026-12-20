import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-10",
  next_session: "2026-11-10",
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false, units: "miles" },
};

const session = {
  date: "2026-11-10",
  session: {
    date: "2026-11-10",
    day_of_week: "Tuesday",
    template_id: "se_400_r90_x6",
    week_number: 1,
  },
  actual: null,
  quality: true,
  note: null,
  viewed: true,
  digest: "digest-1",
  label: "6 × 400 m near goal 800 pace, 90 s rest",
  purpose: "build",
  why_today: {
    line: "Today is speed endurance because phase 4, Speed endurance arrives, trains speed endurance and aerobic power.",
    reason_code: "why_family_speed_endurance",
    family: "speed_endurance",
  },
  pace_why: {
    line: "The pace rule is today's race time, and the input is 1:58.0.",
    reason_code: "pace_progress_today_800",
    rule: "today's race time",
    input: "1:58.0",
  },
  structure: "6 × 400 m, 90 s rest",
  target: "Hit the session.",
  reasons: ["Phase 4"],
  shown_date: "2026-11-10",
  prescription: { line: "6 × 400 m @ 71.2 s, 90 s rest", tolerance: "68.0-74.4 s", block: "12:06.0", average: "71.2 s" },
  logging: "times",
  confirm_adapt: true,
  show_id: false,
  boxes: 6,
  targets: ["71.2", "71.2", "71.2", "71.2", "71.2", "71.2"],
  rest: false,
  seed: [null, null, null, null, null, null],
  seed_from_strava: false,
  summary: "",
  match: null,
  heart_rate: "",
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
    if (path === "/auth/me" || path === "/auth/session") return json(route, athlete);
    if (path === "/home") {
      return json(route, {
        today: "2026-11-10",
        athlete,
        hello: "Hey, Ada",
        strava_offer: false,
        copy: "",
        season: {
          inputs: { current_time: "2:02.9", start_date: "2026-04-19", goal_time: "1:55.0", goal_date: "2027-03-19" },
          digest: "abc",
          view: { days_remaining: 130, phase: "4", mark: null, focus: "Speed endurance" },
          phase: { collapsed: "Phase 4", panel: { headline: "Phase 4", focus: "Speed endurance", days: [], steps: [], marks: "", note: "" } },
          pace_status: "No runs yet",
          next: {
            date: "2026-11-10",
            shown_date: "2026-11-10",
            day_of_week: "Tuesday",
            template_id: "se_400_r90_x6",
            label: "6 × 400 m near goal 800 pace, 90 s rest",
            facts: { distance: "400 m", pace: "Near goal 800", rest: "90 s", reps: "6" },
            prescription: { line: "6 × 400 m @ 71.2 s, 90 s rest", tolerance: "", block: "" },
          },
          upcoming: [],
          next_days: [],
          notes: [],
        },
      });
    }
    if (path === "/seasons/current") {
      return json(route, {
        today: "2026-11-10",
        inputs: { current_time: "2:02.9", start_date: "2026-04-19", goal_time: "1:55.0", goal_date: "2027-03-19" },
        plan: { sessions: [{ date: "2026-11-10", template_id: "se_400_r90_x6" }] },
      });
    }
    if (path.startsWith("/sessions/")) return json(route, session);
    if (path === "/heart-rate") return json(route, { no_monitor: true, resting_hr: null, max_hr: null, zones: [] });
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("home and session show today's stretch and recovery without opening a disclosure", async ({ page }) => {
  await install(page);
  await page.goto("/home");
  await expect(page.getByRole("link", { name: "Today's stretches" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Today's recovery" })).toBeVisible();
  await page.goto("/session?date=2026-11-10");
  await expect(page.getByRole("tab", { name: "Workout" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("link", { name: "Today's stretches" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Today's recovery" })).toBeVisible();
});
