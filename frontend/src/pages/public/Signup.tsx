import { useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";
import { Check } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { homeFor, useAuth, useAuthOptions } from "@/lib/auth";
import { normalizePhone, validateSignup, type Errors } from "@/lib/validation";
import { Button, Field, FormError, Input } from "@/components/ui";
import { AuthCard, GoogleButton, OrDivider } from "./AuthCard";

const PERKS = [
  "A shortlist sorted into reach, match and safe for your marks",
  "First-year costs in rupees at today's exchange rate",
  "Scholarships you're actually eligible for",
  "A counsellor session when you're ready to decide",
];

export default function Signup() {
  const { user, setUser } = useAuth();
  const options = useAuthOptions();
  const [form, setForm] = useState({ name: "", email: "", password: "", phone: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  // Straight into the conversation: this also catches the render right after signing up.
  if (user) return <Navigate to={user.role === "student" ? "/app/chat" : homeFor(user)} replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const v = validateSignup(form);
    setErrors(v);
    setFormError(null);
    if (Object.keys(v).length) return;
    setBusy(true);
    try {
      const phone = form.phone.trim() ? normalizePhone(form.phone) ?? undefined : undefined;
      const u = await api.auth.signup({ name: form.name.trim(), email: form.email.trim(), password: form.password, phone });
      setUser(u);
    } catch (err) {
      if (err instanceof ApiError && err.code === "email_taken") setErrors({ email: "An account with this email already exists. Sign in instead." });
      else {
        setFormError(err);
        if (err instanceof ApiError) setErrors(err.fields);
      }
    } finally {
      setBusy(false);
    }
  };

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  return (
    <AuthCard
      title="Create your account"
      subtitle={<>Already have one? <Link to="/login" className="link">Sign in</Link></>}
      aside={
        <>
          <p className="font-display text-2xl leading-snug">What you get</p>
          <ul className="mt-5 space-y-3.5 text-paper/80">
            {PERKS.map((p) => (
              <li key={p} className="flex gap-3">
                <Check className="mt-0.5 size-4 shrink-0 text-brass-light" aria-hidden />
                {p}
              </li>
            ))}
          </ul>
          <p className="mt-6 text-sm text-paper/55">Free, and you can delete your account and everything in it at any time.</p>
        </>
      }
    >
      {options.demo && (
        <p className="mb-6 rounded-[10px] border border-brass/30 bg-amber-soft/60 p-3 text-sm text-ink">
          This is a public demo. Anyone using the demo counsellor account can see what you enter, so please don't use real personal details.
        </p>
      )}
      {options.google && (
        <>
          <GoogleButton label="Sign up with Google" next="/app/chat" />
          <OrDivider />
        </>
      )}
      <form onSubmit={submit} noValidate className="space-y-5">
        <FormError error={formError} />
        <Field label="Full name" error={errors.name}>
          {(p) => <Input {...p} autoComplete="name" value={form.name} onChange={set("name")} />}
        </Field>
        <Field label="Email" error={errors.email}>
          {(p) => <Input {...p} type="email" autoComplete="email" value={form.email} onChange={set("email")} />}
        </Field>
        <Field label="Password" error={errors.password} hint="At least 8 characters.">
          {(p) => <Input {...p} type="password" autoComplete="new-password" value={form.password} onChange={set("password")} />}
        </Field>
        {options.calls && (
          <Field label="Mobile number" optional error={errors.phone} hint="Lets you link phone calls with Priya to this account after you verify it.">
            {(p) => <Input {...p} type="tel" inputMode="tel" autoComplete="tel" placeholder="98765 43210" value={form.phone} onChange={set("phone")} />}
          </Field>
        )}
        <Button type="submit" size="lg" className="w-full" loading={busy}>Create account</Button>
        <p className="text-center text-[12.5px] text-faint">
          By creating an account you agree to the <Link to="/terms" className="link">terms</Link> and the <Link to="/privacy" className="link">privacy policy</Link>.
        </p>
      </form>
    </AuthCard>
  );
}
