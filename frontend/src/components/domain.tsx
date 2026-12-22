import { BookMarked, CircleHelp, Phone, Globe2 } from "lucide-react";
import type { Brief, Classification, Confidence, FieldMeta, Score, SourceRef, Turn, UniversityMatch } from "@/lib/types";
import { Link } from "react-router-dom";
import { Badge } from "./ui";
import { cn } from "@/lib/cn";
import { PERSONA_LABELS, STATUS_LABELS, time } from "@/lib/format";

/* ---------- Lead classification & status ---------- */

const classTone = { Hot: "brick", Warm: "brass", Cold: "outline" } as const;

export function ClassificationBadge({ value }: { value: Classification }) {
  return (
    <Badge tone={classTone[value]} title={`${value} lead`}>
      <span aria-hidden className={cn("size-1.5 rounded-full", value === "Hot" ? "bg-brick" : value === "Warm" ? "bg-brass" : "bg-faint")} />
      {value}
    </Badge>
  );
}

export function StatusBadge({ value }: { value: string }) {
  const tone = value === "enrolled" ? "moss" : value === "lost" ? "outline" : value === "new" ? "ink" : "neutral";
  return <Badge tone={tone}>{STATUS_LABELS[value] ?? value}</Badge>;
}

export function ChannelBadge({ channel }: { channel: "phone" | "web" }) {
  return (
    <Badge tone="outline">
      {channel === "phone" ? <Phone className="size-3" aria-hidden /> : <Globe2 className="size-3" aria-hidden />}
      {channel === "phone" ? "Phone" : "Web"}
    </Badge>
  );
}

/* ---------- Score ---------- */

/** Circular score gauge. The number carries the meaning; the ring is a secondary cue. */
export function ScoreDial({ score, size = 88, neutral = false }: { score: Score; size?: number; neutral?: boolean }) {
  const r = 40;
  const c = 2 * Math.PI * r;
  const color = neutral ? "var(--color-ink-3)" : score.classification === "Hot" ? "var(--color-brick)" : score.classification === "Warm" ? "var(--color-brass)" : "var(--color-faint)";
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg viewBox="0 0 100 100" className="size-full -rotate-90" aria-hidden>
        <circle cx="50" cy="50" r={r} fill="none" stroke="var(--color-stock)" strokeWidth="8" />
        <circle cx="50" cy="50" r={r} fill="none" stroke={color} strokeWidth="8" strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - Math.min(100, score.total) / 100)} className="transition-[stroke-dashoffset] duration-700" />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div>
          <p className="num font-display text-[1.9rem] leading-none font-semibold">{score.total}</p>
          <p className="text-[11px] text-muted">of 100</p>
        </div>
      </div>
    </div>
  );
}

const DIMENSIONS: { key: "intent" | "financial" | "timeline"; label: string; student: string; max: number }[] = [
  { key: "intent", label: "Intent", student: "Clarity of plan", max: 40 },
  { key: "financial", label: "Financial readiness", student: "Funding plan", max: 30 },
  { key: "timeline", label: "Timeline urgency", student: "Timeline", max: 30 },
];

