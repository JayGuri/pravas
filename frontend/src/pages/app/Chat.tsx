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
import { takeQuestion } from "@/lib/firstQuestion";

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
  const [text, setText] = useState(takeQuestion); // a question asked on the landing page before signing up
  const [sending, setSending] = useState(false);
  const [pending, setPending] = useState<Turn | null>(null);
  const [ending, setEnding] = useState(false);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [fresh, setFresh] = useState<Set<string>>(new Set());
  const [listening, setListening] = useState(false);
  const [voiceOn, setVoiceOn] = useState(false);
  const [ended, setEnded] = useState<Conversation | null>(null);
  const stopRef = useRef<(() => void) | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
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
    const list = listRef.current; // only the message list moves, never the page
    if (conv || pending) list?.scrollTo({ top: list.scrollHeight, behavior: "smooth" });
  }, [conv, pending]);
  useEffect(() => () => {
    stopRef.current?.();
    stopSpeaking();
  }, []);

  const send = async (raw: string) => {
    const msg = raw.trim();
    if (!msg || sending) return;
    const optimistic: Turn = { role: "user", text: msg, at: new Date().toISOString() };
    setPending(optimistic);
    setText("");
    setSending(true);
    try {
      // The first message opens the conversation, so there is nothing to click before typing.
      let current = conv;
      if (!current) {
        current = await api.chat.start(language);
        setConv(current);
      }
      const r = await api.chat.send(current.id, msg);
      setConv((c) => (c ? { ...c, turns: [...c.turns, r.user_turn, r.turn] } : c));
      setProfile(r.profile);
      setFresh(new Set(r.updated_fields));
      if (r.updated_fields.length) {
        qc.invalidateQueries({ queryKey: ["my-profile"] });
        qc.invalidateQueries({ queryKey: ["recommendations"] });
      }
      if (voiceOn) speak(r.turn.text, language);
    } catch (e) {
      setText(msg); // give the text back so nothing is lost
      const message = e instanceof ApiError && e.status === 429 ? "You're sending messages quickly. Wait a few seconds and try again." : errorMessage(e);
      toast(message, "error");
    } finally {
      setPending(null);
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

  const turns = [...(conv?.turns ?? []), ...(pending ? [pending] : [])];

  if (resume.isPending) {
    return <div className="space-y-4"><Skeleton className="h-10 w-1/3" /><Skeleton className="h-[60vh]" /></div>;
  }
  if (resume.error) return <Panel><ErrorState error={resume.error} onRetry={() => resume.refetch()} /></Panel>;

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <section aria-labelledby="chat-title" className="flex h-[calc(100dvh-6.5rem)] min-h-96 flex-col overflow-hidden rounded-[var(--radius-panel)] border border-line bg-card lg:h-[calc(100dvh-4.5rem)]">
        <header className="flex items-center gap-3 border-b border-line px-4 py-3.5 sm:px-5">
          <span className="grid size-9 place-items-center rounded-full bg-ink font-display text-lg font-semibold text-brass-light" aria-hidden>P</span>
          <div className="min-w-0 flex-1">
            <h1 id="chat-title" className="font-sans text-[15px] font-semibold tracking-normal">Priya</h1>
            <p className="truncate text-[12.5px] text-muted">AI counsellor. Every answer shows its sources.</p>
          </div>
          {!conv && (
            <Select aria-label="Language" className="h-9 w-28" value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
              {LANGUAGES.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}
            </Select>
          )}
          {canSpeak() && (
            <Button variant="ghost" size="sm" onClick={() => { if (voiceOn) stopSpeaking(); setVoiceOn(!voiceOn); }} aria-pressed={voiceOn} title={voiceOn ? "Stop reading replies aloud" : "Read replies aloud"}>
              {voiceOn ? <Volume2 className="size-4" aria-hidden /> : <VolumeX className="size-4" aria-hidden />}
              <span className="hidden sm:inline">{voiceOn ? "Voice on" : "Voice off"}</span>
            </Button>
          )}
          {conv && (
            <Button variant="secondary" size="sm" onClick={end} loading={ending} disabled={sending} aria-label="End conversation">
              <span>End<span className="hidden sm:inline"> conversation</span></span>
            </Button>
          )}
        </header>

        <div ref={listRef} className="min-h-0 flex-1 overflow-y-auto px-4 py-5 sm:px-6" aria-live="polite" aria-busy={sending}>
          {turns.length <= 1 && (
            <div className="mx-auto max-w-xl pb-6 sm:pt-8 sm:pb-8">
              <p className="font-display text-[2.1rem] leading-[1.05] font-bold">What would you like to know?</p>
              <p className="mt-2 text-muted">Ask about courses, fees, visas, IELTS, loans or scholarships. Anything you mention about yourself goes into your plan.</p>
              <ul className="mt-6 grid gap-2 sm:grid-cols-2">
                {SUGGESTIONS.map((x) => (
                  <li key={x}>
                    <button type="button" onClick={() => void send(x)} className="h-full w-full rounded-xl bg-stock px-4 py-3 text-left text-[14.5px] leading-snug transition-colors hover:bg-amber-soft">
                      {x}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <ol className="space-y-4">
            {turns.map((t, i) => (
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
              <p className="mt-2 px-1 text-[12px] text-faint max-sm:hidden">
                Enter to send, Shift+Enter for a new line.{!canListen() && " Voice input isn't supported in this browser."}
              </p>
            </form>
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
            <Button onClick={() => { setEnded(null); inputRef.current?.focus(); }}>Ask something else</Button>
          </>
        }
      >
        <div className="flex items-start gap-3">
          <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-moss" aria-hidden />
          <p className="text-sm text-muted">Your counsellor gets this summary. Your plan has been updated with everything you shared.</p>
        </div>
        {ended?.brief ? (
          <div className="mt-4 max-h-[50vh] overflow-y-auto rounded-md border border-line bg-paper p-4">
            <BriefView brief={ended.brief} audience="student" />
          </div>
        ) : (
          <div className="mt-4"><Spinner label="Preparing summary" /></div>
        )}
        {ended && <div className="mt-3"><Badge tone="outline">{ended.turns.length} messages</Badge></div>}
      </Dialog>
    </div>
  );
}
