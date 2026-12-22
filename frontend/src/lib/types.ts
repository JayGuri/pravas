// Mirrors the API contract in ARCHITECTURE.md. Keep in sync with backend/app/schemas.py.

export type Role = "student" | "counsellor" | "admin";
export type Language = "en-IN" | "hi-IN" | "mr-IN";
export type Classification = "Hot" | "Warm" | "Cold";
export type LeadStatus = "new" | "contacted" | "qualified" | "applying" | "enrolled" | "lost";
export type Country = "UK" | "Ireland" | "UAE";
export type Confidence = "confirmed" | "inferred" | "parent_reported";
export type FieldSource = "phone" | "web_chat" | "self" | "counsellor";

export interface User {
  id: string;
  name: string;
  email: string;
  role: Role;
  phone: string | null;
  phone_verified: boolean;
  pending_phone?: string | null;
  has_password?: boolean;
  google_linked?: boolean;
  created_at: string;
}

/** Sign-in features the server offers (GET /auth/options). */
export interface AuthOptions {
  google: boolean;
  password_reset: boolean;
  demo: boolean;
  /** The phone line is connected, so calls and number verification can be offered. */
  calls: boolean;
}

export interface FieldMeta {
  source: FieldSource;
  confidence: Confidence;
  updated_at: string;
}

export interface Profile {
  name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  /** Target level of study: "Undergraduate" = wants a bachelor's, "Postgraduate" = wants a master's. */
  education_level: "Undergraduate" | "Postgraduate" | null;
  field: string | null;
  institution: string | null;
  gpa_percent: number | null;
  target_countries: Country[];
  course_interest: string | null;
  intake: string | null;
  test_type: "IELTS" | "PTE" | "TOEFL" | null;
  test_score: number | null;
  test_stage: "not_started" | "preparing" | "completed" | null;
  budget_lakh: number | null;
  scholarship_interest: boolean | null;
  work_experience_years: number | null;
  field_meta: Record<string, FieldMeta>;
}

export interface Score {
  total: number;
  intent: number;
  financial: number;
  timeline: number;
  classification: Classification;
  reasons: string[];
}

export interface Completeness {
  percent: number;
  missing: { field: string; label: string }[];
}

export interface ProfileResponse {
  profile: Profile;
  completeness: Completeness;
  score: Score;
}

export interface PersonRef {
  id: string;
  name: string;
}

export interface Note {
  id: string;
  text: string;
  author: PersonRef;
  at: string;
}

export interface Lead extends Profile {
  id: string;
  user_id: string | null;
  status: LeadStatus;
  assigned_to: PersonRef | null;
  persona: string | null;
  flags: { callback_requested?: boolean; competitor_mentioned?: boolean; ielts_upsell?: boolean };
  score: Score;
  notes: Note[];
  created_at: string;
  last_contact_at: string | null;
}

export interface LeadSummary {
  id: string;
  name: string | null;
  phone: string | null;
  email: string | null;
  location: string | null;
  course_interest: string | null;
  target_countries: Country[];
  score: Score;
  status: LeadStatus;
  persona: string | null;
  assigned_to: PersonRef | null;
  last_contact_at: string | null;
  completeness: number;
}

export interface SourceRef {
  id: string;
  title: string;
}

export interface Turn {
  role: "user" | "assistant";
  text: string;
  at: string;
  intent?: string | null;
  sources?: SourceRef[];
  grounded?: boolean;
}

export interface Brief {
  headline?: string;
  summary: string;
  persona?: string | null;
  sentiment?: string | null;
  key_facts: { label: string; value: string; confidence?: Confidence | string }[];
  objections?: string[];
  recommended_actions?: string[];
  shortlist: string[];
  open_questions: string[];
  generated_by: "llm" | "rules";
  generated_at: string;
}

export interface Conversation {
  id: string;
  lead_id: string;
  channel: "phone" | "web";
  language: Language;
  status: "active" | "completed";
  started_at: string;
  ended_at: string | null;
  turns: Turn[];
  brief: Brief | null;
  lead?: LeadSummary;
}

export interface ConversationSummary {
  id: string;
  lead_id: string;
  lead_name: string | null;
  channel: "phone" | "web";
  language: Language;
  status: "active" | "completed";
  started_at: string;
  ended_at: string | null;
  turn_count: number;
  last_message: string | null;
}

export interface ChatReply {
  turn: Turn;
  user_turn: Turn;
  profile: Profile;
  score: Score;
  updated_fields: string[];
}

