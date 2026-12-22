import { ExternalLink } from "lucide-react";
import type { Scholarship, ScholarshipMatch } from "@/lib/types";
import { countryLabel } from "@/lib/countries";
import { Badge } from "./ui";

/** "Citizenship: X; Degree: Y" as separate facts; the provider's page has the full list. */
const facts = (text: string | null) =>
  (text ?? "").split("; ").map((f) => /^([^:]{3,30}): (.+)$/.exec(f)).filter((m) => m !== null).slice(0, 3);

/** `heading` keeps the outline valid: h2 directly under a page title, h3 inside a titled section. */
export function ScholarshipCard({ s, heading: H = "h3" }: { s: Scholarship | ScholarshipMatch; heading?: "h2" | "h3" }) {
  const reasons = "reasons" in s ? s.reasons : [];
  const eligibility = facts(s.eligibility_summary);
  const deadline = s.deadline_note?.split("; ")[0]?.replace(/^Status: /, "") || "Check this year's deadline with the provider";
  return (
    <article className="flex h-full flex-col rounded-[var(--radius-panel)] border border-line bg-card p-5">
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge tone={s.funding_level === "full" ? "moss" : "brass"}>{s.funding_level === "full" ? "Fully funded" : "Partial"}</Badge>
        <Badge tone="outline">{countryLabel(s.country)}</Badge>
      </div>
      <H className="mt-3 font-display text-[1.35rem] leading-snug">{s.name}</H>
      <p className="text-sm text-muted">{[s.provider, s.level_of_study.join(", ")].filter(Boolean).join(" · ")}</p>
      {s.amount_summary && <p className="mt-3 text-[17px] leading-snug font-semibold">{s.amount_summary}</p>}
      {eligibility.length > 0 ? (
        <dl className="mt-3 space-y-1.5 text-sm">
          {eligibility.map(([, label, value]) => (
            <div key={label}><dt className="inline text-muted">{label}: </dt><dd className="inline">{value}</dd></div>
          ))}
        </dl>
      ) : (
        s.eligibility_summary && <p className="mt-3 line-clamp-4 text-sm">{s.eligibility_summary}</p>
      )}
      {reasons.length > 0 && (
        <ul className="mt-3 space-y-1 text-sm text-moss">
          {reasons.map((r) => <li key={r}>{r}</li>)}
        </ul>
      )}
      <div className="mt-auto flex flex-wrap items-center justify-between gap-3 pt-4 text-sm">
        <span className="min-w-0 flex-1 text-muted">{deadline}</span>
        {s.url && (
          <a href={s.url} target="_blank" rel="noreferrer" className="link inline-flex items-center gap-1">
            Details <ExternalLink className="size-3.5" aria-hidden />
          </a>
        )}
      </div>
    </article>
  );
}
