export type Errors = Record<string, string>;

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** Indian mobile (10 digits starting 6-9), optionally +91, or any E.164 number. */
export function normalizePhone(raw: string): string | null {
  const digits = raw.replace(/[^\d+]/g, "");
  if (/^[6-9]\d{9}$/.test(digits)) return `+91${digits}`;
  if (/^91[6-9]\d{9}$/.test(digits)) return `+${digits}`;
  if (/^\+[1-9]\d{7,14}$/.test(digits)) return digits;
  return null;
}

export function validateSignup(v: { name: string; email: string; password: string; phone: string }): Errors {
  const e: Errors = {};
  if (v.name.trim().length < 2) e.name = "Enter your full name.";
  if (!EMAIL.test(v.email.trim())) e.email = "Enter a valid email address.";
  if (v.password.length < 8) e.password = "Use at least 8 characters.";
  if (v.phone.trim() && !normalizePhone(v.phone)) e.phone = "Enter a 10-digit Indian mobile or a number with country code.";
  return e;
}

export function validateLogin(v: { email: string; password: string }): Errors {
  const e: Errors = {};
  if (!EMAIL.test(v.email.trim())) e.email = "Enter a valid email address.";
  if (!v.password) e.password = "Enter your password.";
  return e;
}

export function validateProfile(v: {
  gpa_percent: string;
  test_score: string;
  test_type: string;
  budget_lakh: string;
  work_experience_years: string;
  email: string;
}): Errors {
  const e: Errors = {};
  const num = (s: string) => (s.trim() === "" ? null : Number(s));
  const gpa = num(v.gpa_percent);
  if (gpa !== null && (Number.isNaN(gpa) || gpa < 35 || gpa > 100)) e.gpa_percent = "Enter a percentage between 35 and 100.";
  const score = num(v.test_score);
  if (score !== null) {
    const ranges: Record<string, [number, number]> = { IELTS: [0, 9], PTE: [10, 90], TOEFL: [0, 120] };
    const [lo, hi] = ranges[v.test_type] ?? [0, 120];
    if (Number.isNaN(score) || score < lo || score > hi) e.test_score = `Enter a ${v.test_type || "test"} score between ${lo} and ${hi}.`;
    if (!v.test_type) e.test_type = "Choose which test this score is for.";
  }
  const budget = num(v.budget_lakh);
  if (budget !== null && (Number.isNaN(budget) || budget < 1 || budget > 500)) e.budget_lakh = "Enter a budget in lakh rupees, e.g. 35.";
  const exp = num(v.work_experience_years);
  if (exp !== null && (Number.isNaN(exp) || exp < 0 || exp > 40)) e.work_experience_years = "Enter years between 0 and 40.";
  if (v.email.trim() && !EMAIL.test(v.email.trim())) e.email = "Enter a valid email address.";
  return e;
}

export function validateEmail(v: string): string | undefined {
  return EMAIL.test(v.trim()) ? undefined : "Enter a valid email address.";
}

export function validateNewPassword(password: string, confirm: string): Errors {
  const e: Errors = {};
  if (password.length < 8) e.password = "Use at least 8 characters.";
  else if (password.length > 128) e.password = "Use 128 characters or fewer.";
  if (!e.password && confirm !== password) e.confirm = "The passwords don't match.";
  return e;
}
