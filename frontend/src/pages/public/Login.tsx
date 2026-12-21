import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { api, ApiError } from "@/lib/api";
import { homeFor, useAuth, useAuthOptions } from "@/lib/auth";
import { validateLogin, type Errors } from "@/lib/validation";
import { Button, Field, FormError, Input } from "@/components/ui";
import { AuthCard, DemoSignIn, GoogleButton, OrDivider } from "./AuthCard";

const OAUTH_ERRORS: Record<string, string> = {
  google_cancelled: "Google sign-in was cancelled. You can try again or use your email.",
  google_failed: "Google sign-in didn't complete. Please try again.",
  google_unverified: "Your Google account's email address isn't verified, so we can't use it to sign you in.",
  google_unavailable: "Google sign-in isn't available on this site right now. Use your email instead.",
  account_disabled: "This account has been deactivated. Contact an administrator if you think that's a mistake.",
};

export default function Login() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from;
  const options = useAuthOptions();
  const [params] = useSearchParams();
  const oauthError = OAUTH_ERRORS[params.get("error") ?? ""];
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
      {options.demo && <DemoSignIn />}
      {oauthError && <div className="mb-5"><FormError error={new Error(oauthError)} /></div>}
      {options.google && (
        <>
          <GoogleButton label="Continue with Google" next={from} />
          <OrDivider />
        </>
      )}
      <form onSubmit={submit} noValidate className="space-y-5">
        <FormError error={formError} />
        <Field label="Email" error={errors.email}>
          {(p) => <Input {...p} type="email" autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />}
        </Field>
        <Field label="Password" error={errors.password}>
          {(p) => <Input {...p} type="password" autoComplete="current-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />}
        </Field>
        {options.password_reset && (
          <p className="-mt-2 text-right text-sm"><Link to="/forgot-password" className="link">Forgot your password?</Link></p>
        )}
        <Button type="submit" size="lg" className="w-full" loading={busy}>Sign in</Button>
      </form>
    </AuthCard>
  );
}
