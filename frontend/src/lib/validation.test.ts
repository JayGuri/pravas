import { describe, expect, it } from "vitest";
import { normalizePhone, validateLogin, validateProfile, validateSignup } from "./validation";
import { validateNewPassword } from "./validation";

const emptyProfile = { gpa_percent: "", test_score: "", test_type: "", budget_lakh: "", work_experience_years: "", email: "" };

describe("normalizePhone", () => {
  it.each([
    ["98765 43210", "+919876543210"],
    ["919876543210", "+919876543210"],
    ["+44 7700 900123", "+447700900123"],
  ])("%s → %s", (raw, out) => expect(normalizePhone(raw)).toBe(out));
  it.each(["12345", "5876543210", "abc"])("rejects %s", (raw) => expect(normalizePhone(raw)).toBeNull());
});

describe("validateSignup", () => {
  it("accepts a valid signup without a phone", () => {
    expect(validateSignup({ name: "Asha Rao", email: "asha@example.com", password: "longenough", phone: "" })).toEqual({});
  });
  it("flags each bad field", () => {
    expect(validateSignup({ name: "A", email: "nope", password: "short", phone: "123" })).toEqual({
      name: expect.any(String), email: expect.any(String), password: expect.any(String), phone: expect.any(String),
    });
  });
});

describe("validateLogin", () => {
  it("requires both fields", () => expect(Object.keys(validateLogin({ email: "", password: "" }))).toEqual(["email", "password"]));
});

describe("validateProfile", () => {
  it("accepts an empty form (everything optional)", () => expect(validateProfile(emptyProfile)).toEqual({}));
  it("checks score range for the chosen test", () => {
    expect(validateProfile({ ...emptyProfile, test_type: "IELTS", test_score: "9.5" }).test_score).toMatch(/between 0 and 9/);
    expect(validateProfile({ ...emptyProfile, test_type: "PTE", test_score: "65" })).toEqual({});
    expect(validateProfile({ ...emptyProfile, test_type: "TOEFL", test_score: "121" }).test_score).toBeDefined();
  });
  it("needs a test type when a score is given", () => {
    expect(validateProfile({ ...emptyProfile, test_score: "7" }).test_type).toBeDefined();
  });
  it("bounds marks, budget and experience", () => {
    const e = validateProfile({ ...emptyProfile, gpa_percent: "104", budget_lakh: "0", work_experience_years: "-1" });
    expect(validateProfile({ ...emptyProfile, gpa_percent: "30" }).gpa_percent).toMatch(/35 and 100/);
    expect(Object.keys(e).sort()).toEqual(["budget_lakh", "gpa_percent", "work_experience_years"]);
  });
  it("rejects non-numeric input", () => expect(validateProfile({ ...emptyProfile, gpa_percent: "seventy" }).gpa_percent).toBeDefined());
});

describe("validateNewPassword", () => {
  it("needs 8+ characters and a matching confirmation", () => {
    expect(validateNewPassword("short", "short")).toEqual({ password: "Use at least 8 characters." });
    expect(validateNewPassword("long-enough", "different")).toEqual({ confirm: "The passwords don't match." });
    expect(validateNewPassword("long-enough", "long-enough")).toEqual({});
  });
});
