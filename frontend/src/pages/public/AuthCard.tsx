import { useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import { Button, FormError } from "@/components/ui";

/** Shared frame for sign-in and sign-up: form on paper, a quiet reminder of what you get on ink. */
export function AuthCard({ title, subtitle, children, aside }: { title: string; subtitle: ReactNode; children: ReactNode; aside: ReactNode }) {
  return (
    <div className="mx-auto grid max-w-5xl gap-10 px-5 py-12 md:grid-cols-[1fr_0.85fr] md:py-20">
      <div className="mx-auto w-full max-w-md">
        <h1 className="text-[2.4rem] leading-tight">{title}</h1>
        <p className="mt-2 text-muted">{subtitle}</p>
        <div className="mt-8">{children}</div>
      </div>
      <aside className="hidden rounded-[14px] bg-ink p-8 text-paper md:block">{aside}</aside>
    </div>
  );
}

/** Google's multicolour "G", per their sign-in branding guidelines. */
function GoogleMark() {
  return (
    <svg viewBox="0 0 48 48" className="size-[18px]" aria-hidden>
      <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
      <path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
      <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2c-2 1.5-4.5 2.4-7.2 2.4-5.2 0-9.6-3.3-11.3-7.9l-6.5 5C9.5 39.6 16.2 44 24 44z" />
      <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
    </svg>
  );
}

export function GoogleButton({ label, next }: { label: string; next?: string }) {
  return (
    <a
      href={api.auth.googleStartUrl(next)}
      className="inline-flex h-12 w-full items-center justify-center gap-3 rounded-[var(--radius-control)] border border-line-strong bg-card text-[15px] font-medium text-ink transition-colors hover:border-ink/40 hover:bg-white"
    >
      <GoogleMark />
      {label}
    </a>
  );
}

export function OrDivider() {
  return (
    <div className="my-6 flex items-center gap-3 text-[12.5px] text-faint" role="separator">
      <span className="h-px flex-1 bg-line" />
      or with email
      <span className="h-px flex-1 bg-line" />
    </div>
  );
}

/** One-click sign-in to the shared demo accounts (only when the server runs in demo mode). */
export function DemoSignIn() {
  const { setUser } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState<"student" | "counsellor" | null>(null);
  const [error, setError] = useState<unknown>(null);
  const go = async (role: "student" | "counsellor") => {
    setBusy(role);
    setError(null);
    try {
      const u = await api.auth.demo(role);
      setUser(u);
      navigate(homeFor(u), { replace: true });
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="mb-8 rounded-[12px] border border-brass/30 bg-amber-soft/60 p-4">
      <p className="font-medium text-ink">Just looking around?</p>
      <p className="mt-1 text-sm text-muted">Open a shared demo account. No sign-up needed.</p>
      <FormError error={error} />
      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        <Button variant="secondary" loading={busy === "student"} disabled={!!busy} onClick={() => go("student")}>Try as a student</Button>
        <Button variant="secondary" loading={busy === "counsellor"} disabled={!!busy} onClick={() => go("counsellor")}>Try the counsellor console</Button>
      </div>
    </div>
  );
}
