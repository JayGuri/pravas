import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, ApiError } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import { validateNewPassword, type Errors } from "@/lib/validation";
import { Button, Field, FormError, Input } from "@/components/ui";
import { useToast } from "@/components/Toast";
import { AuthCard } from "./AuthCard";

export default function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const { setUser } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [form, setForm] = useState({ password: "", confirm: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [expired, setExpired] = useState(false);
  const [formError, setFormError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const v = validateNewPassword(form.password, form.confirm);
    setErrors(v);
    setFormError(null);
    if (Object.keys(v).length) return;
    setBusy(true);
    try {
      const u = await api.auth.resetPassword(token, form.password);
      setUser(u);
      toast("Password updated. You're signed in.");
      navigate(homeFor(u), { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.code === "invalid_token") setExpired(true);
      else {
        setFormError(err);
        if (err instanceof ApiError) setErrors(err.fields);
      }
    } finally {
      setBusy(false);
    }
  };

  const invalid = !token || expired;
  return (
    <AuthCard
      title="Choose a new password"
      subtitle={<>Back to <Link to="/login" className="link">sign in</Link></>}
      aside={
        <>
          <p className="font-display text-2xl leading-snug">One last step.</p>
          <p className="mt-3 text-paper/70">Changing your password signs you out everywhere else, so an old session on another device stops working.</p>
        </>
      }
    >
      {invalid ? (
        <div role="alert" className="rounded-[12px] border border-brick/30 bg-brick-soft/50 p-5 text-sm">
          <p className="font-medium text-ink">{token ? "This link has expired or was already used." : "This reset link is incomplete."}</p>
          <p className="mt-1 text-muted">Reset links work once and last 30 minutes.</p>
          <Link to="/forgot-password" className="link mt-3 inline-block">Request a new link</Link>
        </div>
      ) : (
        <form onSubmit={submit} noValidate className="space-y-5">
          <FormError error={formError} />
          <Field label="New password" error={errors.password} hint="At least 8 characters.">
            {(p) => <Input {...p} type="password" autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />}
          </Field>
          <Field label="Confirm new password" error={errors.confirm}>
            {(p) => <Input {...p} type="password" autoComplete="new-password" value={form.confirm} onChange={(e) => setForm({ ...form, confirm: e.target.value })} />}
          </Field>
          <Button type="submit" size="lg" className="w-full" loading={busy}>Save password</Button>
        </form>
      )}
    </AuthCard>
  );
}
