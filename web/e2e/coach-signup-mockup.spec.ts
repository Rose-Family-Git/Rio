import { expect, test } from "@playwright/test";

test("coach sign-up mockups render the index and CS-01 through CS-03", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(String(error)));

  const index = await page.goto("/mockups/coach-signup");
  expect(index?.status()).toBe(200);
  await expect(page.locator(".rio-cs-id")).toHaveText("Index");
  await expect(page.getByRole("link", { name: "CS-01 Coach sign-up" })).toBeVisible();
  await expect(page.getByRole("link", { name: "CS-02 Pending approval" })).toBeVisible();
  await expect(page.getByRole("link", { name: "CS-03 Coach requests" })).toBeVisible();
  await expect(page.getByRole("link", { name: "CS-03 Empty queue" })).toBeVisible();
  await expect(page.getByRole("link", { name: "CS-03 Approved and declined" })).toBeVisible();
  expect(await page.content()).toContain("noindex");

  await page.goto("/mockups/coach-signup/cs-01");
  await expect(page.locator(".rio-cs-id")).toHaveText("CS-01");
  await expect(page.getByRole("link", { name: "Mockup index" })).toBeVisible();
  await expect(page.getByLabel("Name", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Team or club name", { exact: true })).toBeVisible();
  await expect(page.getByLabel("I confirm I am 18 or older")).toBeVisible();
  await expect(page.getByLabel("Coaching goals and background")).toBeVisible();
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByText("Enter your name.")).toBeVisible();
  await expect(page.getByText("Confirm you are 18 or older.")).toBeVisible();
  await expect(page.getByText("Describe your coaching goals and background.")).toBeVisible();

  await page.getByLabel("Name", { exact: true }).fill("Riley Sample");
  await page.getByLabel("Team or club name", { exact: true }).fill("Example Club");
  await page.getByLabel("I confirm I am 18 or older").check();
  await page.getByLabel("Coaching goals and background").fill("I coach a small adult group and want an 800 plan.");
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page).toHaveURL(/\/mockups\/coach-signup\/cs-02/);
  await expect(page.getByText("CS-02", { exact: true })).toBeVisible();
  await expect(page.getByText("Your coach request was submitted and is waiting for admin approval.")).toBeVisible();
  await expect(page.getByText("This account stays an athlete account until an admin approves it.")).toBeVisible();
  await expect(page.getByText("Name: Riley Sample")).toBeVisible();
  await expect(page.getByText("Team or club: Example Club")).toBeVisible();
  await expect(page.getByText("The admin has been emailed about this request.")).toBeVisible();

  await page.goto("/mockups/coach-signup/cs-02");
  await expect(page.getByText("CS-02", { exact: true })).toBeVisible();
  await expect(page.getByText("Name: Avery Sample")).toBeVisible();
  await expect(page.getByText("Team or club: North Loop Club")).toBeVisible();

  await page.getByRole("link", { name: "Admin" }).click();
  await expect(page.getByText("CS-03", { exact: true })).toBeVisible();
  await expect(page.getByText("avery.sample@example.com")).toBeVisible();
  await expect(page.getByText("jordan.example@example.com")).toBeVisible();
  await expect(page.getByText("casey.placeholder@example.com")).toBeVisible();
  await page.getByRole("button", { name: "Approve" }).first().click();
  await expect(page.getByText("Status: Approved")).toBeVisible();
  await page.getByRole("button", { name: "Decline" }).first().click();
  await expect(page.getByText("Status: Declined")).toBeVisible();

  await page.getByRole("link", { name: "Empty", exact: true }).click();
  await expect(page.getByText("No pending coach requests.")).toBeVisible();
  await page.getByRole("link", { name: "Approved and declined" }).click();
  await expect(page.getByText("Status: Approved")).toBeVisible();
  await expect(page.getByText("Status: Declined")).toBeVisible();

  expect(errors).toEqual([]);
});
