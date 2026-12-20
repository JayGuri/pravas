import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Analytics as A } from "@/lib/types";
import { date } from "@/lib/format";
import { ErrorState, PageHeader, Panel, PanelHeader, Segmented, Skeleton } from "@/components/ui";

const INTENT_LABELS: Record<string, string> = {
  cost_inquiry: "Costs", university_inquiry: "Universities", visa_inquiry: "Visas", ielts_pte_inquiry: "IELTS / PTE",
  scholarship_inquiry: "Scholarships", post_study_work: "Post-study work", course_inquiry: "Courses",
  ireland_inquiry: "Ireland", document_inquiry: "Documents", loan_inquiry: "Education loans",
  accommodation_inquiry: "Accommodation", booking: "Booking a counsellor", greeting: "Greetings", other: "Other",
};

/** Daily activity as paired columns. A visually hidden table carries the same numbers for screen readers. */
function DailyChart({ data }: { data: A["daily"] }) {
  const max = Math.max(1, ...data.flatMap((d) => [d.conversations, d.leads]));
  const W = 720, H = 200, pad = 24;
  const bw = (W - pad) / Math.max(data.length, 1);
  const y = (v: number) => H - pad - (v / max) * (H - pad * 2);
  const every = Math.ceil(data.length / 8);
  return (
    <figure>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={`Conversations and new leads per day over the last ${data.length} days. Peak ${max}. Full figures in the table below.`}>
        {(max > 1 ? [0, 0.5, 1] : [0, 1]).filter((f) => Number.isInteger(max * f)).map((f) => (
          <g key={f}>
            <line x1={pad} x2={W} y1={y(max * f)} y2={y(max * f)} stroke="var(--color-line)" strokeDasharray={f ? "3 3" : undefined} />
            <text x={0} y={y(max * f) + 4} fontSize="10" fill="var(--color-faint)">{Math.round(max * f)}</text>
          </g>
        ))}
        {data.map((d, i) => {
          const x = pad + i * bw;
          const w = Math.max(1.5, bw / 2 - 1.5);
          return (
            <g key={d.date}>
              <rect x={x + 1} y={y(d.conversations)} width={w} height={H - pad - y(d.conversations)} fill="var(--color-ink-3)" rx="1"><title>{`${date(d.date)}: ${d.conversations} conversations`}</title></rect>
              <rect x={x + 2 + w} y={y(d.leads)} width={w} height={H - pad - y(d.leads)} fill="var(--color-brass)" rx="1"><title>{`${date(d.date)}: ${d.leads} new leads`}</title></rect>
              {i % every === 0 && <text x={x + bw / 2} y={H - 6} fontSize="10" textAnchor="middle" fill="var(--color-faint)">{date(d.date, { day: "numeric", month: "short" })}</text>}
            </g>
          );
        })}
      </svg>
      <figcaption className="mt-2 flex gap-4 text-[12.5px] text-muted">
        <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-ink-3" aria-hidden />Conversations</span>
        <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-brass" aria-hidden />New leads</span>
      </figcaption>
      <table className="sr-only">
        <caption>Daily activity</caption>
        <thead><tr><th scope="col">Date</th><th scope="col">Conversations</th><th scope="col">New leads</th></tr></thead>
        <tbody>{data.map((d) => <tr key={d.date}><td>{date(d.date)}</td><td>{d.conversations}</td><td>{d.leads}</td></tr>)}</tbody>
      </table>
    </figure>
  );
}

