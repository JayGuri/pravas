import { Link } from "react-router-dom";
import { cn } from "@/lib/cn";

export function Brand({ tone = "ink", to = "/" }: { tone?: "ink" | "paper"; to?: string }) {
  return (
    <Link to={to} className="group inline-flex items-center gap-2.5" aria-label="Pravas home">
      <svg viewBox="0 0 64 64" className="size-8 shrink-0" aria-hidden>
        <rect width="64" height="64" rx="14" fill={tone === "ink" ? "#10301f" : "#ffffff"} />
        <path fillRule="evenodd" d="M21 48V16h14.5C42.4 16 47 20.6 47 27s-4.6 11-11.5 11H28v10zm7-26v10h7c3.3 0 5.3-2 5.3-5s-2-5-5.3-5z" fill={tone === "ink" ? "#ffb81c" : "#10301f"} />
        <circle cx="46" cy="46" r="3" fill="#f26a0a" />
      </svg>
      <span className={cn("font-display text-[1.5rem] leading-none font-bold tracking-tight", tone === "ink" ? "text-ink" : "text-paper")}>
        Pravas
      </span>
    </Link>
  );
}
