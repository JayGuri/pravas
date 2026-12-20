import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, MessagesSquare } from "lucide-react";
import { api } from "@/lib/api";
import { LANGUAGES, dateTime, relative } from "@/lib/format";
import { Badge, ButtonLink, EmptyState, ErrorState, PageHeader, Panel, PanelHeader, Skeleton } from "@/components/ui";
import { BriefView, ChannelBadge, Transcript } from "@/components/domain";
import NotFound from "@/pages/public/NotFound";
import { ApiError } from "@/lib/api";

const langLabel = (v: string) => LANGUAGES.find((l) => l.value === v)?.label ?? v;
const statusLabel = { active: "In progress", completed: "Ended", dropped: "Dropped" } as const;

function Detail({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["my-conversation", id], queryFn: () => api.me.conversation(id) });
  if (q.isPending) return <div className="space-y-4"><Skeleton className="h-10 w-1/2" /><Skeleton className="h-96" /></div>;
  if (q.error) return q.error instanceof ApiError && q.error.status === 404 ? <NotFound inline /> : <Panel><ErrorState error={q.error} onRetry={() => q.refetch()} /></Panel>;
  const c = q.data;
  return (
    <div className="space-y-6">
      <Link to="/app/conversations" className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"><ArrowLeft className="size-4" aria-hidden /> All conversations</Link>
      <PageHeader
        title={c.brief?.headline ?? `Conversation on ${dateTime(c.started_at)}`}
        description={<span className="flex flex-wrap items-center gap-2"><ChannelBadge channel={c.channel} /><Badge tone="outline">{langLabel(c.language)}</Badge><Badge tone={c.status === "active" ? "brass" : "neutral"}>{statusLabel[c.status]}</Badge><span className="text-[13px]">{dateTime(c.started_at)}</span></span>}
        actions={c.status === "active" && c.channel === "web" ? <ButtonLink to="/app/chat">Continue</ButtonLink> : undefined}
      />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <Panel>
          <PanelHeader title="Transcript" description={`${c.turns.length} messages`} />
          <div className="px-4 py-5 sm:px-6">{c.turns.length ? <Transcript turns={c.turns} /> : <p className="text-sm text-muted">No messages.</p>}</div>
        </Panel>
        <Panel as="aside" className="h-fit">
          <PanelHeader title="Summary" />
          <div className="px-5 py-5">{c.brief ? <BriefView brief={c.brief} /> : <p className="text-sm text-muted">{c.status === "active" ? "A summary is written when the conversation ends." : "No summary was saved for this conversation."}</p>}</div>
        </Panel>
      </div>
    </div>
  );
}

function List() {
  const q = useQuery({ queryKey: ["my-conversations"], queryFn: api.me.conversations });
  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title="History" description="Every conversation you've had with Priya, on the web or by phone." actions={<ButtonLink to="/app/chat" variant="secondary">New conversation</ButtonLink>} />
      <Panel>
        {q.isPending ? (
          <div className="space-y-3 p-5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-16" />)}</div>
        ) : q.error ? (
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        ) : q.data.length === 0 ? (
          <EmptyState icon={<MessagesSquare className="size-5" />} title="No conversations yet" action={<ButtonLink to="/app/chat">Talk to Priya</ButtonLink>}>Your chats will be saved here with a short summary of each.</EmptyState>
        ) : (
          <ul className="divide-y divide-line">
            {q.data.map((c) => (
              <li key={c.id}>
                <Link to={`/app/conversations/${c.id}`} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-4 transition-colors hover:bg-stock/50 focus-visible:bg-stock/50">
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{c.last_message ?? "No messages"}</p>
                    <p className="mt-0.5 text-[13px] text-muted">{dateTime(c.started_at)}, {c.turn_count} messages</p>
                  </div>
                  <ChannelBadge channel={c.channel} />
                  <Badge tone={c.status === "active" ? "brass" : "neutral"}>{statusLabel[c.status]}</Badge>
                  <span className="w-20 text-right text-[13px] text-faint">{relative(c.ended_at ?? c.started_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}

export default function Conversations() {
  const { id } = useParams();
  return id ? <Detail id={id} /> : <List />;
}
