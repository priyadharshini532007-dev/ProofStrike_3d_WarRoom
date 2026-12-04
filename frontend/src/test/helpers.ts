/* frontend/src/test/helpers.ts - shared test data: the recorded live run as reducer state, and a fetch stub. */
import { vi } from "vitest";
import type { Envelope, LedgerLine } from "../events/types";
import { initialState, reduce, type WarRoomState } from "../state/warroom";
import run from "./fixtures/run.json";

export const RUN_ID = run.run_id;
export const EVENTS = run.events as unknown as Envelope[];
export const LEDGER = run.ledger as unknown as LedgerLine[];

/** Reducer state after the first `n` events of the recorded run (all of them by default). */
export function runState(n = EVENTS.length, source: "live" | "replay" = "live"): WarRoomState {
  let s = reduce(initialState(), { kind: "source", source: { kind: source, label: source === "live" ? "LIVE" : "REPLAY" } });
  for (const env of EVENTS.slice(0, n)) s = reduce(s, { kind: "event", env });
  return s;
}

type Route = unknown | ((url: string, init?: RequestInit) => unknown);
/** Stub fetch: the first route whose key is contained in the URL answers (status 200 JSON, or {status, body}). */
export function mockFetch(routes: Record<string, Route>) {
  const calls: { url: string; init?: RequestInit }[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init });
    const key = Object.keys(routes).sort((a, b) => b.length - a.length).find((k) => url.includes(k));
    if (key === undefined) return new Response(JSON.stringify({ detail: `no route for ${url}` }), { status: 404 });
    let v = routes[key];
    if (typeof v === "function") v = await (v as (u: string, i?: RequestInit) => unknown)(url, init);
    const r = v as { status?: number; body?: unknown };
    if (r && typeof r === "object" && "status" in r && typeof r.status === "number")
      return new Response(JSON.stringify(r.body ?? {}), { status: r.status });
    return new Response(JSON.stringify(v), { status: 200 });
  });
  vi.stubGlobal("fetch", fn);
  return calls;
}

export const tick = (ms = 0) => new Promise((r) => setTimeout(r, ms));
