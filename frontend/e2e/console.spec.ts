import { expect, test } from "@playwright/test";
import { COUNSELLOR, login } from "./helpers";

test("counsellor opens a lead and adds a note", async ({ page }) => {
  await login(page, COUNSELLOR.email, COUNSELLOR.password);
  await expect(page).toHaveURL(/\/console/);

  await page.getByRole("navigation").getByRole("link", { name: "Leads" }).click();
  const table = page.getByRole("table");
  await expect(table).toBeVisible();
  await page.getByLabel("Classification").selectOption("Hot");
  await expect(page).toHaveURL(/classification=Hot/);
  await page.getByLabel("Classification").selectOption("");

  await table.locator("tbody tr").first().getByRole("link").click();
  await expect(page).toHaveURL(/\/console\/leads\/.+/);
  await expect(page.getByRole("heading", { name: "Score" })).toBeVisible();

  const note = `Called and discussed loan options (${Date.now()})`;
  await page.getByLabel("Add a note").fill(note);
  await page.getByRole("button", { name: "Add note" }).click();
  await expect(page.getByText(note)).toBeVisible();
});
