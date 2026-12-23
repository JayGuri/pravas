import type {
  Analytics, AuthOptions, Appointment, ChatReply, CityCost, Conversation, ConversationSummary, Estimate, Fx, GuestAnswer,
  KbEntry, KbGap, KbSearchResult, Language, Lead, LeadSummary, OutboundMessage, Overview, Paged,
  Profile, ProfileResponse, Recommendations, Scholarship, Slot, University, User,
} from "./types";

/** Error carrying the backend envelope `{error:{code,message,fields}}`. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: Record<string, string>;

  constructor(status: number, code: string, message: string, fields: Record<string, string> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

type Query = Record<string, string | number | boolean | null | undefined>;

function withQuery(path: string, query?: Query): string {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null && v !== "") params.set(k, String(v));
  }
  const qs = params.toString();
  return qs ? `${path}?${qs}` : path;
}

/** Normalise FastAPI's default 422 shape (`detail: [{loc, msg}]`) as well as our envelope. */
async function toApiError(res: Response): Promise<ApiError> {
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    /* non-JSON error body */
  }
  const env = (body as { error?: { code?: string; message?: string; fields?: Record<string, string> } })?.error;
  if (env) return new ApiError(res.status, env.code ?? "error", env.message ?? res.statusText, env.fields ?? {});

  const detail = (body as { detail?: unknown })?.detail;
  if (Array.isArray(detail)) {
    const fields: Record<string, string> = {};
    for (const d of detail as { loc?: (string | number)[]; msg?: string }[]) {
      const key = d.loc?.[d.loc.length - 1];
      if (key !== undefined && d.msg) fields[String(key)] = d.msg;
    }
    return new ApiError(res.status, "validation_error", "Some fields need attention.", fields);
  }
  if (typeof detail === "string") return new ApiError(res.status, "error", detail);
  const fallback = res.status >= 500 ? "The server hit a problem. Try again in a moment." : res.statusText || "Request failed";
  return new ApiError(res.status, res.status === 0 ? "network" : "error", fallback);
}