export interface Course {
  name: string;
  level: string;
  fee: number | null;
  currency: string;
  duration: string | null;
  ielts_min: number | null;
  min_percentage: number | null;
  intake: string | null;
}

export interface University {
  id: string;
  name: string;
  short_name: string | null;
  country: Country;
  city: string;
  type: string | null;
  qs_rank: number | null;
  website: string | null;
  subject_strengths: string[];
  notable: string | null;
  intakes: string[];
  deposit_gbp: number | null;
  courses?: Course[];
  /** On list results only. */
  course_count?: number;
  fee_from?: number | null;
  ielts_from?: number | null;
  percent_from?: number | null;
}

export interface Estimate {
  currency: string;
  tuition: number;
  living: number;
  visa_and_health: number;
  total: number;
  total_inr: number;
  fx_rate: number;
  months_living: number;
  breakdown_note: string;
}

export interface UniversityMatch extends University {
  fit: "reach" | "match" | "safe";
  fit_score: number;
  reasons: string[];
  course: Course | null;
  estimate: Estimate;
  over_budget_lakh: number | null;
}

export interface Scholarship {
  id: string;
  name: string;
  country: Country;
  provider: string | null;
  funding_level: "full" | "partial";
  amount_summary: string | null;
  covers: string[];
  level_of_study: string[];
  eligibility_summary: string | null;
  deadline_note: string | null;
  url: string | null;
}

export interface ScholarshipMatch extends Scholarship {
  match_score: number;
  reasons: string[];
}

export interface CityCost {
  id: string;
  city: string;
  country: string;
  currency: string;
  monthly: { min: number; realistic: number; comfortable: number };
  breakdown: Record<string, string | number>;
}

export interface Fx {
  rates: { GBP: number; EUR: number; AED: number };
  fetched_at: string | null;
  source: string;
  stale: boolean;
}

export interface NextStep {
  id: string;
  title: string;
  detail: string;
  priority: "high" | "medium" | "low";
  action?: { label: string; href: string };
}

export interface Recommendations {
  universities: UniversityMatch[];
  scholarships: ScholarshipMatch[];
  costs: CityCost[];
  next_steps: NextStep[];
  fx: Fx;
}

export interface Slot {
  starts_at: string;
  available: boolean;
}

export interface Appointment {
  id: string;
  starts_at: string;
  duration_min: number;
  mode: "video" | "phone";
  topic: string;
  status: "booked" | "cancelled" | "completed";
  counsellor: PersonRef | null;
  student: PersonRef | null;
  lead_id?: string | null;
  meeting_link: string | null;
}

export interface KbGap {
  id: string;
  question: string;
  occurrences: number;
  status: "open" | "answered" | "dismissed";
  answer: string | null;
  created_at: string;
  last_seen_at: string;
  lead_id: string | null;
  conversation_id: string | null;
}

export interface KbEntry {
  id: string;
  title: string;
  text: string;
  tags: string[];
  created_at: string;
  created_by?: PersonRef | null;
}

export interface KbSearchResult {
  id: string;
  title: string;
  source_type: string;
  score: number;
  text: string;
}

export interface OutboundMessage {
  id: string;
  lead_id: string;
  lead_name: string | null;
  channel: "whatsapp";
  kind: string;
  body: string;
  status: "sent" | "failed" | "skipped";
  error: string | null;
  created_at: string;
}

export interface Paged<T> {
  items: T[];
  total: number;
  page: number;
  pages: number;
}

export interface Overview {
  leads: { total: number; hot: number; warm: number; cold: number; new_this_week: number };
  conversations: { today: number; active: number; avg_turns: number };
  appointments: { upcoming: number };
  kb_gaps: { open: number };
  recent_hot: LeadSummary[];
}

export interface Analytics {
  daily: { date: string; conversations: number; leads: number }[];
  classification: { hot: number; warm: number; cold: number };
  funnel: { stage: string; count: number }[];
  intents: { intent: string; count: number }[];
  countries: { country: string; count: number }[];
  channels: { phone: number; web: number };
  gap_rate: number;
  avg_score: number;
}

export interface LiveEvent {
  type: "conversation.started" | "conversation.turn" | "conversation.ended";
  conversation_id: string;
  lead_id: string;
  channel: "phone" | "web";
  lead_name?: string | null;
  turn?: Turn;
}

/** One answer for a visitor without an account; the server keeps nothing. */
export interface GuestAnswer {
  answer: string;
  grounded: boolean | null;
  sources: { id: string; title: string }[];
  profile: Partial<Profile>;
  budget_check: string | null;
}
