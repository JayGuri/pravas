import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SlotPicker } from "./SlotPicker";

const slots = [
  { starts_at: "2026-12-21T04:30:00Z", available: true },
  { starts_at: "2026-12-21T05:00:00Z", available: false },
  { starts_at: "2026-12-21T05:30:00Z", available: true },
];

describe("SlotPicker", () => {
  it("lists free and booked slots, with booked ones disabled", () => {
    render(<SlotPicker slots={slots} value={null} onChange={() => {}} />);
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(3);
    expect(radios[1]).toBeDisabled();
    expect(screen.getByText(/2 of 3 times free/)).toBeInTheDocument();
    expect(screen.getByText("(booked)")).toBeInTheDocument();
  });

  it("reports the chosen slot", async () => {
    const onChange = vi.fn();
    render(<SlotPicker slots={slots} value={null} onChange={onChange} />);
    await userEvent.click(screen.getAllByRole("radio")[2]!);
    expect(onChange).toHaveBeenCalledWith("2026-12-21T05:30:00Z");
  });

  it("ignores clicks on booked slots", async () => {
    const onChange = vi.fn();
    render(<SlotPicker slots={slots} value={null} onChange={onChange} />);
    await userEvent.click(screen.getAllByRole("radio")[1]!);
    expect(onChange).not.toHaveBeenCalled();
  });

  it("explains an empty or fully booked day", () => {
    const { rerender } = render(<SlotPicker slots={[]} value={null} onChange={() => {}} />);
    expect(screen.getByText(/no sessions run on this day/i)).toBeInTheDocument();
    rerender(<SlotPicker slots={slots.map((s) => ({ ...s, available: false }))} value={null} onChange={() => {}} />);
    expect(screen.getByText(/every slot on this day is booked/i)).toBeInTheDocument();
  });

  it("says so when no counsellor takes sessions, instead of calling every slot booked", () => {
    render(<SlotPicker slots={[{ starts_at: "2026-12-24T04:30:00Z", available: false }]} staffed={false} value={null} onChange={() => {}} />);
    expect(screen.getByText(/No counsellor is taking sessions/)).toBeInTheDocument();
    expect(screen.queryByRole("radio")).toBeNull();
  });
});
