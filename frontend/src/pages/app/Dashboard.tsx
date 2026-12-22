import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, Landmark, MessageSquareText } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { countryLabel } from "@/lib/countries";
import { lakh, money } from "@/lib/format";
import type { UniversityMatch } from "@/lib/types";
import { Badge, Button, ButtonLink, EmptyState, ErrorState, PageHeader, Panel, PanelHeader, Segmented, Skeleton } from "@/components/ui";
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
          <div className="sm:text-right">
            <p className="num font-medium">{lakh(u.estimate.total_inr)}</p>
            {u.over_budget_lakh ? (
              <p className="num text-[12.5px] font-medium text-brick">₹{u.over_budget_lakh.toFixed(1)} L over budget</p>
            ) : (
              <p className="text-[12.5px] text-muted">first year, all in</p>
            )}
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
  const [showAll, setShowAll] = useState(false);
  const [fit, setFit] = useState<"all" | UniversityMatch["fit"]>("all");
  const profile = useQuery({ queryKey: ["my-profile"], queryFn: api.me.profile });
  const recs = useQuery({ queryKey: ["recommendations"], queryFn: api.me.recommendations });

  const first = user?.name.split(" ")[0] ?? "";
  const thin = (profile.data?.completeness.percent ?? 0) < 25;
  const unis = (recs.data?.universities ?? []).filter((u) => fit === "all" || u.fit === fit);
  const shown = showAll ? unis : unis.slice(0, 5);

  return (
    <>
      <PageHeader
        title={`${greeting()}, ${first}`}
        description="Your plan updates as you talk to Priya or edit your profile."
        actions={<ButtonLink to="/app/chat" variant="brass"><MessageSquareText className="size-4" aria-hidden /> Talk to Priya</ButtonLink>}
      />

      {thin && !profile.isPending && !profile.error && (
        <Panel className="mb-6 flex flex-col items-start gap-4 bg-ink p-6 text-paper sm:flex-row sm:items-center">
          <div className="flex-1">
            <p className="font-display text-2xl font-bold">Start with a short conversation</p>
            <p className="mt-1 text-paper/75">Tell Priya your marks, budget and where you'd like to study. Your shortlist fills in as you talk.</p>
          </div>
          <ButtonLink to="/app/chat" variant="brass">Start talking</ButtonLink>
        </Panel>
      )}

      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_19rem]">
        <section aria-labelledby="matches" className="min-w-0">
          <Panel>
            <PanelHeader
              title={<span id="matches">Universities for you</span>}
              description="Safe, match and reach compare your marks and English score with what each course asks for. Cost is shown next to it."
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
              <>
                <ul>{shown.map((u) => <MatchRow key={u.id} u={u} />)}</ul>
                {unis.length > shown.length && (
                  <div className="border-t border-line p-3 text-center">
                    <Button variant="ghost" size="sm" onClick={() => setShowAll(true)}>Show all {unis.length}</Button>
                  </div>
                )}
              </>
            )}
          </Panel>
        </section>

        <div className="space-y-6">
          <section aria-labelledby="steps">
            <Panel>
              <PanelHeader title={<span id="steps">Next steps</span>} />
              {recs.isPending ? (
                <div className="space-y-3 p-5"><Skeleton className="h-12" /><Skeleton className="h-12" /></div>
              ) : (
                <ol className="divide-y divide-line">
                  {(recs.data?.next_steps ?? []).map((s) => (
                    <li key={s.id} className="px-5 py-4">
                      {s.priority === "high" && <Badge tone="brick" className="mb-1.5">Do this first</Badge>}
                      <p className="font-medium">{s.title}</p>
                      <p className="mt-1 text-sm text-muted">{s.detail}</p>
                      {s.action && <Link to={s.action.href} className="link mt-2 inline-block text-sm">{s.action.label}</Link>}
                    </li>
                  ))}
                  {recs.data?.next_steps.length === 0 && <li className="px-5 py-6 text-sm text-muted">You're all caught up.</li>}
                </ol>
              )}
            </Panel>
          </section>

          <Panel>
            <PanelHeader title="Your profile" action={<Link to="/app/profile" className="link text-sm">Edit</Link>} />
            {profile.error ? (
              <ErrorState error={profile.error} onRetry={() => profile.refetch()} />
            ) : profile.isPending ? (
              <div className="p-5"><Skeleton className="h-40" /></div>
            ) : (
              <div className="px-5 py-4">
                <p className="text-sm"><span className="num font-display text-[1.7rem] font-bold">{profile.data.completeness.percent}%</span> <span className="text-muted">complete</span></p>
                <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-stock" role="progressbar" aria-valuenow={profile.data.completeness.percent} aria-valuemin={0} aria-valuemax={100} aria-label="Profile completeness">
                  <div className="h-full rounded-full bg-marigold-deep transition-[width] duration-700" style={{ width: `${profile.data.completeness.percent}%` }} />
                </div>
                {profile.data.completeness.missing.length > 0 && (
                  <p className="mt-3 text-[13px] text-muted">Still to add: {profile.data.completeness.missing.slice(0, 5).map((m) => m.label.toLowerCase().replace("ielts", "IELTS")).join(", ")}</p>
                )}
                <div className="mt-5 border-t border-line pt-4">
                  <p className="mb-3 text-sm font-medium">How ready your plan is</p>
                  <ScoreBreakdown score={profile.data.score} audience="student" showReasons={false} />
                </div>
              </div>
            )}
          </Panel>
        </div>
      </div>

      <section className="mt-10" aria-labelledby="schol">
        <div className="mb-3 flex items-end justify-between gap-3">
          <h2 id="schol" className="text-[1.7rem]">Scholarships you could apply for</h2>
          <Link to="/scholarships" className="link shrink-0 text-sm">See all</Link>
        </div>
        {recs.isPending ? (
          <div className="grid gap-4 md:grid-cols-3"><Skeleton className="h-48" /><Skeleton className="h-48" /><Skeleton className="h-48" /></div>
        ) : recs.data && recs.data.scholarships.length > 0 ? (
          <ul className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {recs.data.scholarships.slice(0, 6).map((s) => <li key={s.id}><ScholarshipCard s={s} /></li>)}
          </ul>
        ) : (
          <Panel><EmptyState title="None matched yet">Scholarships appear once we know your destination and level of study.</EmptyState></Panel>
        )}
      </section>
    </>
  );
}
