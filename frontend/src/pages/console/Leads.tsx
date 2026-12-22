import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Search, Users } from "lucide-react";
import { api } from "@/lib/api";
import { parseLeadsQuery, toApiQuery, toSearchParams, updateLeadsQuery, type LeadsQuery } from "@/lib/leadsQuery";
import { STATUS_LABELS, relative } from "@/lib/format";
import type { LeadSummary } from "@/lib/types";
import { Button, EmptyState, ErrorState, Input, PageHeader, Panel, Segmented, Select, Skeleton } from "@/components/ui";
import { ClassificationBadge, StatusBadge } from "@/components/domain";

export function LeadFilters({ query, onChange }: { query: LeadsQuery; onChange: (q: LeadsQuery) => void }) {
  const [text, setText] = useState(query.q);
  const [lastQ, setLastQ] = useState(query.q);
  if (lastQ !== query.q) { setLastQ(query.q); setText(query.q); }
  const submit = (e: FormEvent) => { e.preventDefault(); onChange(updateLeadsQuery(query, { q: text })); };
  return (
    <div className="flex flex-wrap items-end gap-3 border-b border-line px-4 py-3">
      <form onSubmit={submit} role="search" className="relative min-w-56 flex-1">
        <label htmlFor="lead-search" className="sr-only">Search leads</label>
        <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-faint" aria-hidden />
        <Input id="lead-search" type="search" className="pl-9" placeholder="Name, phone, email or course" value={text} onChange={(e) => setText(e.target.value)} onBlur={() => text !== query.q && onChange(updateLeadsQuery(query, { q: text }))} />
      </form>
      <label className="flex flex-col gap-1 text-[12.5px] text-muted">
        Classification
        <Select className="h-9 w-32 text-sm" value={query.classification} onChange={(e) => onChange(updateLeadsQuery(query, { classification: e.target.value as LeadsQuery["classification"] }))}>
          <option value="">All</option><option>Hot</option><option>Warm</option><option>Cold</option>
        </Select>
      </label>
      <label className="flex flex-col gap-1 text-[12.5px] text-muted">
        Status
        <Select className="h-9 w-36 text-sm" value={query.status} onChange={(e) => onChange(updateLeadsQuery(query, { status: e.target.value as LeadsQuery["status"] }))}>
          <option value="">All</option>
          {Object.entries(STATUS_LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </Select>
      </label>
      <Segmented label="Assigned to" value={query.assigned} onChange={(v) => onChange(updateLeadsQuery(query, { assigned: v }))} options={[{ value: "any", label: "Everyone" }, { value: "me", label: "Mine" }]} />
      <Segmented label="Sort by" value={query.sort} onChange={(v) => onChange(updateLeadsQuery(query, { sort: v }))} options={[{ value: "score", label: "Score" }, { value: "recent", label: "Recent" }]} />
    </div>
  );
}

function Row({ l }: { l: LeadSummary }) {
  const nav = useNavigate();
  return (
    <tr className="cursor-pointer border-b border-line/70 last:border-0 hover:bg-stock/40" onClick={() => nav(`/console/leads/${l.id}`)}>
      <td className="px-4 py-3">
        <Link to={`/console/leads/${l.id}`} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>{l.name ?? "Unnamed lead"}</Link>
        <p className="num text-[12.5px] break-all text-muted">{l.phone ?? l.email ?? "No contact"}</p>
        <p className="mt-0.5 text-[12.5px] text-muted sm:hidden">{l.score.classification}, {STATUS_LABELS[l.status] ?? l.status}, {relative(l.last_contact_at)}</p>
      </td>
      <td className="num px-4 py-3 font-display text-xl">{l.score.total}</td>
      <td className="hidden px-4 py-3 sm:table-cell"><ClassificationBadge value={l.score.classification} /></td>
      <td className="hidden px-4 py-3 md:table-cell">
        <p className="max-w-56 truncate">{l.course_interest ?? <span className="text-faint">Not known</span>}</p>
        <p className="text-[12.5px] text-muted">{l.target_countries.join(", ") || "No country yet"}</p>
      </td>
      <td className="hidden px-4 py-3 sm:table-cell"><StatusBadge value={l.status} /></td>
      <td className="hidden px-4 py-3 text-[13px] lg:table-cell">{l.assigned_to?.name ?? <span className="text-faint">Unassigned</span>}</td>
      <td className="hidden px-4 py-3 lg:table-cell">
        <div className="flex items-center gap-2" title={`${l.completeness}% of profile known`}>
          <div className="h-1.5 w-14 overflow-hidden rounded-full bg-stock"><div className="h-full bg-ink-3" style={{ width: `${l.completeness}%` }} /></div>
          <span className="num text-[12.5px] text-muted">{l.completeness}%</span>
        </div>
      </td>
      <td className="hidden px-4 py-3 text-right text-[13px] text-faint sm:table-cell">{relative(l.last_contact_at)}</td>
    </tr>
  );
}

export default function Leads() {
  const [params, setParams] = useSearchParams();
  const query = parseLeadsQuery(params);
  const set = (q: LeadsQuery) => setParams(toSearchParams(q));
  const res = useQuery({ queryKey: ["leads", toApiQuery(query)], queryFn: () => api.console.leads(toApiQuery(query)), placeholderData: keepPreviousData });
  const filtered = Boolean(query.q || query.classification || query.status || query.assigned === "me");

  return (
    <div>
      <PageHeader title="Leads" description="Everyone who has spoken to Priya, with a score you can check." />
      <Panel>
        <LeadFilters query={query} onChange={set} />
        {res.isPending ? (
          <div className="space-y-2 p-4">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-12" />)}</div>
        ) : res.error ? (
          <ErrorState error={res.error} onRetry={() => res.refetch()} />
        ) : res.data.items.length === 0 ? (
          <EmptyState icon={<Users className="size-5" />} title={filtered ? "No leads match these filters" : "No leads yet"} action={filtered ? <Button variant="secondary" size="sm" onClick={() => setParams({})}>Clear filters</Button> : undefined}>
            {filtered ? "Try a broader search." : "Leads appear here after a student chats with Priya or calls the voice line."}
          </EmptyState>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className={`w-full text-left text-sm transition-opacity ${res.isPlaceholderData ? "opacity-60" : ""}`}>
                <caption className="sr-only">Leads, sorted by {query.sort === "score" ? "score" : "most recent contact"}</caption>
                <thead className="border-b border-line bg-stock/50 text-[12.5px] text-muted">
                  <tr>
                    <th scope="col" className="px-4 py-2.5 font-medium">Lead</th>
                    <th scope="col" className="px-4 py-2.5 font-medium" aria-sort={query.sort === "score" ? "descending" : "none"}>Score</th>
                    <th scope="col" className="hidden px-4 py-2.5 font-medium sm:table-cell">Class</th>
                    <th scope="col" className="hidden px-4 py-2.5 font-medium md:table-cell">Interest</th>
                    <th scope="col" className="hidden px-4 py-2.5 font-medium sm:table-cell">Status</th>
                    <th scope="col" className="hidden px-4 py-2.5 font-medium lg:table-cell">Owner</th>
                    <th scope="col" className="hidden px-4 py-2.5 font-medium lg:table-cell">Profile</th>
                    <th scope="col" className="hidden px-4 py-2.5 text-right font-medium sm:table-cell" aria-sort={query.sort === "recent" ? "descending" : "none"}>Last contact</th>
                  </tr>
                </thead>
                <tbody>{res.data.items.map((l) => <Row key={l.id} l={l} />)}</tbody>
              </table>
            </div>
            <nav aria-label="Pagination" className="flex items-center justify-between gap-3 border-t border-line px-4 py-3 text-[13px] text-muted">
              <span>{res.data.total} lead{res.data.total === 1 ? "" : "s"}, page {res.data.page} of {Math.max(res.data.pages, 1)}</span>
              <div className="flex gap-2">
                <Button variant="secondary" size="sm" disabled={query.page <= 1} onClick={() => set(updateLeadsQuery(query, { page: query.page - 1 }))}><ChevronLeft className="size-4" aria-hidden /> Previous</Button>
                <Button variant="secondary" size="sm" disabled={query.page >= res.data.pages} onClick={() => set(updateLeadsQuery(query, { page: query.page + 1 }))}>Next <ChevronRight className="size-4" aria-hidden /></Button>
              </div>
            </nav>
          </>
        )}
      </Panel>
    </div>
  );
}
