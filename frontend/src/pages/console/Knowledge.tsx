import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, CircleHelp, Plus, Search, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import type { KbEntry, KbGap } from "@/lib/types";
import { relative } from "@/lib/format";
import { Badge, Button, Dialog, EmptyState, ErrorState, Field, FormError, Input, PageHeader, Panel, Segmented, Skeleton, Spinner, Textarea } from "@/components/ui";
import { useToast } from "@/components/Toast";
import { cn } from "@/lib/cn";

type Tab = "gaps" | "entries" | "search";
const TABS: { value: Tab; label: string }[] = [
  { value: "gaps", label: "Unanswered questions" },
  { value: "entries", label: "Entries" },
  { value: "search", label: "Test retrieval" },
];

function AnswerDialog({ gap, onClose }: { gap: KbGap | null; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [title, setTitle] = useState("");
  const [answer, setAnswer] = useState("");
  const [err, setErr] = useState<string>();
  const [forId, setForId] = useState<string | null>(null);
  if (gap && gap.id !== forId) { setForId(gap.id); setTitle(gap.question.slice(0, 120)); setAnswer(""); setErr(undefined); }
  const save = useMutation({
    mutationFn: () => api.console.answerGap(gap!.id, answer.trim(), title.trim() || undefined),
    onSuccess: () => { toast("Answer added to the knowledge base", "success"); qc.invalidateQueries({ queryKey: ["kb-gaps"] }); qc.invalidateQueries({ queryKey: ["kb-entries"] }); qc.invalidateQueries({ queryKey: ["overview"] }); onClose(); },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (answer.trim().length < 10) { setErr("Write a full answer Priya can quote."); return; } save.mutate(); };
  return (
    <Dialog open={Boolean(gap)} onClose={onClose} title="Answer this question"
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" form="answer-form" loading={save.isPending}>Save answer</Button></>}>
      {gap && (
        <form id="answer-form" onSubmit={submit} className="space-y-4">
          <blockquote className="rounded-md border-l-2 border-brass bg-paper px-3 py-2 text-sm">"{gap.question}"<span className="mt-1 block text-[12.5px] text-muted">Asked {gap.occurrences} time{gap.occurrences === 1 ? "" : "s"}</span></blockquote>
          <Field label="Entry title" hint="Short and searchable.">{(a) => <Input {...a} value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />}</Field>
          <Field label="Answer" error={err} hint="Priya will use this the next time someone asks. Include figures and their source.">{(a) => <Textarea {...a} rows={6} maxLength={4000} value={answer} onChange={(e) => setAnswer(e.target.value)} />}</Field>
          {save.error && <FormError error={save.error} />}
        </form>
      )}
    </Dialog>
  );
}

function Gaps() {
  const qc = useQueryClient();
  const toast = useToast();
  const [status, setStatus] = useState<"open" | "answered" | "dismissed">("open");
  const [answering, setAnswering] = useState<KbGap | null>(null);
  const q = useQuery({ queryKey: ["kb-gaps", status], queryFn: () => api.console.gaps(status) });
  const dismiss = useMutation({
    mutationFn: (id: string) => api.console.dismissGap(id),
    onSuccess: () => { toast("Question dismissed", "success"); qc.invalidateQueries({ queryKey: ["kb-gaps"] }); qc.invalidateQueries({ queryKey: ["overview"] }); },
    onError: () => toast("Couldn't dismiss that question.", "error"),
  });
  return (
    <Panel>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
        <p className="text-sm text-muted">Questions Priya couldn't answer from the knowledge base. She told the student a counsellor would follow up.</p>
        <Segmented label="Show" value={status} onChange={setStatus} options={[{ value: "open", label: "Open" }, { value: "answered", label: "Answered" }, { value: "dismissed", label: "Dismissed" }]} />
      </div>
      {q.isPending ? <div className="space-y-2 p-4"><Skeleton className="h-16" /><Skeleton className="h-16" /></div>
        : q.error ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
        : q.data.length === 0 ? <EmptyState icon={<CircleHelp className="size-5" />} title={status === "open" ? "Nothing waiting" : `No ${status} questions`}>{status === "open" ? "Every question students asked had an answer in the knowledge base." : undefined}</EmptyState>
        : (
          <ul className="divide-y divide-line/70">
            {[...q.data].sort((a, b) => b.occurrences - a.occurrences).map((g) => (
              <li key={g.id} className="flex flex-wrap items-start gap-3 px-4 py-4">
                <span className="num grid size-9 shrink-0 place-items-center rounded-full bg-stock text-sm font-semibold" title={`Asked ${g.occurrences} times`} aria-label={`Asked ${g.occurrences} times`}>{g.occurrences}</span>
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{g.question}</p>
                  <p className="mt-0.5 text-[13px] text-muted">Last asked {relative(g.last_seen_at)}{g.lead_id && <> by <Link to={`/console/leads/${g.lead_id}`} className="link">this lead</Link></>}</p>
                  {g.answer && <p className="mt-2 rounded-md bg-moss-soft px-3 py-2 text-[13.5px]">{g.answer}</p>}
                </div>
                {g.status === "open" && (
                  <div className="flex gap-2">
                    <Button size="sm" onClick={() => setAnswering(g)}>Answer</Button>
                    <Button size="sm" variant="ghost" loading={dismiss.isPending && dismiss.variables === g.id} onClick={() => dismiss.mutate(g.id)}>Dismiss</Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      <AnswerDialog gap={answering} onClose={() => setAnswering(null)} />
    </Panel>
  );
}

function Entries() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["kb-entries"], queryFn: api.console.entries });
  const [filter, setFilter] = useState("");
  const [creating, setCreating] = useState(false);
  const [deleting, setDeleting] = useState<KbEntry | null>(null);
  const [form, setForm] = useState({ title: "", text: "", tags: "" });
  const [errs, setErrs] = useState<Record<string, string>>({});
  const create = useMutation({
    mutationFn: () => api.console.createEntry({ title: form.title.trim(), text: form.text.trim(), tags: form.tags.split(",").map((t) => t.trim()).filter(Boolean) }),
    onSuccess: () => { toast("Entry added", "success"); setCreating(false); setForm({ title: "", text: "", tags: "" }); qc.invalidateQueries({ queryKey: ["kb-entries"] }); },
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.console.deleteEntry(id),
    onSuccess: () => { toast("Entry deleted", "success"); setDeleting(null); qc.invalidateQueries({ queryKey: ["kb-entries"] }); },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const x: Record<string, string> = {};
    if (form.title.trim().length < 3) x.title = "Give the entry a title.";
    if (form.text.trim().length < 10) x.text = "Write the content Priya should use.";
    setErrs(x);
    if (!Object.keys(x).length) create.mutate();
  };
  const items = (q.data ?? []).filter((e) => !filter || `${e.title} ${e.text} ${e.tags.join(" ")}`.toLowerCase().includes(filter.toLowerCase()));
  return (
    <Panel>
      <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3">
        <div className="relative min-w-56 flex-1">
          <label htmlFor="entry-filter" className="sr-only">Filter entries</label>
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-faint" aria-hidden />
          <Input id="entry-filter" type="search" className="pl-9" placeholder="Filter by title, text or tag" value={filter} onChange={(e) => setFilter(e.target.value)} />
        </div>
        <Button onClick={() => setCreating(true)}><Plus className="size-4" aria-hidden /> New entry</Button>
      </div>
      <p className="border-b border-line bg-stock/40 px-4 py-2 text-[12.5px] text-muted">Entries written by the team. University, course, cost and scholarship data comes from the catalogue and isn't listed here.</p>
      {q.isPending ? <div className="space-y-2 p-4"><Skeleton className="h-16" /><Skeleton className="h-16" /></div>
        : q.error ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
        : items.length === 0 ? <EmptyState icon={<BookOpen className="size-5" />} title={filter ? "No entries match" : "No team entries yet"}>{filter ? undefined : "Answer an unanswered question or add an entry directly."}</EmptyState>
        : (
          <ul className="divide-y divide-line/70">
            {items.map((e) => (
              <li key={e.id} className="flex items-start gap-3 px-4 py-4">
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{e.title}</p>
                  <p className="mt-1 line-clamp-3 text-[13.5px] text-muted">{e.text}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">{e.tags.map((t) => <Badge key={t} tone="outline">{t}</Badge>)}<span className="text-[12px] text-faint">Added {relative(e.created_at)}{e.created_by && ` by ${e.created_by.name}`}</span></div>
                </div>
                <Button variant="ghost" size="sm" aria-label={`Delete ${e.title}`} onClick={() => setDeleting(e)}><Trash2 className="size-4" /></Button>
              </li>
            ))}
          </ul>
        )}
      <Dialog open={creating} onClose={() => setCreating(false)} title="New knowledge entry" footer={<><Button variant="secondary" onClick={() => setCreating(false)}>Cancel</Button><Button type="submit" form="entry-form" loading={create.isPending}>Add entry</Button></>}>
        <form id="entry-form" onSubmit={submit} className="space-y-4">
          <Field label="Title" error={errs.title}>{(a) => <Input {...a} maxLength={200} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />}</Field>
          <Field label="Content" error={errs.text}>{(a) => <Textarea {...a} rows={6} maxLength={4000} value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} />}</Field>
          <Field label="Tags" optional hint="Comma separated, e.g. visa, UK">{(a) => <Input {...a} value={form.tags} onChange={(e) => setForm({ ...form, tags: e.target.value })} />}</Field>
          {create.error && <FormError error={create.error} />}
        </form>
      </Dialog>
      <Dialog open={Boolean(deleting)} onClose={() => setDeleting(null)} title="Delete this entry?" footer={<><Button variant="secondary" onClick={() => setDeleting(null)}>Keep it</Button><Button variant="danger" loading={remove.isPending} onClick={() => deleting && remove.mutate(deleting.id)}>Delete entry</Button></>}>
        <p className="text-sm">"{deleting?.title}" will no longer be used in Priya's answers. This can't be undone.</p>
        {remove.error && <div className="mt-3"><FormError error={remove.error} /></div>}
      </Dialog>
    </Panel>
  );
}

function Playground() {
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const q = useQuery({ queryKey: ["kb-search", query], queryFn: () => api.console.search(query), enabled: query.length > 0 });
  return (
    <Panel>
      <form className="flex flex-wrap items-end gap-3 border-b border-line px-4 py-4" onSubmit={(e) => { e.preventDefault(); setQuery(text.trim()); }}>
        <Field label="Ask what a student would ask" className="min-w-64 flex-1">{(a) => <Input {...a} value={text} onChange={(e) => setText(e.target.value)} placeholder="How much is the MSc Data Science at Leeds?" />}</Field>
        <Button type="submit" disabled={!text.trim()}>Search</Button>
      </form>
      {!query ? <p className="px-4 py-6 text-sm text-muted">See which knowledge Priya would retrieve for a question, and how strongly each piece matches.</p>
        : q.isPending ? <div className="p-4"><Spinner label="Searching" /></div>
        : q.error ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
        : (
          <div>
            <p className="border-b border-line px-4 py-2 text-[13px] text-muted">Detected intent: <span className="font-medium text-ink">{q.data.intent}</span>, {q.data.results.length} result{q.data.results.length === 1 ? "" : "s"}</p>
            {q.data.results.length === 0 ? <EmptyState title="Nothing relevant found">Priya would pass this question to a counsellor.</EmptyState> : (
              <ol className="divide-y divide-line/70">
                {q.data.results.map((r, i) => (
                  <li key={r.id} className="px-4 py-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="num text-[13px] text-faint">{i + 1}.</span>
                      <p className="font-medium">{r.title}</p>
                      <Badge tone="outline">{r.source_type}</Badge>
                      <span className="ml-auto flex items-center gap-2 text-[12.5px] text-muted">
                        <span className="h-1.5 w-16 overflow-hidden rounded-full bg-stock"><span className="block h-full bg-brass" style={{ width: `${Math.min(100, Math.max(0, r.score * 100))}%` }} /></span>
                        <span className="num">{r.score.toFixed(2)}</span>
                      </span>
                    </div>
                    <p className="mt-1.5 line-clamp-4 text-[13.5px] text-muted">{r.text}</p>
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}
    </Panel>
  );
}

export default function Knowledge() {
  const [params, setParams] = useSearchParams();
  const tab = (TABS.some((t) => t.value === params.get("tab")) ? params.get("tab") : "gaps") as Tab;
  return (
    <div>
      <PageHeader title="Knowledge" description="What Priya knows, and the questions she couldn't answer." />
      <div role="tablist" aria-label="Knowledge sections" className="mb-4 flex gap-1 overflow-x-auto border-b border-line">
        {TABS.map((t) => (
          <button key={t.value} role="tab" id={`tab-${t.value}`} aria-selected={tab === t.value} aria-controls={`panel-${t.value}`} onClick={() => setParams(t.value === "gaps" ? {} : { tab: t.value })}
            className={cn("-mb-px whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors", tab === t.value ? "border-ink text-ink" : "border-transparent text-muted hover:text-ink")}>
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === "gaps" ? <Gaps /> : tab === "entries" ? <Entries /> : <Playground />}
      </div>
    </div>
  );
}