/** Horizontal bars: the label and value are real text, the bar is decoration. */
function Bars({ rows, color = "bg-ink-3", label }: { rows: { label: string; value: number }[]; color?: string; label: string }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  if (rows.length === 0) return <p className="text-sm text-muted">No data in this period.</p>;
  return (
    <dl className="space-y-2.5" aria-label={label}>
      {rows.map((r) => (
        <div key={r.label} className="grid grid-cols-[7rem_1fr_3rem] items-center gap-3 text-sm sm:grid-cols-[9rem_1fr_3rem]">
          <dt className="truncate text-muted" title={r.label}>{r.label.charAt(0).toUpperCase() + r.label.slice(1)}</dt>
          <div className="h-2.5 overflow-hidden rounded-full bg-stock" aria-hidden><div className={`h-full rounded-full ${color}`} style={{ width: `${(r.value / max) * 100}%` }} /></div>
          <dd className="num text-right">{r.value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Split({ parts }: { parts: { label: string; value: number; color: string }[] }) {
  const total = parts.reduce((s, p) => s + p.value, 0);
  return (
    <div>
      <div className="flex h-3 overflow-hidden rounded-full bg-stock" aria-hidden>{parts.map((p) => <div key={p.label} className={p.color} style={{ width: `${total ? (p.value / total) * 100 : 0}%` }} />)}</div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {parts.map((p) => <li key={p.label} className="inline-flex items-center gap-1.5"><span className={`size-2.5 rounded-sm ${p.color}`} aria-hidden />{p.label} <span className="num font-medium">{p.value}</span> <span className="text-faint">({total ? Math.round((p.value / total) * 100) : 0}%)</span></li>)}
      </ul>
    </div>
  );
}

export default function Analytics() {
  const [days, setDays] = useState<"7" | "30" | "90">("30");
  const q = useQuery({ queryKey: ["analytics", days], queryFn: () => api.console.analytics(Number(days)) });
  return (
    <div>
      <PageHeader title="Analytics" description="How students are finding Priya and how leads move through counselling." actions={<Segmented label="Period" value={days} onChange={setDays} options={[{ value: "7", label: "7 days" }, { value: "30", label: "30 days" }, { value: "90", label: "90 days" }]} />} />
      {q.isPending ? <div className="grid gap-4 lg:grid-cols-2"><Skeleton className="h-72 lg:col-span-2" /><Skeleton className="h-56" /><Skeleton className="h-56" /></div>
        : q.error ? <Panel><ErrorState error={q.error} onRetry={() => q.refetch()} /></Panel>
        : (
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="grid gap-4 sm:grid-cols-3 lg:col-span-2">
              {[
                { l: "Average lead score", v: q.data.avg_score.toFixed(0) },
                { l: "Questions passed to counsellors", v: `${(q.data.gap_rate * 100).toFixed(1)}%` },
                { l: "Conversations in period", v: q.data.daily.reduce((s, d) => s + d.conversations, 0) },
              ].map((s) => <div key={s.l} className="rounded-[var(--radius-panel)] border border-line bg-card px-5 py-4"><p className="text-[13px] text-muted">{s.l}</p><p className="num mt-1 font-display text-[2.2rem] leading-none">{s.v}</p></div>)}
            </div>
            <Panel className="lg:col-span-2"><PanelHeader title="Daily activity" /><div className="px-5 py-5"><DailyChart data={q.data.daily} /></div></Panel>
            <Panel><PanelHeader title="Lead classification" /><div className="px-5 py-5"><Split parts={[{ label: "Hot", value: q.data.classification.hot, color: "bg-brick" }, { label: "Warm", value: q.data.classification.warm, color: "bg-brass" }, { label: "Cold", value: q.data.classification.cold, color: "bg-line-strong" }]} /></div></Panel>
            <Panel><PanelHeader title="Channel" /><div className="px-5 py-5"><Split parts={[{ label: "Phone", value: q.data.channels.phone, color: "bg-ink" }, { label: "Web", value: q.data.channels.web, color: "bg-ink-3" }]} /></div></Panel>
            <Panel><PanelHeader title="Pipeline" description="Leads at each status." /><div className="px-5 py-5"><Bars label="Leads by status" rows={q.data.funnel.map((f) => ({ label: f.stage, value: f.count }))} /></div></Panel>
            <Panel><PanelHeader title="What students ask about" /><div className="px-5 py-5"><Bars label="Questions by topic" color="bg-brass" rows={q.data.intents.slice(0, 8).map((i) => ({ label: INTENT_LABELS[i.intent] ?? i.intent.replace(/_/g, " "), value: i.count }))} /></div></Panel>
            <Panel><PanelHeader title="Target countries" /><div className="px-5 py-5"><Bars label="Leads by country" color="bg-moss" rows={q.data.countries.map((c) => ({ label: c.country, value: c.count }))} /></div></Panel>
          </div>
        )}
    </div>
  );
}