/** `audience="student"` relabels the sales-facing dimensions as readiness and hides lead jargon. */
export function ScoreBreakdown({ score, showReasons = true, audience = "counsellor" }: { score: Score; showReasons?: boolean; audience?: "student" | "counsellor" }) {
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-5">
        <ScoreDial score={score} neutral={audience === "student"} />
        <dl className="flex-1 space-y-2.5">
          {DIMENSIONS.map((d) => {
            const v = score[d.key];
            return (
              <div key={d.key}>
                <div className="flex justify-between text-[13px]">
                  <dt className="text-muted">{audience === "student" ? d.student : d.label}</dt>
                  <dd className="num font-medium">{v}<span className="text-faint">/{d.max}</span></dd>
                </div>
                <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-stock" aria-hidden>
                  <div className="h-full rounded-full bg-ink-3 transition-[width] duration-700" style={{ width: `${(v / d.max) * 100}%` }} />
                </div>
              </div>
            );
          })}
        </dl>
      </div>
      {showReasons && score.reasons.length > 0 && (
        <div>
          <p className="mb-1.5 text-[13px] font-medium">{audience === "student" ? "What counts so far" : "Why this score"}</p>
          <ul className="space-y-1 text-[13px] text-muted">
            {score.reasons.map((r) => (
              <li key={r} className="flex gap-2"><span aria-hidden className="mt-2 size-1 shrink-0 rounded-full bg-brass" />{r}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/* ---------- Fit ---------- */

const fitStyle = {
  safe: { tone: "moss", label: "Safe" },
  match: { tone: "brass", label: "Match" },
  reach: { tone: "brick", label: "Reach" },
} as const;

export function FitBadge({ fit }: { fit: UniversityMatch["fit"] }) {
  const s = fitStyle[fit];
  return <Badge tone={s.tone}>{s.label}</Badge>;
}

/* ---------- Provenance ---------- */

const confidenceCopy: Record<Confidence, { label: string; tone: "moss" | "brass" | "neutral" }> = {
  confirmed: { label: "Confirmed", tone: "moss" },
  inferred: { label: "Inferred", tone: "brass" },
  parent_reported: { label: "Parent-reported", tone: "neutral" },
};
const sourceCopy: Record<string, string> = { phone: "phone call", web_chat: "web chat", self: "student", counsellor: "counsellor" };

export function ProvenanceBadge({ meta }: { meta?: FieldMeta }) {
  if (!meta) return null;
  const c = confidenceCopy[meta.confidence] ?? confidenceCopy.inferred;
  return (
    <Badge tone={c.tone} title={`From ${sourceCopy[meta.source] ?? meta.source}`}>
      {c.label}
      <span className="font-normal opacity-75">· {sourceCopy[meta.source] ?? meta.source}</span>
    </Badge>
  );
}

/* ---------- Conversation ---------- */

/** Where a source can be read in full, when the site has a page for it. */
function sourceHref(id: string): string | null {
  const [kind, key] = id.split(":");
  if (kind === "uni" || kind === "course") return `/universities/${key}`;
  if (kind === "scholarship") return "/scholarships";
  if (kind === "cost") return "/costs";
  return null;
}

export function SourceChips({ sources }: { sources: SourceRef[] }) {
  const chip = "inline-flex items-center gap-1.5 rounded-full border border-line-strong bg-card px-2.5 py-1 text-[12px] leading-snug text-muted";
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label="Sources">
      {sources.map((s) => {
        const href = sourceHref(s.id);
        const body = <><BookMarked className="size-3 shrink-0 text-brass" aria-hidden />{s.title}</>;
        return <li key={s.id}>{href ? <Link to={href} className={cn(chip, "transition-colors hover:border-ink hover:text-ink")}>{body}</Link> : <span className={chip}>{body}</span>}</li>;
      })}
    </ul>
  );
}

export function TurnBubble({ turn, assistantName = "Priya" }: { turn: Turn; assistantName?: string }) {
  const mine = turn.role === "user";
  return (
    <div className={cn("flex flex-col gap-1.5", mine ? "items-end" : "items-start")}>
      <div
        className={cn(
          "max-w-[min(36rem,88%)] rounded-2xl px-4 py-2.5 text-[15px] leading-relaxed whitespace-pre-wrap",
          mine ? "rounded-br-md bg-ink text-paper" : "rounded-bl-md border border-line bg-card text-ink",
        )}
      >
        <span className="sr-only">{mine ? "You" : assistantName}: </span>
        {turn.text}
      </div>
      {!mine && (turn.sources?.length || turn.grounded === false) ? (
        <div className="flex max-w-[88%] flex-wrap items-center gap-1.5 pl-1">
          {turn.grounded === false ? (
            <Badge tone="outline" title="No matching source in the knowledge base; the question was passed to a counsellor.">
              <CircleHelp className="size-3" aria-hidden /> Passed to a counsellor
            </Badge>
          ) : (
            <SourceChips sources={turn.sources ?? []} />
          )}
        </div>
      ) : null}
      <span className="px-1 text-[11px] text-faint">{time(turn.at)}</span>
    </div>
  );
}

export function Transcript({ turns, assistantName }: { turns: Turn[]; assistantName?: string }) {
  if (!turns.length) return <p className="text-sm text-muted">No messages yet.</p>;
  return (
    <ol className="space-y-4">
      {turns.map((t, i) => (
        <li key={`${t.at}-${i}`}>
          <TurnBubble turn={t} assistantName={assistantName} />
        </li>
      ))}
    </ol>
  );
}

/* ---------- Brief ---------- */

/** Students get the summary, facts and shortlist; the sales-side assessment stays with counsellors. */
export function BriefView({ brief, audience = "counsellor" }: { brief: Brief; audience?: "student" | "counsellor" }) {
  const student = audience === "student";
  const section = (title: string, items: string[]) =>
    items.length ? (
      <div>
        <h4 className="mb-1.5 font-sans text-[13px] font-semibold tracking-normal">{title}</h4>
        <ul className="space-y-1 text-sm text-ink/85">
          {items.map((x) => (
            <li key={x} className="flex gap-2"><span aria-hidden className="mt-2.5 size-1 shrink-0 rounded-full bg-brass" />{x}</li>
          ))}
        </ul>
      </div>
    ) : null;

  return (
    <div className="space-y-5">
      <div>
        {!student && <p className="font-display text-xl leading-snug font-semibold">{brief.headline}</p>}
        <p className="mt-1.5 text-sm text-muted">{brief.summary}</p>
        {!student && <div className="mt-3 flex flex-wrap gap-1.5">
          {brief.persona && <Badge tone="ink">{PERSONA_LABELS[brief.persona] ?? brief.persona}</Badge>}
          {brief.sentiment && <Badge tone="outline">Mood: {brief.sentiment}</Badge>}
          <Badge tone="outline" title="How this brief was produced">{brief.generated_by === "llm" ? "AI-written" : "Rule-based"}</Badge>
        </div>}
      </div>
      {brief.key_facts.length > 0 && (
        <dl className="grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2">
          {brief.key_facts.map((f) => (
            <div key={f.label} className="flex justify-between gap-3 border-b border-line/70 pb-1.5 text-sm">
              <dt className="text-muted">{f.label}</dt>
              <dd className="text-right font-medium">{f.value}</dd>
            </div>
          ))}
        </dl>
      )}
      <div className="grid gap-5 sm:grid-cols-2">
        {section("Recommended next actions", brief.recommended_actions ?? [])}
        {section("Objections raised", brief.objections ?? [])}
        {section("Suggested shortlist", brief.shortlist)}
        {section("Still to find out", brief.open_questions)}
      </div>
    </div>
  );
}