export async function request<T>(method: string, path: string, body?: unknown, query?: Query): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${withQuery(path, query)}`, {
      method,
      credentials: "include",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "network", "Can't reach the server. Check your connection and try again.");
  }
  if (!res.ok) throw await toApiError(res);
  if (res.status === 204) return undefined as T;
  const type = res.headers.get("content-type") ?? "";
  return (type.includes("application/json") ? res.json() : res.text()) as Promise<T>;
}

const get = <T>(p: string, q?: Query) => request<T>("GET", p, undefined, q);
const post = <T>(p: string, b?: unknown) => request<T>("POST", p, b ?? {});
const patch = <T>(p: string, b: unknown) => request<T>("PATCH", p, b);
const del = (p: string) => request<void>("DELETE", p);

export const api = {
  auth: {
    session: () => get<{ user: User | null }>("/auth/session").then((r) => r.user),
    login: (email: string, password: string) => post<{ user: User }>("/auth/login", { email, password }).then((r) => r.user),
    signup: (b: { name: string; email: string; password: string; phone?: string }) =>
      post<{ user: User }>("/auth/signup", b).then((r) => r.user),
    logout: () => post<void>("/auth/logout"),
    phoneStart: (phone: string) => post<{ sent: boolean; channel: "sms" | "dev"; dev_code?: string }>("/auth/phone/start", { phone }),
    phoneVerify: (phone: string, code: string) => post<{ user: User }>("/auth/phone/verify", { phone, code }).then((r) => r.user),
    options: () => get<AuthOptions>("/auth/options"),
    /** Full-page navigation target: the backend redirects to Google and back. */
    googleStartUrl: (next?: string) => `/api/auth/google/start${next ? `?next=${encodeURIComponent(next)}` : ""}`,
    forgotPassword: (email: string) => post<{ sent: boolean; dev_link?: string }>("/auth/password/forgot", { email }),
    resetPassword: (token: string, password: string) =>
      post<{ user: User }>("/auth/password/reset", { token, password }).then((r) => r.user),
    changePassword: (b: { current_password?: string; new_password: string }) =>
      post<{ user: User }>("/auth/password/change", b).then((r) => r.user),
    deleteAccount: (password?: string) => post<void>("/auth/delete-account", { password }),
    demo: (role: "student" | "counsellor") => post<{ user: User }>("/auth/demo", { role }).then((r) => r.user),
  },
  me: {
    profile: () => get<ProfileResponse>("/me/profile"),
    updateProfile: (b: Partial<Profile>) => patch<ProfileResponse>("/me/profile", b),
    recommendations: () => get<Recommendations>("/me/recommendations"),
    conversations: () => get<{ items: ConversationSummary[] }>("/me/conversations").then((r) => r.items),
    conversation: (id: string) => get<Conversation>(`/me/conversations/${id}`),
  },
  chat: {
    start: (language: Language) => post<Conversation>("/chat/conversations", { language }),
    send: (id: string, text: string) => post<ChatReply>(`/chat/conversations/${id}/messages`, { text }),
    end: (id: string) => post<Conversation>(`/chat/conversations/${id}/end`),
  },
  appointments: {
    slots: (date: string) => get<{ date: string; timezone: string; counsellors: number; slots: Slot[] }>("/appointments/slots", { date }),
    book: (b: { starts_at: string; mode: "video" | "phone"; topic: string }) => post<Appointment>("/appointments", b),
    list: () => get<{ items: Appointment[] }>("/appointments").then((r) => r.items),
    cancel: (id: string) => post<Appointment>(`/appointments/${id}/cancel`),
    icsUrl: (id: string) => `/api/appointments/${id}/ics`,
  },
  catalog: {
    universities: (q?: { country?: string; q?: string; subject?: string }) =>
      get<{ items: University[] }>("/catalog/universities", q).then((r) => r.items),
    university: (id: string) => get<University>(`/catalog/universities/${id}`),
    scholarships: (q?: { country?: string; level?: string }) =>
      get<{ items: Scholarship[] }>("/catalog/scholarships", q).then((r) => r.items),
    cities: () => get<{ items: CityCost[] }>("/catalog/cities").then((r) => r.items),
    fx: () => get<Fx>("/catalog/fx"),
    ask: (question: string) => post<GuestAnswer>("/catalog/ask", { question }),
    estimate: (b: { university_id: string; course_name?: string; tier: "min" | "realistic" | "comfortable" }) =>
      post<Estimate>("/catalog/estimate", b),
  },
  console: {
    overview: () => get<Overview>("/console/overview"),
    liveTicket: () => get<{ ticket: string }>("/console/live/ticket").then((r) => r.ticket),
    setDemoMode: (enabled: boolean) => request<{ demo_mode: boolean }>("PUT", "/console/site/demo-mode", { enabled }),
    leads: (q: Query) => get<Paged<LeadSummary>>("/console/leads", q),
    lead: (id: string) =>
      get<{ lead: Lead; conversations: ConversationSummary[]; appointments: Appointment[]; messages: OutboundMessage[] }>(`/console/leads/${id}`),
    updateLead: (id: string, b: Record<string, unknown>) => patch<Lead>(`/console/leads/${id}`, b),
    addNote: (id: string, text: string) => post<Lead>(`/console/leads/${id}/notes`, { text }),
    conversations: (q: Query) => get<Paged<ConversationSummary>>("/console/conversations", q),
    conversation: (id: string) => get<Conversation>(`/console/conversations/${id}`),
    regenerateBrief: (id: string) => post<Conversation>(`/console/conversations/${id}/brief`),
    gaps: (status: string) => get<{ items: KbGap[] }>("/console/kb/gaps", { status }).then((r) => r.items),
    answerGap: (id: string, answer: string, title?: string) => post<KbGap>(`/console/kb/gaps/${id}/answer`, { answer, title }),
    dismissGap: (id: string) => post<KbGap>(`/console/kb/gaps/${id}/dismiss`),
    entries: () => get<{ items: KbEntry[] }>("/console/kb/entries").then((r) => r.items),
    createEntry: (b: { title: string; text: string; tags: string[] }) => post<KbEntry>("/console/kb/entries", b),
    deleteEntry: (id: string) => del(`/console/kb/entries/${id}`),
    search: (q: string) => get<{ intent: string; results: KbSearchResult[] }>("/console/kb/search", { q }),
    analytics: (days: number) => get<Analytics>("/console/analytics", { days }),
    messages: (page: number) => get<Paged<OutboundMessage>>("/console/messages", { page }),
    team: () => get<{ items: User[] }>("/console/team").then((r) => r.items),
    createMember: (b: { name: string; email: string; password: string; role: "counsellor" | "admin" }) =>
      post<User>("/console/team", b),
  },
};

/**
 * WebSocket URL for a backend path. Same origin by default (Vite proxy, or one container serving both);
 * set VITE_LIVE_ORIGIN (e.g. wss://api.example.com) when the app is hosted apart from the API, since
 * static hosts like Vercel can't proxy WebSockets. A ticket authenticates the socket across origins.
 */
export function wsUrl(path: string, ticket?: string): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const origin = (import.meta.env.VITE_LIVE_ORIGIN as string | undefined)?.replace(/\/$/, "") || `${proto}//${window.location.host}`;
  return `${origin}/api${path}${ticket ? `?ticket=${encodeURIComponent(ticket)}` : ""}`;
}
