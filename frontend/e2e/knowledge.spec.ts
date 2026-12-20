import { expect, test } from "@playwright/test";
import { COUNSELLOR, login, uniqueEmail } from "./helpers";

test("counsellor answers an open knowledge gap", async ({ page, playwright, baseURL }) => {
  // A student asks something the knowledge base can't answer, which opens a gap.
  const student = await playwright.request.newContext({ baseURL });
  const stamp = Date.now();
  const question = `What is the capital of Peru, reference ${stamp}?`;
  expect((await student.post("/api/auth/signup", { data: { name: "Gap Student", email: uniqueEmail("gap"), password: "e2e-password-1" } })).ok()).toBeTruthy();
  const conv = await (await student.post("/api/chat/conversations", { data: { language: "en-IN" } })).json();
  const reply = await (await student.post(`/api/chat/conversations/${conv.id}/messages`, { data: { text: question } })).json();
  expect(reply.turn.grounded, "an off-topic question should not be grounded").toBe(false);
  await student.dispose();

  await login(page, COUNSELLOR.email, COUNSELLOR.password);
  await expect(page).toHaveURL(/\/console/);
  await page.goto("/console/knowledge");

  const row = page.getByRole("listitem").filter({ hasText: String(stamp) });
  await expect(row).toBeVisible({ timeout: 15_000 });
  await row.getByRole("button", { name: "Answer" }).click();

  const dialog = page.getByRole("dialog", { name: "Answer this question" });
  await dialog.getByLabel("Answer").fill("Lima. We only advise on study abroad, so a counsellor will help with anything course related.");
  await dialog.getByRole("button", { name: "Save answer" }).click();
  await expect(page.getByText("Answer added to the knowledge base")).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: String(stamp) })).toHaveCount(0);

  await page.getByRole("radio", { name: "Answered" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: String(stamp) })).toBeVisible();

  // Clean up: remove the knowledge entry the answer created, so the next run's question stays unanswerable.
  const entries = (await (await page.request.get("/api/console/kb/entries")).json()).items as { id: string; title: string }[];
  for (const e of entries.filter((x) => x.title.includes(String(stamp)))) {
    expect((await page.request.delete(`/api/console/kb/entries/${e.id}`)).status()).toBe(204);
  }
});
