import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, CalendarPlus, Download, Phone, Video } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { Appointment } from "@/lib/types";
import { date, time } from "@/lib/format";
import { Badge, Button, Dialog, EmptyState, ErrorState, Field, FormError, Input, PageHeader, Panel, PanelHeader, Segmented, Skeleton, Spinner, Textarea } from "@/components/ui";
import { SlotPicker } from "@/components/SlotPicker";
import { useToast } from "@/components/Toast";

const isoDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const addDays = (n: number) => { const d = new Date(); d.setDate(d.getDate() + n); return d; };

function BookForm() {
  const qc = useQueryClient();
  const toast = useToast();
  const [day, setDay] = useState(isoDay(addDays(1)));
  const [slot, setSlot] = useState<string | null>(null);
  const [mode, setMode] = useState<"video" | "phone">("video");
  const [topic, setTopic] = useState("");
  const [topicError, setTopicError] = useState<string>();
  const slots = useQuery({ queryKey: ["slots", day], queryFn: () => api.appointments.slots(day), enabled: Boolean(day) });
  const book = useMutation({
    mutationFn: () => api.appointments.book({ starts_at: slot!, mode, topic: topic.trim() }),
    onSuccess: (a) => {
      toast(`Session booked for ${date(a.starts_at, { weekday: "short", day: "numeric", month: "short" })} at ${time(a.starts_at)}`, "success");
      setSlot(null);
      setTopic("");
      qc.invalidateQueries({ queryKey: ["appointments"] });
      qc.invalidateQueries({ queryKey: ["slots"] });
    },
    onError: (e) => {
      if (e instanceof ApiError && e.code === "slot_taken") {
        setSlot(null);
        qc.invalidateQueries({ queryKey: ["slots", day] });
      }
    },
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (topic.trim().length < 3) { setTopicError("Say briefly what you'd like to discuss."); return; }
    setTopicError(undefined);
    book.mutate();
  };

  return (
    <Panel>
      <PanelHeader title="Book a session" description="30 minutes with a counsellor, free." />
      <form onSubmit={submit} className="space-y-5 px-5 py-5">
        <div className="flex flex-wrap items-end gap-4">
          <Field label="Date" className="w-48">
            {(a) => <Input {...a} type="date" min={isoDay(new Date())} max={isoDay(addDays(60))} value={day} onChange={(e) => { setDay(e.target.value); setSlot(null); }} />}
          </Field>
          <div className="flex flex-col gap-1.5">
            <span className="text-[13px] font-medium">How</span>
            <Segmented label="Session type" value={mode} onChange={setMode} options={[{ value: "video", label: "Video call" }, { value: "phone", label: "Phone call" }]} />
          </div>
        </div>
        <div aria-live="polite">
          {slots.isPending ? <Spinner label="Loading times" /> : slots.error ? <ErrorState error={slots.error} onRetry={() => slots.refetch()} /> : <SlotPicker slots={slots.data.slots} staffed={slots.data.counsellors > 0} timezone={slots.data.timezone} value={slot} onChange={setSlot} />}
        </div>
        <Field label="What would you like to discuss?" error={topicError}>
          {(a) => <Textarea {...a} rows={3} maxLength={300} value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="Shortlisting MSc programmes in Ireland and an education loan" />}
        </Field>
        {book.error && <FormError error={book.error instanceof ApiError && book.error.code === "slot_taken" ? new Error("Someone just booked that time. Pick another slot.") : book.error} />}
        <Button type="submit" loading={book.isPending} disabled={!slot}><CalendarPlus className="size-4" aria-hidden /> {slot ? `Book ${time(slot)}` : "Choose a time"}</Button>
      </form>
    </Panel>
  );
}

function AppointmentRow({ a, upcoming, onCancel }: { a: Appointment; upcoming: boolean; onCancel: (a: Appointment) => void }) {
  return (
    <li className="flex flex-wrap items-center gap-4 px-5 py-4">
      <div className="w-14 shrink-0 text-center">
        <p className="text-[12px] text-muted">{date(a.starts_at, { month: "short" })}</p>
        <p className="num font-display text-2xl leading-none">{date(a.starts_at, { day: "numeric" })}</p>
      </div>
      <div className="min-w-0 flex-1">
        <p className="font-medium">{a.topic}</p>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-muted">
          <span className="num">{date(a.starts_at, { weekday: "long" })}, {time(a.starts_at)}</span>
          <span className="inline-flex items-center gap-1">{a.mode === "video" ? <Video className="size-3.5" aria-hidden /> : <Phone className="size-3.5" aria-hidden />}{a.mode === "video" ? "Video" : "Phone"} with {a.counsellor?.name ?? "a counsellor"}</span>
        </p>
      </div>
      {a.status === "cancelled" ? <Badge tone="outline">Cancelled</Badge> : a.status === "completed" ? <Badge tone="moss">Done</Badge> : null}
      {upcoming && (
        <div className="flex gap-2">
          {a.meeting_link && <a href={a.meeting_link} target="_blank" rel="noreferrer" className="link text-sm">Join link</a>}
          <a href={api.appointments.icsUrl(a.id)} download className="inline-flex h-8 items-center gap-1.5 rounded-[var(--radius-control)] border border-line-strong px-3 text-[13px] font-medium hover:border-ink/40">
            <Download className="size-3.5" aria-hidden /> Add to calendar
          </a>
          <Button variant="ghost" size="sm" onClick={() => onCancel(a)}>Cancel</Button>
        </div>
      )}
    </li>
  );
}

export default function Sessions() {
  const qc = useQueryClient();
  const toast = useToast();
  const list = useQuery({ queryKey: ["appointments"], queryFn: api.appointments.list });
  const [cancelling, setCancelling] = useState<Appointment | null>(null);
  const cancel = useMutation({
    mutationFn: (id: string) => api.appointments.cancel(id),
    onSuccess: () => { toast("Session cancelled", "success"); setCancelling(null); qc.invalidateQueries({ queryKey: ["appointments"] }); qc.invalidateQueries({ queryKey: ["slots"] }); },
  });
  const [now] = useState(() => Date.now());
  const items = list.data ?? [];
  const upcoming = items.filter((a) => a.status === "booked" && new Date(a.starts_at).getTime() > now).sort((a, b) => a.starts_at.localeCompare(b.starts_at));
  const past = items.filter((a) => !upcoming.includes(a)).sort((a, b) => b.starts_at.localeCompare(a.starts_at));

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader title="Sessions" description="Talk to a counsellor in person. They'll have read your conversations with Priya." />
      <BookForm />
      <Panel>
        <PanelHeader title="Your sessions" />
        {list.isPending ? (
          <div className="space-y-3 p-5"><Skeleton className="h-14" /><Skeleton className="h-14" /></div>
        ) : list.error ? (
          <ErrorState error={list.error} onRetry={() => list.refetch()} />
        ) : items.length === 0 ? (
          <EmptyState icon={<CalendarDays className="size-5" />} title="No sessions yet">Pick a date above to book your first one.</EmptyState>
        ) : (
          <>
            {upcoming.length > 0 && <ul className="divide-y divide-line" aria-label="Upcoming sessions">{upcoming.map((a) => <AppointmentRow key={a.id} a={a} upcoming onCancel={setCancelling} />)}</ul>}
            {past.length > 0 && (
              <>
                <h3 className="border-y border-line bg-stock/50 px-5 py-2 font-sans text-[13px] font-medium tracking-normal text-muted">Past and cancelled</h3>
                <ul className="divide-y divide-line opacity-80" aria-label="Past sessions">{past.map((a) => <AppointmentRow key={a.id} a={a} upcoming={false} onCancel={setCancelling} />)}</ul>
              </>
            )}
          </>
        )}
      </Panel>
      <Dialog
        open={Boolean(cancelling)}
        onClose={() => { setCancelling(null); cancel.reset(); }}
        title="Cancel this session?"
        footer={<><Button variant="secondary" onClick={() => setCancelling(null)}>Keep it</Button><Button variant="danger" loading={cancel.isPending} onClick={() => cancelling && cancel.mutate(cancelling.id)}>Cancel session</Button></>}
      >
        {cancelling && <p className="text-sm">{date(cancelling.starts_at, { weekday: "long", day: "numeric", month: "long" })} at {time(cancelling.starts_at)} with {cancelling.counsellor?.name ?? "a counsellor"}. The slot will be freed for someone else.</p>}
        {cancel.error && <div className="mt-3"><FormError error={cancel.error} /></div>}
      </Dialog>
    </div>
  );
}
