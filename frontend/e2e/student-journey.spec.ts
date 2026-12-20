import { expect, test } from "@playwright/test";
import { signup } from "./helpers";

test("signup, fill profile, chat with Priya, see the plan on the dashboard", async ({ page }) => {
  await signup(page);

  // Profile: a few facts typed by the student.
  await page.getByRole("navigation").getByRole("link", { name: "Profile" }).click();
  await expect(page.getByRole("heading", { name: "Your profile" })).toBeVisible();
  await page.getByLabel("Level of study").selectOption("Postgraduate");
  await page.getByLabel("Course").fill("MSc Data Science");
  await page.getByText("United Kingdom", { exact: false }).first().click();
  await page.getByLabel("Total budget (₹ lakh)").fill("35");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Profile saved")).toBeVisible();

  // Chat: start, ask, get a reply.
  await page.getByRole("navigation").getByRole("link", { name: "Talk to Priya" }).click();
  const start = page.getByRole("button", { name: "Start conversation" });
  const input = page.getByLabel("Message Priya");
  await expect(start.or(input)).toBeVisible();
  if (await start.isVisible()) await start.click();
  await expect(input).toBeVisible();
  await input.fill("My IELTS score is 7 and I want to start in September 2027. What would Leeds cost?");
  await input.press("Enter");
  const replies = page.locator("li").filter({ has: page.getByText("Priya:", { exact: true }) });
  await expect(replies).toHaveCount(2, { timeout: 45_000 }); // greeting + reply

  await page.getByRole("button", { name: "End conversation" }).click();
  await expect(page.getByRole("dialog", { name: "Conversation saved" })).toBeVisible({ timeout: 45_000 });
  await page.getByRole("link", { name: "See my plan" }).click();

  // Dashboard reflects the profile.
  await expect(page).toHaveURL(/\/app$/);
  await expect(page.getByRole("progressbar")).toBeVisible();
  await expect(page.getByText(/MSc Data Science/i).first()).toBeVisible();
});
