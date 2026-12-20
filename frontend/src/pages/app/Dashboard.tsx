import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, Landmark, MessageSquareText, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { countryLabel } from "@/lib/countries";
import { lakh, money } from "@/lib/format";
import type { UniversityMatch } from "@/lib/types";
import { Badge, ButtonLink, EmptyState, ErrorState, PageHeader, Panel, PanelHeader, Segmented, Skeleton } from "@/components/ui";
import { FitBadge, ScoreBreakdown } from "@/components/domain";
import { ScholarshipCard } from "@/components/ScholarshipCard";
import { cn } from "@/lib/cn";

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

function MatchRow({ u }: { u: UniversityMatch }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="border-b border-line/70 last:border-0">
      <div className="grid gap-3 px-5 py-4 sm:grid-cols-[1fr_auto] sm:items-center">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <FitBadge fit={u.fit} />
            <Link to={`/universities/${u.id}`} className="font-display text-[1.25rem] leading-snug font-semibold hover:underline">{u.name}</Link>
          </div>
          <p className="mt-0.5 text-sm text-muted">
            {u.course?.name ?? "Course to be chosen"} · {u.city}, {countryLabel(u.country)}
          </p>
        </div>
        <div className="flex items-center justify-between gap-4 sm:justify-end">
          <div className="text-right">
            <p className="num font-medium">{lakh(u.estimate.total_inr)}</p>
            <p className="text-[12px] text-muted">first year, estimated</p>
          </div>
          <button
            type="button"
            onClick={() => setOpen(!open)}
            aria-expanded={open}
            className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[13px] text-muted hover:bg-stock hover:text-ink"
          >
            Why
            <ChevronDown className={cn("size-4 transition-transform", open && "rotate-180")} aria-hidden />
          </button>
        </div>
      </div>
      {open && (
        <div className="grid animate-fade gap-5 px-5 pb-5 sm:grid-cols-2">
          <ul className="space-y-1 text-sm">
            {u.reasons.map((r) => (
              <li key={r} className="flex gap-2"><span aria-hidden className="mt-2 size-1 shrink-0 rounded-full bg-brass" />{r}</li>
            ))}
          </ul>
          <dl className="space-y-1.5 text-sm">
            <div className="flex justify-between"><dt className="text-muted">Tuition</dt><dd className="num">{money(u.estimate.tuition, u.estimate.currency)}</dd></div>
            <div className="flex justify-between"><dt className="text-muted">Living ({u.estimate.months_living} months)</dt><dd className="num">{money(u.estimate.living, u.estimate.currency)}</dd></div>
            <div className="flex justify-between"><dt className="text-muted">Visa and health</dt><dd className="num">{money(u.estimate.visa_and_health, u.estimate.currency)}</dd></div>
            {u.course?.ielts_min && <div className="flex justify-between"><dt className="text-muted">IELTS needed</dt><dd className="num">{u.course.ielts_min}</dd></div>}
          </dl>
        </div>
      )}
    </li>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const [fit, setFit] = useState<"all" | UniversityMatch["fit"]>("all");
  const profile = useQuery({ queryKey: ["my-profile"], queryFn: api.me.profile });
  const recs = useQuery({ queryKey: ["recommendations"], queryFn: api.me.recommendations });

  const first = user?.name.split(" ")[0] ?? "";
  const thin = (profile.data?.completeness.percent ?? 0) < 25;
  const unis = (recs.data?.universities ?? []).filter((u) => fit === "all" || u.fit === fit);

  return (
    <>
      <PageHeader
        title={`${greeting()}, ${first}`}
        description="Your plan updates as you talk to Priya or edit your profile."
        actions={<ButtonLink to="/app/chat"><MessageSquareText className="size-4" aria-hidden /> Talk to Priya</ButtonLink>}
      />

      {profile.error ? (
        <Panel><ErrorState error={profile.error} onRetry={() => profile.refetch()} /></Panel>
      ) : (
        <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[1fr_1.15fr]">
          <Panel>
            <PanelHeader title="Your profile" action={<Link to="/app/profile" className="link text-sm">Edit</Link>} />
            <div className="px-5 py-4">
              {profile.isPending ? (
                <Skeleton className="h-28" />
              ) : (
                <>
                  <div className="flex items-baseline gap-2">
                    <span className="num font-display text-[2.6rem] leading-none font-semibold">{profile.data.completeness.percent}%</span>
                    <span className="text-muted">complete</span>
                  </div>
                  <div className="mt-3 h-2 overflow-hidden rounded-full bg-stock" role="progressbar" aria-valuenow={profile.data.completeness.percent} aria-valuemin={0} aria-valuemax={100} aria-label="Profile completeness">
                    <div className="h-full rounded-full bg-brass transition-[width] duration-700" style={{ width: `${profile.data.completeness.percent}%` }} />
                  </div>
                  {profile.data.completeness.missing.length > 0 && (
                    <div className="mt-4">
                      <p className="text-[13px] text-muted">Still needed for a sharper plan:</p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {profile.data.completeness.missing.slice(0, 8).map((m) => <Badge key={m.field} tone="outline">{m.label}</Badge>)}
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          </Panel>
          <Panel>
            <PanelHeader title="Readiness" description="How ready your plan looks to a counsellor." />
            <div className="px-5 py-4">
              {profile.isPending ? <Skeleton className="h-28" /> : <ScoreBreakdown score={profile.data.score} audience="student" />}
            </div>
          </Panel>
        </div>
      )}

      {thin && !profile.isPending && (
        <Panel className="mt-5 flex flex-col items-start gap-4 bg-ink p-6 text-paper sm:flex-row sm:items-center">
          <Sparkles className="size-6 shrink-0 text-brass-light" aria-hidden />
          <div className="flex-1">
            <p className="font-display text-xl">Start with a five-minute conversation</p>
            <p className="text-sm text-paper/70">Tell Priya your marks, budget and where you'd like to study. Your shortlist fills in as you talk.</p>
          </div>
          <ButtonLink to="/app/chat" variant="brass">Start talking</ButtonLink>
        </Panel>
      )}

      <section className="mt-8" aria-labelledby="matches">
        <Panel>
          <PanelHeader
            title={<span id="matches">Universities for you</span>}
            description="Reach, match and safe options for your marks, English score and budget."
            action={
              <Segmented
                label="Filter by fit"
                value={fit}
                onChange={setFit}
                options={[{ value: "all", label: "All" }, { value: "safe", label: "Safe" }, { value: "match", label: "Match" }, { value: "reach", label: "Reach" }]}
              />
            }
          />
          {recs.error ? (
            <ErrorState error={recs.error} onRetry={() => recs.refetch()} />
          ) : recs.isPending ? (
            <div className="space-y-3 p-5">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-14" />)}</div>
          ) : unis.length === 0 ? (
            <EmptyState icon={<Landmark className="size-5" />} title={fit === "all" ? "No matches yet" : `No ${fit} options right now`}>
              {fit === "all" ? "Add your target country and course so we can match universities to you." : "Try another filter, or update your profile."}
            </EmptyState>
          ) : (
            <ul>{unis.map((u) => <MatchRow key={u.id} u={u} />)}</ul>
          )}
        </Panel>
      </section>

      <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-[1fr_22rem]">
        <section aria-labelledby="schol">
          <div className="mb-3 flex items-end justify-between">
            <h2 id="schol" className="text-[1.7rem]">Scholarships you could apply for</h2>
            <Link to="/scholarships" className="link text-sm">See all</Link>
          </div>
          {recs.isPending ? (
            <div className="grid gap-4 md:grid-cols-2"><Skeleton className="h-48" /><Skeleton className="h-48" /></div>
          ) : recs.data && recs.data.scholarships.length > 0 ? (
            <ul className="grid gap-4 md:grid-cols-2">
              {recs.data.scholarships.slice(0, 4).map((s) => <li key={s.id}><ScholarshipCard s={s} /></li>)}
            </ul>
          ) : (
            <Panel><EmptyState title="None matched yet">Scholarships appear once we know your destination and level of study.</EmptyState></Panel>
          )}
        </section>

        <section aria-labelledby="steps">
          <h2 id="steps" className="mb-3 text-[1.7rem]">Next steps</h2>
          <Panel>
            {recs.isPending ? (
              <div className="space-y-3 p-5"><Skeleton className="h-12" /><Skeleton className="h-12" /></div>
            ) : (
              <ol className="divide-y divide-line">
                {(recs.data?.next_steps ?? []).map((s) => (
                  <li key={s.id} className="px-5 py-4">
                    <div className="flex items-start justify-between gap-3">
                      <p className="font-medium">{s.title}</p>
                      {s.priority === "high" && <Badge tone="brick">Do this first</Badge>}
                    </div>
                    <p className="mt-1 text-sm text-muted">{s.detail}</p>
                    {s.action && <Link to={s.action.href} className="link mt-2 inline-block text-sm">{s.action.label}</Link>}
                  </li>
                ))}
                {recs.data?.next_steps.length === 0 && <li className="px-5 py-6 text-sm text-muted">You're all caught up.</li>}
              </ol>
            )}
          </Panel>
        </section>
      </div>
    </>
  );
}
