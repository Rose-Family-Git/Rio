import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-10",
  next_session: null,
  prefs: {
    timezone: "UTC",
    pace_units: "mi",
    units: "miles",
    no_watch: false,
    intro_seen: true,
    date_format: "short",
    start_date: "today",
    confirm_adapt: false,
    show_ids: false,
    compact: false,
    preferred: "",
    weekly_email: false,
  },
};

const offShare = {
  plan: true,
  results: true,
  health: false,
  heart_rate: false,
  injuries: false,
  recovery: false,
};

function home(member: unknown, extra: Record<string, unknown> = {}) {
  return {
    member,
    proposals: [],
    changes: [],
    reason_code: member ? "team_member_active" : "team_member_active",
    ...extra,
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page) {
  const posts: { path: string; body: unknown }[] = [];
  const patches: { path: string; body: unknown }[] = [];
  let joined = false;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8010" && url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/auth/me" || path === "/auth/session") return json(route, { ...athlete, signed_in: true });
    if (path === "/auth/google") return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/auth/sign-up" && method === "POST") {
      return json(route, { email: athlete.email, display_name: "Ada", kind: "local" });
    }
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/username") return json(route, { username: "ada", can_change: true, next_change_on: null });
    if (path === "/seasons/current") return json(route, { detail: "No current season." }, 404);
    if (path === "/strava/status") {
      return json(route, { configured: false, connected: false, athlete_name: "", last_sync_at: null });
    }
    if (path === "/teams/me" && method === "GET") {
      if (!joined) return json(route, home(null));
      return json(route, home({ team_id: "team-1", coach_name: "Coach", status: "active", share: offShare, reason_code: "team_member_active" }, {
        proposals: [
          {
            id: "prop-1",
            kind: "main_race",
            status: "pending",
            summary: "Main race 1:55.0 on 2027-03-19.",
            reason_code: "main_race_proposed",
          },
        ],
        changes: [
          { id: "chg-1", at: "2026-11-10T00:00:00Z", reason_code: "main_race_proposed", summary: "Proposed a main-race change." },
        ],
      }));
    }
    if (path === "/teams/join" && method === "POST") {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      posts.push({ path, body });
      if (body.adult !== true) return json(route, { detail: "Confirm you are 18 or older to join a team.", reason_code: "team_adult_required" }, 400);
      joined = true;
      return json(route, home({
        team_id: "team-1",
        coach_name: "Coach",
        status: "active",
        share: {
          plan: body.plan,
          results: body.results,
          health: body.health,
          heart_rate: body.heart_rate,
          injuries: body.injuries,
          recovery: body.recovery,
        },
        reason_code: "team_join_accepted",
      }, {
        proposals: [
          {
            id: "prop-1",
            kind: "main_race",
            status: "pending",
            summary: "Main race 1:55.0 on 2027-03-19.",
            reason_code: "main_race_proposed",
          },
        ],
        changes: [
          { id: "chg-1", at: "2026-11-10T00:00:00Z", reason_code: "main_race_proposed", summary: "Proposed a main-race change." },
        ],
      }));
    }
    if (path === "/teams/me" && method === "PATCH") {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      patches.push({ path, body });
      return json(route, home({
        team_id: "team-1",
        coach_name: "Coach",
        status: "active",
        share: body,
        reason_code: "team_share_set",
      }));
    }
    if (path === "/teams/leave" && method === "POST") {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      posts.push({ path, body });
      joined = false;
      return json(route, home(null, { reason_code: "team_member_left" }));
    }
    if (path === "/teams/proposals/prop-1/accept" && method === "POST") {
      posts.push({ path, body: route.request().postDataJSON() });
      return json(route, home({
        team_id: "team-1",
        coach_name: "Coach",
        status: "active",
        share: offShare,
        reason_code: "main_race_accepted",
      }, {
        changes: [
          { id: "chg-1", at: "2026-11-10T00:00:00Z", reason_code: "main_race_proposed", summary: "Proposed a main-race change." },
        ],
      }));
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
  return { posts, patches };
}

