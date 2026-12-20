import type { Country } from "./types";

export const COUNTRIES: { value: Country; label: string; currency: "GBP" | "EUR" | "AED" }[] = [
  { value: "UK", label: "United Kingdom", currency: "GBP" },
  { value: "Ireland", label: "Ireland", currency: "EUR" },
  { value: "UAE", label: "Dubai (UAE)", currency: "AED" },
];

export const countryLabel = (c: string) => COUNTRIES.find((x) => x.value === c)?.label ?? c;
