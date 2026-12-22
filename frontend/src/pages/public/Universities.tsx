import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Landmark, Search } from "lucide-react";
import { api } from "@/lib/api";
import { COUNTRIES, countryLabel } from "@/lib/countries";
import { money } from "@/lib/format";
import type { University } from "@/lib/types";
import { EmptyState, ErrorState, Input, PageHeader, Segmented, Select, Skeleton } from "@/components/ui";

const currencyOf = (country: string) => COUNTRIES.find((c) => c.value === country)?.currency;
// Fees are in three currencies; these fixed ratios to the pound only order the list and are never shown.
const FEE_WEIGHT: Record<string, number> = { UK: 1, Ireland: 0.86, UAE: 0.21 };
const LAST = 1e9;
const SORTS = {
  rank: { label: "QS ranking", key: (u: University) => u.qs_rank ?? LAST },
  fee: { label: "Lowest fee", key: (u: University) => (u.fee_from ? u.fee_from * (FEE_WEIGHT[u.country] ?? 1) : LAST) },
  marks: { label: "Lowest marks needed", key: (u: University) => u.percent_from ?? LAST },
} as const;

export default function Universities() {
  const [params, setParams] = useSearchParams();
  const country = params.get("country") ?? "all";
  const subject = params.get("subject") ?? "";
  const sort = (params.get("sort") ?? "rank") in SORTS ? ((params.get("sort") ?? "rank") as keyof typeof SORTS) : "rank";
  const [q, setQ] = useState(params.get("q") ?? "");
  const { data, isPending, error, refetch } = useQuery({ queryKey: ["universities"], queryFn: () => api.catalog.universities() });

  const update = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    if (v && v !== "all") next.set(k, v);
    else next.delete(k);
    setParams(next, { replace: true });
  };

  const subjects = useMemo(() => [...new Set((data ?? []).flatMap((u) => u.subject_strengths))].sort(), [data]);
  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return (data ?? [])
      .filter((u) => country === "all" || u.country === country)
      .filter((u) => !subject || u.subject_strengths.includes(subject))
      .filter((u) => !needle || [u.name, u.short_name, u.city, ...u.subject_strengths].join(" ").toLowerCase().includes(needle))
      .sort((a, b) => SORTS[sort].key(a) - SORTS[sort].key(b));
  }, [data, country, subject, q, sort]);

  return (
    <div className="mx-auto max-w-6xl px-5 py-10 lg:py-14">
      <PageHeader title="Universities" description="Entry requirements, course fees and what each university is known for. Sign in to see which ones fit your profile." />

      <div className="mb-6 flex flex-col gap-3 md:flex-row md:items-center">
        <Segmented
          label="Country"
          value={country}
          onChange={(v) => update("country", v)}
          options={[{ value: "all", label: "All" }, ...COUNTRIES.map((c) => ({ value: c.value, label: c.value === "UAE" ? "Dubai" : c.value }))]}
        />
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-faint" aria-hidden />
          <Input
            aria-label="Search universities"
            placeholder="Search by name, city or subject"
            className="pl-9"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              update("q", e.target.value);
            }}
          />
        </div>
        <Select aria-label="Subject" className="md:w-56" value={subject} onChange={(e) => update("subject", e.target.value)}>
          <option value="">All subjects</option>
          {subjects.map((s) => <option key={s} value={s}>{s}</option>)}
        </Select>
        <Select aria-label="Sort by" className="md:w-48" value={sort} onChange={(e) => update("sort", e.target.value === "rank" ? "" : e.target.value)}>
          {Object.entries(SORTS).map(([k, s]) => <option key={k} value={k}>{s.label}</option>)}
        </Select>
      </div>

      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-44" />)}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState icon={<Landmark className="size-5" />} title="No universities match">
          Try another subject or clear the search.
        </EmptyState>
      ) : (
        <>
          <p className="mb-3 text-sm text-muted" aria-live="polite">{filtered.length} {filtered.length === 1 ? "university" : "universities"}</p>
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {filtered.map((u) => (
              <li key={u.id}>
                <Link to={`/universities/${u.id}`} className="flex h-full flex-col rounded-[var(--radius-panel)] border border-line bg-card p-5 transition-colors hover:border-ink/30">
                  <div className="flex items-start justify-between gap-3">
                    <p className="font-display text-[1.35rem] leading-snug font-semibold">{u.name}</p>
                    {u.qs_rank && <span className="num shrink-0 text-sm text-muted" title="QS World University Ranking">QS {u.qs_rank}</span>}
                  </div>
                  <p className="mt-1 text-sm text-muted">{u.city}, {countryLabel(u.country)}{u.type ? ` · ${u.type}` : ""}</p>
                  <p className="mt-3 line-clamp-2 text-[14px]">{u.subject_strengths.slice(0, 4).join(", ")}</p>
                  <dl className="mt-auto grid grid-cols-[1.4fr_1fr_1fr] gap-3 pt-5 text-[12.5px] text-muted">
                    <div><dt>Tuition from</dt><dd className="num text-[15px] font-semibold text-ink">{u.fee_from ? money(u.fee_from, currencyOf(u.country)) : "Ask"}</dd></div>
                    <div><dt>IELTS from</dt><dd className="num text-[15px] font-semibold text-ink">{u.ielts_from ?? "Varies"}</dd></div>
                    <div><dt>Marks from</dt><dd className="num text-[15px] font-semibold text-ink">{u.percent_from ? `${u.percent_from}%` : "Varies"}</dd></div>
                  </dl>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
