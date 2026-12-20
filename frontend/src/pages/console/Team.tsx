import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { date, initials } from "@/lib/format";
import { validateSignup } from "@/lib/validation";
import { Badge, Button, Dialog, EmptyState, ErrorState, Field, FormError, Input, PageHeader, Panel, Select, Skeleton } from "@/components/ui";
import { useToast } from "@/components/Toast";

const blank = { name: "", email: "", password: "", role: "counsellor" as "counsellor" | "admin" };

export default function Team() {
  const qc = useQueryClient();
  const toast = useToast();
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["team"], queryFn: api.console.team });
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(blank);
  const [errs, setErrs] = useState<Record<string, string>>({});
  const create = useMutation({
    mutationFn: () => api.console.createMember({ ...form, name: form.name.trim(), email: form.email.trim() }),
    onSuccess: (u) => { toast(`${u.name} can now sign in`, "success"); setOpen(false); setForm(blank); qc.invalidateQueries({ queryKey: ["team"] }); },
    onError: (e) => {
      if (e instanceof ApiError && e.code === "email_taken") setErrs({ email: "An account with this email already exists." });
      else if (e instanceof ApiError && e.fields) setErrs(e.fields);
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const x = validateSignup({ ...form, phone: "" });
    setErrs(x);
    if (!Object.keys(x).length) create.mutate();
  };
  const fieldErr = create.error instanceof ApiError && (create.error.fields || create.error.code === "email_taken");
  const staff = (q.data ?? []).filter((u) => u.role !== "student");
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Team" description="Counsellors and admins who can use this console." actions={<Button onClick={() => { setErrs({}); create.reset(); setOpen(true); }}><UserPlus className="size-4" aria-hidden /> Add member</Button>} />
      <Panel>
        {q.isPending ? <div className="space-y-2 p-4"><Skeleton className="h-14" /><Skeleton className="h-14" /></div>
          : q.error ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
          : staff.length === 0 ? <EmptyState title="No team members">Add a counsellor to start assigning leads.</EmptyState>
          : (
            <ul className="divide-y divide-line/70">
              {staff.map((u) => (
                <li key={u.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5">
                  <span className="grid size-9 place-items-center rounded-full bg-ink text-[13px] font-semibold text-paper" aria-hidden>{initials(u.name)}</span>
                  <div className="min-w-0 flex-1"><p className="font-medium">{u.name}{u.id === user?.id && <span className="font-normal text-muted"> (you)</span>}</p><p className="text-[13px] text-muted">{u.email}</p></div>
                  <Badge tone={u.role === "admin" ? "ink" : "neutral"}>{u.role === "admin" ? "Admin" : "Counsellor"}</Badge>
                  <span className="text-[13px] text-faint">Joined {date(u.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
      </Panel>
      <Dialog open={open} onClose={() => setOpen(false)} title="Add a team member" footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" form="member-form" loading={create.isPending}>Create account</Button></>}>
        <form id="member-form" onSubmit={submit} noValidate className="space-y-4">
          <Field label="Full name" error={errs.name}>{(a) => <Input {...a} autoComplete="off" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}</Field>
          <Field label="Work email" error={errs.email}>{(a) => <Input {...a} type="email" autoComplete="off" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />}</Field>
          <Field label="Temporary password" hint="At least 8 characters. Share it with them privately." error={errs.password}>{(a) => <Input {...a} type="password" autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />}</Field>
          <Field label="Role" hint="Admins can also add team members.">{(a) => <Select {...a} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as "counsellor" | "admin" })}><option value="counsellor">Counsellor</option><option value="admin">Admin</option></Select>}</Field>
          {create.error && !fieldErr && <FormError error={create.error} />}
        </form>
      </Dialog>
    </div>
  );
}
