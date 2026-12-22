import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Flame } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth, useAuthOptions } from "@/lib/auth";
import { relative } from "@/lib/format";
import { EmptyState, ErrorState, errorMessage, PageHeader, Panel, PanelHeader, Skeleton } from "@/components/ui";
import { useToast } from "@/components/Toast";
import { ClassificationBadge, StatusBadge } from "@/components/domain";

function Stat({ label, value, to, detail }: { label: string; value: number | string; to?: string; detail?: string }) {
  const body = (
    <>
      <p className="text-[13px] text-muted">{label}</p>
      <p className="num mt-1 font-display text-[2.4rem] leading-none">{value}</p>
      {detail && <p className="mt-2 text-[12.5px] text-faint">{detail}</p>}
    </>
  );
  return to ? (
    <Link to={to} className="block rounded-[var(--radius-panel)] border border-line bg-card px-5 py-4 transition-colors hover:border-line-strong">{body}</Link>
  ) : (
    <div className="rounded-[var(--radius-panel)] border border-line bg-card px-5 py-4">{body}</div>
  );
}

/** Admin-only switch for the public demo: one-click shared accounts and sample students. Off by default. */
function DemoModeToggle() {
  const qc = useQueryClient();
  const toast = useToast();
  const { demo } = useAuthOptions();
  const set = useMutation({
    mutationFn: api.console.setDemoMode,
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["auth-options"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
      toast(r.demo_mode ? "Demo mode is on" : "Demo mode is off", "success");
    },
    onError: (e) => toast(errorMessage(e), "error"),
  });
  return (
    <Panel className="mb-6 flex flex-wrap items-center gap-x-6 gap-y-3 px-5 py-4">
      <div className="min-w-0 flex-1">
        <p id="demo-mode-label" className="font-medium">Public demo mode</p>
        <p className="text-[13px] text-muted">
          {demo
            ? "On: anyone can sign in as the shared demo student or counsellor. They can't send messages or edit the knowledge base, but they can see every lead."
            : "Off: only real accounts can sign in. Turn it on to add one-click demo sign-ins and sample students."}
        </p>
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={demo}
        aria-labelledby="demo-mode-label"
        disabled={set.isPending}
        onClick={() => set.mutate(!demo)}
        className={`relative h-7 w-12 shrink-0 rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60 ${demo ? "bg-ink" : "bg-line-strong"}`}
      >
        <span className={`absolute top-1 left-1 size-5 rounded-full bg-card shadow transition-transform ${demo ? "translate-x-5" : ""}`} />
      </button>
    </Panel>
  );
}

export default function Overview() {
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["overview"], queryFn: api.console.overview, refetchInterval: 60_000 });
  return (
    <div>
      <PageHeader title={`Good ${new Date().getHours() < 12 ? "morning" : new Date().getHours() < 17 ? "afternoon" : "evening"}, ${user?.name.split(" ")[0] ?? ""}`} description="Where things stand across leads, conversations and the knowledge base." />
      {user?.role === "admin" && <DemoModeToggle />}
      {q.isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div>
      ) : q.error ? (
        <Panel><ErrorState error={q.error} onRetry={() => q.refetch()} /></Panel>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Hot leads" value={q.data.leads.hot} to="/console/leads?classification=Hot" detail={`${q.data.leads.warm} warm, ${q.data.leads.cold} cold, ${q.data.leads.total} in all`} />
            <Stat label="New leads this week" value={q.data.leads.new_this_week} to="/console/leads?sort=recent" />
            <Stat label="Conversations today" value={q.data.conversations.today} to="/console/conversations" detail={`${q.data.conversations.active} in progress, ${q.data.conversations.avg_turns.toFixed(1)} messages on average`} />
            <Stat label="Unanswered questions" value={q.data.kb_gaps.open} to="/console/knowledge" detail={`${q.data.appointments.upcoming} upcoming session${q.data.appointments.upcoming === 1 ? "" : "s"}`} />
          </div>
          <Panel>
            <PanelHeader title="Hot leads to call" description="Highest scores first. Hot means a clear plan, funding and a near intake." action={<Link to="/console/leads?classification=Hot" className="link text-sm">All hot leads</Link>} />
            {q.data.recent_hot.length === 0 ? (
              <EmptyState icon={<Flame className="size-5" />} title="No hot leads right now">Leads become hot when the course, budget and intake are all clear.</EmptyState>
            ) : (
              <ul className="divide-y divide-line">
                {q.data.recent_hot.map((l) => (
                  <li key={l.id}>
                    <Link to={`/console/leads/${l.id}`} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-3.5 hover:bg-stock/50">
                      <span className="num w-10 font-display text-2xl">{l.score.total}</span>
                      <div className="min-w-0 flex-1">
                        <p className="font-medium">{l.name ?? "Unnamed lead"}</p>
                        <p className="truncate text-[13px] text-muted">{[l.course_interest, l.target_countries.join(", "), l.location].filter(Boolean).join(", ") || "No details yet"}</p>
                      </div>
                      <ClassificationBadge value={l.score.classification} />
                      <StatusBadge value={l.status} />
                      <span className="w-24 text-right text-[13px] text-faint">{relative(l.last_contact_at)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      )}
    </div>
  );
}
