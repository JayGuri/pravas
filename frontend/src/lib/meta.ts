import type { University } from "./types";

export const SITE_DESCRIPTION =
  "Ask Priya, an AI study-abroad counsellor, about universities, costs in rupees, visas and scholarships in the UK, Ireland and Dubai. Every answer shows its source.";

/** [path, title, description]. Public pages are indexable; signed-in areas and one-off pages are not. */
const META: [RegExp, string, string?][] = [
  [/^\/$/, "Study in the UK, Ireland and Dubai", SITE_DESCRIPTION],
  [/^\/universities\/./, "University", "Courses, entry requirements and first-year costs in rupees."],
  [/^\/universities/, "Universities", "Compare universities in the UK, Ireland and Dubai by subject, ranking and yearly fees, with entry requirements for Indian students."],
  [/^\/scholarships/, "Scholarships", "Scholarships for Indian students in the UK, Ireland and Dubai, with eligibility and deadlines."],
  [/^\/costs/, "Cost calculator", "Estimate tuition and living costs for your first year abroad, in rupees at today's exchange rate."],
  [/^\/privacy/, "Privacy policy", "What Pravas stores, who can see it, and how to delete it."],
  [/^\/terms/, "Terms of use", "The terms for using Pravas and its AI counsellor."],
  [/^\/login/, "Sign in"],
  [/^\/signup/, "Create an account", "Create a free account and get a personal study-abroad plan from Priya."],
  [/^\/forgot-password/, "Reset your password"],
  [/^\/reset-password/, "Choose a new password"],
  [/^\/app\/chat/, "Talk to Priya"],
  [/^\/app\/profile/, "Profile"],
  [/^\/app\/sessions/, "Sessions"],
  [/^\/app\/conversations/, "History"],
  [/^\/app\/?$/, "My plan"],
  [/^\/console\/leads\/./, "Lead"],
  [/^\/console\/leads/, "Leads"],
  [/^\/console\/live/, "Live"],
  [/^\/console\/conversations/, "Conversations"],
  [/^\/console\/knowledge/, "Knowledge"],
  [/^\/console\/appointments/, "Appointments"],
  [/^\/console\/analytics/, "Analytics"],
  [/^\/console\/messages/, "Messages"],
  [/^\/console\/team/, "Team"],
  [/^\/console\/account/, "Your account"],
  [/^\/console\/?$/, "Console"],
];
const INDEXABLE = /^\/$|^\/(universities(\/[\w-]+)?|scholarships|costs|privacy|terms|signup)$/;

export interface PageMeta {
  title: string;
  description: string;
  indexable: boolean;
}

/** Used by the app on navigation and by the prerender step, so crawlers and people see the same thing. */
export function metaFor(pathname: string, uni?: University): PageMeta {
  const path = pathname === "/" ? "/" : pathname.replace(/\/$/, "");
  const hit = META.find(([re]) => re.test(path));
  if (uni) {
    return {
      title: `${uni.name}: courses, fees and entry requirements · Pravas`,
      description: `${uni.name}, ${uni.city}: ${uni.courses?.length ?? 0} courses with yearly fees, IELTS and minimum marks for Indian students.`,
      indexable: true,
    };
  }
  return { title: `${hit?.[1] ?? "Page not found"} · Pravas`, description: hit?.[2] ?? SITE_DESCRIPTION, indexable: Boolean(hit) && INDEXABLE.test(path) };
}
