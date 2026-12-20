import type { Classification, LeadStatus } from "./types";

export interface LeadsQuery {
  q: string;
  classification: Classification | "";
  status: LeadStatus | "";
  assigned: "any" | "me";
  sort: "score" | "recent";
  page: number;
}

const CLASSES = ["Hot", "Warm", "Cold"];
const STATUSES = ["new", "contacted", "qualified", "applying", "enrolled", "lost"];

/** Read the leads filters from the URL, dropping anything invalid so a hand-edited link can't break the request. */
export function parseLeadsQuery(p: URLSearchParams): LeadsQuery {
  const page = Number(p.get("page"));
  return {
    q: (p.get("q") ?? "").slice(0, 100),
    classification: CLASSES.includes(p.get("classification") ?? "") ? (p.get("classification") as Classification) : "",
    status: STATUSES.includes(p.get("status") ?? "") ? (p.get("status") as LeadStatus) : "",
    assigned: p.get("assigned") === "me" ? "me" : "any",
    sort: p.get("sort") === "recent" ? "recent" : "score",
    page: Number.isInteger(page) && page > 0 ? page : 1,
  };
}

/** Write filters back to the URL, omitting defaults so links stay short. Changing any filter resets to page 1. */
export function toSearchParams(q: LeadsQuery): URLSearchParams {
  const out = new URLSearchParams();
  if (q.q.trim()) out.set("q", q.q.trim());
  if (q.classification) out.set("classification", q.classification);
  if (q.status) out.set("status", q.status);
  if (q.assigned !== "any") out.set("assigned", q.assigned);
  if (q.sort !== "score") out.set("sort", q.sort);
  if (q.page > 1) out.set("page", String(q.page));
  return out;
}

export function updateLeadsQuery(q: LeadsQuery, patch: Partial<LeadsQuery>): LeadsQuery {
  return { ...q, ...patch, page: "page" in patch ? patch.page! : 1 };
}

/** The API request: same keys, plus a fixed page size, with empty filters left out. */
export function toApiQuery(q: LeadsQuery): Record<string, string | number> {
  const out: Record<string, string | number> = { sort: q.sort, page: q.page, limit: 20, assigned: q.assigned };
  if (q.q.trim()) out.q = q.q.trim();
  if (q.classification) out.classification = q.classification;
  if (q.status) out.status = q.status;
  return out;
}
