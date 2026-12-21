import { useEffect } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { countryLabel } from "@/lib/countries";
import { money } from "@/lib/format";
import { useAuth } from "@/lib/auth";
import { Badge, ButtonLink, EmptyState, ErrorState, Panel, PanelHeader, Skeleton } from "@/components/ui";

export default function UniversityDetail() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const { data: u, isPending, error, refetch } = useQuery({ queryKey: ["university", id], queryFn: () => api.catalog.university(id) });

  // Name the page after the university. The timeout runs after App's route-level meta effect, which
  // would otherwise overwrite this with the generic "University" title when the data is already cached.
  useEffect(() => {
    if (!u) return;
    const t = setTimeout(() => {
      const title = `${u.name} · Pravas`;
      const description = `${u.name}, ${u.city}: courses, entry requirements and first-year costs in rupees for Indian students.`;
      document.title = title;
      document.querySelector('meta[property="og:title"]')?.setAttribute("content", title);
      document.querySelector('meta[name="description"]')?.setAttribute("content", description);
      document.querySelector('meta[property="og:description"]')?.setAttribute("content", description);
    });
    return () => clearTimeout(t);
  }, [u]);

  if (error instanceof ApiError && error.status === 404) {
    return (
      <div className="mx-auto max-w-6xl px-5 py-16">
        <EmptyState title="We don't have that university" action={<ButtonLink to="/universities" variant="secondary">See all universities</ButtonLink>}>
          It may have been removed from the knowledge base.
        </EmptyState>
      </div>
    );
  }

  return (
    <div className="mx-auto min-h-[85vh] max-w-6xl px-5 py-10 lg:py-14">
      <Link to="/universities" className="mb-6 inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink">
        <ArrowLeft className="size-4" aria-hidden /> All universities
      </Link>
      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : isPending || !u ? (
        <div className="space-y-4"><Skeleton className="h-12 w-2/3" /><Skeleton className="h-64" /></div>
      ) : (
        <>
          <header className="mb-8">
            <h1 className="text-[2.4rem] leading-tight sm:text-[3rem]">{u.name}</h1>
            <p className="mt-2 text-muted">
              {u.city}, {countryLabel(u.country)}
              {u.type && ` · ${u.type}`}
              {u.qs_rank && ` · QS world rank ${u.qs_rank}`}
            </p>
            {u.notable && <p className="mt-4 max-w-3xl text-[17px] leading-relaxed">{u.notable}</p>}
          </header>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_20rem]">
            <Panel>
              <PanelHeader title="Courses" description="Annual tuition for international students. Check the university site before applying." />
              {u.courses?.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[36rem] text-sm">
                    <thead className="text-left text-[12.5px] text-muted">
                      <tr className="border-b border-line">
                        <th scope="col" className="px-5 py-2.5 font-medium">Course</th>
                        <th scope="col" className="px-3 py-2.5 text-right font-medium">Fee / year</th>
                        <th scope="col" className="px-3 py-2.5 text-right font-medium">IELTS</th>
                        <th scope="col" className="px-3 py-2.5 text-right font-medium">Min. %</th>
                        <th scope="col" className="px-5 py-2.5 font-medium">Duration</th>
                      </tr>
                    </thead>
                    <tbody>
                      {u.courses.map((c) => (
                        <tr key={c.name} className="border-b border-line/70 last:border-0">
                          <th scope="row" className="px-5 py-3 text-left font-medium">{c.name}</th>
                          <td className="num px-3 py-3 text-right">{money(c.fee, c.currency)}</td>
                          <td className="num px-3 py-3 text-right">{c.ielts_min ?? "—"}</td>
                          <td className="num px-3 py-3 text-right">{c.min_percentage ? `${c.min_percentage}%` : "—"}</td>
                          <td className="px-5 py-3 text-muted">{c.duration ?? "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="px-5 py-6 text-sm text-muted">No course-level data for this university yet. Ask Priya or a counsellor.</p>
              )}
            </Panel>

            <div className="space-y-4">
              <Panel className="p-5">
                <dl className="space-y-3 text-sm">
                  <div className="flex justify-between gap-3"><dt className="text-muted">Intakes</dt><dd className="text-right">{u.intakes.join(", ") || "—"}</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-muted">Deposit after offer</dt><dd className="num">{money(u.deposit_gbp, "GBP")}</dd></div>
                </dl>
                {u.subject_strengths.length > 0 && (
                  <div className="mt-4 flex flex-wrap gap-1.5">
                    {u.subject_strengths.map((s) => <Badge key={s}>{s}</Badge>)}
                  </div>
                )}
                {u.website && (
                  <a href={u.website.startsWith("http") ? u.website : `https://${u.website}`} target="_blank" rel="noreferrer" className="link mt-4 inline-flex items-center gap-1.5 text-sm">
                    Official website <ExternalLink className="size-3.5" aria-hidden />
                  </a>
                )}
              </Panel>
              <Panel className="bg-ink p-5 text-paper">
                <p className="font-display text-xl leading-snug">Is {u.short_name ?? "it"} right for you?</p>
                <p className="mt-2 text-sm text-paper/70">Priya can check your marks and budget against these courses and estimate your first-year cost.</p>
                <ButtonLink to={user ? "/app/chat" : "/signup"} variant="brass" className="mt-4">Ask Priya</ButtonLink>
              </Panel>
              <Link to={`/costs?university=${u.id}`} className="link block text-sm">Estimate the first-year cost</Link>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