test("with the public teams flag off, this file does not replace the 404 check", async ({ page }) => {
  const root = await page.request.get("/teams");
  test.skip(root.status() !== 404, "flagged server is covered by the join flow");
  expect(root.status()).toBe(404);
});

test("joining requires the 18+ box, health starts off, and Your team can leave", async ({ page }) => {
  const root = await page.request.get("/teams");
  test.skip(root.status() === 404, "public teams flag is off");
  const state = await install(page);

  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
  await page.locator("summary", { hasText: "Your team" }).click();
  const heart = page.getByLabel("Heart rate");
  const injuries = page.getByLabel("Injuries");
  const recovery = page.getByLabel("Recovery routines");
  await expect(heart).not.toBeChecked();
  await expect(injuries).not.toBeChecked();
  await expect(recovery).not.toBeChecked();
  await expect(page.getByRole("button", { name: "Join team" })).toBeDisabled();

  await page.getByLabel("I am 18 or older").check();
  await expect(page.getByRole("button", { name: "Join team" })).toBeDisabled();
  await page.locator("#team-code").fill("JOIN2345");
  await expect(page.getByRole("button", { name: "Join team" })).toBeEnabled();
  await page.getByLabel("I am 18 or older").uncheck();
  await expect(page.getByRole("button", { name: "Join team" })).toBeDisabled();
  await page.getByLabel("I am 18 or older").check();

  await heart.check();
  await expect(injuries).toBeChecked();
  await expect(recovery).toBeChecked();
  await heart.uncheck();
  await expect(injuries).not.toBeChecked();
  await expect(recovery).not.toBeChecked();

  await page.getByRole("button", { name: "Join team" }).click();
  await expect.poll(() => state.posts.length).toBe(1);
  expect(state.posts[0].body).toMatchObject({
    code: "JOIN2345",
    adult: true,
    plan: true,
    results: true,
    health: false,
    heart_rate: false,
    injuries: false,
    recovery: false,
  });

  await expect(page.getByText("Coach: Coach")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Pending proposals" })).toBeVisible();
  await expect(page.getByText("Main race 1:55.0 on 2027-03-19.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "What Coach changed" })).toBeVisible();
  await expect(page.getByText("Proposed a main-race change.")).toBeVisible();

  await page.getByRole("button", { name: "Accept" }).click();
  await expect(page.getByText("You accepted the main-race change.")).toBeVisible();
  await expect.poll(() => state.posts.some((item) => item.path.endsWith("/accept"))).toBe(true);

  await page.getByLabel("Heart rate").check();
  await expect.poll(() => state.patches.length).toBe(1);
  expect(state.patches[0].body).toMatchObject({
    heart_rate: true,
    injuries: true,
    recovery: true,
    health: true,
  });

  await expect(page.getByRole("button", { name: "Leave team" })).toBeDisabled();
  await page.getByLabel("Leave this team").check();
  await page.getByRole("button", { name: "Leave team" }).click();
  await expect(page.getByText("You left the team. This takes effect the next time your coach opens it.")).toBeVisible();
  const leave = state.posts.find((item) => item.path === "/teams/leave");
  expect(leave?.body).toEqual({ confirm: true });
  await expect(page.getByRole("button", { name: "Join team" })).toBeVisible();
});

test("sign-up can join a team before the rest of the app", async ({ page }) => {
  const root = await page.request.get("/teams");
  test.skip(root.status() === 404, "public teams flag is off");
  await install(page);
  await page.goto("/create-account");
  await page.locator("#name").fill("Ada");
  await page.locator("#email").fill("ada@example.com");
  await page.locator("#password").fill("password12");
  await page.locator("#username").fill("ada");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Join a team" })).toBeVisible();
  await expect(page.getByLabel("Heart rate")).not.toBeChecked();
  await expect(page.getByLabel("Injuries")).not.toBeChecked();
  await expect(page.getByLabel("Recovery routines")).not.toBeChecked();
  await expect(page.getByRole("button", { name: "Join team" })).toBeDisabled();
  await page.getByRole("button", { name: "Skip for now" }).click();
  await expect(page).toHaveURL(/\/easy-pace/);
});
