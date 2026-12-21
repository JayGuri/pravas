import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { KeyRound, Mail, ShieldAlert } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth, useAuthOptions } from "@/lib/auth";
import { validateNewPassword, type Errors } from "@/lib/validation";
import { Badge, Button, Dialog, Field, FormError, Input, Panel, PanelHeader } from "./ui";
import { useToast } from "./Toast";

/** Sign-in methods, password change, and (for students) account deletion. */
export function AccountSecurity({ allowDelete }: { allowDelete: boolean }) {
  const { user } = useAuth();
  const options = useAuthOptions();
  if (!user) return null;
  return (
    <>
      <Panel>
        <PanelHeader title="Sign-in and security" description="How you sign in to this account." />
        <div className="space-y-6 p-5">
          <ul className="divide-y divide-line rounded-[10px] border border-line">
            <li className="flex items-center gap-3 px-4 py-3">
              <Mail className="size-4 text-muted" aria-hidden />
              <span className="flex-1 text-sm">Email and password <span className="text-muted">· {user.email}</span></span>
              <Badge tone={user.has_password ? "moss" : "neutral"}>{user.has_password ? "Set" : "Not set"}</Badge>
            </li>
            {(options.google || user.google_linked) && (
              <li className="flex items-center gap-3 px-4 py-3">
                <KeyRound className="size-4 text-muted" aria-hidden />
                <span className="flex-1 text-sm">Google</span>
                <Badge tone={user.google_linked ? "moss" : "neutral"}>{user.google_linked ? "Linked" : "Not linked"}</Badge>
              </li>
            )}
          </ul>
          <ChangePassword hasPassword={!!user.has_password} />
        </div>
      </Panel>
      {allowDelete && <DeleteAccount hasPassword={!!user.has_password} />}
    </>
  );
}

function ChangePassword({ hasPassword }: { hasPassword: boolean }) {
  const { setUser } = useAuth();
  const toast = useToast();
  const [form, setForm] = useState({ current: "", next: "", confirm: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const v: Errors = { ...validateNewPassword(form.next, form.confirm) };
    if (hasPassword && !form.current) v.current_password = "Enter your current password.";
    const mapped: Errors = { current_password: v.current_password, new_password: v.password, confirm: v.confirm };
    Object.keys(mapped).forEach((k) => mapped[k] === undefined && delete mapped[k]);
    setErrors(mapped);
    setFormError(null);
    if (Object.keys(mapped).length) return;
    setBusy(true);
    try {
      const u = await api.auth.changePassword({ current_password: hasPassword ? form.current : undefined, new_password: form.next });
      setUser(u);
      setForm({ current: "", next: "", confirm: "" });
      toast(hasPassword ? "Password changed. Other devices have been signed out." : "Password set. You can now also sign in with your email.");
    } catch (err) {
      setFormError(err instanceof ApiError && err.fields?.current_password ? null : err);
      if (err instanceof ApiError) setErrors(err.fields);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <h3 className="font-sans text-[15px] font-semibold tracking-normal">{hasPassword ? "Change password" : "Set a password"}</h3>
      <FormError error={formError} />
      <div className="grid gap-4 sm:grid-cols-3">
        {hasPassword && (
          <Field label="Current password" error={errors.current_password}>
            {(p) => <Input {...p} type="password" autoComplete="current-password" value={form.current} onChange={(e) => setForm({ ...form, current: e.target.value })} />}
          </Field>
        )}
        <Field label="New password" error={errors.new_password} hint="At least 8 characters.">
          {(p) => <Input {...p} type="password" autoComplete="new-password" value={form.next} onChange={(e) => setForm({ ...form, next: e.target.value })} />}
        </Field>
        <Field label="Confirm new password" error={errors.confirm}>
          {(p) => <Input {...p} type="password" autoComplete="new-password" value={form.confirm} onChange={(e) => setForm({ ...form, confirm: e.target.value })} />}
        </Field>
      </div>
      <Button type="submit" variant="secondary" loading={busy}>{hasPassword ? "Change password" : "Set password"}</Button>
    </form>
  );
}

function DeleteAccount({ hasPassword }: { hasPassword: boolean }) {
  const { setUser } = useAuth();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [confirmText, setConfirmText] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const ready = confirmText.trim().toUpperCase() === "DELETE" && (!hasPassword || password.length > 0);

  const close = () => { setOpen(false); setConfirmText(""); setPassword(""); setError(null); };
  const remove = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.auth.deleteAccount(hasPassword ? password : undefined);
      navigate("/", { replace: true });
      qc.clear();
      setUser(null);
      toast("Your account and its data have been deleted.");
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  };

  return (
    <Panel className="border-brick/25">
      <PanelHeader title="Delete account" description="Permanently removes your account, profile, conversations with Priya and booked sessions." />
      <div className="flex flex-wrap items-center gap-3 p-5">
        <ShieldAlert className="size-5 text-brick" aria-hidden />
        <p className="flex-1 text-sm text-muted">This can't be undone. Questions Priya couldn't answer stay in the knowledge queue, without your name.</p>
        <Button variant="danger" onClick={() => setOpen(true)}>Delete my account</Button>
      </div>
      <Dialog
        open={open}
        onClose={close}
        title="Delete your account?"
        footer={
          <>
            <Button variant="ghost" onClick={close}>Cancel</Button>
            <Button variant="danger" disabled={!ready} loading={busy} onClick={remove}>Delete permanently</Button>
          </>
        }
      >
        <div className="space-y-4">
          <FormError error={error} />
          <p className="text-sm text-muted">Your profile, chat and call history, and sessions will be erased. Type <strong className="text-ink">DELETE</strong> to confirm.</p>
          <Field label="Type DELETE">
            {(p) => <Input {...p} autoComplete="off" value={confirmText} onChange={(e) => setConfirmText(e.target.value)} />}
          </Field>
          {hasPassword && (
            <Field label="Your password">
              {(p) => <Input {...p} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />}
            </Field>
          )}
        </div>
      </Dialog>
    </Panel>
  );
}
