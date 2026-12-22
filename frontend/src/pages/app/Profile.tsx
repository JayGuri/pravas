import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, Phone } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { Country, Profile as ProfileT, ProfileResponse } from "@/lib/types";
import { COUNTRIES } from "@/lib/countries";
import { normalizePhone, validateProfile, type Errors } from "@/lib/validation";
import { useAuth, useAuthOptions } from "@/lib/auth";
import { Badge, Button, ErrorState, Field, FormError, Input, PageHeader, Panel, PanelHeader, Select, Skeleton } from "@/components/ui";
import { ProvenanceBadge } from "@/components/domain";
import { useToast } from "@/components/Toast";
import { AccountSecurity } from "@/components/AccountSecurity";

type Form = {
  name: string; email: string; location: string;
  education_level: string; field: string; institution: string; gpa_percent: string;
  target_countries: Country[]; course_interest: string; intake: string;
  test_type: string; test_score: string; test_stage: string;
  budget_lakh: string; scholarship_interest: string; work_experience_years: string;
};

const s = (v: unknown) => (v === null || v === undefined ? "" : String(v));

function toForm(p: ProfileT): Form {
  return {
    name: s(p.name), email: s(p.email), location: s(p.location),
    education_level: s(p.education_level), field: s(p.field), institution: s(p.institution), gpa_percent: s(p.gpa_percent),
    target_countries: p.target_countries ?? [], course_interest: s(p.course_interest), intake: s(p.intake),
    test_type: s(p.test_type), test_score: s(p.test_score), test_stage: s(p.test_stage),
    budget_lakh: s(p.budget_lakh), scholarship_interest: p.scholarship_interest === null ? "" : p.scholarship_interest ? "yes" : "no",
    work_experience_years: s(p.work_experience_years),
  };
}

/** Only send fields that changed, with empty strings cleared to null. */
function diff(f: Form, p: ProfileT): Partial<ProfileT> {
  const out: Record<string, unknown> = {};
  const txt = (k: keyof Form & keyof ProfileT) => { const v = (f[k] as string).trim() || null; if (v !== (p[k] ?? null)) out[k] = v; };
  const num = (k: keyof Form & keyof ProfileT) => { const raw = (f[k] as string).trim(); const v = raw === "" ? null : Number(raw); if (v !== (p[k] ?? null)) out[k] = v; };
  (["name", "email", "location", "education_level", "field", "institution", "course_interest", "intake", "test_type", "test_stage"] as const).forEach(txt);
  (["gpa_percent", "test_score", "budget_lakh", "work_experience_years"] as const).forEach(num);
  const sch = f.scholarship_interest === "" ? null : f.scholarship_interest === "yes";
  if (sch !== p.scholarship_interest) out.scholarship_interest = sch;
  if ([...f.target_countries].sort().join() !== [...(p.target_countries ?? [])].sort().join()) out.target_countries = f.target_countries;
  return out as Partial<ProfileT>;
}

function PhoneVerify() {
  const { user, setUser } = useAuth();
  const toast = useToast();
  const [phone, setPhone] = useState(user?.phone ?? user?.pending_phone ?? "");
  const [code, setCode] = useState("");
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [devCode, setDevCode] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const start = useMutation({
    mutationFn: (p: string) => api.auth.phoneStart(p),
    onSuccess: (r, p) => { setSentTo(p); setDevCode(r.dev_code ?? null); setError(null); },
    onError: (e) => setError(e instanceof ApiError ? (e.fields?.phone ?? e.message) : "Couldn't send the code."),
  });
  const verify = useMutation({
    mutationFn: () => api.auth.phoneVerify(sentTo!, code.trim()),
    onSuccess: (u) => { setUser(u); setSentTo(null); setCode(""); toast("Phone number verified", "success"); },
    onError: (e) => setError(e instanceof ApiError ? (e.fields?.code ?? e.message) : "That code didn't work."),
  });

  if (user?.phone_verified) {
    return (
      <p className="flex items-center gap-2 px-5 py-5 text-sm">
        <BadgeCheck className="size-4 text-moss" aria-hidden /> <span className="num">{user.phone}</span> is verified.
      </p>
    );
  }
  return (
    <div className="space-y-4 px-5 py-5">
      {!sentTo ? (
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); const p = normalizePhone(phone); if (!p) { setError("Enter a 10-digit Indian mobile or a number with country code."); return; } start.mutate(p); }}>
          <Field label="Mobile number" error={error ?? undefined} className="min-w-56 flex-1">
            {(a) => <Input {...a} type="tel" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="98765 43210" />}
          </Field>
          <Button type="submit" variant="secondary" loading={start.isPending}><Phone className="size-4" aria-hidden /> Send code</Button>
        </form>
      ) : (
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); verify.mutate(); }}>
          <p className="text-sm text-muted">We sent a 6-digit code to <span className="num text-ink">{sentTo}</span>.</p>
          {devCode && (
            <p className="rounded-md border border-brass/30 bg-amber-soft px-3 py-2 text-[13px]">
              SMS isn't configured on this server, so here is the code: <span className="num font-semibold">{devCode}</span>
            </p>
          )}
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Verification code" error={error ?? undefined} className="w-44">
              {(a) => <Input {...a} inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />}
            </Field>
            <Button type="submit" loading={verify.isPending} disabled={code.length < 4}>Verify</Button>
            <Button variant="ghost" onClick={() => { setSentTo(null); setError(null); }}>Change number</Button>
          </div>
        </form>
      )}
    </div>
  );
}

