import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Mic, MicOff, SendHorizontal, Volume2, VolumeX } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { Conversation, Language, Profile, Turn } from "@/lib/types";
import { FIELD_LABELS, LANGUAGES, fieldValue } from "@/lib/format";
import { canListen, canSpeak, listen, MIC_ERRORS, speak, stopSpeaking } from "@/lib/speech";
import { Badge, Button, ButtonLink, Dialog, ErrorState, Panel, PanelHeader, Select, Skeleton, Spinner, errorMessage } from "@/components/ui";
import { BriefView, TurnBubble } from "@/components/domain";
import { useToast } from "@/components/Toast";
import { cn } from "@/lib/cn";

const SUGGESTIONS = [
  "What would an MSc in the UK cost me in total?",
  "Which universities accept a 3-year BSc?",
  "How much money do I need to show for the visa?",
  "Are there scholarships for Indian students in Ireland?",
];

const CAPTURE_ORDER = ["name", "location", "education_level", "field", "institution", "gpa_percent", "target_countries", "course_interest", "intake", "test_type", "test_score", "budget_lakh", "scholarship_interest", "work_experience_years"] as const;

function CapturedPanel({ profile, fresh }: { profile: Profile | null; fresh: Set<string> }) {
  const known = profile ? CAPTURE_ORDER.filter((k) => {
    const v = profile[k];
    return v !== null && v !== undefined && v !== "" && !(Array.isArray(v) && v.length === 0);
  }) : [];
  return (
    <Panel as="aside" className="h-fit">
      <PanelHeader title="What Priya has noted" description="Saved to your profile as you talk. You can correct anything on the Profile page." />
      {known.length === 0 ? (
        <p className="px-5 py-5 text-sm text-muted">Nothing yet. Mention your marks, budget or the course you want and it will appear here.</p>
      ) : (
        <dl className="divide-y divide-line/70 px-5 py-2 text-sm" aria-live="polite">
          {known.map((k) => (
            <div key={k} className={cn("flex justify-between gap-3 py-2 transition-colors", fresh.has(k) && "-mx-2 rounded bg-amber-soft px-2")}>
              <dt className="text-muted">{FIELD_LABELS[k]}</dt>
              <dd className="text-right font-medium">
                {fieldValue(profile![k])}
                {fresh.has(k) && <span className="sr-only"> (just added)</span>}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </Panel>
  );
}

export default function Chat() {
  const qc = useQueryClient();
  const toast = useToast();
  const [conv, setConv] = useState<Conversation | null>(null);
  const [language, setLanguage] = useState<Language>("en-IN");
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [starting, setStarting] = useState(false);
  const [ending, setEnding] = useState(false);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [fresh, setFresh] = useState<Set<string>>(new Set());
  const [listening, setListening] = useState(false);
  const [voiceOn, setVoiceOn] = useState(false);
  const [ended, setEnded] = useState<Conversation | null>(null);
  const stopRef = useRef<(() => void) | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Resume the latest active web conversation if there is one.
  const resume = useQuery({
    queryKey: ["chat-resume"],
    queryFn: async () => {
      const list = await api.me.conversations();
      const active = list.find((c) => c.channel === "web" && c.status === "active");
      return active ? api.me.conversation(active.id) : null;
    },
    staleTime: Infinity,
  });
  const me = useQuery({ queryKey: ["my-profile"], queryFn: api.me.profile });

  const [resumed, setResumed] = useState(false);
  if (!resumed && resume.data !== undefined) {
    setResumed(true);
    if (resume.data) {
      setConv(resume.data);
      setLanguage(resume.data.language);
    }
  }
  const shownProfile = profile ?? me.data?.profile ?? null;

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [conv?.turns.length, sending]);
  useEffect(() => () => {
    stopRef.current?.();
    stopSpeaking();
  }, []);

  const start = async () => {
    setStarting(true);
    try {
      const c = await api.chat.start(language);
      setConv(c);
      setEnded(null);
      const greet = c.turns.at(-1);
      if (voiceOn && greet) speak(greet.text, language);
      setTimeout(() => inputRef.current?.focus(), 50);
    } catch (e) {
      toast(errorMessage(e), "error");
    } finally {
      setStarting(false);
    }
  };

  const send = async (raw: string) => {
    const msg = raw.trim();
    if (!msg || !conv || sending) return;
    const optimistic: Turn = { role: "user", text: msg, at: new Date().toISOString() };
    setConv({ ...conv, turns: [...conv.turns, optimistic] });
    setText("");
    setSending(true);
    try {
      const r = await api.chat.send(conv.id, msg);
      setConv((c) => (c ? { ...c, turns: [...c.turns.slice(0, -1), r.user_turn, r.turn] } : c));
      setProfile(r.profile);
      setFresh(new Set(r.updated_fields));
      if (r.updated_fields.length) {
        qc.invalidateQueries({ queryKey: ["my-profile"] });
        qc.invalidateQueries({ queryKey: ["recommendations"] });
      }
      if (voiceOn) speak(r.turn.text, language);
    } catch (e) {
      // Roll back the optimistic turn and give the text back so nothing is lost.
      setConv((c) => (c ? { ...c, turns: c.turns.slice(0, -1) } : c));
      setText(msg);
      const message = e instanceof ApiError && e.status === 429 ? "You're sending messages quickly. Wait a few seconds and try again." : errorMessage(e);
      toast(message, "error");
    } finally {
      setSending(false);
      inputRef.current?.focus();
    }
  };

  const end = async () => {
    if (!conv) return;
    setEnding(true);
    try {
      const c = await api.chat.end(conv.id);
      setEnded(c);
      setConv(null);
      stopSpeaking();
      qc.invalidateQueries({ queryKey: ["chat-resume"] });
      qc.invalidateQueries({ queryKey: ["recommendations"] });
    } catch (e) {
      toast(errorMessage(e), "error");
    } finally {
      setEnding(false);
    }
  };

  const toggleMic = () => {
    if (listening) {
      stopRef.current?.();
      return;
    }
    stopSpeaking();
    setListening(true);
    stopRef.current = listen(
      language,
      (t) => setText(t),
      (err) => {
        setListening(false);
        stopRef.current = null;
        if (err && err !== "aborted") toast(MIC_ERRORS[err] ?? "Voice input stopped. You can type instead.", "error");
      },
    );
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void send(text);
  };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void send(text);
    }
  };

  if (resume.isPending) {
    return <div className="space-y-4"><Skeleton className="h-10 w-1/3" /><Skeleton className="h-[60vh]" /></div>;
  }
  if (resume.error) return <Panel><ErrorState error={resume.error} onRetry={() => resume.refetch()} /></Panel>;

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <section aria-labelledby="chat-title" className="flex min-h-[calc(100dvh-8rem)] flex-col rounded-[var(--radius-panel)] border border-line bg-card lg:min-h-[calc(100dvh-5rem)]">
        <header className="flex items-center gap-3 border-b border-line px-4 py-3.5 sm:px-5">
          <span className="grid size-9 place-items-center rounded-full bg-ink font-display text-lg font-semibold text-brass-light" aria-hidden>P</span>
          <div className="min-w-0 flex-1">
            <h1 id="chat-title" className="font-sans text-[15px] font-semibold tracking-normal">Priya</h1>
            <p className="truncate text-[12.5px] text-muted">AI counsellor, answering from the knowledge base</p>
          </div>
          {canSpeak() && (
            <Button variant="ghost" size="sm" onClick={() => { if (voiceOn) stopSpeaking(); setVoiceOn(!voiceOn); }} aria-pressed={voiceOn} title={voiceOn ? "Stop reading replies aloud" : "Read replies aloud"}>
              {voiceOn ? <Volume2 className="size-4" aria-hidden /> : <VolumeX className="size-4" aria-hidden />}
              <span className="hidden sm:inline">{voiceOn ? "Voice on" : "Voice off"}</span>
            </Button>
          )}
          {conv && (
            <Button variant="secondary" size="sm" onClick={end} loading={ending} disabled={sending} aria-label="End conversation">
              End<span className="hidden sm:inline">&nbsp;conversation</span>
            </Button>
          )}
        </header>

        {!conv ? (
          <div className="flex flex-1 flex-col items-center justify-center px-6 py-14 text-center">
            <p className="font-display text-[2rem] leading-tight">Ask Priya anything about studying abroad</p>
            <p className="mt-2 max-w-md text-muted">Courses, fees, visas, IELTS, loans and scholarships. She'll note what you tell her so your plan fills in.</p>
            <div className="mt-6 flex flex-wrap items-end justify-center gap-3">
              <label className="flex flex-col items-start gap-1.5 text-left text-[13px] font-medium">
                Language
                <Select className="w-40" value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
                  {LANGUAGES.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}
                </Select>
              </label>
              <Button size="lg" onClick={start} loading={starting}>Start conversation</Button>
            </div>
          </div>
        ) : (
          <>
            <div className="flex-1 overflow-y-auto px-4 py-5 sm:px-6" aria-live="polite" aria-busy={sending}>
              <ol className="space-y-4">
                {conv.turns.map((t, i) => (
                  <li key={`${t.at}-${i}`}><TurnBubble turn={t} /></li>
                ))}
              </ol>
              {sending && (
                <div className="mt-4 inline-flex items-center gap-1.5 rounded-2xl rounded-bl-md border border-line bg-card px-4 py-3" role="status" aria-label="Priya is replying">
                  {[0, 1, 2].map((i) => (
                    <span key={i} className="size-1.5 animate-pulse rounded-full bg-muted" style={{ animationDelay: `${i * 160}ms` }} />
                  ))}
                </div>
              )}
              {conv.turns.length <= 1 && !sending && (
                <div className="mt-6">
                  <p className="mb-2 text-[13px] text-muted">Try asking:</p>
                  <div className="flex flex-wrap gap-2">
                    {SUGGESTIONS.map((s) => (
                      <button key={s} type="button" onClick={() => void send(s)} className="rounded-full border border-line-strong bg-paper px-3 py-1.5 text-left text-[13.5px] transition-colors hover:border-ink/40">
                        {s}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <div ref={endRef} />
            </div>

            <form onSubmit={onSubmit} className="border-t border-line p-3 sm:p-4">
              <div className="flex items-end gap-2 rounded-[12px] border border-line-strong bg-paper p-2 focus-within:border-ink">
                <label htmlFor="chat-input" className="sr-only">Message Priya</label>
                <textarea
                  id="chat-input"
                  ref={inputRef}
                  rows={1}
                  maxLength={1000}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={onKey}
                  placeholder={listening ? "Listening…" : "Type your question"}
                  className="max-h-40 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-[15px] focus:outline-none"
                  style={{ fieldSizing: "content" } as React.CSSProperties}
                />
                {canListen() ? (
                  <Button variant={listening ? "brass" : "ghost"} className="size-10 px-0" onClick={toggleMic} aria-pressed={listening} aria-label={listening ? "Stop voice input" : "Speak your question"} title={listening ? "Stop" : "Speak"}>
                    {listening ? <MicOff className="size-4" /> : <Mic className="size-4" />}
                  </Button>
                ) : null}
                <Button type="submit" className="size-10 px-0" disabled={!text.trim() || sending} aria-label="Send message">
                  <SendHorizontal className="size-4" />
                </Button>
              </div>
              <p className="mt-2 px-1 text-[12px] text-faint">
                Enter to send, Shift+Enter for a new line.{!canListen() && " Voice input isn't supported in this browser."}
              </p>
            </form>
          </>
        )}
      </section>

      <div className="space-y-4">
        {me.isPending && !profile ? <Skeleton className="h-64" /> : <CapturedPanel profile={shownProfile} fresh={fresh} />}
        <Panel className="p-5 text-sm">
          <p className="font-medium">Want a person?</p>
          <p className="mt-1 text-muted">Book a session with a counsellor. They'll see this conversation.</p>
          <Link to="/app/sessions" className="link mt-2 inline-block">Book a session</Link>
        </Panel>
      </div>

      <Dialog
        open={Boolean(ended)}
        onClose={() => setEnded(null)}
        title="Conversation saved"
        footer={
          <>
            <ButtonLink to="/app" variant="secondary">See my plan</ButtonLink>
            <Button onClick={() => { setEnded(null); void start(); }}>Start a new one</Button>
          </>
        }
      >
        <div className="flex items-start gap-3">
          <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-moss" aria-hidden />
          <p className="text-sm text-muted">Your counsellor gets this summary. Your plan has been updated with everything you shared.</p>
        </div>
        {ended?.brief ? (
          <div className="mt-4 max-h-[50vh] overflow-y-auto rounded-md border border-line bg-paper p-4">
            <BriefView brief={ended.brief} />
          </div>
        ) : (
          <div className="mt-4"><Spinner label="Preparing summary" /></div>
        )}
        {ended && <div className="mt-3"><Badge tone="outline">{ended.turns.length} messages</Badge></div>}
      </Dialog>
    </div>
  );
}
