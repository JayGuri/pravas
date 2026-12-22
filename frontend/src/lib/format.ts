const inr = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });

export function money(amount: number | null | undefined, currency = "GBP"): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) return "—";
  return new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-GB", {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
  }).format(amount);
}

/** ₹ amounts in lakh, the unit Indian families budget in. */
export function lakh(amountInr: number | null | undefined): string {
  if (amountInr === null || amountInr === undefined) return "—";
  if (amountInr >= 1e5) return `₹${(amountInr / 1e5).toFixed(amountInr >= 1e7 ? 0 : 1)} lakh`;
  return inr.format(amountInr);
}

export function date(iso: string | null | undefined, opts: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" }): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("en-IN", opts);
}

export function time(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
}

export function dateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return `${date(iso, { day: "numeric", month: "short" })}, ${time(iso)}`;
}

export function relative(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "never";
  const diff = Math.round((now - new Date(iso).getTime()) / 1000);
  if (diff < 45) return "just now";
  const mins = Math.round(diff / 60);
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days} d ago`;
  return date(iso);
}

export const LANGUAGES: { value: "en-IN" | "hi-IN" | "mr-IN"; label: string }[] = [
  { value: "en-IN", label: "English" },
  { value: "hi-IN", label: "Hindi" },
  { value: "mr-IN", label: "Marathi" },
];

/** Human labels for profile fields (used for "captured" panels, provenance and completeness). */
export const FIELD_LABELS: Record<string, string> = {
  name: "Name",
  email: "Email",
  phone: "Phone",
  location: "City",
  education_level: "Wants to study",
  field: "Field of interest",
  institution: "Institution",
  gpa_percent: "Academic score (%)",
  target_countries: "Target countries",
  course_interest: "Course",
  intake: "Intake",
  test_type: "English test",
  test_score: "Test score",
  test_stage: "Test status",
  budget_lakh: "Budget (lakh ₹)",
  scholarship_interest: "Scholarships",
  work_experience_years: "Work experience",
};

const VALUE_LABELS: Record<string, string> = {
  Undergraduate: "Bachelor's degree",
  Postgraduate: "Master's degree",
  not_started: "Not started",
  preparing: "Preparing",
  completed: "Taken",
  UAE: "Dubai (UAE)",
};

export function fieldValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (Array.isArray(value)) return value.length ? value.map((v) => VALUE_LABELS[String(v)] ?? String(v)).join(", ") : "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "string") return VALUE_LABELS[value] ?? value.replace(/_/g, " ");
  return String(value);
}

export const STATUS_LABELS: Record<string, string> = {
  new: "New",
  contacted: "Contacted",
  qualified: "Qualified",
  applying: "Applying",
  enrolled: "Enrolled",
  lost: "Lost",
};

export function initials(name: string | null | undefined): string {
  if (!name) return "?";
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join("");
}

export const PERSONA_LABELS: Record<string, string> = {
  researched_scholar: "Well researched",
  anxious_first_timer: "Anxious first-timer",
  proxy_parent: "Parent or guardian",
  budget_constrained: "Budget first",
  returning_dropout: "Trying again",
  explorer: "Exploring options",
};

/** How the exchange-rate service names itself, in words. */
export const fxSource = (s: string) =>
  s === "frankfurter_ecb" ? "European Central Bank rate, via Frankfurter" : s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
