import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Radio } from "lucide-react";
import { api, ApiError, wsUrl } from "@/lib/api";
import type { LiveEvent, Turn } from "@/lib/types";
import { relative } from "@/lib/format";
import { Badge, EmptyState, PageHeader, Panel, PanelHeader } from "@/components/ui";
import { ChannelBadge, TurnBubble } from "@/components/domain";

type Status = "connecting" | "open" | "closed" | "denied";
interface LiveConv { id: string; lead_id: string; name: string | null; channel: "phone" | "web"; turns: Turn[]; ended: boolean; updated: number }

/** Subscribes to the console event stream and reconnects with backoff (1s, 2s, 4s… up to 30s). */
function useLiveFeed() {
  const [status, setStatus] = useState<Status>("connecting");
  const [convs, setConvs] = useState<Record<string, LiveConv>>({});
  useEffect(() => {
    let ws: WebSocket | null = null;
    let tries = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let stopped = false;
    const retry = () => { timer = setTimeout(connect, Math.min(30_000, 1000 * 2 ** tries++)); };
    const connect = async () => {
      setStatus("connecting");
      let ticket: string;
      try {
        ticket = await api.console.liveTicket(); // authenticates the socket even when the API is on another origin
      } catch (e) {
        if (stopped) return;
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) { setStatus("denied"); return; }
        setStatus("closed");
        retry();
        return;
      }
      if (stopped) return;
      ws = new WebSocket(wsUrl("/console/live", ticket));
      ws.onopen = () => { tries = 0; setStatus("open"); };
      ws.onmessage = (m) => {
        let ev: LiveEvent;
        try { ev = JSON.parse(m.data); } catch { return; }
        // The server also sends "hello" and keep-alive "ping" frames; only conversation events matter here.
        if (!ev.type?.startsWith("conversation.") || !ev.conversation_id) return;
        setConvs((prev) => {
          const cur = prev[ev.conversation_id] ?? { id: ev.conversation_id, lead_id: ev.lead_id, name: null, channel: ev.channel, turns: [], ended: false, updated: 0 };
          const next = { ...cur, name: ev.lead_name ?? cur.name, updated: Date.now() };
          if (ev.type === "conversation.turn" && ev.turn) next.turns = [...cur.turns, ev.turn].slice(-20);
          if (ev.type === "conversation.ended") next.ended = true;
          return { ...prev, [ev.conversation_id]: next };
        });
      };
      ws.onclose = (e) => {
        if (stopped) return;
        if (e.code === 4401 || e.code === 4403) { setStatus("denied"); return; } // not allowed; retrying won't help
        setStatus("closed");
        retry();
      };
    };
    void connect();
    // Chats that were already going when the page opened. The database has no "still typing" signal, so a
    // conversation counts as live if its last message is under half an hour old.
    void api.console.conversations({ status: "active", limit: 6 })
      .then(({ items }) => Promise.all(items.map((c) => api.console.conversation(c.id).then((full) => ({ ...full, name: c.lead_name })))))
      .then((open) => {
        if (stopped) return;
        const recent = open.map((c) => ({ id: c.id, lead_id: c.lead_id, name: c.name, channel: c.channel, turns: c.turns.slice(-20), ended: false, updated: Date.parse(c.turns.at(-1)?.at ?? c.started_at) }))
          .filter((c) => Date.now() - c.updated < 30 * 60_000);
        setConvs((prev) => ({ ...Object.fromEntries(recent.map((c) => [c.id, c])), ...prev }));
      })
      .catch(() => undefined); // the feed itself still works
    return () => { stopped = true; clearTimeout(timer); ws?.close(); };
  }, []);
  return { status, convs: Object.values(convs).sort((a, b) => Number(a.ended) - Number(b.ended) || b.updated - a.updated) };
}

export default function Live() {
  const { status, convs } = useLiveFeed();
  const active = convs.filter((c) => !c.ended).length;
  return (
    <div>
      <PageHeader
        title="Live"
        description="Conversations as they happen. New messages appear without refreshing."
        actions={
          <span role="status" className="inline-flex items-center gap-2 text-sm">
            <span className={`size-2 rounded-full ${status === "open" ? "bg-moss" : status === "connecting" ? "animate-pulse bg-brass" : "bg-brick"}`} aria-hidden />
            {status === "open" ? "Connected" : status === "connecting" ? "Connecting" : status === "denied" ? "Not allowed, sign in again" : "Disconnected, retrying"}
          </span>
        }
      />
      {convs.length === 0 ? (
        <Panel>
          <EmptyState icon={<Radio className="size-5" />} title="Nothing live right now">
            {status === "open" ? "When a student starts a chat, it shows up here as it happens." : "Waiting for the connection to the server."}
          </EmptyState>
        </Panel>
      ) : (
        <>
          <p className="mb-3 text-sm text-muted" aria-live="polite">{active} in progress</p>
          <div className="grid gap-4 xl:grid-cols-2">
            {convs.map((c) => (
              <Panel key={c.id} className={c.ended ? "opacity-70" : ""}>
                <PanelHeader
                  title={<span className="inline-flex items-center gap-2"><span className="font-medium">{c.name ?? "New visitor"}</span><ChannelBadge channel={c.channel} />{c.ended ? <Badge tone="outline">Ended</Badge> : <Badge tone="moss">Live</Badge>}</span>}
                  description={`Updated ${relative(new Date(c.updated).toISOString())}`}
                  action={<div className="flex gap-3 text-sm"><Link to={`/console/conversations/${c.id}`} className="link">Conversation</Link><Link to={`/console/leads/${c.lead_id}`} className="link">Lead</Link></div>}
                />
                <ol className="max-h-96 space-y-3 overflow-y-auto px-4 py-4" aria-live="polite">
                  {c.turns.length === 0 ? <li className="text-sm text-muted">Started. Waiting for the first message.</li> : c.turns.map((t, i) => <li key={`${t.at}-${i}`}><TurnBubble turn={t} /></li>)}
                </ol>
              </Panel>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
