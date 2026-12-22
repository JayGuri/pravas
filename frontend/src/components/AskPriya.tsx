import { useRef, useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowRight, CircleHelp, SendHorizontal } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { FIELD_LABELS, fieldValue } from "@/lib/format";
import { useAuth } from "@/lib/auth";
import { rememberQuestion } from "@/lib/firstQuestion";
import { SourceChips } from "./domain";
import { ButtonLink, errorMessage } from "./ui";

const EXAMPLES = [
  "How much money do I need to show for a UK student visa?",
  "I have 72% and ₹30 lakh. MSc Data Science in Ireland?",
  "Can I work part time while studying?",
];

/** Ask Priya one question without an account. Everything shown comes back from the API. */
export function AskPriya() {
  const { user } = useAuth();
  const [text, setText] = useState("");
  const resultRef = useRef<HTMLDivElement>(null);
  const ask = useMutation({
    mutationFn: (q: string) => api.catalog.ask(q),
    onSuccess: () => requestAnimationFrame(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" })),
  });
  const q = ask.variables;
  const send = (question: string) => {
    if (question.trim().length < 3 || ask.isPending) return;
    ask.mutate(question.trim());
    rememberQuestion(question.trim());
    setText("");
  };
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    send(text);
  };
  const noted = Object.entries(ask.data?.profile ?? {}).filter(([k]) => k in FIELD_LABELS);
  const limited = ask.error instanceof ApiError && ask.error.status === 429;

  return (
    <div className="h-fit rounded-[20px] bg-card p-4 shadow-[0_24px_60px_-28px_rgb(16_48_31/0.55)] sm:p-5">
      <form onSubmit={onSubmit} className="flex items-center gap-2 rounded-[14px] border-2 border-ink bg-card p-1.5 pl-4 focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-ink/40">
        <label htmlFor="ask" className="sr-only">Ask Priya a question</label>
        <input
          id="ask"
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={300}
          autoComplete="off"
          enterKeyHint="send"
          placeholder={ask.data ? "Ask something else" : "Type your question"}
          className="h-11 min-w-0 flex-1 bg-transparent text-[16px] text-ink placeholder:text-faint focus:outline-none"
        />
        <button type="submit" disabled={ask.isPending} className="inline-flex h-11 shrink-0 items-center gap-2 rounded-[10px] bg-ink px-4 font-medium text-paper transition-colors hover:bg-ink-2 disabled:opacity-60">
          <span className="max-sm:sr-only">Ask Priya</span>
          <SendHorizontal className="size-4" aria-hidden />
        </button>
      </form>

      <div ref={resultRef} aria-live="polite" className="scroll-my-6">
        {ask.isIdle && (
          <div className="mt-4">
            <p className="text-[13px] text-muted">Or start with one of these</p>
            <ul className="mt-2 flex flex-col items-start gap-2">
              {EXAMPLES.map((x) => (
                <li key={x}>
                  <button type="button" onClick={() => send(x)} className="rounded-2xl bg-stock px-3.5 py-2 text-left text-[14px] leading-snug text-ink transition-colors hover:bg-amber-soft">
                    {x}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {!ask.isIdle && <p className="mt-5 ml-auto w-fit max-w-[88%] rounded-2xl rounded-br-md bg-ink px-4 py-2.5 text-[15px] text-paper">{q}</p>}
        {ask.isPending && <p className="mt-3 animate-pulse px-1 text-[14px] text-muted">Priya is checking her sources…</p>}
        {ask.error && (
          <p className="mt-3 rounded-2xl bg-brick-soft px-4 py-3 text-[14px] text-brick" role="alert">
            {limited ? "That's a lot of questions in a short time. Create a free account to keep talking, or try again in a few minutes." : errorMessage(ask.error)}
          </p>
        )}
        {ask.data && (
          <div className="mt-3 animate-rise">
            <p className="max-h-72 overflow-y-auto rounded-2xl rounded-bl-md bg-stock px-4 py-3 text-[15px] leading-relaxed whitespace-pre-wrap">{ask.data.answer}</p>
            {ask.data.sources.length > 0 && (
              <div className="mt-2"><SourceChips sources={ask.data.sources} /></div>
            )}
            {ask.data.grounded === false && (
              <p className="mt-2 flex items-center gap-1.5 text-[12.5px] text-muted"><CircleHelp className="size-3.5" aria-hidden /> Not covered by her sources</p>
            )}
            {(noted.length > 0 || ask.data.budget_check) && (
              <dl className="mt-4 rounded-xl bg-amber-soft px-4 py-3 text-[13.5px]">
                <dt className="font-medium">What she noted for your plan</dt>
                <dd className="mt-1 text-ink/85">
                  {noted.map(([k, v]) => `${FIELD_LABELS[k]}: ${fieldValue(v)}`).join(" · ")}
                  {ask.data.budget_check && <span className="mt-1 block font-medium text-brass-deep">{ask.data.budget_check[0]!.toUpperCase() + ask.data.budget_check.slice(1)}</span>}
                </dd>
              </dl>
            )}
            <ButtonLink to={user ? "/app/chat" : "/signup"} variant="brass" className="mt-4 w-full">
              {user ? "Continue in chat" : "Keep going with a free account"} <ArrowRight className="ml-2 size-4" aria-hidden />
            </ButtonLink>
          </div>
        )}
      </div>
    </div>
  );
}
