import { Link, useSearchParams } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, MessageCircle } from "lucide-react";
import { api } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { Badge, Button, EmptyState, ErrorState, PageHeader, Panel, Skeleton } from "@/components/ui";

export default function Messages() {
  const [params, setParams] = useSearchParams();
  const page = Math.max(1, Number(params.get("page")) || 1);
  const q = useQuery({ queryKey: ["messages", page], queryFn: () => api.console.messages(page), placeholderData: keepPreviousData });
  return (
    <div>
      <PageHeader title="Messages" description="WhatsApp follow-ups sent automatically after conversations. Skipped means messaging isn't configured on this server." />
      <Panel>
        {q.isPending ? <div className="space-y-2 p-4">{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-16" />)}</div>
          : q.error ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
          : q.data.items.length === 0 ? <EmptyState icon={<MessageCircle className="size-5" />} title="No messages yet">Follow-ups go out when a conversation ends with a phone number on file.</EmptyState>
          : (
            <>
              <ul className={`divide-y divide-line/70 ${q.isPlaceholderData ? "opacity-60" : ""}`}>
                {q.data.items.map((m) => (
                  <li key={m.id} className="px-5 py-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link to={`/console/leads/${m.lead_id}`} className="font-medium hover:underline">{m.lead_name ?? "Unnamed lead"}</Link>
                      <Badge tone="outline">{m.kind.replace(/_/g, " ")}</Badge>
                      <Badge tone={m.status === "sent" ? "moss" : m.status === "failed" ? "brick" : "neutral"}>{m.status === "sent" ? "Sent" : m.status === "failed" ? "Failed" : "Skipped"}</Badge>
                      <span className="ml-auto text-[13px] text-faint">{dateTime(m.created_at)}</span>
                    </div>
                    <p className="mt-1.5 whitespace-pre-wrap text-sm text-muted">{m.body}</p>
                    {m.error && <p className="mt-1 text-[13px] text-brick">{m.error}</p>}
                  </li>
                ))}
              </ul>
              <nav aria-label="Pagination" className="flex items-center justify-between gap-3 border-t border-line px-4 py-3 text-[13px] text-muted">
                <span>{q.data.total} in all, page {q.data.page} of {Math.max(q.data.pages, 1)}</span>
                <div className="flex gap-2">
                  <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => setParams(page - 1 > 1 ? { page: String(page - 1) } : {})}><ChevronLeft className="size-4" aria-hidden /> Previous</Button>
                  <Button variant="secondary" size="sm" disabled={page >= q.data.pages} onClick={() => setParams({ page: String(page + 1) })}>Next <ChevronRight className="size-4" aria-hidden /></Button>
                </div>
              </nav>
            </>
          )}
      </Panel>
    </div>
  );
}
