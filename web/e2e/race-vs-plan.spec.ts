import { expect, test, type Page, type Route } from "@playwright/test";

const goal = "2026-11-21";
const swappedDay = "2026-11-19";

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

const GAP = "Your splits were slower than the plan, so a later session changed.";
const KEPT = "The plan is back to what it was before the swap.";
const SWAP_WHY = "This session was swapped after the race.";

function session(date: string, weekday: string, week: number, template: string, label: string, codes: string[]) {
  return {
    date,
    shown_date: date,
    day_of_week: weekday,
    week_number: week,
    template_id: template,
    label,
    reason_codes: codes,
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, today: string) {
  let signed = false;
  let digest = "digest-1";
  let actuals: Record<string, object> = {};
  let swapped = true;
  let adjustPosts = 0;
  let timePosts = 0;
  const seen: unknown[] = [];

  await page.exposeFunction("rioRacePosts", () => ({ adjustPosts, timePosts, seen }));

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
    const thursday = session(swappedDay, "Thursday", 2, "se_300_r75_x8", "Speed", [
      "phase_4",
      ...(swapped ? ["race_adjust_swapped"] : []),
    ]);
    const race = session(goal, "Saturday", 2, "rr_800_r0_x1", "800 m race", ["phase_8", "race_on_goal_date"]);
    const planBody = {
      inputs,
      digest,
      marks: {},
      prefs: { ...athlete.prefs, today },
      months: ["2026-11-01"],
      month: "2026-11",
      month_title: "November 2026",
      calendar: [[{ date: goal, in_month: true, day: 21, label: "Race", template_id: "rr_800_r0_x1", today: goal === today }]],
      weeks: [
        { week: 1, phase: "4", status: "past", days_remaining: 0, meters: 0, volume: "0 m" },
        { week: 2, phase: "8", status: "current", days_remaining: 0, meters: 0, volume: "0 m" },
      ],
      sessions: [thursday, race],
      actuals,
      pace_status: "No runs yet",
    };
    if (path === "/seasons/current" && method === "GET") {
      return json(route, {
        today,
        inputs,
        digest,
        marks: {},
        actuals,
        plan: { sessions: [thursday, race] },
      });
    }
    if (path === "/plan") return json(route, planBody);
    if (path === "/seasons/current/race-time" && method === "POST") {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      timePosts += 1;
      seen.push(body);
      expect(Object.keys(body).sort()).toEqual(["date", "time"]);
      expect(JSON.stringify(body)).not.toMatch(/score|probability|readiness|mark/);
      actuals = {
        [String(body.date)]: {
          template_id: "rr_800_r0_x1",
          text: body.time,
          kind: "race",
          source: "rio",
          committed: true,
        },
      };
      digest = "digest-time";
      return json(route, { reason_code: "race_time_logged", digest, committed: true, pb: false });
    }
    if (path === "/seasons/current/race-adjustment" && method === "POST") {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      adjustPosts += 1;
      seen.push(body);
      expect(JSON.stringify(body)).not.toMatch(/score|probability|readiness|mark/);
      if (body.keep === "Keep my plan") {
        expect(Object.keys(body)).toEqual(["keep"]);
        swapped = false;
        digest = "digest-kept";
        return json(route, {
          reason_code: "race_adjust_kept",
          reason_codes: ["race_adjust_kept"],
          committed: true,
          digest,
        });
      }
      expect(Object.keys(body).sort()).toEqual(["date", "splits", "time"]);
      expect(body.splits).toEqual(["28.4", "59.0", "1:31.0", "2:05.0"]);
      actuals = {
        [String(body.date)]: {
          template_id: "rr_800_r0_x1",
          text: body.time,
          kind: "race",
          source: "rio",
          committed: true,
        },
      };
      swapped = true;
      digest = "digest-adjust";
      return json(route, {
        reason_code: "race_adjust_swapped",
        reason_codes: ["race_adjust_swapped"],
        keep: "Keep my plan",
        committed: true,
        digest,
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
}

test("the final time saves with no splits", async ({ page }) => {
  await install(page, goal);
  await signIn(page);
  await page.goto("/plan");
  const form = page.getByTestId("race-time-form");
  await expect(form.getByTestId("race-vs-plan")).toHaveText("Your race vs plan");
  await form.getByLabel("The time you ran, like 2:02.00.").fill("2:01.40");
  await form.getByRole("button", { name: "Save time" }).click();
  await expect(form.getByLabel("The time you ran, like 2:02.00.")).toHaveValue("2:01.40");
  await expect(form.getByTestId("race-gap-line")).toHaveCount(0);
  await expect(form.getByRole("button", { name: "Keep my plan" })).toHaveCount(0);
  const posts = await page.evaluate(
    () => (window as unknown as { rioRacePosts: () => Promise<{ timePosts: number; adjustPosts: number }> }).rioRacePosts(),
  );
  expect(posts.timePosts).toBe(1);
  expect(posts.adjustPosts).toBe(0);
});

test("splits save the time, show the gap line and Keep my plan, and a swapped day has a why line", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await install(page, goal);
  await signIn(page);
  await page.goto("/plan");
  await page.getByRole("radio", { name: "This week" }).click();
  await expect(page.getByTestId("race-adjust-why")).toHaveCount(1);
  await expect(page.getByTestId("race-adjust-why")).toHaveText(SWAP_WHY);

  const form = page.getByTestId("race-time-form");
  await form.getByLabel("The time you ran, like 2:02.00.").fill("2:05.00");
  await form.getByLabel("200 m").fill("28.4");
  await form.getByRole("button", { name: "Save time" }).click();
  await expect(form.getByText("Enter all four splits, or leave them blank.")).toBeVisible();
  const partial = await page.evaluate(
    () => (window as unknown as { rioRacePosts: () => Promise<{ timePosts: number; adjustPosts: number }> }).rioRacePosts(),
  );
  expect(partial.adjustPosts).toBe(0);

  await form.getByLabel("400 m").fill("59.0");
  await form.getByLabel("600 m").fill("1:31.0");
  await form.getByLabel("800 m").fill("2:05.0");
  await form.getByRole("button", { name: "Save time" }).click();
  await expect(form.getByTestId("race-gap-line")).toHaveText(GAP);
  await expect(form.getByRole("button", { name: "Keep my plan" })).toBeVisible();
  await expect(form.getByLabel("The time you ran, like 2:02.00.")).toHaveValue("2:05.00");
  await page.getByRole("radio", { name: "This week" }).click();
  await expect(page.getByTestId("recap-race-time")).toHaveText("2:05.00");

  await form.getByRole("button", { name: "Keep my plan" }).click();
  await expect(form.getByTestId("race-gap-line")).toHaveText(KEPT);
  await expect(form.getByRole("button", { name: "Keep my plan" })).toHaveCount(0);
  await expect(page.getByTestId("race-adjust-why")).toHaveCount(0);
  const posts = await page.evaluate(
    () => (window as unknown as { rioRacePosts: () => Promise<{ timePosts: number; adjustPosts: number }> }).rioRacePosts(),
  );
  expect(posts.timePosts).toBe(0);
  expect(posts.adjustPosts).toBe(2);
});

test("the result form stays hidden before the race day", async ({ page }) => {
  await install(page, "2026-11-10");
  await signIn(page);
  await page.goto("/plan");
  await expect(page.getByTestId("race-time-form")).toHaveCount(0);
  await expect(page.getByTestId("race-vs-plan")).toHaveCount(0);
});
