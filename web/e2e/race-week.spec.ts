import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-12-12",
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false },
};

const season = {
  today: "2026-12-12",
  inputs: {
    current_time: "2:02.9",
    start_date: "2026-11-21",
    goal_time: "1:55.0",
    goal_date: "2026-12-12",
  },
};

function item(id: string, label: string, when: string | null, minutes: number | null, ticked = false) {
  return {
    id,
    group: minutes == null ? "prep" : "morning",
    label,
    ticked,
    when,
    minutes_before: minutes,
  };
}

function card(start: string | null, ticked: string[] = []) {
  const clock = start != null;
  return {
    visible: true,
    heading: "Race week",
    event: "Goal 800",
    goal_date: "2026-12-12",
    shown_date: "2026-12-12",
    offset: 0,
    label: "Race day",
    start_time: start,
    start_hint: clock ? "" : "Add the start time to see clock times.",
    reason_codes: ["race_checklist_goal", "race_checklist_window", clock ? "race_checklist_clock" : "race_checklist_clock_waiting"],
    groups: [
      { id: "prep", title: "This week" },
      { id: "morning", title: "Race morning" },
    ],
    items: [
      item("kit", "Lay out spikes, kit, and bib", null, null, ticked.includes("kit")),
      item("jog", "Easy jog", clock ? "09:15" : "45 min before", 45),
      item("line", "Walk to the line", clock ? "09:55" : "5 min before", 5),
    ],
  };
}

const home = {
  today: "2026-12-12",
  athlete,
  hello: "Hey, Ada",
  strava_offer: false,
  copy: "",
  season: {
    inputs: season.inputs,
    digest: "abc",
    view: { days_remaining: 0, phase: "8", mark: null, focus: "Race week" },
    phase: null,
    pace_status: "No runs yet",
    next: {
      date: "2026-12-12",
      shown_date: "2026-12-12",
      day_of_week: "Saturday",
      template_id: "rr_800_r0_x1",
      label: "800 m race",
      facts: { distance: "800 m", pace: "Race", rest: "—", reps: "1" },
      prescription: { line: "800 m race" },
    },
    upcoming: [],
    next_days: [],
    notes: [],
  },
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, raceWeek: unknown) {
  let signed = false;
  let current = raceWeek;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me") {
      if (!signed) return json(route, { detail: "Sign in again." }, 401);
      return json(route, { ...athlete, next_session: "2026-12-12" });
    }
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
    }
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/seasons/current") return json(route, season);
    if (path === "/heart-rate") return json(route, { no_monitor: true, resting_hr: null, max_hr: null, zones: [] });
    if (path === "/home") return json(route, { ...home, race_week: current });
    if (path === "/seasons/current/race-checklist" && route.request().method() === "POST") {
      const body = route.request().postDataJSON() as { id?: string; ticked?: boolean; start_time?: string };
      const shown = card(
        "start_time" in body ? body.start_time || null : (current as { start_time: string | null }).start_time,
        body.id === "kit" && body.ticked ? ["kit"] : (current as { items: { id: string; ticked: boolean }[] }).items.filter((item) => item.ticked).map((item) => item.id),
      );
      current = shown;
      return json(route, { ...shown, reason_code: "race_checklist_ticked" });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

async function signIn(page: Page) {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill("ada@example.com");
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/home$/);
}

test("race week shows on race day, a tick stays, and a start time shows the clock", async ({ page }) => {
  await install(page, card(null));
  await signIn(page);
  const list = page.getByRole("region", { name: "Race week" });
  await expect(list.getByRole("heading", { name: "Race week" })).toBeVisible();
  await expect(list.getByText("Goal 800 · 2026-12-12")).toBeVisible();
  await expect(list.getByText("Race day")).toBeVisible();
  await expect(list.getByText("45 min before")).toBeVisible();
  await expect(list.getByText("Add the start time to see clock times.")).toBeVisible();
  const kit = list.getByRole("checkbox", { name: "Lay out spikes, kit, and bib" });
  await kit.click();
  await expect(kit).toBeChecked();
  await page.reload();
  await expect(page.getByRole("checkbox", { name: "Lay out spikes, kit, and bib" })).toBeChecked();
  await page.getByLabel("Start time").fill("10:00");
  await expect(page.getByRole("region", { name: "Race week" }).getByText("09:15")).toBeVisible();
  await expect(page.getByText("45 min before")).toHaveCount(0);
  await expect(page.getByText("Add the start time to see clock times.")).toHaveCount(0);
});

test("the checklist is gone when today is outside race week", async ({ page }) => {
  await install(page, {
    visible: false,
    heading: "Race week",
    event: "Goal 800",
    goal_date: "2026-12-12",
    shown_date: "2026-12-12",
    offset: 1,
    label: "The day after the race",
    start_time: null,
    start_hint: "",
    reason_codes: ["race_checklist_goal", "race_checklist_after"],
    groups: [],
    items: [],
  });
  await signIn(page);
  await expect(page.getByRole("heading", { name: /days to/ })).toBeVisible();
  await expect(page.getByRole("region", { name: "Race week" })).toHaveCount(0);
  await expect(page.getByText("45 min before")).toHaveCount(0);
});
