import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CalendarDays, Mail, MessageSquareText, Phone, Send } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Lead, LeadStatus } from "@/lib/types";
import { PERSONA_LABELS, FIELD_LABELS, STATUS_LABELS, dateTime, fieldValue, initials, relative } from "@/lib/format";
import { Badge, Button, EmptyState, ErrorState, Field, FormError, PageHeader, Panel, PanelHeader, Select, Skeleton, Spinner, Textarea } from "@/components/ui";
import { BriefView, ChannelBadge, ClassificationBadge, ProvenanceBadge, ScoreBreakdown, Transcript } from "@/components/domain";
import { useToast } from "@/components/Toast";
import NotFound from "@/pages/public/NotFound";

const PROFILE_FIELDS = ["education_level", "field", "institution", "gpa_percent", "course_interest", "target_countries", "intake", "test_type", "test_stage", "test_score", "budget_lakh", "scholarship_interest", "work_experience_years", "location"] as const;

function Controls({ lead }: { lead: Lead }) {
  const qc = useQueryClient();
  const toast = useToast();
  const { user } = useAuth();
  const team = useQuery({ queryKey: ["team"], queryFn: api.console.team, staleTime: 5 * 60_000 });
  const update = useMutation({
    mutationFn: (b: Record<string, unknown>) => api.console.updateLead(lead.id, b),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["lead", lead.id] }); qc.invalidateQueries({ queryKey: ["leads"] }); toast("Lead updated", "success"); },
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn't update the lead.", "error"),
  });
  const staff = (team.data ?? []).filter((u) => u.role !== "student");
  return (
    <div className="flex flex-wrap items-end gap-3">
      <label className="flex flex-col gap-1 text-[12.5px] text-muted">
        Status
        <Select className="h-9 w-36 text-sm" value={lead.status} disabled={update.isPending} onChange={(e) => update.mutate({ status: e.target.value as LeadStatus })}>
          {Object.entries(STATUS_LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </Select>
      </label>
      <label className="flex flex-col gap-1 text-[12.5px] text-muted">
        Owner
        <Select className="h-9 w-44 text-sm" value={lead.assigned_to?.id ?? ""} disabled={update.isPending || team.isPending} onChange={(e) => update.mutate({ assigned_to: e.target.value || null })}>
          <option value="">Unassigned</option>
          {staff.map((u) => <option key={u.id} value={u.id}>{u.name}{u.id === user?.id ? " (you)" : ""}</option>)}
          {lead.assigned_to && !staff.some((u) => u.id === lead.assigned_to!.id) && <option value={lead.assigned_to.id}>{lead.assigned_to.name}</option>}
        </Select>
      </label>
      {update.isPending && <Spinner label="Saving" />}
    </div>
  );
}

function Notes({ lead }: { lead: Lead }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [err, setErr] = useState<string>();
  const add = useMutation({
    mutationFn: () => api.console.addNote(lead.id, text.trim()),
    onSuccess: () => { setText(""); qc.invalidateQueries({ queryKey: ["lead", lead.id] }); },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (!text.trim()) { setErr("Write a note first."); return; } setErr(undefined); add.mutate(); };
  const notes = [...lead.notes].sort((a, b) => b.at.localeCompare(a.at));
  return (
    <Panel>
      <PanelHeader title="Notes" description="Visible to the counselling team only." />
      <form onSubmit={submit} className="space-y-2 border-b border-line px-5 py-4">
        <Field label="Add a note" error={err}>{(a) => <Textarea {...a} rows={3} maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} placeholder="Called, discussed loan options; father joining next call." />}</Field>
        {add.error && <FormError error={add.error} />}
        <Button type="submit" size="sm" loading={add.isPending}><Send className="size-3.5" aria-hidden /> Add note</Button>
      </form>
      {notes.length === 0 ? <p className="px-5 py-4 text-sm text-muted">No notes yet.</p> : (
        <ol className="divide-y divide-line/70" aria-label="Notes, newest first">
          {notes.map((n) => (
            <li key={n.id} className="flex gap-3 px-5 py-3.5">
              <span className="grid size-8 shrink-0 place-items-center rounded-full bg-stock text-[12px] font-semibold" aria-hidden>{initials(n.author.name)}</span>
              <div className="min-w-0">
                <p className="text-[13px]"><span className="font-medium">{n.author.name}</span> <span className="text-faint">{relative(n.at)}</span></p>
                <p className="mt-0.5 whitespace-pre-wrap text-sm">{n.text}</p>
              </div>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}

function BriefPanel({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["console-conversation", id], queryFn: () => api.console.conversation(id) });
  if (q.isPending) return <Skeleton className="h-48" />;
  if (q.error) return <Panel><ErrorState error={q.error} onRetry={() => q.refetch()} /></Panel>;
  const c = q.data;
  return (
    <Panel>
      <PanelHeader title="Latest brief" description={<span className="inline-flex items-center gap-2"><ChannelBadge channel={c.channel} /> {dateTime(c.started_at)}</span>} action={<Link to={`/console/conversations/${c.id}`} className="link text-sm">Open conversation</Link>} />
      <div className="px-5 py-5">{c.brief ? <BriefView brief={c.brief} /> : <p className="text-sm text-muted">{c.status === "active" ? "The conversation is still going. A brief is written when it ends." : "No brief for this conversation yet. Open it to write one."}</p>}</div>
    </Panel>
  );
}

function TranscriptPanel({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["console-conversation", id], queryFn: () => api.console.conversation(id) });
  const [showAll, setShowAll] = useState(false);
  if (q.isPending) return <Skeleton className="h-64" />;
  if (q.error) return <Panel><ErrorState error={q.error} onRetry={() => q.refetch()} /></Panel>;
  const c = q.data;
  const turns = showAll ? c.turns : c.turns.slice(-8);
  return (
    <Panel>
      <PanelHeader
        title={c.status === "active" ? "Current conversation" : "Latest conversation"}
        description={<span className="inline-flex items-center gap-2"><ChannelBadge channel={c.channel} /> {dateTime(c.started_at)}, {c.turns.length} messages</span>}
        action={c.turns.length > 8 && <Button variant="ghost" size="sm" onClick={() => setShowAll(!showAll)}>{showAll ? "Show last 8" : `Show all ${c.turns.length}`}</Button>}
      />
      <div className="px-4 py-5 sm:px-6">{turns.length ? <Transcript turns={turns} /> : <p className="text-sm text-muted">No messages.</p>}</div>
    </Panel>
  );
}

export default function LeadDetail() {
  const { id = "" } = useParams();
  const q = useQuery({ queryKey: ["lead", id], queryFn: () => api.console.lead(id) });
  if (q.isPending) return <div className="space-y-4"><Skeleton className="h-12 w-1/3" /><div className="grid gap-6 lg:grid-cols-3"><Skeleton className="h-80 lg:col-span-2" /><Skeleton className="h-80" /></div></div>;
  if (q.error) return q.error instanceof ApiError && q.error.status === 404 ? <NotFound inline /> : <Panel><ErrorState error={q.error} onRetry={() => q.refetch()} /></Panel>;
  const { lead, conversations, appointments, messages } = q.data;
  const byRecent = [...conversations].sort((a, b) => b.started_at.localeCompare(a.started_at));
  const latest = byRecent[0];
  // The brief comes from the newest finished conversation; an active one has none yet.
  const briefFrom = byRecent.find((c) => c.status !== "active") ?? latest;
  const flags = [lead.flags.callback_requested && "Asked for a callback", lead.flags.competitor_mentioned && "Mentioned another consultancy", lead.flags.ielts_upsell && "Needs IELTS coaching"].filter(Boolean) as string[];

  return (
    <div className="space-y-6">
      <Link to="/console/leads" className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"><ArrowLeft className="size-4" aria-hidden /> Leads</Link>
      <PageHeader
        title={lead.name ?? "Unnamed lead"}
        description={
          <span className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[14px]">
            <ClassificationBadge value={lead.score.classification} />
            {lead.phone && <a href={`tel:${lead.phone}`} className="num inline-flex items-center gap-1.5 hover:text-ink"><Phone className="size-3.5" aria-hidden />{lead.phone}</a>}
            {lead.email && <a href={`mailto:${lead.email}`} className="inline-flex items-center gap-1.5 hover:text-ink"><Mail className="size-3.5" aria-hidden />{lead.email}</a>}
            {lead.persona && <Badge tone="outline">{PERSONA_LABELS[lead.persona] ?? lead.persona}</Badge>}
            <span className="text-faint">First seen {relative(lead.created_at)}</span>
          </span>
        }
        actions={<Controls lead={lead} />}
      />
      {flags.length > 0 && <div className="flex flex-wrap gap-2">{flags.map((f) => <Badge key={f} tone="brass">{f}</Badge>)}</div>}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="min-w-0 space-y-6">
          {briefFrom && <BriefPanel id={briefFrom.id} />}
          {latest ? <TranscriptPanel id={latest.id} /> : <Panel><EmptyState icon={<MessageSquareText className="size-5" />} title="No conversations">This lead was created without a conversation.</EmptyState></Panel>}
          <Notes lead={lead} />
          {conversations.length > 1 && (
            <Panel>
              <PanelHeader title="All conversations" />
              <ul className="divide-y divide-line/70">
                {conversations.map((c) => (
                  <li key={c.id}><Link to={`/console/conversations/${c.id}`} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm hover:bg-stock/40"><ChannelBadge channel={c.channel} /><span className="min-w-0 flex-1 truncate">{c.last_message ?? "No messages"}</span><span className="text-[13px] text-faint">{dateTime(c.started_at)}, {c.turn_count} msgs</span></Link></li>
                ))}
              </ul>
            </Panel>
          )}
        </div>

        <div className="space-y-6">
          <Panel>
            <PanelHeader title="Score" />
            <div className="px-5 py-5"><ScoreBreakdown score={lead.score} audience="counsellor" /><p className="mt-4 text-[12.5px] text-faint">Out of 100. Hot is 70 and above, warm 40 to 69.</p></div>
          </Panel>
          <Panel>
            <PanelHeader title="Profile" description="Where each fact came from." />
            <dl className="divide-y divide-line/70 px-5 py-1 text-sm">
              {PROFILE_FIELDS.map((k) => {
                const v = lead[k];
                const known = !(v === null || v === undefined || v === "" || (Array.isArray(v) && v.length === 0));
                return (
                  <div key={k} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 py-2">
                    <dt className="text-muted">{FIELD_LABELS[k] ?? k}</dt>
                    <dd className="text-right">{known ? <><span className="font-medium">{fieldValue(v)}</span> <ProvenanceBadge meta={lead.field_meta?.[k]} /></> : <span className="text-faint">Unknown</span>}</dd>
                  </div>
                );
              })}
            </dl>
          </Panel>
          <Panel>
            <PanelHeader title="Sessions" />
            {appointments.length === 0 ? <p className="px-5 py-4 text-sm text-muted">None booked.</p> : (
              <ul className="divide-y divide-line/70">
                {appointments.map((a) => (
                  <li key={a.id} className="flex items-start gap-3 px-5 py-3 text-sm">
                    <CalendarDays className="mt-0.5 size-4 text-muted" aria-hidden />
                    <div className="min-w-0 flex-1"><p className="font-medium">{dateTime(a.starts_at)}</p><p className="text-[13px] text-muted">{a.topic}, with {a.counsellor?.name ?? "a counsellor"}</p></div>
                    <Badge tone={a.status === "booked" ? "ink" : "outline"}>{a.status === "booked" ? "Booked" : a.status === "cancelled" ? "Cancelled" : "Done"}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <Panel>
            <PanelHeader title="WhatsApp messages" />
            {messages.length === 0 ? <p className="px-5 py-4 text-sm text-muted">None sent.</p> : (
              <ul className="divide-y divide-line/70">
                {messages.map((m) => (
                  <li key={m.id} className="px-5 py-3 text-sm">
                    <div className="flex items-center justify-between gap-2"><span className="font-medium">{m.kind.replace(/_/g, " ")}</span><Badge tone={m.status === "sent" ? "moss" : m.status === "failed" ? "brick" : "outline"}>{m.status}</Badge></div>
                    <p className="mt-1 line-clamp-3 text-[13px] text-muted">{m.body}</p>
                    {m.error && <p className="mt-1 text-[12.5px] text-brick">{m.error}</p>}
                    <p className="mt-1 text-[12px] text-faint">{dateTime(m.created_at)}</p>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>
    </div>
  );
}