function ProfileForm({ data }: { data: ProfileResponse }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [form, setForm] = useState<Form>(() => toForm(data.profile));
  const [errors, setErrors] = useState<Errors>({});
  const meta = data.profile.field_meta ?? {};
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => ({ ...f, [k]: v }));
  const save = useMutation({
    mutationFn: (b: Partial<ProfileT>) => api.me.updateProfile(b),
    onSuccess: (r) => {
      qc.setQueryData(["my-profile"], r);
      qc.invalidateQueries({ queryKey: ["recommendations"] });
      setForm(toForm(r.profile));
      toast("Profile saved", "success");
    },
    onError: (e) => { if (e instanceof ApiError && e.fields) setErrors(e.fields); },
  });
  const changes = diff(form, data.profile);
  const dirty = Object.keys(changes).length > 0;

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    const errs = validateProfile(form);
    setErrors(errs);
    if (Object.keys(errs).length) {
      document.getElementById("profile-form")?.querySelector<HTMLElement>("[aria-invalid=true]")?.focus();
      return;
    }
    save.mutate(changes);
  };

  const prov = (k: string) => meta[k] ? <ProvenanceBadge meta={meta[k]} /> : null;
  const row = "grid gap-4 sm:grid-cols-2";

  return (
    <form id="profile-form" onSubmit={onSubmit} noValidate className="space-y-6">
      <Panel>
        <PanelHeader title="About you" />
        <div className={`${row} px-5 py-5`}>
          <Field label="Full name" error={errors.name}>{(a) => <div className="space-y-1"><Input {...a} autoComplete="name" value={form.name} onChange={(e) => set("name", e.target.value)} />{prov("name")}</div>}</Field>
          <Field label="Email" error={errors.email}>{(a) => <div className="space-y-1"><Input {...a} type="email" autoComplete="email" value={form.email} onChange={(e) => set("email", e.target.value)} />{prov("email")}</div>}</Field>
          <Field label="City you live in" optional error={errors.location}>{(a) => <div className="space-y-1"><Input {...a} autoComplete="address-level2" value={form.location} onChange={(e) => set("location", e.target.value)} placeholder="Pune" />{prov("location")}</div>}</Field>
        </div>
      </Panel>

      <Panel>
        <PanelHeader title="Your studies so far" />
        <div className={`${row} px-5 py-5`}>
          <Field label="Subject you studied" error={errors.field}>{(a) => <div className="space-y-1"><Input {...a} value={form.field} onChange={(e) => set("field", e.target.value)} placeholder="Computer engineering" />{prov("field")}</div>}</Field>
          <Field label="College or school" optional error={errors.institution}>{(a) => <div className="space-y-1"><Input {...a} value={form.institution} onChange={(e) => set("institution", e.target.value)} />{prov("institution")}</div>}</Field>
          <Field label="Marks (percentage)" hint="Convert a CGPA by multiplying by 9.5." error={errors.gpa_percent}>{(a) => <div className="space-y-1"><Input {...a} inputMode="decimal" value={form.gpa_percent} onChange={(e) => set("gpa_percent", e.target.value)} placeholder="72" />{prov("gpa_percent")}</div>}</Field>
          <Field label="Work experience (years)" optional error={errors.work_experience_years}>{(a) => <div className="space-y-1"><Input {...a} inputMode="decimal" value={form.work_experience_years} onChange={(e) => set("work_experience_years", e.target.value)} />{prov("work_experience_years")}</div>}</Field>
        </div>
      </Panel>

      <Panel>
        <PanelHeader title="What you want to study" />
        <div className={`${row} px-5 py-5`}>
          <Field label="Level of study" error={errors.education_level}>{(a) => (
            <div className="space-y-1">
              <Select {...a} value={form.education_level} onChange={(e) => set("education_level", e.target.value)}>
                <option value="">Not decided</option>
                <option value="Undergraduate">Bachelor's degree</option>
                <option value="Postgraduate">Master's degree</option>
              </Select>{prov("education_level")}
            </div>
          )}</Field>
          <Field label="Course" error={errors.course_interest}>{(a) => <div className="space-y-1"><Input {...a} value={form.course_interest} onChange={(e) => set("course_interest", e.target.value)} placeholder="MSc Data Science" />{prov("course_interest")}</div>}</Field>
          <fieldset className="sm:col-span-2">
            <legend className="mb-1.5 text-[13px] font-medium">Countries</legend>
            <div className="flex flex-wrap gap-2">
              {COUNTRIES.map((c) => {
                const on = form.target_countries.includes(c.value);
                return (
                  <label key={c.value} className={`flex cursor-pointer items-center gap-2 rounded-[var(--radius-control)] border px-3 py-2 text-sm transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-brass ${on ? "border-ink bg-ink text-paper" : "border-line-strong bg-card hover:border-ink/40"}`}>
                    <input type="checkbox" className="sr-only" checked={on} onChange={() => set("target_countries", on ? form.target_countries.filter((x) => x !== c.value) : [...form.target_countries, c.value])} />
                    {c.label}
                  </label>
                );
              })}
            </div>
            <div className="mt-1">{prov("target_countries")}</div>
          </fieldset>
          <Field label="Intake" optional hint="For example, September 2027." error={errors.intake}>{(a) => <div className="space-y-1"><Input {...a} value={form.intake} onChange={(e) => set("intake", e.target.value)} />{prov("intake")}</div>}</Field>
          <Field label="Total budget (₹ lakh)" hint="Tuition plus living, for the whole course." error={errors.budget_lakh}>{(a) => <div className="space-y-1"><Input {...a} inputMode="decimal" value={form.budget_lakh} onChange={(e) => set("budget_lakh", e.target.value)} placeholder="35" />{prov("budget_lakh")}</div>}</Field>
          <Field label="Interested in scholarships?" optional error={errors.scholarship_interest}>{(a) => (
            <div className="space-y-1">
              <Select {...a} value={form.scholarship_interest} onChange={(e) => set("scholarship_interest", e.target.value)}>
                <option value="">Not sure</option><option value="yes">Yes</option><option value="no">No</option>
              </Select>{prov("scholarship_interest")}
            </div>
          )}</Field>
        </div>
      </Panel>

      <Panel>
        <PanelHeader title="English test" />
        <div className="grid gap-4 px-5 py-5 sm:grid-cols-3">
          <Field label="Test" error={errors.test_type}>{(a) => (
            <div className="space-y-1">
              <Select {...a} value={form.test_type} onChange={(e) => set("test_type", e.target.value)}>
                <option value="">None yet</option><option>IELTS</option><option>PTE</option><option>TOEFL</option>
              </Select>{prov("test_type")}
            </div>
          )}</Field>
          <Field label="Stage" optional error={errors.test_stage}>{(a) => (
            <div className="space-y-1">
              <Select {...a} value={form.test_stage} onChange={(e) => set("test_stage", e.target.value)}>
                <option value="">Not set</option><option value="not_started">Not started</option><option value="preparing">Preparing</option><option value="completed">Taken</option>
              </Select>{prov("test_stage")}
            </div>
          )}</Field>
          <Field label="Score" optional error={errors.test_score}>{(a) => <div className="space-y-1"><Input {...a} inputMode="decimal" value={form.test_score} onChange={(e) => set("test_score", e.target.value)} placeholder={form.test_type === "PTE" ? "65" : form.test_type === "TOEFL" ? "95" : "6.5"} />{prov("test_score")}</div>}</Field>
        </div>
      </Panel>

      {save.error && !(save.error instanceof ApiError && save.error.fields) && <FormError error={save.error} />}
      <div className="sticky bottom-0 -mx-1 flex items-center gap-3 border-t border-line bg-paper/95 px-1 py-3 backdrop-blur">
        <Button type="submit" loading={save.isPending} disabled={!dirty}>Save changes</Button>
        {dirty ? <span className="text-[13px] text-muted">{Object.keys(changes).length} unsaved change{Object.keys(changes).length === 1 ? "" : "s"}</span> : <span className="text-[13px] text-faint">All changes saved</span>}
        {dirty && <Button variant="ghost" onClick={() => { setForm(toForm(data.profile)); setErrors({}); }}>Discard</Button>}
      </div>
    </form>
  );
}

export default function Profile() {
  const { calls } = useAuthOptions();
  const q = useQuery({ queryKey: ["my-profile"], queryFn: api.me.profile });
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Your profile"
        description="Priya fills this in as you talk. Anything you edit here is marked as confirmed by you."
        actions={q.data && <Badge tone="outline">{q.data.completeness.percent}% complete</Badge>}
      />
      <div className="space-y-6">
        {q.isPending ? <Skeleton className="h-96" /> : q.error ? <Panel><ErrorState error={q.error} onRetry={() => q.refetch()} /></Panel> : <ProfileForm key={q.dataUpdatedAt} data={q.data} />}
        {calls && (
          <Panel>
            <PanelHeader title="Phone verification" description="Counsellors call verified numbers first." />
            <PhoneVerify />
          </Panel>
        )}
        <AccountSecurity allowDelete />
      </div>
    </div>
  );
}
