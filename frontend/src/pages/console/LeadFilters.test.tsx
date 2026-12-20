import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { parseLeadsQuery, toApiQuery, toSearchParams, updateLeadsQuery, type LeadsQuery } from "@/lib/leadsQuery";
import { LeadFilters } from "./Leads";

const base = parseLeadsQuery(new URLSearchParams());

describe("leads query", () => {
  it("defaults to score order, everyone, page 1", () => {
    expect(base).toEqual({ q: "", classification: "", status: "", assigned: "any", sort: "score", page: 1 });
  });
  it("drops invalid values from a hand-edited URL", () => {
    expect(parseLeadsQuery(new URLSearchParams("classification=Lukewarm&status=x&page=-3&sort=name"))).toEqual(base);
  });
  it("round-trips through the URL, omitting defaults", () => {
    const q: LeadsQuery = { q: "pune", classification: "Hot", status: "new", assigned: "me", sort: "recent", page: 3 };
    expect(parseLeadsQuery(toSearchParams(q))).toEqual(q);
    expect(toSearchParams(base).toString()).toBe("");
  });
  it("resets to page 1 when a filter changes, but not when paging", () => {
    const onPage4 = { ...base, page: 4 };
    expect(updateLeadsQuery(onPage4, { status: "lost" }).page).toBe(1);
    expect(updateLeadsQuery(onPage4, { page: 5 }).page).toBe(5);
  });
  it("builds the API request with page size and without empty filters", () => {
    expect(toApiQuery({ ...base, classification: "Warm" })).toEqual({ sort: "score", page: 1, limit: 20, assigned: "any", classification: "Warm" });
  });
});

describe("LeadFilters", () => {
  it("applies classification and status selections", async () => {
    const onChange = vi.fn();
    render(<LeadFilters query={base} onChange={onChange} />);
    await userEvent.selectOptions(screen.getByLabelText("Classification"), "Hot");
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ classification: "Hot", page: 1 }));
    await userEvent.selectOptions(screen.getByLabelText("Status"), "qualified");
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ status: "qualified" }));
  });

  it("searches on Enter and toggles sort and ownership", async () => {
    const onChange = vi.fn();
    render(<LeadFilters query={base} onChange={onChange} />);
    await userEvent.type(screen.getByRole("searchbox", { name: "Search leads" }), "asha{Enter}");
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ q: "asha" }));
    await userEvent.click(screen.getByRole("radio", { name: "Recent" }));
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ sort: "recent" }));
    await userEvent.click(screen.getByRole("radio", { name: "Mine" }));
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ assigned: "me" }));
  });
});
