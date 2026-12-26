import { expect, test, type Page, type Route } from "@playwright/test";

const goal = "2026-11-21";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  prefs: { intro_seen: true, date_format: "iso", units: "miles", confirm_adapt: false },
};

const inputs = {
  current_time: "2:05.0",
  start_date: "2026-11-08",
  goal_time: "1:58.0",
  goal_date: goal,
};

type Cell = { date: string; in_month: boolean; day: number; label: string; template_id: string; today: boolean };
type Race = { id: string; date: string; meters: number; name?: string };

const speed: Cell = { date: "2026-11-10", in_month: true, day: 10, label: "Speed", template_id: "se_400_r90_x6", today: false };
const easy: Cell = { date: "2026-11-03", in_month: true, day: 3, label: "Easy", template_id: "aer_8000_r0_x1", today: false };
const raceDay: Cell = { date: goal, in_month: true, day: 21, label: "Race", template_id: "rr_800_r0_x1", today: false };

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, today: string) {
  let signed = false;
  let digest = "digest-1";
  let races: Race[] = [];
  let actuals: Record<string, object> = {};
  const cells: Record<string, Cell> = {
    [speed.date]: { ...speed, today: speed.date === today },
    [easy.date]: { ...easy, today: easy.date === today },
    [goal]: { ...raceDay, today: goal === today },
  };
  const originals = clone(cells);

  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/auth/me") {
      if (!signed) return json(route, { detail: "Sign in again." }, 401);
      return json(route, { ...athlete, today, prefs: { ...athlete.prefs, today } });
    }
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
    }
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/seasons/current" && method === "GET") {
      return json(route, {
        today,
        inputs,
        digest,
        marks: {},
        actuals,
        plan: { races, sessions: Object.values(cells).map((cell) => ({ date: cell.date, template_id: cell.template_id })) },
      });
    }
    if (path === "/plan") {
      return json(route, {
        inputs,
        digest,
        marks: {},
        prefs: { ...athlete.prefs, today },
        months: ["2026-11-01"],
        month: "2026-11",
        month_title: "November 2026",
        calendar: [Object.values(cells)],
        weeks: [
          { week: 1, phase: "4", status: "current", days_remaining: 11, meters: 0, volume: "0 m" },
          { week: 2, phase: "8", status: "upcoming", days_remaining: 0, meters: 0, volume: "0 m" },
        ],
        sessions: [
          {
            date: speed.date,
            shown_date: speed.date,
            day_of_week: "Tuesday",
            week_number: 1,
            template_id: cells[speed.date]?.template_id,
            label: cells[speed.date]?.label,
            reason_codes: ["phase_4"],
          },
          {
            date: goal,
            shown_date: goal,
            day_of_week: "Saturday",
            week_number: 2,
            template_id: "rr_800_r0_x1",
            label: "800 m race",
            reason_codes: ["phase_8", "race_on_goal_date"],
          },
        ],
        actuals,
        pace_status: "No runs yet",
      });
    }
    if (path === "/seasons/current/races" && method === "POST") {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      expect(Object.keys(body).sort()).toEqual(body.name ? ["date", "meters", "name"] : ["date", "meters"]);
      expect(JSON.stringify(body)).not.toMatch(/score|probability|readiness/);
      digest = "digest-2";
      const race: Race = { id: "r1", date: String(body.date), meters: Number(body.meters) };
      if (typeof body.name === "string") race.name = body.name;
      races = [race];
      const day = cells[race.date];
      if (day) {
        day.template_id = `rr_${race.meters}_r0_x1`;
        day.label = "Race";
      }
      return json(route, { reason_code: "smaller_race_added", digest, committed: true, race });
    }
    const move = path.match(/^\/seasons\/current\/races\/([^/]+)$/);
    if (move && method === "PATCH") {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      expect(Object.keys(body)).toEqual(["date"]);
      expect(JSON.stringify(body)).not.toMatch(/score|probability|readiness/);
      const next = String(body.date);
      const current = races[0];
      if (!current) return json(route, { detail: "That race is not on the plan." }, 400);
      const previous = cells[current.date];
      const target = cells[next];
      if (previous && originals[current.date]) Object.assign(previous, originals[current.date], { today: current.date === today });
      if (target) {
        target.template_id = `rr_${current.meters}_r0_x1`;
        target.label = "Race";
      }
      current.date = next;
      digest = "digest-3";
      return json(route, { reason_code: "smaller_race_moved", digest, committed: true, race: current });
    }
    if (move && method === "DELETE") {
      const current = races[0];
      if (current && cells[current.date] && originals[current.date]) {
        Object.assign(cells[current.date], originals[current.date], { today: current.date === today });
      }
      races = [];
      digest = "digest-4";
      return json(route, { reason_code: "smaller_race_deleted", digest, committed: true, race: null });
    }
    if (path === "/seasons/current/race-time" && method === "POST") {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      expect(Object.keys(body).sort()).toEqual(["date", "time"]);
      expect(JSON.stringify(body)).not.toMatch(/score|probability|readiness/);
      actuals = {
        [String(body.date)]: {
          template_id: "rr_800_r0_x1",
          text: body.time,
          kind: "race",
          source: "rio",
          committed: true,
          numbers: [121.4],
        },
      };
      digest = "digest-5";
      return json(route, { reason_code: "race_time_logged", digest, committed: true, pb: false });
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

test("add, move, and delete a race from calendar cells", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await install(page, "2026-11-10");
  await signIn(page);
  await page.goto("/plan");
  await expect(page.getByTestId("race-time-form")).toHaveCount(0);
  await expect(page.locator('a[data-date="2026-11-21"]')).toBeVisible();
  await expect(page.getByRole("button", { name: "Add race on 2026-11-21" })).toHaveCount(0);
  await expect(page.locator('a[data-date="2026-11-10"]')).toHaveAttribute("href", "/session?date=2026-11-10");
  const width = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    client: document.documentElement.clientWidth,
  }));
  expect(width.scroll).toBeLessThanOrEqual(width.client + 1);

  await page.getByRole("button", { name: "Add race", exact: true }).click();
  await page.getByRole("button", { name: "Add race on 2026-11-10" }).click();
  const dialog = page.getByTestId("add-race");
  await expect(dialog.getByRole("heading", { name: "Add a race" })).toBeVisible();
  await dialog.getByLabel("Name").fill("Club 400");
  await dialog.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "Move race on 2026-11-10" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Delete race on 2026-11-10" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Add race on 2026-11-10" })).toHaveCount(0);

  await page.getByRole("button", { name: "Move race on 2026-11-10" }).click();
  await expect(page.getByText("Pick another day for this race.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Place race on 2026-11-21" })).toHaveCount(0);
  await page.getByRole("button", { name: "Place race on 2026-11-03" }).click();
  await expect(page.getByRole("button", { name: "Delete race on 2026-11-03" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Add race", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Add race on 2026-11-10" })).toHaveCount(0);

  await page.getByRole("button", { name: "Delete race on 2026-11-03" }).click();
  await expect(page.getByRole("button", { name: "Add race", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Delete race on 2026-11-03" })).toHaveCount(0);
});

test("the time form is on the race day and the recap shows the time", async ({ page }) => {
  await install(page, goal);
  await signIn(page);
  await page.goto("/plan");
  const form = page.getByTestId("race-time-form");
  await expect(form).toBeVisible();
  await expect(form).toHaveAttribute("data-date", goal);
  await form.getByLabel("The time you ran, like 2:02.00.").fill("2:01.40");
  await form.getByRole("button", { name: "Save time" }).click();
  await expect(form.getByLabel("The time you ran, like 2:02.00.")).toHaveValue("2:01.40");
  await page.getByRole("radio", { name: "This week" }).click();
  await expect(page.getByTestId("recap-race-time")).toHaveText("2:01.40");
});

test("the time form stays up after the race day", async ({ page }) => {
  await install(page, "2026-11-22");
  await signIn(page);
  await page.goto("/plan");
  await expect(page.getByTestId("race-time-form")).toBeVisible();
  await expect(page.getByTestId("race-time-form")).toHaveAttribute("data-date", goal);
});
