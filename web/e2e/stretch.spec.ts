import { expect, test, type Page, type Route } from "@playwright/test";
import { prescribe } from "../lib/stretch-content";

const today = "2026-11-10";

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

const season = {
  today,
  inputs: {
    current_time: "2:05.0",
    start_date: "2026-11-08",
    goal_time: "1:58.0",
    goal_date: "2026-12-19",
  },
  plan: {
    sessions: [
      {
        date: today,
        day_of_week: "Tuesday",
        template_id: "se_400_r90_x6",
        reason_codes: ["phase_4", "phase_primary"],
      },
    ],
  },
};

type Spot = {
  region: string;
  severity: string;
  started_on: string;
  check_in_on: string;
  cleared: boolean;
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, options?: { season?: typeof season | null }) {
  const seasonBody = options && "season" in options ? options.season : season;
  const spots: Spot[] = [];
  const completions: { date: string; routine_id: string }[] = [];
  const body = () => ({ today, spots, completions });
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/auth/me") return json(route, athlete);
    if (path === "/seasons/current") {
      if (!seasonBody) return json(route, { detail: "No current season." }, 404);
      return json(route, seasonBody);
    }
    if (path === "/stretch" && method === "GET") return json(route, body());
    if (path === "/stretch/spots" && method === "POST") {
      const payload = route.request().postDataJSON() as { region: string; severity: string };
      const next = {
        region: payload.region,
        severity: payload.severity,
        started_on: today,
        check_in_on: "2026-11-17",
        cleared: false,
      };
      const index = spots.findIndex((spot) => spot.region === payload.region);
      if (index >= 0) spots[index] = next;
      else spots.push(next);
      return json(route, body());
    }
    if (path === "/stretch/completions" && method === "POST") {
      const payload = route.request().postDataJSON() as { routine_id: string; done?: boolean };
      const index = completions.findIndex((row) => row.routine_id === payload.routine_id && row.date === today);
      const remove = payload.done === false || (payload.done !== true && index >= 0);
      if (remove) {
        if (index >= 0) completions.splice(index, 1);
      } else if (index < 0) {
        completions.push({ date: today, routine_id: payload.routine_id });
      }
      return json(route, body());
    }
    if (path.startsWith("/stretch/spots/") && method === "DELETE") {
      const region = decodeURIComponent(path.split("/").pop() || "");
      const found = spots.find((spot) => spot.region === region);
      if (found) found.cleared = true;
      return json(route, body());
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

async function clickMuscle(page: Page, name: string) {
  const group = page.getByRole("button", { name });
  await group.scrollIntoViewIfNeeded();
  const point = await group.evaluate((element) => {
    const paths = [...element.querySelectorAll("path")];
    for (const path of paths) {
      const box = path.getBoundingClientRect();
      for (let iy = 0.15; iy <= 0.85; iy += 0.1) {
        for (let ix = 0.15; ix <= 0.85; ix += 0.1) {
          const x = box.x + box.width * ix;
          const y = box.y + box.height * iy;
          if (document.elementFromPoint(x, y) === path) return { x, y };
        }
      }
    }
    return null;
  });
  expect(point, name).toBeTruthy();
  await page.mouse.click(point!.x, point!.y);
}

test("body-map hit areas are at least 44px", async ({ page }) => {
  await install(page);
  for (const width of [390, 1024, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/stretch");
    await expect(page.locator(".rio-hit-pad[data-hit='44']").first()).toBeAttached();
    const short = await page.locator(".rio-region, .rio-body-legend button").evaluateAll((nodes) =>
      nodes.flatMap((node) => {
        const box = node.getBoundingClientRect();
        const name = node.getAttribute("aria-label") || node.textContent?.trim() || "hit";
        const widthShort = box.width < 44;
        const heightShort = box.height < 44;
        return widthShort || heightShort ? [`${Math.round(box.width)}x${Math.round(box.height)} ${name}`] : [];
      }),
    );
    expect(short, `${width}`).toEqual([]);
  }
});

test("the muscle legend stays at least 44px tall on a laptop", async ({ page }) => {
  await install(page);
  for (const width of [1024, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/stretch");
    const buttons = page.locator(".rio-body-legend button");
    await expect(buttons.first()).toBeVisible();
    const short = await buttons.evaluateAll((nodes) =>
      nodes.flatMap((node) => {
        const box = node.getBoundingClientRect();
        return Math.round(box.height) < 44 ? [`${Math.round(box.height)}px ${node.textContent?.trim()}`] : [];
      }),
    );
    expect(short, `${width}`).toEqual([]);
  }
});

test("tapping a region adds its stretches, sharp pain does not, and Done sticks", async ({ page }) => {
  await install(page);
  await page.goto("/stretch");
  await expect(page.getByRole("heading", { name: "Stretching", exact: true })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "Library" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.getByRole("navigation", { name: "Library" }).getByRole("link", { name: "Stretching" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  const todayPlan = prescribe({
    today,
    session: season.plan.sessions[0],
    sessions: season.plan.sessions,
  });
  const warmup = todayPlan.routines[0]?.routine.name || "";
  const cooldown = todayPlan.routines[1]?.routine.name || "";
  const prescription = page.getByTestId("stretch-prescription");
  await expect(prescription.getByRole("heading", { name: warmup })).toBeVisible();
  await expect(prescription.getByRole("heading", { name: cooldown })).toBeVisible();
  await expect(page.locator("img")).toHaveCount(0);
  await expect(prescription.locator("svg")).toHaveCount(0);
  await expect(page.getByTestId("stretch-library").locator("svg")).toHaveCount(0);
  await expect(page.getByTestId("body-front")).toBeAttached();
  await expect(page.locator(".rio-region-hit")).toHaveCount(0);

  const neck = page.getByRole("button", { name: "Neck, front view" });
  await neck.focus();
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Sharp pain / getting worse" }).click();
  await expect(prescription.getByText("Stop stretching that area")).toBeVisible();
  await expect(prescription.getByRole("heading", { name: "Dynamic moves in the warm-up" })).toHaveCount(0);
  await expect(prescription.getByRole("heading", { name: "Holds after the run" })).toHaveCount(0);

  await clickMuscle(page, "Hip flexors, front view");
  await expect(page.getByRole("heading", { name: "Hip flexors", exact: true })).toBeVisible();
  await clickMuscle(page, "IT band / outer hip, front view");
  await expect(page.getByRole("heading", { name: "IT band / outer hip", exact: true })).toBeVisible();
  await clickMuscle(page, "IT band / outer hip, back view");
  await expect(page.getByRole("heading", { name: "IT band / outer hip", exact: true })).toBeVisible();

  await clickMuscle(page, "Calves / Achilles, front view");
  await page.getByRole("button", { name: "Moderate", exact: true }).click();
  await expect(page.getByText("A dynamic move goes in the warm-up. A hold goes after the run.")).toBeVisible();
  const dynamic = page.getByTestId("stretch-extras-warmup");
  const holds = page.getByTestId("stretch-extras-after");
  await expect(dynamic.getByRole("heading", { name: "Dynamic moves in the warm-up" })).toBeVisible();
  await expect(dynamic.getByRole("heading", { name: "Downward dog calf pedal" })).toBeVisible();
  await expect(dynamic.getByText("Dynamic move, in the warm-up")).toBeVisible();
  await expect(dynamic.getByRole("heading", { name: "Wall calf stretch, straight knee" })).toHaveCount(0);
  await expect(dynamic.getByRole("heading", { name: "Wall calf stretch, bent knee/soleus" })).toHaveCount(0);
  await expect(holds.getByRole("heading", { name: "Holds after the run" })).toBeVisible();
  await expect(holds.getByRole("heading", { name: "Wall calf stretch, straight knee" })).toBeVisible();
  await expect(holds.getByRole("heading", { name: "Wall calf stretch, bent knee/soleus" })).toBeVisible();
  await expect(holds.getByText("Hold, after the run").first()).toBeVisible();
  await expect(holds.getByRole("heading", { name: "Downward dog calf pedal" })).toHaveCount(0);
  const order = await page.evaluate(() => {
    const warmup = document.querySelector("[data-testid=stretch-extras-warmup]");
    const after = document.querySelector("[data-testid=stretch-extras-after]");
    const routine = document.querySelector(".rio-stretch-routine");
    if (!warmup || !after || !routine) return null;
    return {
      dynamicBeforeWarmup: Boolean(warmup.compareDocumentPosition(routine) & Node.DOCUMENT_POSITION_FOLLOWING),
      holdsAfterWarmup: Boolean(routine.compareDocumentPosition(after) & Node.DOCUMENT_POSITION_FOLLOWING),
    };
  });
  expect(order).toEqual({ dynamicBeforeWarmup: true, holdsAfterWarmup: true });

  await page.getByTestId("stretch-library").getByRole("button", { name: "Hamstrings", exact: true }).click();
  await page.getByRole("button", { name: "Static", exact: true }).click();
  await expect(page.getByTestId("stretch-library").getByRole("heading", { name: "Lying strap hamstring stretch" })).toBeVisible();
  await expect(page.getByTestId("stretch-library").getByRole("heading", { name: "Leg swings front-back" })).toHaveCount(0);

  await page.getByRole("button", { name: `Mark done: ${warmup}` }).click();
  await expect(page.getByRole("button", { name: `Done today: ${warmup}` })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("stretch-week")).toHaveText("1 routine done this week · 1-day streak");
  await expect(page.getByText("What this page means")).toBeVisible();
  await page.getByRole("button", { name: `Done today: ${warmup}` }).click();
  await expect(page.getByRole("button", { name: `Mark done: ${warmup}` })).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByTestId("stretch-week")).toHaveText("0 routines done this week · No streak yet");
});

test("a rest day with no season posts Done, and a second click clears it", async ({ page }) => {
  await install(page, { season: null });
  const posts: { routine_id: string; done?: boolean }[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().includes("/stretch/completions")) {
      posts.push(request.postDataJSON() as { routine_id: string; done?: boolean });
    }
  });
  await page.goto("/stretch");
  await expect(page.getByText("Today · Rest day")).toBeVisible();
  await page.getByRole("button", { name: "Mark done: Spine opener" }).click();
  await expect(page.getByRole("button", { name: "Done today: Spine opener" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("stretch-week")).toHaveText("1 routine done this week · 1-day streak");
  expect(posts).toEqual([{ routine_id: "rest-warm-spine", done: true }]);
  await page.getByRole("button", { name: "Done today: Spine opener" }).click();
  await expect(page.getByRole("button", { name: "Mark done: Spine opener" })).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByTestId("stretch-week")).toHaveText("0 routines done this week · No streak yet");
  expect(posts[1]).toEqual({ routine_id: "rest-warm-spine", done: false });
});
