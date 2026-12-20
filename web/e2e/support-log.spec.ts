import { expect, test, type Locator, type Page, type Route } from "@playwright/test";
import { circuitFor, coreSupportExercises } from "../lib/core-content";
import { dayBlocks, injurySupportExercises } from "../lib/injury-content";
import { loggedLine, type SupportExercise, type SupportResult } from "../lib/support-log";
import { prescribe, stretchSupportExercises } from "../lib/stretch-content";

const coreDay = "2026-11-10";
const strengthDay = "2026-11-09";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: coreDay,
  next_session: coreDay,
  prefs: { timezone: "America/Los_Angeles", intro_seen: true, compact: false },
};

type Posted = {
  part: string;
  day: string;
  items: { id: string }[];
  result: SupportResult[];
};

type Stored = Posted & { reason_code: string; ontology_version: string; created_at: string };

function sessionBody(date: string, kind: "quality" | "easy") {
  const quality = kind === "quality";
  return {
    date,
    session: {
      date,
      day_of_week: quality ? "Tuesday" : "Monday",
      template_id: quality ? "se_400_r90_x6" : "aer_8000_r0_x1",
      week_number: 1,
      reason_codes: quality ? ["phase_4"] : ["extra_easy_day"],
    },
    actual: null,
    quality,
    note: null,
    viewed: true,
    digest: "digest-1",
    label: quality ? "6 × 400 m" : "8 km easy",
    structure: quality ? "6 × 400 m, 90 s rest" : "One continuous easy run.",
    target: quality ? "Hit the session." : "Stay easy.",
    reasons: [quality ? "Hard day" : "Easy day"],
    shown_date: date,
    prescription: { line: quality ? "6 × 400 m" : "Run easy", tolerance: "", block: "", average: "" },
    logging: "times",
    confirm_adapt: false,
    show_id: false,
    boxes: 0,
    seed: [],
    summary: "",
    match: null,
    heart_rate: "",
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(
  page: Page,
  posted: Posted[],
  options: { today: string; plan: { date: string; day_of_week: string; template_id: string; reason_codes: string[] }[] },
) {
  const sessions: Stored[] = [];
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/auth/me") return json(route, { ...athlete, today: options.today, next_session: options.today });
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/seasons/current") {
      return json(route, {
        today: options.today,
        inputs: { current_time: "2:05.0", start_date: "2026-11-08", goal_time: "1:58.0", goal_date: "2026-12-19" },
        plan: { sessions: options.plan },
      });
    }
    if (path.startsWith("/sessions/")) return json(route, sessionBody(options.today, options.today === coreDay ? "quality" : "easy"));
    if (path === "/core" && method === "GET") return json(route, { today: options.today, completions: [] });
    if (path === "/injury" && method === "GET") return json(route, { today: options.today, areas: [], completions: [] });
    if (path === "/stretch" && method === "GET") return json(route, { today: options.today, spots: [], completions: [] });
    if (path === "/support" && method === "GET") {
      const day = url.searchParams.get("day");
      const rows = day ? sessions.filter((row) => row.day === day) : sessions;
      return json(route, { today: options.today, sessions: rows });
    }
    if (path === "/support" && method === "POST") {
      const body = route.request().postDataJSON() as Posted;
      posted.push(body);
      const stored: Stored = {
        ...body,
        reason_code: "pace_support_domain",
        ontology_version: "rio/v0.3",
        created_at: "2026-11-10T15:00:00Z",
      };
      const index = sessions.findIndex((row) => row.day === body.day && row.part === body.part);
      if (index >= 0) sessions[index] = stored;
      else sessions.push(stored);
      return json(route, { today: options.today, sessions });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

async function fillExercise(log: Locator, exercise: SupportExercise, index: number) {
  const group = log.getByRole("group", { name: exercise.name, exact: true });
  await group.getByLabel("Sets").fill(String(index + 1));
  const amount = String((exercise.measure === "seconds" ? 20 : 8) + index);
  await group.getByLabel(exercise.measure === "seconds" ? "Seconds" : "Reps").fill(amount);
  await group.getByLabel("Load").fill(index % 2 === 0 ? "0" : "2.5");
}

function expected(exercise: SupportExercise, index: number): SupportResult {
  const sets = index + 1;
  const amount = (exercise.measure === "seconds" ? 20 : 8) + index;
  const load = index % 2 === 0 ? 0 : 2.5;
  if (exercise.measure === "seconds") return { id: exercise.id, sets, seconds: amount, load };
  return { id: exercise.id, sets, reps: amount, load };
}

async function logSession(log: Locator, exercises: readonly SupportExercise[]) {
  await expect(log.getByText("This does not change your pace.")).toBeVisible();
  await expect(log.getByText(/readiness|probability/)).toHaveCount(0);
  for (const [index, exercise] of exercises.entries()) await fillExercise(log, exercise, index);
  const first = log.getByRole("group", { name: exercises[0].name, exact: true });
  await first.getByLabel("Load").fill("");
  await log.getByRole("button", { name: "Save support log" }).click();
  await expect(log.getByText("Enter the load for each exercise.")).toBeVisible();
  await first.getByLabel("Load").fill(expected(exercises[0], 0).load === 0 ? "0" : String(expected(exercises[0], 0).load));
  await log.getByRole("button", { name: "Save support log" }).click();
  for (const [index, exercise] of exercises.entries()) {
    await expect(log.getByText(loggedLine(exercise.name, expected(exercise, index)))).toBeVisible();
  }
}

function assertPosted(posted: Posted[], part: string, day: string, exercises: readonly SupportExercise[]) {
  expect(posted).toHaveLength(1);
  const body = posted[0];
  expect(body.part).toBe(part);
  expect(body.day).toBe(day);
  expect(body.items.map((item) => item.id)).toEqual(exercises.map((exercise) => exercise.id));
  expect(body.result).toEqual(exercises.map((exercise, index) => expected(exercise, index)));
  const text = JSON.stringify(body);
  expect(text.includes("score")).toBe(false);
  expect(text.includes("probability")).toBe(false);
  expect(text.includes("readiness")).toBe(false);
  for (const row of body.result) {
    expect(row.reps === undefined || row.seconds === undefined).toBe(true);
    expect(row.reps !== undefined || row.seconds !== undefined).toBe(true);
  }
}

test("a runner logs the core circuit once per exercise", async ({ page }) => {
  const posted: Posted[] = [];
  const plan = [{ date: coreDay, day_of_week: "Tuesday", template_id: "se_400_r90_x6", reason_codes: ["phase_4"] }];
  await install(page, posted, { today: coreDay, plan });
  const circuit = circuitFor(coreDay, plan);
  expect(circuit).not.toBeNull();
  const exercises = coreSupportExercises(circuit?.exercises ?? []);
  expect(exercises.length).toBeGreaterThan(1);

  await page.goto(`/session?date=${coreDay}`);
  await page.getByRole("tab", { name: "Warm-up & details" }).click();
  await page.getByRole("button", { name: "Core", exact: true }).click();
  const log = page.getByRole("region", { name: "Support log, Core work" });
  await logSession(log, exercises);
  assertPosted(posted, "core", coreDay, exercises);

  await page.reload();
  await page.getByRole("tab", { name: "Warm-up & details" }).click();
  await page.getByRole("button", { name: "Core", exact: true }).click();
  const again = page.getByRole("region", { name: "Support log, Core work" });
  await expect(again.getByText(loggedLine(exercises[0].name, expected(exercises[0], 0)))).toBeVisible();
  await expect(again.getByRole("group", { name: exercises[0].name, exact: true }).getByLabel("Load")).toHaveValue(
    expected(exercises[0], 0).load === 0 ? "0" : String(expected(exercises[0], 0).load),
  );
});

test("a runner logs the weekly strength set once per exercise", async ({ page }) => {
  const posted: Posted[] = [];
  const plan = [{ date: strengthDay, day_of_week: "Monday", template_id: "aer_8000_r0_x1", reason_codes: ["extra_easy_day"] }];
  await install(page, posted, { today: strengthDay, plan });
  const block = dayBlocks(strengthDay, plan, []).find((item) => item.id === "general");
  expect(block).toBeTruthy();
  const exercises = injurySupportExercises(block?.exercises ?? []);
  expect(exercises.map((exercise) => exercise.id)).toEqual(["an-balance", "ac-iso", "gm-clamshell", "lb-dead-bug"]);

  await page.goto(`/session?date=${strengthDay}`);
  await page.getByRole("tab", { name: "Warm-up & details" }).click();
  await page.getByRole("button", { name: "Injury prevention", exact: true }).click();
  const log = page.getByRole("region", { name: "Support log, General prevention" });
  await logSession(log, exercises);
  assertPosted(posted, "general", strengthDay, exercises);
});

test("a runner logs today's stretch routine once per exercise", async ({ page }) => {
  const posted: Posted[] = [];
  const plan = [{ date: coreDay, day_of_week: "Tuesday", template_id: "se_400_r90_x6", reason_codes: ["phase_4"] }];
  await install(page, posted, { today: coreDay, plan });
  const prescription = prescribe({ today: coreDay, session: plan[0], sessions: plan });
  const routine = prescription.routines[0];
  expect(routine).toBeTruthy();
  const exercises = stretchSupportExercises(routine.exercises);
  expect(exercises.length).toBeGreaterThan(1);

  await page.goto("/stretch");
  const log = page.getByRole("region", { name: `Support log, ${routine.routine.name}` });
  await logSession(log, exercises);
  assertPosted(posted, routine.routine.id, coreDay, exercises);
});
