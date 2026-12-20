import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api, ApiError } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import { validateLogin, type Errors } from "@/lib/validation";
import { Button, Field, FormError, Input } from "@/components/ui";
import { AuthCard } from "./AuthCard";

export default function Login() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from;
  const [form, setForm] = useState({ email: "", password: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={from ?? homeFor(user)} replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const v = validateLogin(form);
    setErrors(v);
    setFormError(null);
    if (Object.keys(v).length) return;
    setBusy(true);
    try {
      const u = await api.auth.login(form.email.trim(), form.password);
      setUser(u);
      const allowed = from && (u.role === "student" ? from.startsWith("/app") : from.startsWith("/console"));
      navigate(allowed ? from : homeFor(u), { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) setFormError(new Error("That email and password don't match an account."));
      else setFormError(err);
      if (err instanceof ApiError) setErrors(err.fields);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthCard
      title="Sign in"
      subtitle={<>New here? <Link to="/signup" className="link">Create an account</Link></>}
      aside={
        <>
          <p className="font-display text-2xl leading-snug">Pick up where you left off.</p>
          <p className="mt-3 text-paper/70">Your profile, shortlist and conversations with Priya are saved to your account. Counsellors sign in here too.</p>
        </>
      }
    >
      <form onSubmit={submit} noValidate className="space-y-5">
        <FormError error={formError} />
        <Field label="Email" error={errors.email}>
          {(p) => <Input {...p} type="email" autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />}
        </Field>
        <Field label="Password" error={errors.password}>
          {(p) => <Input {...p} type="password" autoComplete="current-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />}
        </Field>
        <Button type="submit" size="lg" className="w-full" loading={busy}>Sign in</Button>
      </form>
    </AuthCard>
  );
}
