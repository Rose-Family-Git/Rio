import { expect, test, type Page, type Route } from "@playwright/test";

const today = "2026-12-19";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today,
  prefs: { intro_seen: true, date_format: "iso", units: "miles", confirm_adapt: false },
};

const admin = {
  ...athlete,
  id: "admin",
  email: "admin@example.com",
  display_name: "Admin",
  role: "admin",
};

type Stored = {
  id: string;
  status: string;
  full_name: string;
  team_or_club: string;
  confirmed_adult_18_plus: boolean;
  coaching_goals: string;
  created_at: string;
  reviewed_at: string | null;
  email: string;
};

function json(route: Route, body: unknown, status = 200) {
  return route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

async function install(page: Page, who: "athlete" | "admin", start: Stored | null) {
  const person = who === "admin" ? admin : athlete;
  let current = start;
  const queue: Stored[] = start
    ? [start]
    : [
        {
          id: "req-1",
          status: "pending",
          full_name: "Avery Sample",
          team_or_club: "North Loop Club",
          confirmed_adult_18_plus: true,
          coaching_goals: "I coach adults at a small club and want an 800 plan they can follow together.",
          created_at: "2026-12-02T00:00:00+00:00",
          reviewed_at: null,
          email: "avery.sample@example.com",
        },
      ];
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/auth/session" || path === "/auth/me") return json(route, person);
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/home") {
      return json(route, { today, athlete: person, hello: "Hey", strava_offer: false, copy: "", season: null });
    }
    if (path === "/coach-requests/me" && method === "GET") {
      const view = current
        ? {
            id: current.id,
            status: current.status,
            full_name: current.full_name,
            team_or_club: current.team_or_club,
            confirmed_adult_18_plus: current.confirmed_adult_18_plus,
            coaching_goals: current.coaching_goals,
            created_at: current.created_at,
            reviewed_at: current.reviewed_at,
          }
        : null;
      return json(route, { request: view, reason_code: view ? view.status : "coach_request_none" });
    }
    if (path === "/coach-requests" && method === "POST") {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      current = {
        id: "req-live",
        status: "pending",
        full_name: String(body.full_name || ""),
        team_or_club: String(body.team_or_club || ""),
        confirmed_adult_18_plus: body.confirmed_adult_18_plus === true,
        coaching_goals: String(body.coaching_goals || ""),
        created_at: "2026-12-19T00:00:00+00:00",
        reviewed_at: null,
        email: person.email,
      };
      return json(route, { request: current, reason_code: "coach_request_pending" });
    }
    if (path === "/admin/coach-requests" && method === "GET") {
      if (who !== "admin") return json(route, { detail: "That page is for the admin account." }, 403);
      return json(route, { requests: queue });
    }
    if (path === "/admin/coach-requests/req-1/approve" && method === "POST") {
      queue[0] = { ...queue[0], status: "approved", reviewed_at: "2026-12-19T00:00:00+00:00" };
      return json(route, { request: queue[0], reason_code: "coach_request_approved" });
    }
    if (path === "/admin/coach-requests/req-1/decline" && method === "POST") {
      queue[0] = { ...queue[0], status: "declined", reviewed_at: "2026-12-19T00:00:00+00:00" };
      return json(route, { request: queue[0], reason_code: "coach_request_declined" });
    }
    if (path === "/admin/accounts") return json(route, { available: true, accounts: [] });
    if (path === "/admin/membership") return json(route, { available: true, memberships: [], reason_code: "admin_membership_read" });
    if (path === "/admin/hero") return json(route, { photos: [] });
    if (path.startsWith("/admin/")) return json(route, { detail: "Not mocked." }, 404);
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("CS-01 validates, submits, and CS-02 shows the pending summary", async ({ page }) => {
  await install(page, "athlete", null);
  await page.goto("/coach-signup");
  await expect(page.getByRole("heading", { name: "Coach sign-up" })).toBeVisible();
  await expect(page.getByLabel("Name", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Team or club name", { exact: true })).toBeVisible();
  await expect(page.getByLabel("I confirm I am 18 or older")).toBeVisible();
  await expect(page.getByLabel("Coaching goals and background")).toBeVisible();
  await expect(page.getByLabel("Email")).toHaveCount(0);
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByText("Enter your name.")).toBeVisible();
  await expect(page.getByText("Confirm you are 18 or older.")).toBeVisible();
  await expect(page.getByText("Describe your coaching goals and background.")).toBeVisible();

  await page.getByLabel("Name", { exact: true }).fill("Riley Sample");
  await page.getByLabel("Team or club name", { exact: true }).fill("Example Club");
  await page.getByLabel("I confirm I am 18 or older").check();
  await page.getByLabel("Coaching goals and background").fill("I coach a small adult group and want an 800 plan.");
  await page.getByRole("checkbox", { name: /I agree to the/ }).check();
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByRole("heading", { name: "Request submitted" })).toBeVisible();
  await expect(page.getByText("Your coach request was submitted and is waiting for admin approval.")).toBeVisible();
  await expect(page.getByText("This account stays an athlete account until an admin approves it.")).toBeVisible();
  await expect(page.getByText("Name: Riley Sample")).toBeVisible();
  await expect(page.getByText("Team or club: Example Club")).toBeVisible();
  await expect(page.getByText("The admin has been emailed about this request.")).toBeVisible();
  await expect(page.getByText("admin@example.com")).toHaveCount(0);
});

test("approved banner links to the coach dashboard", async ({ page }) => {
  await install(page, "athlete", {
    id: "req-ok",
    status: "approved",
    full_name: "Avery Sample",
    team_or_club: "North Loop Club",
    confirmed_adult_18_plus: true,
    coaching_goals: "Club 800s.",
    created_at: "2026-12-02T00:00:00+00:00",
    reviewed_at: "2026-12-03T00:00:00+00:00",
    email: "ada@example.com",
  });
  await page.goto("/coach-signup");
  const banner = page.getByRole("link", { name: "You're approved—open Coach Dashboard" });
  await expect(banner).toBeVisible();
  await expect(banner).toHaveAttribute("href", "/team");
});

test("declined status is polite and the form can be sent again", async ({ page }) => {
  await install(page, "athlete", {
    id: "req-no",
    status: "declined",
    full_name: "Avery Sample",
    team_or_club: "",
    confirmed_adult_18_plus: true,
    coaching_goals: "Club 800s.",
    created_at: "2026-12-02T00:00:00+00:00",
    reviewed_at: "2026-12-03T00:00:00+00:00",
    email: "ada@example.com",
  });
  await page.goto("/coach-signup");
  await expect(page.getByText("Your coach request wasn't approved")).toBeVisible();
  await expect(page.getByRole("button", { name: "Submit" })).toBeVisible();
});

test("CS-03 queue approves and asks before decline", async ({ page }) => {
  await install(page, "admin", null);
  await page.goto("/admin");
  await expect(page.getByRole("heading", { name: "Coach requests" })).toBeVisible();
  await expect(page.getByText("avery.sample@example.com")).toBeVisible();
  await expect(page.getByText("I coach adults at a small club and want an 800 plan they can follow together.")).toBeVisible();
  await page.getByRole("listitem").getByRole("button", { name: "Decline" }).click();
  await expect(page.getByText("Status: Pending")).toBeVisible();
  await page.getByRole("button", { name: "Confirm decline" }).click();
  await expect(page.getByText("Status: Declined")).toBeVisible();
});

test("CS-03 approve marks the request approved", async ({ page }) => {
  await install(page, "admin", null);
  await page.goto("/admin");
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Status: Approved")).toBeVisible();
});

test("signed-out coach sign-up goes to sign-in", async ({ page }) => {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    if (url.pathname === "/auth/session" || url.pathname === "/auth/me") {
      return json(route, { detail: "Sign in again." }, 401);
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
  await page.goto("/coach-signup");
  await expect(page).toHaveURL(/\/sign-in/);
});
