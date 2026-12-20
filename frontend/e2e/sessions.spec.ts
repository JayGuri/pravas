import { expect, test } from "@playwright/test";
import { nextWeekday, signup } from "./helpers";

test("book a session and cancel it", async ({ page }) => {
  await signup(page);
  await page.goto("/app/sessions");
  await page.getByLabel("Date").fill(nextWeekday());

  const free = page.locator('input[name="slot"]:not([disabled])').first();
  await expect(free).toBeAttached({ timeout: 15_000 });
  await free.locator("xpath=..").click();
  await page.getByLabel("What would you like to discuss?").fill("Shortlisting MSc courses in the UK");
  await page.getByRole("button", { name: /^Book / }).click();
  await expect(page.getByText(/Session booked for/)).toBeVisible();

  const upcoming = page.getByRole("list", { name: "Upcoming sessions" });
  await expect(upcoming.getByText("Shortlisting MSc courses in the UK")).toBeVisible();
  await expect(upcoming.getByRole("link", { name: /add to calendar/i })).toHaveAttribute("href", /\/api\/appointments\/.+\/ics$/);

  await upcoming.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Cancel session" }).click();
  await expect(page.getByText("Session cancelled")).toBeVisible();
  await expect(page.getByRole("list", { name: "Past sessions" }).getByText("Cancelled")).toBeVisible();
});
