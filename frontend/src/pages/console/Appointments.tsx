import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, Phone, Video } from "lucide-react";
import { api } from "@/lib/api";
import type { Appointment } from "@/lib/types";
import { date, time } from "@/lib/format";
import { Badge, Button, Dialog, EmptyState, ErrorState, FormError, PageHeader, Panel, Segmented, Skeleton } from "@/components/ui";
import { useToast } from "@/components/Toast";

const dayKey = (iso: string) => new Date(iso).toDateString();

export default function Appointments() {
  const qc = useQueryClient();
  const toast = useToast();
  const [view, setView] = useState<"upcoming" | "past">("upcoming");
  const [cancelling, setCancelling] = useState<Appointment | null>(null);
  const q = useQuery({ queryKey: ["appointments"], queryFn: api.appointments.list });
  const cancel = useMutation({
    mutationFn: (id: string) => api.appointments.cancel(id),
    onSuccess: () => { toast("Session cancelled", "success"); setCancelling(null); qc.invalidateQueries({ queryKey: ["appointments"] }); },
  });
  const [now] = useState(() => Date.now());
  const isUpcoming = (a: Appointment) => a.status === "booked" && new Date(a.starts_at).getTime() >= now - 30 * 60_000;
  const items = (q.data ?? [])
    .filter((a) => (view === "upcoming" ? isUpcoming(a) : !isUpcoming(a)))
    .sort((a, b) => (view === "upcoming" ? a.starts_at.localeCompare(b.starts_at) : b.starts_at.localeCompare(a.starts_at)));
  const days = items.reduce<Map<string, Appointment[]>>((m, a) => m.set(dayKey(a.starts_at), [...(m.get(dayKey(a.starts_at)) ?? []), a]), new Map());
  const today = new Date().toDateString();

  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title="Appointments" description="Sessions students have booked with you. Admins see everyone's." actions={<Segmented label="Show" value={view} onChange={setView} options={[{ value: "upcoming", label: "Upcoming" }, { value: "past", label: "Past and cancelled" }]} />} />
      {q.isPending ? <div className="space-y-3"><Skeleton className="h-24" /><Skeleton className="h-24" /></div>
        : q.error ? <Panel><ErrorState error={q.error} onRetry={() => q.refetch()} /></Panel>
        : items.length === 0 ? <Panel><EmptyState icon={<CalendarDays className="size-5" />} title={view === "upcoming" ? "No upcoming sessions" : "Nothing here yet"}>{view === "upcoming" ? "Students book from their Sessions page; new bookings show up here." : undefined}</EmptyState></Panel>
        : (
          <div className="space-y-6">
            {[...days.entries()].map(([d, list]) => (
              <section key={d} aria-label={date(list[0]!.starts_at, { weekday: "long", day: "numeric", month: "long" })}>
                <h2 className="mb-2 font-sans text-[13px] font-semibold tracking-normal text-muted">{d === today ? "Today, " : ""}{date(list[0]!.starts_at, { weekday: "long", day: "numeric", month: "long" })}</h2>
                <Panel>
                  <ul className="divide-y divide-line/70">
                    {list.map((a) => (
                      <li key={a.id} className="flex flex-wrap items-center gap-4 px-5 py-3.5">
                        <span className="num w-20 shrink-0 whitespace-nowrap font-display text-xl">{time(a.starts_at)}</span>
                        <div className="min-w-0 flex-1 basis-48">
                          <p className="font-medium">{a.lead_id ? <Link to={`/console/leads/${a.lead_id}`} className="hover:underline">{a.student?.name ?? "Student"}</Link> : a.student?.name ?? "Student"}</p>
                          <p className="text-[13px] text-muted">{a.topic}</p>
                        </div>
                        <span className="inline-flex items-center gap-1 text-[13px] text-muted">{a.mode === "video" ? <Video className="size-3.5" aria-hidden /> : <Phone className="size-3.5" aria-hidden />}{a.mode === "video" ? "Video" : "Phone"}, {a.duration_min} min</span>
                        <span className="text-[13px] text-muted">{a.counsellor?.name ?? "Unassigned"}</span>
                        {a.status !== "booked" && <Badge tone="outline">{a.status === "cancelled" ? "Cancelled" : "Done"}</Badge>}
                        {a.status === "booked" && (
                          <div className="flex items-center gap-2">
                            {a.meeting_link && <a href={a.meeting_link} target="_blank" rel="noreferrer" className="link text-sm">Join</a>}
                            <a href={api.appointments.icsUrl(a.id)} download className="link text-sm">Calendar file</a>
                            <Button variant="ghost" size="sm" onClick={() => setCancelling(a)}>Cancel</Button>
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                </Panel>
              </section>
            ))}
          </div>
        )}
      <p className="mt-6 text-[13px] text-faint">To read a student's background before the call, open their record from <Link to="/console/leads" className="link">Leads</Link>.</p>
      <Dialog open={Boolean(cancelling)} onClose={() => setCancelling(null)} title="Cancel this session?" footer={<><Button variant="secondary" onClick={() => setCancelling(null)}>Keep it</Button><Button variant="danger" loading={cancel.isPending} onClick={() => cancelling && cancel.mutate(cancelling.id)}>Cancel session</Button></>}>
        {cancelling && <p className="text-sm">{cancelling.student?.name ?? "Student"}, {date(cancelling.starts_at, { weekday: "long", day: "numeric", month: "long" })} at {time(cancelling.starts_at)}.</p>}
        {cancel.error && <div className="mt-3"><FormError error={cancel.error} /></div>}
      </Dialog>
    </div>
  );
}
