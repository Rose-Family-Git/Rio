import { expect, test, type Page, type Route } from "@playwright/test";
import { INJURY_DISCLAIMER, dayBlocks } from "../lib/injury-content";
import { MEDICAL_NOTE } from "../lib/glossary";

const today = "2026-11-09";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today,
  next_session: today,
  prefs: { timezone: "America/Los_Angeles", intro_seen: true, compact: false },
};

type Area = {
  area_id: string;
  anchor_on: string;
  level: number;
  level_now: number;
  level_name: "easy" | "medium" | "hard";
  reason_codes?: string[];
};

function state(areas: Area[], completions: { date: string; block_id: string }[]) {
  return { today, areas, completions };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page) {
  const areas: Area[] = [];
  const completions: { date: string; block_id: string }[] = [];
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/auth/me") return json(route, athlete);
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/seasons/current") {
      return json(route, {
        today,
        inputs: { current_time: "2:05.0", start_date: "2026-11-08", goal_time: "1:58.0", goal_date: "2026-12-19" },
        plan: { sessions: [{ date: today, day_of_week: "Monday", template_id: "aer_8000_r0_x1", reason_codes: ["extra_easy_day"] }] },
      });
    }
    if (path === "/sessions/2026-11-09") {
      return json(route, {
        date: today,
        session: { date: today, day_of_week: "Monday", template_id: "aer_8000_r0_x1", week_number: 1 },
        actual: null,
        quality: false,
        note: null,
        viewed: true,
        digest: "digest-1",
        label: "8 km easy",
        structure: "One continuous easy run.",
        target: "Stay easy.",
        reasons: ["Easy day"],
        shown_date: today,
        prescription: { line: "Run easy", tolerance: "", block: "", average: "" },
        logging: "times",
        confirm_adapt: false,
        show_id: false,
        boxes: 0,
        seed: [],
        summary: "",
        match: null,
        heart_rate: "",
      });
    }
    if (path === "/injury" && method === "GET") return json(route, state(areas, completions));
    if (path === "/injury/areas" && method === "POST") {
      const payload = route.request().postDataJSON() as { area_id: string };
      if (!areas.some((area) => area.area_id === payload.area_id)) {
        areas.push({ area_id: payload.area_id, anchor_on: today, level: 0, level_now: 0, level_name: "easy" });
      }
      return json(route, state(areas, completions));
    }
    if (path.startsWith("/injury/areas/") && method === "DELETE") {
      const areaId = decodeURIComponent(path.split("/").pop() || "");
      const index = areas.findIndex((area) => area.area_id === areaId);
      if (index >= 0) areas.splice(index, 1);
      return json(route, state(areas, completions));
    }
    if (path === "/injury/completions" && method === "POST") {
      const payload = route.request().postDataJSON() as { block_id: string; done?: boolean };
      const index = completions.findIndex((row) => row.block_id === payload.block_id && row.date === today);
      if (payload.done === false) {
        if (index >= 0) completions.splice(index, 1);
      } else if (index < 0) {
        completions.push({ date: today, block_id: payload.block_id });
      }
      return json(route, state(areas, completions));
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("recovery lists every exercise, saves a rebuilding area, and the day shows the set", async ({ page }) => {
  await install(page);
  await page.goto("/recovery");
  await expect(page.getByRole("heading", { name: "Recovery", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "What's bothering you?" })).toBeVisible();
  await expect(page.getByText(MEDICAL_NOTE).first()).toBeVisible();
  await expect(page.getByText(INJURY_DISCLAIMER).first()).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Library" }).getByRole("link", { name: "Recovery" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.getByRole("heading", { name: "Towel scrunches" })).toHaveCount(0);
  const held = { release: () => {} };
  let postStarted = false;
  await page.route("**/injury/areas", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    postStarted = true;
    await new Promise<void>((resolve) => {
      held.release = resolve;
    });
    return route.fallback();
  });
  await page.getByRole("button", { name: "Feet & ankles" }).click();
  const plantar = page.getByRole("button", { name: /Plantar fascia/ });
  const opened = Date.now();
  await plantar.click();
  await expect(page.getByRole("heading", { name: "Towel scrunches" })).toBeVisible();
  await expect(page.getByText("1×10").first()).toBeVisible();
  expect(Date.now() - opened).toBeLessThan(800);
  expect(postStarted).toBe(false);

  await page.getByRole("button", { name: "Achilles & soleus" }).click();
  await page.getByRole("button", { name: /Achilles tendon/ }).click();
  await expect(page.getByRole("heading", { name: "Isometric calf-raise holds" })).toBeVisible();
  const rebuildAt = Date.now();
  await page.getByRole("button", { name: "Rebuild this" }).click();
  await expect(page.getByText("Achilles tendon is Easy.")).toBeVisible();
  await expect(page.getByText("Already at easy.")).toBeVisible();
  expect(Date.now() - rebuildAt).toBeLessThan(800);
  await expect.poll(() => postStarted).toBe(true);
  held.release();

  await page.getByRole("button", { name: "Shins" }).click();
  await page.getByRole("button", { name: /Bone stress/ }).click();
  await expect(page.getByText("Walk-run return only. See a doctor first.")).toBeVisible();

  if (process.env.RIO_SHOTS) {
    await page.getByRole("button", { name: "Feet & ankles" }).click();
    await page.getByRole("button", { name: /Plantar fascia/ }).click();
    await page.setViewportSize({ width: 1280, height: 1100 });
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/recovery-desktop.png` });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/recovery-phone.png` });
  }

  if (process.env.RIO_SHOTS) {
    await page.setViewportSize({ width: 1280, height: 1400 });
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/pr-a-recovery-desktop.png` });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/pr-a-recovery-phone.png` });
  }

  const monday = dayBlocks(today, [], []);
  const first = monday[0]?.exercises[0]?.exercise.name || "";
  await page.goto(`/session?date=${today}`);
  await page.getByRole("tab", { name: "Warm-up & details" }).click();
  await page.getByRole("button", { name: "Injury prevention", exact: true }).click();
  await expect(page.getByRole("region", { name: "Injury prevention" })).toBeVisible();
  await expect(page.getByText(INJURY_DISCLAIMER).first()).toBeVisible();
  await expect(page.getByText(MEDICAL_NOTE).first()).toBeVisible();
  await expect(page.getByText(first, { exact: false }).first()).toBeVisible();
  await page.getByRole("button", { name: "Mark done" }).click();
  await expect(page.getByRole("button", { name: "Done" })).toBeVisible();

  if (process.env.RIO_SHOTS) {
    const block = page.getByRole("region", { name: "Injury prevention" });
    await page.setViewportSize({ width: 1280, height: 1000 });
    await block.evaluate((element) => element.scrollIntoView({ block: "center" }));
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/pr-a-session-desktop.png` });
    await page.setViewportSize({ width: 390, height: 844 });
    await block.evaluate((element) => element.scrollIntoView({ block: "center" }));
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/pr-a-session-phone.png` });
  }
});

