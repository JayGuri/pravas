import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { TurnBubble } from "./domain";

const at = "2026-12-01T10:30:00Z";

describe("TurnBubble", () => {
  it("labels the speaker for screen readers", () => {
    render(<TurnBubble turn={{ role: "user", text: "Hi there", at }} />);
    expect(screen.getByText("You:")).toHaveClass("sr-only");
    expect(screen.getByText("Hi there")).toBeInTheDocument();
  });

  it("shows source chips on a grounded assistant reply", () => {
    render(<TurnBubble turn={{ role: "assistant", text: "Tuition is about £31,000.", at, grounded: true, sources: [{ id: "k1", title: "University of Leeds" }, { id: "k2", title: "UK visa funds" }] }} />);
    expect(screen.getByText("Priya:")).toBeInTheDocument();
    expect(screen.getByText("University of Leeds")).toBeInTheDocument();
    expect(screen.getByText("UK visa funds")).toBeInTheDocument();
    expect(screen.queryByText(/passed to a counsellor/i)).not.toBeInTheDocument();
  });

  it("marks an ungrounded reply as passed to a counsellor instead of listing sources", () => {
    render(<TurnBubble turn={{ role: "assistant", text: "I'll check with a counsellor.", at, grounded: false, sources: [] }} />);
    expect(screen.getByText(/passed to a counsellor/i)).toBeInTheDocument();
  });

  it("never shows source chips on the student's own message", () => {
    render(<TurnBubble turn={{ role: "user", text: "Fees?", at, sources: [{ id: "k1", title: "Leak" }] }} />);
    expect(screen.queryByText("Leak")).not.toBeInTheDocument();
  });
});
