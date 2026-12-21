import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { MailCheck } from "lucide-react";
import { api } from "@/lib/api";
import { useAuthOptions } from "@/lib/auth";
import { validateEmail } from "@/lib/validation";
import { Button, Field, FormError, Input } from "@/components/ui";
import { AuthCard } from "./AuthCard";

export default function ForgotPassword() {
  const options = useAuthOptions();
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | undefined>();
  const [formError, setFormError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<{ to: string; devLink?: string } | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const v = validateEmail(email);
    setError(v);
    setFormError(null);
    if (v) return;
    setBusy(true);
    try {
      const r = await api.auth.forgotPassword(email.trim());
      setSent({ to: email.trim(), devLink: r.dev_link });
    } catch (err) {
      setFormError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthCard
      title="Reset your password"
      subtitle={<>Remembered it? <Link to="/login" className="link">Sign in</Link></>}
      aside={
        <>
          <p className="font-display text-2xl leading-snug">It happens.</p>
          <p className="mt-3 text-paper/70">We'll email you a link that lets you choose a new password. It works once and expires after 30 minutes.</p>
          <p className="mt-3 text-paper/70">Signed up with Google? Use “Continue with Google” on the sign-in page instead.</p>
        </>
      }
    >
      {sent ? (
        <div role="status" className="rounded-[12px] border border-line bg-card p-5">
          <MailCheck className="size-6 text-moss" aria-hidden />
          <p className="mt-3 font-medium text-ink">Check your inbox</p>
          <p className="mt-1 text-sm text-muted">
            If there's an account for <span className="font-medium text-ink">{sent.to}</span>, a reset link is on its way. It can take a minute; check spam too.
          </p>
          {sent.devLink && (
            <p className="mt-4 rounded-md bg-amber-soft/70 p-3 text-sm">
              Development mode, no email provider set up: <a className="link" href={sent.devLink}>open the reset link</a>.
            </p>
          )}
          <Button variant="ghost" className="mt-3 -ml-3" onClick={() => setSent(null)}>Use a different email</Button>
        </div>
      ) : !options.password_reset ? (
        <p className="rounded-[12px] border border-line bg-card p-5 text-sm text-muted">
          Password reset by email isn't set up on this site yet. If you signed up with Google, sign in with Google; otherwise ask a counsellor or the site's administrator to help.
        </p>
      ) : (
        <form onSubmit={submit} noValidate className="space-y-5">
          <FormError error={formError} />
          <Field label="Email" error={error}>
            {(p) => <Input {...p} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />}
          </Field>
          <Button type="submit" size="lg" className="w-full" loading={busy}>Send reset link</Button>
        </form>
      )}
    </AuthCard>
  );
}
