import { motion, useReducedMotion } from "framer-motion";
import { Link } from "react-router-dom";
import { BookMarked, CalendarCheck2, CircleHelp, Landmark, MessagesSquare, PhoneCall, Calculator, GraduationCap } from "lucide-react";
import { ButtonLink } from "@/components/ui";
import { useAuth, homeFor } from "@/lib/auth";

/** Illustrative exchange shown in the hero. Labelled as an example; not a real student. */
const EXAMPLE = [
  { who: "student", text: "I finished BTech at a Pune college with 72%. Is an MSc in Data Science in the UK realistic on about 35 lakh?" },
  { who: "priya", text: "Yes. With 72% you meet the entry bar at Leeds, Sheffield and Birmingham, where the course runs about £29,000–£33,000 a year. Outside London, plan for £1,171 a month in living costs for the visa. Have you taken IELTS yet?", sources: ["Leeds · MSc Data Science", "UK visa funds rule"] },
  { who: "student", text: "Not yet, I'm aiming for September next year." },
];

const FIELDS = [
  { label: "Background", value: "BTech, Pune", at: 0 },
  { label: "Academic score", value: "72%", at: 0 },
  { label: "Course", value: "MSc Data Science", at: 0 },
  { label: "Budget", value: "₹35 lakh", at: 0 },
  { label: "Destination", value: "United Kingdom", at: 1 },
  { label: "English test", value: "Not taken yet", at: 2 },
  { label: "Intake", value: "September", at: 2 },
];

function HeroArtifact() {
  const reduce = useReducedMotion();
  const turnDelay = (i: number) => (reduce ? 0 : 0.5 + i * 1.1);
  const appear = (delay: number) =>
    reduce ? {} : { initial: { opacity: 0, y: 8 }, animate: { opacity: 1, y: 0 }, transition: { delay, duration: 0.45, ease: [0.2, 0.7, 0.2, 1] as const } };

  return (
    <figure className="relative" aria-label="Example: a conversation with Priya and the profile it builds">
      <div className="grid gap-3 md:grid-cols-[1.25fr_1fr]">
        {/* Conversation */}
        <div className="rounded-[14px] border border-white/10 bg-white/[0.04] p-4 sm:p-5">
          <div className="mb-4 flex items-center justify-between text-[12px] text-paper/55">
            <span className="flex items-center gap-2">
              <span className="grid size-6 place-items-center rounded-full bg-brass font-display text-[13px] font-semibold text-white">P</span>
              Priya, AI counsellor
            </span>
            <span>Example conversation</span>
          </div>
          <ol className="space-y-3">
            {EXAMPLE.map((t, i) => (
              <motion.li key={i} {...appear(turnDelay(i))} className={t.who === "student" ? "flex justify-end" : "flex flex-col items-start gap-1.5"}>
                <p className={t.who === "student" ? "max-w-[85%] rounded-2xl rounded-br-md bg-paper px-3.5 py-2 text-[14px] leading-relaxed text-ink" : "max-w-[92%] rounded-2xl rounded-bl-md border border-white/12 bg-ink-2 px-3.5 py-2 text-[14px] leading-relaxed text-paper/90"}>
                  {t.text}
                </p>
                {t.sources && (
                  <span className="flex flex-wrap gap-1.5">
                    {t.sources.map((s) => (
                      <span key={s} className="inline-flex items-center gap-1 rounded-full border border-brass-light/25 px-2 py-0.5 text-[11.5px] text-brass-light">
                        <BookMarked className="size-3" aria-hidden />
                        {s}
                      </span>
                    ))}
                  </span>
                )}
              </motion.li>
            ))}
          </ol>
        </div>

        {/* The dossier it fills in */}
        <div className="rounded-[14px] bg-paper p-4 text-ink shadow-[0_30px_60px_-30px_rgb(0_0_0/0.6)] sm:p-5">
          <div className="border-b border-line pb-2.5">
            <p className="font-display text-lg font-semibold leading-tight">Student profile</p>
            <p className="text-[12px] text-muted">Built from the conversation</p>
          </div>
          <dl className="mt-2 divide-y divide-line/70 text-[13.5px]">
            {FIELDS.map((f) => (
              <motion.div key={f.label} {...appear(turnDelay(f.at) + 0.35)} className="flex justify-between gap-3 py-1.5">
                <dt className="text-muted">{f.label}</dt>
                <dd className="text-right font-medium">{f.value}</dd>
              </motion.div>
            ))}
          </dl>
          <motion.div {...appear(turnDelay(2) + 0.8)} className="mt-3 flex items-center justify-between rounded-lg bg-stock px-3 py-2">
            <span className="text-[13px] text-muted">Next step</span>
            <span className="text-[13px] font-medium">Book IELTS by March</span>
          </motion.div>
        </div>
      </div>
    </figure>
  );
}

const STEPS = [
  { icon: MessagesSquare, title: "Talk it through", body: "Call Priya, or chat here in English, Hindi or Marathi. Ask about courses, fees, visas, IELTS, loans or scholarships. No forms." },
  { icon: GraduationCap, title: "Get a plan built from your profile", body: "Universities sorted into reach, match and safe for your marks and budget, with first-year costs in rupees and scholarships you qualify for." },
  { icon: CalendarCheck2, title: "Decide with a counsellor", body: "Book a session. Your counsellor already has the brief, so you start from your questions instead of your marksheet." },
];

