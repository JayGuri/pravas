import type { ReactNode } from "react";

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
