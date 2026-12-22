import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, CircleHelp } from "lucide-react";
import { api } from "@/lib/api";
import { money } from "@/lib/format";
import { useAuth, homeFor } from "@/lib/auth";
import type { Country } from "@/lib/types";
import { AskPriya } from "@/components/AskPriya";
import { Toran } from "@/components/Toran";
import { ButtonLink } from "@/components/ui";

const PLACES: { value: Country; name: string; currency: string; cities: string; line: string; style: string }[] = [
  { value: "UK", name: "United Kingdom", currency: "GBP", cities: "London, Leeds, Manchester, Glasgow", line: "One-year master's degrees and the widest choice of courses.", style: "bg-ink text-paper" },
  { value: "Ireland", name: "Ireland", currency: "EUR", cities: "Dublin, Cork, Galway, Limerick", line: "Smaller cities, strong tech and pharma, English everywhere.", style: "bg-moss text-white" },
  { value: "UAE", name: "Dubai", currency: "AED", cities: "Dubai", line: "British and Australian degrees, three hours from Mumbai.", style: "bg-brass text-white" },
];

function Places() {
  const { data } = useQuery({ queryKey: ["universities"], queryFn: () => api.catalog.universities() });
  return (
    <ul className="mt-10 grid gap-4 md:grid-cols-3">
      {PLACES.map((p) => {
        const unis = (data ?? []).filter((u) => u.country === p.value);
        const fees = unis.flatMap((u) => u.fee_from ?? []);
        return (
          <li key={p.value}>
            <Link to={`/universities?country=${p.value}`} className={`group flex h-full min-h-72 flex-col rounded-[20px] p-6 transition-transform duration-200 hover:-translate-y-1 ${p.style}`}>
              <span className="font-display text-[2rem] leading-none font-bold">{p.name}</span>
              <span className="mt-3 text-[15px]">{p.line}</span>
              <span className="mt-auto pt-8 text-[14px]">
                {unis.length > 0 && (
                  <>
                    <span className="num block font-display text-[1.7rem] leading-tight font-bold">From {money(Math.min(...fees), p.currency)}</span>
                    <span className="block">yearly tuition, across {unis.length} universities</span>
                  </>
                )}
              </span>
              <span className="mt-4 inline-flex items-center gap-2 border-t border-current/25 pt-4 text-[14px] font-medium">
                {p.cities}
                <ArrowRight className="ml-auto size-4 transition-transform group-hover:translate-x-1" aria-hidden />
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

const PLAN = [
  { title: "Universities sorted by your chances", body: "Reach, match and safe, worked out from your marks and budget." },
  { title: "The first year in rupees", body: "Tuition, living, visa and health costs at the current exchange rate." },
  { title: "Scholarships you can apply for", body: "Matched to your level, country and marks, with deadlines." },
  { title: "A counsellor who has read it all", body: "Book a free 30-minute session and skip the retelling." },
];

export default function Landing() {
  const { user } = useAuth();
  const start = user ? homeFor(user) : "/signup";

  return (
    <>
      <section className="relative overflow-hidden bg-marigold">
        <Toran className="absolute inset-x-0 top-0 origin-top motion-safe:animate-sway" />
        <div className="relative mx-auto grid max-w-6xl gap-10 px-5 pt-36 pb-16 lg:grid-cols-[1.05fr_1fr] lg:gap-14 lg:pt-44 lg:pb-24">
          <div>
            <h1 className="text-[2.9rem] leading-[0.98] font-extrabold tracking-[-0.03em] sm:text-[4rem] lg:text-[4.9rem]">
              Ask anything about studying abroad
            </h1>
            <p className="mt-5 max-w-lg text-[18px] leading-relaxed text-ink">
              Priya is an AI counsellor for Indian students heading to the UK, Ireland or Dubai. She answers on courses, fees, visas and scholarships, and shows where each answer comes from.
            </p>
            <p className="mt-4 text-[15px] font-medium text-ink">Free. Try it here, no account needed.</p>
          </div>
          <AskPriya />
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-5 py-20 lg:py-28" aria-labelledby="places">
        <h2 id="places" className="max-w-2xl text-[2.3rem] leading-[1.05] sm:text-[3rem]">Three places, priced honestly</h2>
        <p className="mt-3 max-w-xl text-[17px] text-muted">Every university lists its fees, IELTS score and minimum marks. No account, no brochure request.</p>
        <Places />
        <p className="mt-6 flex flex-wrap gap-x-6 gap-y-2">
          <Link to="/costs" className="link">Work out a first-year budget</Link>
          <Link to="/scholarships" className="link">Browse scholarships</Link>
        </p>
      </section>

      <section className="bg-stock" aria-labelledby="plan">
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 py-20 lg:grid-cols-[1fr_1.25fr] lg:py-28">
          <div>
            <h2 id="plan" className="text-[2.3rem] leading-[1.05] sm:text-[3rem]">Talk for ten minutes, leave with a plan</h2>
            <p className="mt-3 text-[17px] text-muted">There's no form to fill in. Mention your marks or budget while you chat and the plan fills itself in.</p>
            <dl className="mt-8 space-y-5">
              {PLAN.map((x) => (
                <div key={x.title} className="border-l-4 border-marigold pl-4">
                  <dt className="font-medium">{x.title}</dt>
                  <dd className="text-muted">{x.body}</dd>
                </div>
              ))}
            </dl>
          </div>
          <img
            src="/plan.webp"
            width={1280}
            height={960}
            loading="lazy"
            decoding="async"
            alt="A student's plan in Pravas: profile progress, a readiness score with its reasons, and universities matched to their marks"
            className="h-auto w-full rounded-[16px] border border-line-strong shadow-[0_30px_60px_-36px_rgb(16_48_31/0.6)]"
          />
        </div>
      </section>

      <section className="mx-auto grid max-w-6xl items-center gap-10 px-5 py-20 lg:grid-cols-2 lg:py-28" aria-labelledby="honest">
        <div>
          <h2 id="honest" className="text-[2.3rem] leading-[1.05] sm:text-[3rem]">She won't guess with your money</h2>
          <p className="mt-4 max-w-lg text-[17px] text-muted">
            A wrong visa figure can cost lakhs. If Priya's sources don't cover your question she says so and passes it to a counsellor. Their answer goes into her sources for the next student who asks.
          </p>
        </div>
        <figure className="space-y-3">
          <p className="ml-auto w-fit max-w-sm rounded-2xl rounded-br-md bg-ink px-4 py-2.5 text-[15px] text-paper">Can I take my pet dog with me?</p>
          <p className="max-w-md rounded-2xl rounded-bl-md border border-line bg-card px-4 py-2.5 text-[15px]">
            That's a good question, and I don't want to guess. I've passed it to our counsellors so they can get back to you with a verified answer.
          </p>
          <figcaption className="flex items-center gap-1.5 text-[13px] text-muted"><CircleHelp className="size-4 text-brass" aria-hidden /> A real reply to a question she has no source for</figcaption>
        </figure>
      </section>

      <section className="bg-ink text-paper" aria-labelledby="cta">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-8 px-5 py-16 lg:py-20">
          <div>
            <h2 id="cta" className="max-w-xl text-[2.3rem] leading-[1.05] text-paper sm:text-[3rem]">Know your marks and a rough budget? That's enough.</h2>
            <p className="mt-3 text-paper/80">Chat in English, Hindi or Marathi.</p>
          </div>
          <ButtonLink to={start} variant="brass" size="lg">{user ? "Continue my plan" : "Create a free account"}</ButtonLink>
        </div>
      </section>
    </>
  );
}
