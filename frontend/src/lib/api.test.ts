import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, wsUrl } from "./api";

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("sends cookies, JSON body and unwraps the user", async () => {
    const fetch = vi.fn().mockResolvedValue(json(200, { user: { id: "u1", name: "Asha" } }));
    vi.stubGlobal("fetch", fetch);
    const user = await api.auth.login("a@b.co", "secret123");
    expect(user).toEqual({ id: "u1", name: "Asha" });
    const [url, init] = fetch.mock.calls[0]!;
    expect(url).toBe("/api/auth/login");
    expect(init).toMatchObject({ method: "POST", credentials: "include" });
    expect(JSON.parse(init.body)).toEqual({ email: "a@b.co", password: "secret123" });
  });

  it("parses the error envelope including field errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(409, { error: { code: "email_taken", message: "Email in use", fields: { email: "Already registered" } } })));
    const err = await api.auth.signup({ name: "A", email: "a@b.co", password: "12345678" }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 409, code: "email_taken", message: "Email in use", fields: { email: "Already registered" } });
  });

  it("maps FastAPI's 422 detail list onto field errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(422, { detail: [{ loc: ["body", "gpa_percent"], msg: "must be ≤ 100" }] })));
    const err = await api.me.updateProfile({ gpa_percent: 140 }).catch((e) => e);
    expect(err).toMatchObject({ status: 422, code: "validation_error", fields: { gpa_percent: "must be ≤ 100" } });
  });

  it("turns a failed fetch into a network error with a readable message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const err = await api.catalog.fx().catch((e) => e);
    expect(err).toMatchObject({ status: 0, code: "network" });
    expect(err.message).toMatch(/can't reach the server/i);
  });

  it("gives a generic message for a 500 without a body", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("oops", { status: 500 })));
    const err = await api.catalog.cities().catch((e) => e);
    expect(err).toMatchObject({ status: 500 });
    expect(err.message).toMatch(/server hit a problem/i);
  });

  it("drops empty query params and returns undefined on 204", async () => {
    const fetch = vi.fn().mockResolvedValueOnce(json(200, { items: [] })).mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetch);
    await api.console.leads({ q: "", sort: "score", page: 2, status: undefined });
    expect(fetch.mock.calls[0]![0]).toBe("/api/console/leads?sort=score&page=2");
    await expect(api.console.deleteEntry("e1")).resolves.toBeUndefined();
  });

  it("derives the websocket URL from the page origin", () => {
    expect(wsUrl("/console/live")).toBe(`ws://${window.location.host}/api/console/live`);
    expect(wsUrl("/console/live", "a b")).toBe(`ws://${window.location.host}/api/console/live?ticket=a%20b`);
  });
});
