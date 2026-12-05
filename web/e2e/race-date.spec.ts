import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test } from "@playwright/test";

// Both tests rewrite the shared local account file outside the API.
test.describe.configure({ mode: "serial" });

const ACCOUNTS = "/tmp/rio-playwright-accounts.json";
const INPUTS = {
  current_time: "2:02.9",
  start_date: "2026-04-19",
  goal_time: "1:55.0",
  goal_date: "2027-03-19",
};

function shiftStoredRace(email: string, marked: boolean) {
  const script = `
import json, sys
from pathlib import Path
from api.state import state_key
from services.season_store import save_local_season
from ui.accounts import authenticate, read_record, write_record
from ui.plan_store import storage_key

email, marked, accounts = sys.argv[1], sys.argv[2] == "marked", Path(sys.argv[3])
found = authenticate(accounts, email, "correct-horse")
if found is None:
    raise SystemExit("account did not open")
email, seal = found
inputs = ("2:02.9", "2026-04-19", "1:55.0", "2027-03-19")
raw = read_record(accounts, email, seal, state_key(inputs))
stored = json.loads(raw or "")
plan = stored["plan"]
plan.pop("goal_date", None)
plan.pop("race_repaired_on", None)
for session in plan["sessions"]:
    if session.get("template_id") != "rr_800_r0_x1":
        continue
    session["date"] = "2027-03-20"
    session["day_of_week"] = "Saturday"
    session["reason_codes"] = [code for code in session["reason_codes"] if code != "race_on_goal_date"]
write_record(accounts, email, seal, state_key(inputs), json.dumps(stored))
marks = {1: "on_track"} if marked else {}
save_local_season(accounts, email, seal, storage_key(inputs), marks, {}, [])
`;
  execFileSync("python3", ["-c", script, email, marked ? "marked" : "open", ACCOUNTS], {
    cwd: path.join(__dirname, "../.."),
    env: process.env,
  });
}

async function signedInSeason(page: import("@playwright/test").Page, email: string) {
  const created = await page.request.post("http://localhost:8000/auth/sign-up", {
    data: { email, password: "correct-horse", name: "Ada" },
  });
  expect(created.ok()).toBeTruthy();
  const pace = await page.request.patch("http://localhost:8000/settings", {
    data: { easy_pace: "7:25", easy_pace_unit: "mi", intro_seen: true },
  });
  expect(pace.ok()).toBeTruthy();
  const season = await page.request.post("http://localhost:8000/seasons", { data: INPUTS });
  expect(season.ok()).toBeTruthy();
}

test("an unmarked season repairs on Home with no button", async ({ page }) => {
  test.setTimeout(120_000);
  const email = `repair-open-${Date.now()}@example.com`;
  await signedInSeason(page, email);
  shiftStoredRace(email, false);
  await page.goto("/home");
  await expect(page.getByText("Your race date is 19 March 2027. The 800 sits on that day.")).toBeVisible();
  await expect(page.getByText("The last phase is a short taper so you show up fresh on 19 March 2027.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Fix my race date" })).toHaveCount(0);
});

test("a marked season keeps the button until it is tapped", async ({ page }) => {
  test.setTimeout(120_000);
  const email = `repair-mark-${Date.now()}@example.com`;
  await signedInSeason(page, email);
  shiftStoredRace(email, true);
  const before = await page.request.get("http://localhost:8000/seasons/current");
  expect(before.ok()).toBeTruthy();
  const early = (await before.json()).plan.sessions.find(
    (session: { week_number?: number; day_of_week?: string }) => session.week_number === 1 && session.day_of_week === "Tuesday",
  );
  await page.goto("/home");
  const button = page.getByRole("button", { name: "Fix my race date" });
  await expect(button).toBeVisible();
  await expect(page.getByText("Past weeks stay as they are.")).toBeVisible();
  await expect(page.getByText("Your race date is 19 March 2027.")).toHaveCount(0);
  await button.click();
  await expect(page.getByText("Your race date is 19 March 2027. The 800 sits on that day.")).toBeVisible();
  await expect(page.getByText("show up fresh on 19 March 2027.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Fix my race date" })).toHaveCount(0);
  const after = await page.request.get("http://localhost:8000/seasons/current");
  expect(after.ok()).toBeTruthy();
  const later = (await after.json()).plan.sessions.find(
    (session: { week_number?: number; day_of_week?: string }) => session.week_number === 1 && session.day_of_week === "Tuesday",
  );
  expect(later.template_id).toBe(early.template_id);
  expect(later.date).toBe(early.date);
  const races = (await after.json()).plan.sessions.filter(
    (session: { template_id?: string }) => session.template_id === "rr_800_r0_x1",
  );
  expect(races).toHaveLength(1);
  expect(races[0].date).toBe("2027-03-19");
});
