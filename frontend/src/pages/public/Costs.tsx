import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { countryLabel } from "@/lib/countries";
import { date, lakh, money } from "@/lib/format";
import type { Estimate } from "@/lib/types";
import { Badge, ErrorState, Field, PageHeader, Panel, PanelHeader, Segmented, Select, Skeleton } from "@/components/ui";

type Tier = "min" | "realistic" | "comfortable";
const TIERS: { value: Tier; label: string }[] = [
  { value: "min", label: "Frugal" },
  { value: "realistic", label: "Realistic" },
  { value: "comfortable", label: "Comfortable" },
];

function EstimateView({ e }: { e: Estimate }) {
  const rows = [
    { label: "Tuition (first year)", v: e.tuition },
    { label: `Living costs (${e.months_living} months)`, v: e.living },
    { label: "Visa and health surcharge", v: e.visa_and_health },
  ];
  return (
    <div>
      <dl className="divide-y divide-line">
        {rows.map((r) => (
          <div key={r.label} className="flex items-baseline justify-between gap-4 py-3">
            <dt className="text-muted">{r.label}</dt>
            <dd className="num font-medium">{money(r.v, e.currency)}</dd>
          </div>
        ))}
        <div className="flex items-baseline justify-between gap-4 py-4">
          <dt className="font-medium">First-year total</dt>
          <dd className="text-right">
            <span className="num block font-display text-[2rem] leading-none font-semibold">{lakh(e.total_inr)}</span>
            <span className="num text-sm text-muted">{money(e.total, e.currency)} at ₹{e.fx_rate.toFixed(2)}</span>
          </dd>
        </div>
      </dl>
      {e.breakdown_note && <p className="mt-2 text-[13px] text-muted">{e.breakdown_note}</p>}
    </div>
  );
}

export default function Costs() {
  const [params, setParams] = useSearchParams();
  const uniId = params.get("university") ?? "";
  const [course, setCourse] = useState("");
  const [tier, setTier] = useState<Tier>("realistic");

  const unis = useQuery({ queryKey: ["universities"], queryFn: () => api.catalog.universities() });
  const uni = useQuery({ queryKey: ["university", uniId], queryFn: () => api.catalog.university(uniId), enabled: Boolean(uniId) });
  const fx = useQuery({ queryKey: ["fx"], queryFn: api.catalog.fx, staleTime: 10 * 60_000 });
  const cities = useQuery({ queryKey: ["cities"], queryFn: api.catalog.cities });
  const estimate = useQuery({
    queryKey: ["estimate", uniId, course, tier],
    queryFn: () => api.catalog.estimate({ university_id: uniId, course_name: course || undefined, tier }),
    enabled: Boolean(uniId),
  });

  const sorted = useMemo(() => [...(unis.data ?? [])].sort((a, b) => a.name.localeCompare(b.name)), [unis.data]);

  return (
    <div className="mx-auto max-w-6xl px-5 py-10 lg:py-14">
      <PageHeader
        title="Cost calculator"
        description="Estimate your first year abroad: tuition, living costs and visa charges, converted to rupees at the current exchange rate."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[22rem_1fr]">
        <Panel className="h-fit p-5">
          <div className="space-y-5">
            <Field label="University">
              {(p) => (
                <Select
                  {...p}
                  value={uniId}
                  onChange={(e) => {
                    setCourse("");
                    setParams(e.target.value ? { university: e.target.value } : {}, { replace: true });
                  }}
                  disabled={unis.isPending}
                >
                  <option value="">Choose a university</option>
                  {sorted.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
                </Select>
              )}
            </Field>
            <Field label="Course" optional hint={uniId ? undefined : "Choose a university first."}>
              {(p) => (
                <Select {...p} value={course} onChange={(e) => setCourse(e.target.value)} disabled={!uni.data?.courses?.length}>
                  <option value="">Typical course fee</option>
                  {uni.data?.courses?.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
                </Select>
              )}
            </Field>
            <div>
              <p className="mb-1.5 text-[13px] font-medium">Lifestyle</p>
              <Segmented label="Lifestyle" value={tier} onChange={setTier} options={TIERS} />
            </div>
          </div>
          {fx.data && (
            <div className="mt-6 border-t border-line pt-4 text-[13px] text-muted">
              <p className="num">£1 = ₹{fx.data.rates.GBP.toFixed(2)} · €1 = ₹{fx.data.rates.EUR.toFixed(2)}{fx.data.rates.AED ? ` · AED 1 = ₹${fx.data.rates.AED.toFixed(2)}` : ""}</p>
              <p className="mt-1">
                {fx.data.source}
                {fx.data.fetched_at && `, updated ${date(fx.data.fetched_at)}`}
                {fx.data.stale && <Badge tone="brass" className="ml-2">May be out of date</Badge>}
              </p>
            </div>
          )}
        </Panel>

        <Panel>
          <PanelHeader title={uni.data ? uni.data.name : "Your estimate"} description={uni.data ? `${uni.data.city}, ${countryLabel(uni.data.country)}` : undefined} />
          <div className="px-5 py-4">
            {!uniId ? (
              <p className="py-8 text-center text-muted">Choose a university to see a first-year estimate.</p>
            ) : estimate.error ? (
              <ErrorState error={estimate.error} onRetry={() => estimate.refetch()} title="Couldn't calculate this estimate" />
            ) : estimate.isPending ? (
              <div className="space-y-3 py-2">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-8" />)}</div>
            ) : (
              <EstimateView e={estimate.data} />
            )}
          </div>
        </Panel>
      </div>

      <section className="mt-12" aria-labelledby="cities">
        <h2 id="cities" className="text-[1.9rem]">Monthly living costs by city</h2>
        <p className="mt-1 text-muted">Rent, food, transport and bills for one student.</p>
        <Panel className="mt-5 overflow-x-auto">
          {cities.error ? (
            <ErrorState error={cities.error} onRetry={() => cities.refetch()} />
          ) : cities.isPending ? (
            <div className="space-y-2 p-5">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-7" />)}</div>
          ) : (
            <table className="w-full min-w-[34rem] text-sm">
              <thead className="text-left text-[12.5px] text-muted">
                <tr className="border-b border-line">
                  <th scope="col" className="px-5 py-2.5 font-medium">City</th>
                  {TIERS.map((t) => <th key={t.value} scope="col" className="px-5 py-2.5 text-right font-medium">{t.label}</th>)}
                </tr>
              </thead>
              <tbody>
                {cities.data?.map((c) => (
                  <tr key={c.id} className="border-b border-line/70 last:border-0">
                    <th scope="row" className="px-5 py-3 text-left font-medium">{c.city} <span className="font-normal text-muted">· {countryLabel(c.country)}</span></th>
                    {TIERS.map((t) => <td key={t.value} className="num px-5 py-3 text-right">{money(c.monthly[t.value], c.currency)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Panel>
      </section>
    </div>
  );
}
