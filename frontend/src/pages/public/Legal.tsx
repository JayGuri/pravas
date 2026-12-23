import type { ReactNode } from "react";
import { Link } from "react-router-dom";

const LEGAL_UPDATED = "23 December 2026";

/** Shared frame for the privacy policy and terms: readable measure, numbered sections. */
export function LegalPage({ title, intro, children }: { title: string; intro: ReactNode; children: ReactNode }) {
  return (
    <article className="mx-auto max-w-[44rem] px-5 py-12 md:py-16">
      <p className="text-sm text-faint">Last updated {LEGAL_UPDATED}</p>
      <h1 className="mt-2 text-[2.4rem] leading-tight">{title}</h1>
      <div className="mt-4 text-[17px] leading-relaxed text-muted">{intro}</div>
      <div className="legal mt-10 space-y-9 text-[15.5px] leading-relaxed text-ink/90">{children}</div>
      <p className="mt-12 border-t border-line pt-6 text-sm text-muted">
        See also the <Link className="link" to={title.startsWith("Privacy") ? "/terms" : "/privacy"}>{title.startsWith("Privacy") ? "terms of use" : "privacy policy"}</Link>.
      </p>
    </article>
  );
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="font-sans text-lg font-semibold tracking-normal text-ink">{title}</h2>
      <div className="mt-2 space-y-3">{children}</div>
    </section>
  );
}
