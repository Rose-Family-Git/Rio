import { expect, test } from "@playwright/test";

test("HR-A01 create account Terms checkbox starts unchecked and blocks submit", async ({ page }) => {
  await page.goto("/create-account");
  const box = page.getByRole("checkbox", { name: /I agree to the/ });
  const age = page.getByRole("checkbox", { name: "I confirm I am 13 or older" });
  await expect(box).toBeVisible();
  await expect(box).not.toBeChecked();
  await expect(age).toBeVisible();
  await expect(age).not.toBeChecked();
  await expect(page.getByLabel("I confirm I am 13 or older")).toBeVisible();
  await expect(page.getByRole("link", { name: "Terms" }).first()).toHaveAttribute("target", "_blank");
  await expect(page.getByRole("link", { name: "Privacy Policy" })).toHaveAttribute("target", "_blank");
  await page.getByLabel("Name", { exact: true }).fill("Ada");
  await page.getByLabel("Email").fill("ada@example.com");
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByLabel("Username").fill("adalane");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Please agree to the Terms and Privacy Policy to continue.")).toBeVisible();
  await box.focus();
  await expect(box).toBeFocused();
  await box.check();
  let sent = false;
  await page.route("**/auth/sign-up", async (route) => {
    sent = true;
    await route.continue();
  });
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Confirm you are 13 or older.")).toBeVisible();
  expect(sent).toBe(false);
  await age.focus();
  await expect(age).toBeFocused();
});

test("HR-A03 gate is keyboard reachable after a local account without acceptance", async ({ page }) => {
  const email = `gate-${Date.now()}@example.com`;
  const created = await page.request.post("http://localhost:8000/auth/sign-up", {
    data: { email, password: "correct-horse", name: "Ada", username: email.replace(/[^a-z0-9]/gi, "").slice(0, 20) },
  });
  expect(created.ok()).toBeTruthy();
  // Local signup records acceptance. Clear it by signing in after a raw account would still be accepted.
  // Existing-account gate is covered when /auth/me reports legal_accepted false.
  await page.route("**/auth/me", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({
      status: response.status(),
      contentType: "application/json",
      body: JSON.stringify({ ...body, legal_accepted: false }),
    });
  });
  await page.route("**/auth/session", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({
      status: response.status(),
      contentType: "application/json",
      body: JSON.stringify({ ...body, legal_accepted: false }),
    });
  });
  await page.goto("/home");
  await expect(page.getByRole("heading", { name: "Before you start" })).toBeVisible();
  await expect(page.getByText("Rio gives training guidance. It is not medical advice.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Agree and continue" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Log out" })).toBeVisible();
  const box = page.getByRole("checkbox", { name: /I agree to the/ });
  const age = page.getByRole("checkbox", { name: "I confirm I am 13 or older" });
  await expect(box).not.toBeChecked();
  await expect(age).toBeVisible();
  await expect(age).not.toBeChecked();
  await box.focus();
  await expect(box).toBeFocused();
  await page.keyboard.press("Space");
  await expect(page.getByRole("button", { name: "Agree and continue" })).toBeDisabled();
  await age.focus();
  await expect(age).toBeFocused();
  await page.keyboard.press("Space");
  await expect(page.getByRole("button", { name: "Agree and continue" })).toBeEnabled();
});

test("HR-A04 and HR-A06 heart-rate opt-in and no-monitor hide", async ({ page }) => {
  test.setTimeout(180_000);
  const email = `hr01-${Date.now()}@example.com`;
  await page.goto("/create-account");
  await page.getByLabel("Name", { exact: true }).fill("Rita");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByLabel("Username").fill(email.replace(/[^a-z0-9]/gi, "").slice(0, 20));
  await page.getByRole("checkbox", { name: /I agree to the/ }).check();
  await page.getByRole("checkbox", { name: "I confirm I am 13 or older" }).check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/easy-pace$/);
  await page.goto("/heart-rate");
  await expect(page.getByRole("checkbox", { name: "Save detailed heart-rate data" })).toBeVisible();
  await expect(page.getByRole("checkbox", { name: "Save detailed heart-rate data" })).not.toBeChecked();
  await expect(page.getByRole("button", { name: "Delete my HR data" })).toBeVisible();
  await page.getByRole("checkbox", { name: "Save detailed heart-rate data" }).check();
  await expect(page.getByRole("checkbox", { name: "Save detailed heart-rate data" })).toBeChecked();
  await page.getByRole("checkbox", { name: "Save detailed heart-rate data" }).click();
  await expect(page.getByText("Delete saved heart-rate details and resting heart-rate history? Your zones stay.")).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click({ timeout: 15_000 });
  await expect(page.getByRole("checkbox", { name: "Save detailed heart-rate data" })).toBeChecked();
  await page.getByLabel("I don't have a heart rate monitor").check();
  await expect(page.getByRole("checkbox", { name: "Save detailed heart-rate data" })).toHaveCount(0);
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { name: "Your easy pace" })).toBeVisible();
  await page.goto("/settings");
  await page.getByRole("tab", { name: "Data & privacy" }).click();
  await page.locator("#toc-privacy > summary").click();
  await expect(page.getByRole("checkbox", { name: "Save detailed heart-rate data" })).toHaveCount(0);
});

test("HR-A05 settings privacy delete confirm", async ({ page }) => {
  test.setTimeout(120_000);
  const email = `priv-${Date.now()}@example.com`;
  await page.goto("/create-account");
  await page.getByLabel("Name", { exact: true }).fill("Rita");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByLabel("Username").fill(email.replace(/[^a-z0-9]/gi, "").slice(0, 20));
  await page.getByRole("checkbox", { name: /I agree to the/ }).check();
  await page.getByRole("checkbox", { name: "I confirm I am 13 or older" }).check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/easy-pace$/);
  await page.goto("/settings");
  await page.getByRole("tab", { name: "Data & privacy" }).click();
  await page.locator("#toc-privacy > summary").click();
  await expect(page.getByRole("checkbox", { name: "Save detailed heart-rate data" })).toBeVisible();
  await page.getByRole("button", { name: "Delete my HR data" }).click();
  await expect(page.getByText("Delete saved heart-rate details and resting heart-rate history? Your zones stay.")).toBeVisible();
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByText("Heart-rate details deleted.")).toBeVisible();
});
