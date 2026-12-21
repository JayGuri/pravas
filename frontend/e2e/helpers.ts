import { expect, type Page } from "@playwright/test";

/** Seeded staff accounts. Override with env vars if the seed prints different ones. */
export const COUNSELLOR = {
  email: process.env.E2E_COUNSELLOR_EMAIL ?? "arjun@pravas.example",
  password: process.env.E2E_COUNSELLOR_PASSWORD ?? "PravasCounsel#2026",
};

export const uniqueEmail = (tag: string) => `e2e-${tag}-${Date.now()}-${Math.floor(Math.random() * 1e4)}@example.com`;

export async function signup(page: Page, name = "Asha Kulkarni") {
  const email = uniqueEmail("student");
  await page.goto("/signup");
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("e2e-password-1");
  await page.getByRole("button", { name: /create account/i }).click();
  await expect(page).toHaveURL(/\/app/);
  return email;
}

export async function login(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: /sign in/i }).click();
}

/** Next Monday–Friday at least one day ahead, as YYYY-MM-DD in local time. */
export function nextWeekday(): string {
  const d = new Date();
  do d.setDate(d.getDate() + 1);
  while (d.getDay() === 0 || d.getDay() === 6);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
