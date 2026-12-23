import type { Slot } from "@/lib/types";
import { time } from "@/lib/format";
import { cn } from "@/lib/cn";

/** Radio grid of time slots. Taken slots stay visible but disabled so the day's shape is clear. */
export function SlotPicker({ slots, value, onChange, timezone, staffed = true }: { slots: Slot[]; staffed?: boolean; value: string | null; onChange: (startsAt: string) => void; timezone?: string }) {
  if (!staffed) return <p className="text-sm text-muted">No counsellor is taking sessions right now, so there are no times to book. Priya can still answer your questions.</p>;
  if (slots.length === 0) return <p className="text-sm text-muted">No sessions run on this day. Pick a weekday.</p>;
  const open = slots.filter((s) => s.available).length;
  return (
    <fieldset>
      <legend className="mb-2 text-[13px] text-muted">
        {open === 0 ? "Every slot on this day is booked. Try another date" : `${open} of ${slots.length} times free`}
        {timezone && <span>. Times are {timezone.replace("_", " ")}.</span>}
      </legend>
      <div className="grid grid-cols-3 gap-2 sm:grid-cols-4 lg:grid-cols-6">
        {slots.map((s) => {
          const on = value === s.starts_at;
          return (
            <label
              key={s.starts_at}
              className={cn(
                "num flex h-10 items-center justify-center rounded-[var(--radius-control)] border text-sm transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-brass",
                !s.available && "cursor-not-allowed border-dashed border-line text-faint line-through",
                s.available && !on && "cursor-pointer border-line-strong bg-card hover:border-ink/50",
                on && "border-ink bg-ink text-paper",
              )}
            >
              <input type="radio" name="slot" className="sr-only" value={s.starts_at} checked={on} disabled={!s.available} onChange={() => onChange(s.starts_at)} />
              {time(s.starts_at)}
              {!s.available && <span className="sr-only"> (booked)</span>}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
