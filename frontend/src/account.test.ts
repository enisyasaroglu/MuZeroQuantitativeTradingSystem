import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { loadAccount } from "./account";
import { getSession, setSession } from "./api";

const answer = (status: number, body: unknown) =>
  vi.stubGlobal("fetch", async () => new Response(JSON.stringify(body), { status }));

beforeEach(() => {
  const kept = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => void kept.set(k, v),
    removeItem: (k: string) => void kept.delete(k),
  });
  setSession("my-session");
});
afterEach(() => vi.unstubAllGlobals());

describe("checking who is signed in", () => {
  it("keeps the session through a short server problem", async () => {
    answer(503, { detail: "busy" });
    await expect(loadAccount()).rejects.toThrow("busy");
    vi.stubGlobal("fetch", async () => { throw new TypeError("Failed to fetch"); });
    await expect(loadAccount()).rejects.toThrow("Failed to fetch");
    expect(getSession()).toBe("my-session");
  });

  it("forgets a session the server no longer accepts", async () => {
    answer(401, { detail: "Sign in to make changes" });
    expect(await loadAccount()).toBeNull();
    expect(getSession()).toBe("");
  });
});
