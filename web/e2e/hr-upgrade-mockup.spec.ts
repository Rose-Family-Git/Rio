import { expect, test } from "@playwright/test";

const SCREENS = [
  { path: "/mockups/hr-upgrade/hr-a01", id: "HR-A01" },
  { path: "/mockups/hr-upgrade/hr-a01?state=error", id: "HR-A01" },
  { path: "/mockups/hr-upgrade/hr-a01?state=checked", id: "HR-A01" },
  { path: "/mockups/hr-upgrade/hr-a02", id: "HR-A02" },
  { path: "/mockups/hr-upgrade/hr-a02?state=error", id: "HR-A02" },
  { path: "/mockups/hr-upgrade/hr-a02?state=checked", id: "HR-A02" },
  { path: "/mockups/hr-upgrade/hr-a03?role=google", id: "HR-A03" },
  { path: "/mockups/hr-upgrade/hr-a03?role=existing", id: "HR-A03" },
  { path: "/mockups/hr-upgrade/hr-a03?role=username", id: "HR-A03" },
  { path: "/mockups/hr-upgrade/hr-a03?role=reprompt", id: "HR-A03" },
  { path: "/mockups/hr-upgrade/hr-a04", id: "HR-A04" },
  { path: "/mockups/hr-upgrade/hr-a04?state=on", id: "HR-A04" },
  { path: "/mockups/hr-upgrade/hr-a05", id: "HR-A05" },
  { path: "/mockups/hr-upgrade/hr-a05?state=on", id: "HR-A05" },
  { path: "/mockups/hr-upgrade/hr-a05?state=confirm", id: "HR-A05" },
  { path: "/mockups/hr-upgrade/hr-a05?state=deleted", id: "HR-A05" },
  { path: "/mockups/hr-upgrade/hr-a06", id: "HR-A06" },
  { path: "/mockups/hr-upgrade/hr-a07", id: "HR-A07" },
  { path: "/mockups/hr-upgrade/hr-a07?mode=lthr", id: "HR-A07" },
  { path: "/mockups/hr-upgrade/hr-a07?mode=lthr-165", id: "HR-A07" },
  { path: "/mockups/hr-upgrade/hr-a07?mode=lthr&runner=lthr-only", id: "HR-A07" },
  { path: "/mockups/hr-upgrade/hr-a07?mode=switch", id: "HR-A07" },
  { path: "/mockups/hr-upgrade/hr-a08", id: "HR-A08" },
  { path: "/mockups/hr-upgrade/hr-a08?state=accepted", id: "HR-A08" },
  { path: "/mockups/hr-upgrade/hr-a08?state=kept", id: "HR-A08" },
  { path: "/mockups/hr-upgrade/hr-a08?state=dismissed", id: "HR-A08" },
] as const;

test("HR upgrade mockups render the index and HR-A01 through HR-A08", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(String(error)));

  const index = await page.goto("/mockups/hr-upgrade");
  expect(index?.status()).toBe(200);
  await expect(page.locator(".rio-hrm-id")).toHaveText("Index");
  await expect(page.getByRole("link", { name: "HR-A01 /create-account, Terms unchecked" })).toBeVisible();
  await expect(page.getByRole("link", { name: "HR-A08 Suggestion dismissed" })).toBeVisible();
  expect(await page.content()).toContain("noindex");

  for (const screen of SCREENS) {
    const response = await page.goto(screen.path);
    expect(response?.status(), screen.path).toBe(200);
    await expect(page.locator(".rio-hrm-id")).toHaveText(screen.id);
    await expect(page.getByRole("link", { name: "Mockup index" })).toBeVisible();
    expect(await page.content()).toContain("noindex");
  }

  await page.goto("/mockups/hr-upgrade/hr-a01");
  await expect(page.getByLabel("I agree to the")).not.toBeChecked();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Please agree to the Terms and Privacy Policy to continue.")).toBeVisible();

  await page.goto("/mockups/hr-upgrade/hr-a03?role=google");
  await expect(page.getByRole("heading", { name: "Before you start" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Agree and continue" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Log out" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Skip" })).toHaveCount(0);

  await page.goto("/mockups/hr-upgrade/hr-a06");
  await expect(page.getByLabel("I don't have a heart rate monitor")).toBeChecked();
  await expect(page.getByLabel("Save detailed heart-rate data")).toHaveCount(0);

  await page.goto("/mockups/hr-upgrade/hr-a07?mode=lthr");
  await expect(page.getByText("30–144 bpm")).toBeVisible();
  await expect(page.getByText("145–152 bpm")).toBeVisible();
  await expect(page.getByText("170–230 bpm")).toBeVisible();

  await page.goto("/mockups/hr-upgrade/hr-a08");
  await expect(page.getByText("Your recent runs suggest your threshold heart rate may be about 176 bpm.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Use 176 bpm" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Keep mine" })).toBeVisible();
  await page.getByRole("button", { name: "Use 176 bpm" }).click();
  await expect(page.getByLabel("Threshold heart rate")).toHaveValue("176");
  await expect(page.getByText("176–230 bpm")).toBeVisible();

  await page.goto("/mockups/hr-upgrade/hr-a08?state=accepted");
  await expect(page.getByLabel("Threshold heart rate")).toHaveValue("176");
  await expect(page.getByText("176–230 bpm")).toBeVisible();

  expect(errors).toEqual([]);
});
