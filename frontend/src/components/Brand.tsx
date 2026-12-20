import { Link } from "react-router-dom";
import { cn } from "@/lib/cn";

export function Brand({ tone = "ink", to = "/" }: { tone?: "ink" | "paper"; to?: string }) {
  return (
    <Link to={to} className="group inline-flex items-center gap-2.5" aria-label="Fateh AI home">
      <svg viewBox="0 0 64 64" className="size-8 shrink-0" aria-hidden>
        <rect width="64" height="64" rx="14" fill={tone === "ink" ? "#14213a" : "#f5f0e6"} />
        <path d="M22 47V17h22v5H28v8h13v5H28v12z" fill={tone === "ink" ? "#e7cf9b" : "#14213a"} />
        <circle cx="46" cy="44" r="3" fill="#a87b2f" />
      </svg>
      <span className={cn("font-display text-[1.35rem] leading-none font-semibold tracking-tight", tone === "ink" ? "text-ink" : "text-paper")}>
        Fateh <span className="font-medium italic text-brass">AI</span>
      </span>
    </Link>
  );
}
