/*
 * frontend/src/events/bus.ts - the three event sources the war room can show (REQ-WEB-003, REQ-EVT-005).
 *
 * In:   live  - EventSource on /api/stream (app/events.py), "event: ps", gap refetch from /api/runs/{id}/events?after=N
 *       replay - a recorded run file (public/replay/*.json, written by tools/record_run.py), played at its own pace
 *       dev   - a dev fixture file (public/dev/*.json); must carry mode "dev_fixture" and a DEV- run id
 * Out:  dispatch({kind:"event", env}) in strict seq order, dispatch({kind:"connection", status}).
 * Used by: src/App.tsx.
 *
 * Every envelope is validated against contracts/events.schema.json first; an invalid one is dropped and counted.
 * Ordering is enforced here (buffer + refetch) and again in the reducer (which refuses gaps).
 */
import type { Action } from "../state/warroom";
import { validateEnvelope } from "./schema";
import type { Envelope, LedgerLine } from "./types";

export interface BusStats { received: number; rejected: number; refetches: number; lastError: string | null }

export interface RecordedRun {
  label: string; recorded_at: string; run_id: string; events: Envelope[]; ledger?: LedgerLine[];
  baseline?: { provider?: string; model?: string; answer: string } | null; detector?: string;
}

type Dispatch = (a: Action) => void;

/** Orders envelopes per run: drops duplicates, holds early ones and asks for the missing range. */
export class Sequencer {
  private last = new Map<string, number>();
  private held = new Map<string, Map<number, Envelope>>();
  constructor(private deliver: (e: Envelope) => void, private requestGap: (runId: string, after: number) => void) {}

  /** Forget a run, so that following it again replays it from its first event. */
  forget(runId: string): void {
    this.last.delete(runId);
    this.held.delete(runId);
  }

  lastSeq(runId: string): number {
    return this.last.get(runId) ?? 0;
  }

  push(env: Envelope): void {
    const last = this.lastSeq(env.run_id);
    if (env.seq <= last) return;
    if (env.seq > last + 1) {
      const h = this.held.get(env.run_id) ?? new Map();
      h.set(env.seq, env);
      this.held.set(env.run_id, h);
      this.requestGap(env.run_id, last);
      return;
    }
    this.last.set(env.run_id, env.seq);
    this.deliver(env);
    const h = this.held.get(env.run_id);
    while (h && h.has(this.lastSeq(env.run_id) + 1)) {
      const n = h.get(this.lastSeq(env.run_id) + 1)!;
      h.delete(n.seq);
      this.last.set(n.run_id, n.seq);
      this.deliver(n);
    }
  }
}

export class LiveSource {
  private es: EventSource | null = null;
  private seqr: Sequencer;
  private fetching = new Set<string>();
  stats: BusStats = { received: 0, rejected: 0, refetches: 0, lastError: null };

  constructor(private dispatch: Dispatch, private onStats: (s: BusStats) => void = () => {}) {
    this.seqr = new Sequencer((env) => dispatch({ kind: "event", env }), (run, after) => void this.refetch(run, after));
  }

  start(runId?: string): void {
    this.stop();
    if (runId) this.seqr.forget(runId);      // the screen was reset: the run must be delivered again from event 1
    this.dispatch({ kind: "connection", status: "connecting" });
    const url = runId ? `/api/stream?run_id=${encodeURIComponent(runId)}&after=0` : "/api/stream";
    const es = new EventSource(url);
    this.es = es;
    es.addEventListener("open", () => {
      this.dispatch({ kind: "connection", status: "connected" });
    });
    es.addEventListener("error", () => {
      // EventSource reconnects by itself; until then the screen freezes (REQ-WEB-015)
      this.dispatch({ kind: "connection", status: "lost" });
    });
    es.addEventListener("ps", (m) => this.accept((m as MessageEvent).data));
  }

  accept(raw: string): void {
    this.stats.received += 1;
    let parsed: unknown;
    try {
      parsed = JSON.parse(raw);
    } catch {
      this.reject("not JSON");
      return;
    }
    const v = validateEnvelope(parsed);
    if (!v.ok) {
      this.reject(v.errors.join("; "));
      return;
    }
    this.seqr.push(v.env);
    this.onStats({ ...this.stats });
  }

  private reject(why: string) {
    this.stats.rejected += 1;
    this.stats.lastError = why;
    this.onStats({ ...this.stats });
  }

  async refetch(runId: string, after: number): Promise<void> {
    if (this.fetching.has(runId)) return;
    this.fetching.add(runId);
    this.stats.refetches += 1;
    try {
      const r = await fetch(`/api/runs/${encodeURIComponent(runId)}/events?after=${after}`);
      if (!r.ok) throw new Error(`refetch ${r.status}`);
      const j = (await r.json()) as { events: unknown[] };
      for (const e of j.events) {
        const v = validateEnvelope(e);
        if (v.ok) this.seqr.push(v.env);
        else this.reject(v.errors.join("; "));
      }
    } catch (e) {
      this.stats.lastError = String(e);
    } finally {
      this.fetching.delete(runId);
      this.onStats({ ...this.stats });
    }
  }

  stop(): void {
    this.es?.close();
    this.es = null;
  }
}

/** Plays a recorded run. Timing follows the recorded timestamps, squeezed into [minMs, maxMs] per step / speed. */
export class ReplaySource {
  private timer: ReturnType<typeof setTimeout> | null = null;
  private i = 0;
  stats: BusStats = { received: 0, rejected: 0, refetches: 0, lastError: null };

  constructor(private dispatch: Dispatch, private onStats: (s: BusStats) => void = () => {}, private minMs = 40, private maxMs = 900) {}

  static async load(url: string): Promise<RecordedRun> {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`could not load ${url}: ${r.status}`);
    return (await r.json()) as RecordedRun;
  }

  play(run: RecordedRun, speed = 1, expectMode: "replay" | "dev_fixture" = "replay"): void {
    this.stop();
    const first = run.events[0];
    if (!first || first.type !== "run.started" || (first.payload as { mode?: string }).mode !== expectMode) {
      this.stats.lastError = `file is not a ${expectMode} recording (first event must be run.started, mode ${expectMode})`;
      this.onStats({ ...this.stats });
      return;
    }
    if (expectMode === "dev_fixture" && !run.run_id.startsWith("DEV-")) {
      this.stats.lastError = "dev fixtures must use a DEV- run id";
      this.onStats({ ...this.stats });
      return;
    }
    this.dispatch({ kind: "connection", status: "connected" });
    this.i = 0;
    const step = () => {
      const e = run.events[this.i];
      if (!e) return;
      this.stats.received += 1;
      const v = validateEnvelope(e);
      if (v.ok) this.dispatch({ kind: "event", env: v.env });
      else {
        this.stats.rejected += 1;
        this.stats.lastError = v.errors.join("; ");
      }
      this.onStats({ ...this.stats });
      this.i += 1;
      const n = run.events[this.i];
      if (!n) return;
      const gap = Date.parse(n.ts) - Date.parse(e.ts);
      const ms = Math.min(this.maxMs, Math.max(this.minMs, Number.isFinite(gap) ? gap : this.minMs)) / speed;
      this.timer = setTimeout(step, ms);
    };
    step();
  }

  stop(): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
  }
}
