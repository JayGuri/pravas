import { ExternalLink } from "lucide-react";
import type { Scholarship, ScholarshipMatch } from "@/lib/types";
import { countryLabel } from "@/lib/countries";
import { Badge } from "./ui";

/** `heading` keeps the outline valid: h2 directly under a page title, h3 inside a titled section. */
export function ScholarshipCard({ s, heading: H = "h3" }: { s: Scholarship | ScholarshipMatch; heading?: "h2" | "h3" }) {
  const reasons = "reasons" in s ? s.reasons : [];
  return (
    <article className="flex h-full flex-col rounded-[var(--radius-panel)] border border-line bg-card p-5">
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge tone={s.funding_level === "full" ? "moss" : "brass"}>{s.funding_level === "full" ? "Fully funded" : "Partial"}</Badge>
        <Badge tone="outline">{countryLabel(s.country)}</Badge>
        {s.level_of_study.map((l) => <Badge key={l} tone="outline">{l}</Badge>)}
      </div>
      <H className="mt-3 font-display text-[1.35rem] leading-snug">{s.name}</H>
      {s.provider && <p className="text-sm text-muted">{s.provider}</p>}
      {s.amount_summary && <p className="mt-3 font-medium">{s.amount_summary}</p>}
      {s.eligibility_summary && <p className="mt-2 line-clamp-4 text-sm text-muted" title={s.eligibility_summary}>{s.eligibility_summary}</p>}
      {reasons.length > 0 && (
        <ul className="mt-3 space-y-1 text-sm text-moss">
          {reasons.map((r) => <li key={r}>{r}</li>)}
        </ul>
      )}
      <div className="mt-auto flex flex-wrap items-center justify-between gap-3 pt-4 text-sm">
        <span className="text-muted">{s.deadline_note ?? "Deadline varies"}</span>
        {s.url && (
          <a href={s.url} target="_blank" rel="noreferrer" className="link inline-flex items-center gap-1">
            Details <ExternalLink className="size-3.5" aria-hidden />
          </a>
        )}
      </div>
    </article>
  );
}
