import { Link, useParams, useSearchParams } from "react-router-dom";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ChevronLeft, ChevronRight, MessagesSquare, RefreshCw } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { LANGUAGES, dateTime, relative } from "@/lib/format";
import { Badge, Button, EmptyState, ErrorState, PageHeader, Panel, PanelHeader, Segmented, Skeleton } from "@/components/ui";
import { BriefView, ChannelBadge, ClassificationBadge, Transcript } from "@/components/domain";
import { useToast } from "@/components/Toast";
import NotFound from "@/pages/public/NotFound";

const statusLabel = { active: "In progress", completed: "Ended", dropped: "Dropped" } as const;
const langLabel = (v: string) => LANGUAGES.find((l) => l.value === v)?.label ?? v;

function Detail({ id }: { id: string }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["console-conversation", id], queryFn: () => api.console.conversation(id) });
  const regen = useMutation({
    mutationFn: () => api.console.regenerateBrief(id),
    onSuccess: (c) => { qc.setQueryData(["console-conversation", id], c); toast("Brief rewritten", "success"); },
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn't write the brief.", "error"),
  });
  if (q.isPending) return <div className="space-y-4"><Skeleton className="h-10 w-1/2" /><Skeleton className="h-96" /></div>;
  if (q.error) return q.error instanceof ApiError && q.error.status === 404 ? <NotFound inline /> : <Panel><ErrorState error={q.error} onRetry={() => q.refetch()} /></Panel>;
  const c = q.data;
  return (
    <div className="space-y-6">
      <Link to="/console/conversations" className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"><ArrowLeft className="size-4" aria-hidden /> Conversations</Link>
      <PageHeader
        title={c.lead?.name ?? "Unnamed lead"}
        description={<span className="flex flex-wrap items-center gap-2"><ChannelBadge channel={c.channel} /><Badge tone="outline">{langLabel(c.language)}</Badge><Badge tone={c.status === "active" ? "brass" : "neutral"}>{statusLabel[c.status]}</Badge>{c.lead && <ClassificationBadge value={c.lead.score.classification} />}<span className="text-[13px]">{dateTime(c.started_at)}</span></span>}
        actions={<Link to={`/console/leads/${c.lead_id}`} className="link text-sm">Open lead</Link>}
      />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_24rem]">
        <Panel>
          <PanelHeader title="Transcript" description={`${c.turns.length} messages`} />
          <div className="px-4 py-5 sm:px-6">{c.turns.length ? <Transcript turns={c.turns} /> : <p className="text-sm text-muted">No messages.</p>}</div>
        </Panel>
        <Panel as="aside" className="h-fit">
          <PanelHeader title="Brief" action={c.turns.length > 1 && <Button variant="secondary" size="sm" loading={regen.isPending} onClick={() => regen.mutate()}><RefreshCw className="size-3.5" aria-hidden /> {c.brief ? "Rewrite" : "Write brief"}</Button>} />
          <div className="px-5 py-5">{c.brief ? <BriefView brief={c.brief} /> : <p className="text-sm text-muted">No brief yet.</p>}</div>
        </Panel>
      </div>
    </div>
  );
}

function List() {
  const [params, setParams] = useSearchParams();
  const status = (["active", "completed", "dropped"].includes(params.get("status") ?? "") ? params.get("status") : "") as "" | "active" | "completed" | "dropped";
  const channel = (["phone", "web"].includes(params.get("channel") ?? "") ? params.get("channel") : "") as "" | "phone" | "web";
  const page = Math.max(1, Number(params.get("page")) || 1);
  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    if (!("page" in patch)) next.delete("page");
    setParams(next);
  };
  const query = { status: status || undefined, channel: channel || undefined, page };
  const q = useQuery({ queryKey: ["console-conversations", query], queryFn: () => api.console.conversations(query), placeholderData: keepPreviousData });

  return (
    <div>
      <PageHeader title="Conversations" description="Every phone call and web chat, newest first." />
      <Panel>
        <div className="flex flex-wrap gap-3 border-b border-line px-4 py-3">
          <Segmented label="Status" value={status || "all"} onChange={(v) => set({ status: v === "all" ? "" : v })} options={[{ value: "all", label: "All" }, { value: "active", label: "In progress" }, { value: "completed", label: "Ended" }, { value: "dropped", label: "Dropped" }]} />
          <Segmented label="Channel" value={channel || "all"} onChange={(v) => set({ channel: v === "all" ? "" : v })} options={[{ value: "all", label: "Both" }, { value: "phone", label: "Phone" }, { value: "web", label: "Web" }]} />
        </div>
        {q.isPending ? (
          <div className="space-y-2 p-4">{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-14" />)}</div>
        ) : q.error ? (
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        ) : q.data.items.length === 0 ? (
          <EmptyState icon={<MessagesSquare className="size-5" />} title="No conversations match">{status || channel ? "Try another filter." : "Conversations appear once students start chatting or calling."}</EmptyState>
        ) : (
          <>
            <ul className={`divide-y divide-line/70 ${q.isPlaceholderData ? "opacity-60" : ""}`}>
              {q.data.items.map((c) => (
                <li key={c.id}>
                  <Link to={`/console/conversations/${c.id}`} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3.5 hover:bg-stock/40">
                    <div className="min-w-0 flex-1">
                      <p className="font-medium">{c.lead_name ?? "Unnamed lead"}</p>
                      <p className="truncate text-[13px] text-muted">{c.last_message ?? "No messages"}</p>
                    </div>
                    <ChannelBadge channel={c.channel} />
                    <Badge tone={c.status === "active" ? "brass" : "neutral"}>{statusLabel[c.status]}</Badge>
                    <span className="num w-16 text-right text-[13px] text-muted">{c.turn_count} msgs</span>
                    <span className="w-24 text-right text-[13px] text-faint">{relative(c.started_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
            <nav aria-label="Pagination" className="flex items-center justify-between gap-3 border-t border-line px-4 py-3 text-[13px] text-muted">
              <span>{q.data.total} in all, page {q.data.page} of {Math.max(q.data.pages, 1)}</span>
              <div className="flex gap-2">
                <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => set({ page: String(page - 1) })}><ChevronLeft className="size-4" aria-hidden /> Previous</Button>
                <Button variant="secondary" size="sm" disabled={page >= q.data.pages} onClick={() => set({ page: String(page + 1) })}>Next <ChevronRight className="size-4" aria-hidden /></Button>
              </div>
            </nav>
          </>
        )}
      </Panel>
    </div>
  );
}

export default function Conversations() {
  const { id } = useParams();
  return id ? <Detail id={id} /> : <List />;
}