test("rebuild and plyo stay off a hard day, and the two weeks before a race drop the jumps", async ({ page }) => {
  const race = "2026-11-22";
  const open = "2026-11-01";
  const capped = "2026-11-08";
  const hard = "2026-11-10";
  const plan = [
    { date: open, day_of_week: "Sunday", template_id: "aer_5000_r0_x1", reason_codes: [] },
    { date: capped, day_of_week: "Sunday", template_id: "aer_5000_r0_x1", reason_codes: [] },
    { date: hard, day_of_week: "Tuesday", template_id: "se_400_r90_x6", reason_codes: ["phase_4"] },
    { date: race, day_of_week: "Sunday", template_id: "rr_800_r0_x1", reason_codes: [] },
  ];
  const injury = {
    today: capped,
    areas: [{ area_id: "achilles", anchor_on: open, level: 2, level_now: 2, level_name: "hard" as const }],
    completions: [],
  };
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me") {
      return json(route, { ...athlete, today: capped, next_session: capped });
    }
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/seasons/current") {
      return json(route, {
        today: capped,
        inputs: { current_time: "2:05.0", start_date: open, goal_time: "1:58.0", goal_date: race },
        plan: { sessions: plan },
      });
    }
    if (path === "/injury" && route.request().method() === "GET") return json(route, injury);
    if (path.startsWith("/sessions/")) {
      const date = decodeURIComponent(path.slice("/sessions/".length));
      const row = plan.find((item) => item.date === date);
      if (!row) return json(route, { detail: "Not mocked." }, 404);
      return json(route, {
        date,
        session: { ...row, week_number: 1 },
        actual: null,
        quality: row.day_of_week === "Tuesday",
        note: null,
        viewed: true,
        digest: "digest-1",
        label: row.template_id,
        structure: "One session.",
        target: "Stay with the plan.",
        reasons: [],
        shown_date: date,
        prescription: { line: "Run", tolerance: "", block: "", average: "" },
        logging: "times",
        confirm_adapt: false,
        show_id: false,
        boxes: 0,
        seed: [],
        summary: "",
        match: null,
        heart_rate: "",
      });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });

  await page.goto("/recovery");
  await page.getByRole("button", { name: "Details" }).first().click();
  await expect(page.getByText("A hard day and the long run do not get that work.")).toBeVisible();
  await expect(page.getByText("The 14 days before a race stay at the easy dose, and the jumps stay off.")).toBeVisible();

  await page.goto(`/session?date=${open}`);
  await page.getByRole("tab", { name: "Warm-up & details" }).click();
  await page.getByRole("button", { name: "Injury prevention", exact: true }).click();
  const early = page.getByRole("region", { name: "Injury prevention" });
  await expect(early.getByRole("heading", { name: /Achilles tendon/ })).toBeVisible();
  await expect(early.getByText("Weighted bent-knee calf raises").first()).toBeVisible();
  await expect(early.getByRole("heading", { name: "Plyometrics" })).toBeVisible();
  await expect(early.getByText("Pogo hops").first()).toBeVisible();

  await page.goto(`/session?date=${hard}`);
  await page.getByRole("tab", { name: "Warm-up & details" }).click();
  await page.getByRole("button", { name: "Injury prevention", exact: true }).click();
  const quality = page.getByRole("region", { name: "Injury prevention" });
  await expect(quality.getByText("Rebuild work and jumps stay off a hard day and the long run.")).toBeVisible();
  await expect(quality.getByRole("heading", { name: /Achilles tendon/ })).toHaveCount(0);
  await expect(quality.getByRole("heading", { name: "Plyometrics" })).toHaveCount(0);

  await page.goto(`/session?date=${capped}`);
  await page.getByRole("tab", { name: "Warm-up & details" }).click();
  await page.getByRole("button", { name: "Injury prevention", exact: true }).click();
  const taper = page.getByRole("region", { name: "Injury prevention" });
  await expect(taper.getByRole("heading", { name: /Achilles tendon/ })).toBeVisible();
  await expect(taper.getByText("Easy dose before the race. Jumps stay off.")).toBeVisible();
  await expect(taper.getByText("Isometric calf-raise holds").first()).toBeVisible();
  await expect(taper.getByText("Pogo hops")).toHaveCount(0);
  await expect(taper.getByRole("heading", { name: "Plyometrics" })).toHaveCount(0);
});

