import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada Lovelace",
  username: "",
  role: "athlete",
  kind: "local",
  today: "2026-11-10",
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false, preferred: "" },
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, username = "") {
  const user = structuredClone(athlete);
  user.username = username;
  let handle = username;
  let canChange = true;
  let nextChange: string | null = null;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/auth/me") return json(route, user);
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/auth/google") return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/seasons/current") return json(route, { detail: "No current season." }, 404);
    if (path === "/username" && method === "GET") {
      return json(route, { username: handle, can_change: canChange, next_change_on: nextChange, needs_username: handle === "" });
    }
    if (path === "/username" && method === "PUT") {
      const body = route.request().postDataJSON() as { username?: string };
      if (body.username === "rio") {
        return json(route, { detail: "That username is not available.", reason_code: "username_refused" }, 400);
      }
      handle = String(body.username || "").toLowerCase();
      canChange = false;
      nextChange = "2027-01-03";
      user.username = handle;
      return json(route, {
        username: handle,
        can_change: false,
        next_change_on: nextChange,
        reason_code: "username_set",
        message: "Username saved.",
      });
    }
    if (path === "/home") {
      return json(route, {
        today: user.today,
        athlete: user,
        hello: handle ? `Hey, ${handle}` : "Welcome back",
        strava_offer: false,
        copy: "",
        season: null,
      });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("create account ends with a username field", async ({ page }) => {
  await install(page);
  await page.goto("/create-account");
  const name = await page.locator("#name").boundingBox();
  const username = await page.locator("#username").boundingBox();
  expect(name && username && username.y > name.y).toBeTruthy();
  await page.getByLabel("Name", { exact: true }).fill("Ada");
  await page.getByLabel("Email").fill("ada@example.com");
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Use 1 to 40 letters and digits, and include a letter.")).toBeVisible();
  await expect(page.locator("main").getByText("Ada Lovelace")).toHaveCount(0);
});

test("settings asks for a username and then holds it for 30 days", async ({ page }) => {
  await install(page);
  await page.goto("/settings");
  await expect(page.getByText("Pick a username")).toBeVisible();
  await expect(page.locator("main").getByText("Ada Lovelace")).toHaveCount(0);
  await page.locator("#settings-username").fill("rio");
  await page.locator("#settings-username").blur();
  await expect(page.getByText("That username is not available.")).toBeVisible();
  await page.locator("#settings-username").fill("lane4");
  await page.locator("#settings-username").blur();
  await expect(page.getByText("You can change your username again on 2027-01-03.")).toBeVisible();
  await expect(page.locator("#settings-username")).toBeDisabled();
});

test("a new google account ends on the username page", async ({ page }) => {
  await install(page);
  await page.route("**/auth/google/callback**", async (route) => {
    await json(route, {
      email: "ada@example.com",
      display_name: "Ada Lovelace",
      kind: "hosted",
      needs_username: true,
      username: "",
    });
  });
  await page.goto("/auth/callback?code=abc&flow=flow");
  await expect(page.getByRole("heading", { name: "Pick a username" })).toBeVisible();
  await expect(page.locator("main").getByText("Ada Lovelace")).toHaveCount(0);
  await expect(page.getByText("Your account name is not shown.")).toBeVisible();
});