const TOOLS = [
  { to: "/universities", icon: Landmark, title: "Universities and courses", body: "Fees, entry scores and IELTS minimums for each course." },
  { to: "/scholarships", icon: GraduationCap, title: "Scholarships", body: "Government and university awards open to Indian students." },
  { to: "/costs", icon: Calculator, title: "Cost calculator", body: "Tuition, living and visa costs for the first year, converted at today's rate." },
];

export default function Landing() {
  const { user } = useAuth();
  const start = user ? homeFor(user) : "/signup";

  return (
    <>
      <section className="relative overflow-hidden bg-ink text-paper">
        <div aria-hidden className="pointer-events-none absolute inset-0 bg-[radial-gradient(60%_50%_at_85%_10%,rgb(168_123_47/0.18),transparent_70%)]" />
        <div className="relative mx-auto grid max-w-6xl items-center gap-12 px-5 pt-14 pb-20 lg:grid-cols-[1fr_1.15fr] lg:pt-20 lg:pb-28">
          <div>
            <h1 className="text-[2.75rem] leading-[1.02] font-semibold text-paper sm:text-[3.6rem] lg:text-[4.1rem]">
              Your degree abroad, planned in one conversation.
            </h1>
            <p className="mt-5 max-w-lg text-[17px] leading-relaxed text-paper/75">
              Priya is an AI counsellor for students heading to the UK, Ireland or Dubai. She answers from a checked knowledge base, says so when she doesn't know, and hands everything she learns to a human counsellor.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <ButtonLink to={start} variant="brass" size="lg">{user ? "Continue my plan" : "Talk to Priya"}</ButtonLink>
              <ButtonLink to="/universities" size="lg" className="border border-white/20 bg-transparent text-paper hover:bg-white/10">
                Browse universities
              </ButtonLink>
            </div>
            <p className="mt-6 flex items-center gap-2 text-sm text-paper/55">
              <PhoneCall className="size-4" aria-hidden />
              Prefer the phone? Priya also takes calls, and both channels share one profile.
            </p>
          </div>
          <HeroArtifact />
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-5 py-20 lg:py-24" aria-labelledby="how">
        <h2 id="how" className="max-w-xl text-[2.2rem] leading-tight sm:text-[2.6rem]">From first question to a shortlist you trust</h2>
        <ol className="mt-12 grid gap-10 md:grid-cols-3 md:gap-8">
          {STEPS.map((s, i) => (
            <li key={s.title} className="relative border-t border-line-strong pt-6">
              <span className="num absolute -top-3 left-0 bg-paper pr-3 font-display text-lg font-semibold text-brass">{i + 1}</span>
              <s.icon className="size-5 text-ink-3" aria-hidden />
              <h3 className="mt-3 text-[1.45rem] leading-snug">{s.title}</h3>
              <p className="mt-2 text-muted">{s.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="border-y border-line bg-stock/50" aria-labelledby="honest">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-5 py-20 lg:grid-cols-2">
          <div>
            <h2 id="honest" className="text-[2.2rem] leading-tight sm:text-[2.6rem]">She won't guess about your money</h2>
            <p className="mt-4 max-w-lg text-muted">
              Fees, visa funds, deadlines and scholarship rules come from a curated knowledge base, and each answer shows its source. When a question isn't covered, Priya tells you, and the question goes to a counsellor who answers it. That answer is then available for the next student who asks.
            </p>
          </div>
          <div className="space-y-3">
            <div className="ml-auto max-w-sm rounded-2xl rounded-br-md bg-ink px-4 py-2.5 text-[15px] text-paper">
              Can I count my uncle's fixed deposit for the visa funds?
            </div>
            <div className="max-w-md rounded-2xl rounded-bl-md border border-line bg-card px-4 py-2.5 text-[15px]">
              Funds held by parents are accepted, but I don't have a verified rule for other relatives' deposits. I've passed this to your counsellor so you get a definite answer rather than my guess.
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-line-strong px-2.5 py-1 text-[12px] text-muted">
              <CircleHelp className="size-3.5" aria-hidden /> Passed to a counsellor
            </span>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-5 py-20" aria-labelledby="tools">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <h2 id="tools" className="text-[2.2rem] leading-tight">Look things up yourself</h2>
          <p className="text-muted">No account needed.</p>
        </div>
        <ul className="mt-8 grid gap-4 md:grid-cols-3">
          {TOOLS.map((t) => (
            <li key={t.to}>
              <Link to={t.to} className="group flex h-full flex-col rounded-[var(--radius-panel)] border border-line bg-card p-6 transition-colors hover:border-ink/30">
                <t.icon className="size-5 text-brass" aria-hidden />
                <span className="mt-4 font-display text-[1.45rem] leading-snug font-semibold">{t.title}</span>
                <span className="mt-1.5 text-muted">{t.body}</span>
                <span className="mt-auto pt-5 text-sm font-medium underline decoration-brass/50 underline-offset-4 group-hover:decoration-brass">Open</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section className="bg-ink text-paper" aria-labelledby="cta">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-6 px-5 py-16">
          <div>
            <h2 id="cta" className="text-[2rem] leading-tight text-paper">Start with what you already know</h2>
            <p className="mt-2 text-paper/70">Your marks, a rough budget and where you'd like to study are enough for a first plan.</p>
          </div>
          <ButtonLink to={start} variant="brass" size="lg">{user ? "Continue my plan" : "Create a free account"}</ButtonLink>
        </div>
      </section>
    </>
  );
}