test("a due area stays easy until the runner checks in", async ({ page }) => {
  const today = "2026-11-08";
  const anchor = "2026-10-11";
  const areas: Area[] = [
    {
      area_id: "achilles",
      anchor_on: anchor,
      level: 0,
      level_now: 0,
      level_name: "easy",
      reason_codes: ["injury_level_waiting"],
    },
  ];
  const plan = [{ date: today, day_of_week: "Sunday", template_id: "aer_5000_r0_x1", reason_codes: [] }];
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/auth/me") return json(route, { ...athlete, today, next_session: today });
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/seasons/current") {
      return json(route, {
        today,
        inputs: { current_time: "2:05.0", start_date: "2026-11-01", goal_time: "1:58.0", goal_date: "2026-12-19" },
        plan: { sessions: plan },
      });
    }
    if (path === "/sessions/2026-11-08") {
      return json(route, {
        date: today,
        session: { ...plan[0], week_number: 1 },
        actual: null,
        quality: false,
        note: null,
        viewed: true,
        digest: "digest-1",
        label: "5 km easy",
        structure: "One continuous easy run.",
        target: "Stay easy.",
        reasons: ["Easy day"],
        shown_date: today,
        prescription: { line: "Run easy", tolerance: "", block: "", average: "" },
        logging: "times",
        confirm_adapt: false,
        show_id: false,
        boxes: 0,
        seed: [],
        summary: "",
        match: null,
        heart_rate: "",
      });
    }
    if (path === "/injury" && method === "GET") return json(route, { today, areas, completions: [] });
    if (path === "/injury/areas/achilles/check-in" && method === "POST") {
      areas[0] = {
        area_id: "achilles",
        anchor_on: today,
        level: 1,
        level_now: 1,
        level_name: "medium",
        reason_codes: ["injury_level_check_in"],
      };
      return json(route, { today, areas, completions: [] });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });

  await page.goto("/recovery");
  await page.getByRole("button", { name: "Achilles & soleus" }).click();
  await page.getByRole("button", { name: /Achilles tendon/ }).click();
  await expect(page.getByRole("heading", { name: "Isometric calf-raise holds" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Double-leg straight-leg calf raises" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Weighted bent-knee calf raises" })).toHaveCount(0);
  await expect(page.getByText("It moves up every two weeks")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Check in and move up a level" })).toBeVisible();

  await page.goto(`/session?date=${today}`);
  await page.getByRole("tab", { name: "Warm-up & details" }).click();
  await page.getByRole("button", { name: "Injury prevention", exact: true }).click();
  const block = page.getByRole("region", { name: "Injury prevention" });
  await expect(block.getByText("Isometric calf-raise holds").first()).toBeVisible();
  await expect(block.getByText("Double-leg straight-leg calf raises")).toHaveCount(0);
  await expect(block.getByText("Weighted bent-knee calf raises")).toHaveCount(0);
  await expect(block.getByText("Pogo hops")).toHaveCount(0);
  await block.getByRole("button", { name: "Check in and move up a level" }).click();
  await expect(block.getByText("Double-leg straight-leg calf raises").first()).toBeVisible();
  await expect(block.getByText("Isometric calf-raise holds")).toHaveCount(0);
  await expect(block.getByText("Weighted bent-knee calf raises")).toHaveCount(0);
  await expect(block.getByRole("button", { name: "Check in and move up a level" })).toHaveCount(0);

  await page.goto("/recovery");
  await page.getByRole("button", { name: "Achilles & soleus" }).click();
  await page.getByRole("button", { name: /Achilles tendon/ }).click();
  await expect(page.getByRole("heading", { name: "Double-leg straight-leg calf raises" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Weighted bent-knee calf raises" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Check in and move up a level" })).toHaveCount(0);
});
