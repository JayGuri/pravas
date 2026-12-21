import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Award } from "lucide-react";
import { api } from "@/lib/api";
import { COUNTRIES } from "@/lib/countries";
import { EmptyState, ErrorState, PageHeader, Segmented, Select, Skeleton } from "@/components/ui";
import { ScholarshipCard } from "@/components/ScholarshipCard";

export default function Scholarships() {
  const [country, setCountry] = useState("all");
  const [level, setLevel] = useState("");
  const [funding, setFunding] = useState("all");
  const { data, isPending, error, refetch } = useQuery({ queryKey: ["scholarships"], queryFn: () => api.catalog.scholarships() });

  const levels = useMemo(() => [...new Set((data ?? []).flatMap((s) => s.level_of_study))].sort(), [data]);
  const items = useMemo(
    () =>
      (data ?? [])
        .filter((s) => country === "all" || s.country === country)
        .filter((s) => !level || s.level_of_study.includes(level))
        .filter((s) => funding === "all" || s.funding_level === funding)
        .sort((a, b) => Number(b.funding_level === "full") - Number(a.funding_level === "full")),
    [data, country, level, funding],
  );

  return (
    <div className="mx-auto max-w-6xl px-5 py-10 lg:py-14">
      <PageHeader title="Scholarships" description="Awards open to Indian students. Signed-in students see which ones match their profile." />
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <Segmented label="Country" value={country} onChange={setCountry} options={[{ value: "all", label: "All" }, ...COUNTRIES.map((c) => ({ value: c.value, label: c.value === "UAE" ? "Dubai" : c.value }))]} />
        <Segmented label="Funding" value={funding} onChange={setFunding} options={[{ value: "all", label: "Any funding" }, { value: "full", label: "Fully funded" }, { value: "partial", label: "Partial" }]} />
        <Select aria-label="Level of study" className="w-48" value={level} onChange={(e) => setLevel(e.target.value)}>
          <option value="">Any level</option>
          {levels.map((l) => <option key={l} value={l}>{l}</option>)}
        </Select>
      </div>
      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : isPending ? (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-56" />)}</div>
      ) : items.length === 0 ? (
        <EmptyState icon={<Award className="size-5" />} title="No scholarships match these filters">Widen the level or funding filter.</EmptyState>
      ) : (
        <ul className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {items.map((s) => <li key={s.id}><ScholarshipCard s={s} heading="h2" /></li>)}
        </ul>
      )}
    </div>
  );
}
