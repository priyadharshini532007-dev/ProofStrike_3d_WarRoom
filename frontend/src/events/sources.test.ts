// @vitest-environment jsdom
// The live and replay event sources, the UI phase store and the API client's error and upload paths.
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import { phaseOf, useUi } from "../state/ui";
import type { Action } from "../state/warroom";
import { EVENTS, LEDGER, RUN_ID, mockFetch, runState, tick } from "../test/helpers";
import { LiveSource, ReplaySource } from "./bus";

class FakeES {
  static last: FakeES;
  handlers: Record<string, (m: unknown) => void> = {};
  closed = false;
  constructor(public url: string) { FakeES.last = this; }
  addEventListener(t: string, f: (m: unknown) => void) { this.handlers[t] = f; }
  close() { this.closed = true; }
}

afterEach(() => vi.useRealTimers());

describe("LiveSource", () => {
  it("connects, accepts, rejects, fills gaps and reports a lost stream", async () => {
    vi.stubGlobal("EventSource", FakeES);
    const acts: Action[] = [];
    const stats: unknown[] = [];
    const src = new LiveSource((a) => acts.push(a), (s) => stats.push(s));
    src.start(RUN_ID);
    expect(FakeES.last.url).toContain("run_id=");
    FakeES.last.handlers.open({});
    FakeES.last.handlers.error({});
    expect(acts.map((a) => (a.kind === "connection" ? a.status : a.kind))).toEqual(["connecting", "connected", "lost"]);
    src.accept("not json");
    src.accept(JSON.stringify({ hello: 1 }));
    expect(src.stats.rejected).toBe(2);
    FakeES.last.handlers.ps({ data: JSON.stringify(EVENTS[0]) });
    // event 3 arrives before 2: the gap is refetched (one bad envelope included)
    mockFetch({ "/events?after=1": { events: [EVENTS[1], { bad: true }] } });
    src.accept(JSON.stringify(EVENTS[2]));
    await tick(10);
    expect(acts.filter((a) => a.kind === "event")).toHaveLength(3);
    expect(src.stats.refetches).toBe(1);
    // a refetch that fails is recorded, and a second request for the same run while one is running is skipped
    mockFetch({ "/events": { status: 500, body: {} } });
    const p = src.refetch(RUN_ID, 3);
    await src.refetch(RUN_ID, 3);
    await p;
    expect(src.stats.lastError).toMatch(/refetch 500/);
    src.start();
    expect(FakeES.last.url).toBe("/api/stream");
    src.stop();
    expect(FakeES.last.closed).toBe(true);
    new LiveSource(() => {}).accept("x"); // default onStats
  });

  it("delivers a run again from its first event when it is followed a second time", () => {
    vi.stubGlobal("EventSource", FakeES);
    const acts: Action[] = [];
    const src = new LiveSource((a) => acts.push(a));
    for (let i = 0; i < 2; i++) {
      src.start(RUN_ID);
      src.accept(JSON.stringify(EVENTS[0]));
    }
    expect(acts.filter((a) => a.kind === "event")).toHaveLength(2);
    src.stop();
  });
});

describe("ReplaySource", () => {
  const asReplay = [{ ...EVENTS[0], payload: { ...(EVENTS[0].payload as object), mode: "replay" } }, ...EVENTS.slice(1)] as typeof EVENTS;
  const rec = (events = asReplay) => ({ label: "r", recorded_at: "", run_id: RUN_ID, events, ledger: LEDGER });

  it("plays a recording at its own pace and drops invalid envelopes", async () => {
    vi.useFakeTimers();
    const acts: Action[] = [];
    const src = new ReplaySource((a) => acts.push(a), undefined, 1, 2);
    src.play(rec([...asReplay.slice(0, 3), { ...EVENTS[3], seq: -1 } as never, { ...EVENTS[4], ts: "x" }]), 2);
    await vi.runAllTimersAsync();
    expect(acts.filter((a) => a.kind === "event").length + src.stats.rejected).toBe(5);
    expect(src.stats.rejected).toBeGreaterThanOrEqual(1);
    src.stop();
  });

  it("refuses files that are not recordings, and dev fixtures without a DEV- id", async () => {
    const src = new ReplaySource(() => {});
    src.play(rec([]));
    expect(src.stats.lastError).toMatch(/not a replay recording/);
    const dev = { ...EVENTS[0], payload: { ...(EVENTS[0].payload as object), mode: "dev_fixture" } };
    src.play(rec([dev]), 1, "dev_fixture");
    expect(src.stats.lastError).toMatch(/DEV-/);
    mockFetch({ "/replay/ok.json": rec(), "/replay/no.json": { status: 404, body: {} } });
    expect((await ReplaySource.load("/replay/ok.json")).run_id).toBe(RUN_ID);
    await expect(ReplaySource.load("/replay/no.json")).rejects.toThrow(/404/);
  });
});

describe("ui store", () => {
  it("phase follows the reducer once a run is known", () => {
    const u = useUi.getState();
    u.setLocal("VALIDATING");
    u.setDock(false);
    u.setInspect("scout");
    u.setDashboard(true);
    expect(useUi.getState()).toMatchObject({ local: "VALIDATING", dockOpen: false, inspect: "scout", dashboard: true });
    const idle = runState(0);
    expect(phaseOf("IDLE", idle)).toBe("IDLE");
    expect(phaseOf("IDLE", runState(3))).toBe("RUNNING");
    expect(phaseOf("IDLE", runState())).toBe("COMPLETED");
    expect(phaseOf("IDLE", { ...idle, run: { ...idle.run, status: "error" } })).toBe("ERROR");
  });
});

describe("api client", () => {
  it("calls every route and turns errors into messages", async () => {
    const calls = mockFetch({
      "/api/session": (_u: string, i?: RequestInit) => (i?.method === "DELETE" ? {} : { profile: { id: "P-1" } }),
      "/api/profiles": { profiles: [] },
      "/api/worlds": { worlds: [], world: { id: "W" } },
      "/api/runs/R-1/explain": { run_id: "R-1" },
      "/api/runs/R-1/outcome": {},
      "/api/runs/R-1/baseline": { statements: [] },
      "/api/runs/R-1/approval": {},
      "/api/runs/R-1": { run: { status: "finished" } },
      "/api/runs/R-2": { run: { status: "running" } },
      "/api/runs": { runs: [] },
      "/api/strategy/model": { n: 0 },
      "/api/kb/lookup": { subject: "cannon" },
      "/api/kb": { coverage: {} },
      "/api/agents": { runs: 2, generated_at: "t", agents: { scout: { key: "scout" } } },
      "/api/health": { ok: true },
      "/api/about": { disclaimer: "d" },
      "/api/rules": { version: "v" },
      "/api/facts/B-1/correct": {},
      "/api/ledger/verify": { ok: true },
      "/api/ledger/lines": { lines: [] },
      "/api/err/text": { status: 409, body: { detail: "busy" } },
    });
    expect(await api.session()).toEqual({ id: "P-1" });
    await api.profiles();
    await api.signIn({ name: "a" });
    await api.signOut();
    await api.worlds();
    await api.createWorld({ name: "w", role: "player", source: "starter" });
    await api.world("W-1");
    await api.explainPlace("W-1", "cannon", 1, 2);
    await api.act("W-1", { type: "place" });
    await api.attack("W-1", "W-2");
    await api.explainRun("R-1");
    await api.reportOutcome("R-1", 1, 50, "");
    await api.strategyModel();
    await api.kb();
    await api.kbLookup("cannon", "range", 13);
    await api.kbLookup("cannon", "range");
    expect((await api.agent("scout")).runs).toBe(2);
    await api.health();
    await api.about();
    await api.rules();
    await api.runs();
    expect((await api.waitRun("R-1", 1)).status).toBe("finished");
    await expect(api.waitRun("R-2", 1, 0)).rejects.toThrow(/did not finish/);
    await api.correct("B-1", { run_id: "R-1", kind: "remove" });
    await api.verifyServer("R-1");
    await api.ledgerLines();
    await api.baseline("R-1");
    await api.approve("R-1", "approved", "");
    expect(calls.length).toBeGreaterThan(25);

    mockFetch({
      "/api/session": { status: 401, body: {} },
      "/api/profiles": { status: 422, body: { detail: [{ msg: "bad" }] } },
      "/api/rules": { status: 500, body: { error: "x" } },
    });
    expect(await api.session()).toBeNull();
    await expect(api.profiles()).rejects.toThrow(/bad/);
    await expect(api.rules()).rejects.toThrow(/error/);
    vi.stubGlobal("fetch", vi.fn(async () => new Response("<html>", { status: 502 })));
    await expect(api.health()).rejects.toThrow("502");
    return;
    await expect(api.rules()).rejects.toThrow(/error/);
  });

  it("uploads with progress and reports upload failures", async () => {
    type X = { status: number; responseText: string; onload?: () => void; onerror?: () => void; upload: { onprogress?: (e: unknown) => void }; sent?: FormData };
    const made: X[] = [];
    let reply: { status: number; text: string } | "neterr" = { status: 200, text: JSON.stringify({ run_id: "R-1", stream: "s", source: null }) };
    class FakeXHR {
      status = 0; responseText = ""; upload: X["upload"] = {}; onload?: () => void; onerror?: () => void; sent?: FormData;
      open() {}
      send(fd: FormData) {
        this.sent = fd;
        made.push(this as unknown as X);
        this.upload.onprogress?.({ lengthComputable: true, loaded: 5, total: 10 });
        this.upload.onprogress?.({ lengthComputable: false, loaded: 5, total: 10 });
        if (reply === "neterr") return this.onerror?.();
        this.status = reply.status;
        this.responseText = reply.text;
        this.onload?.();
      }
    }
    vi.stubGlobal("XMLHttpRequest", FakeXHR);
    const prog: number[] = [];
    const img = new File(["x"], "a.png", { type: "image/png" });
    const r = await api.startRun(img, 13, [[1, 2], [3, 4]], (p) => prog.push(p));
    expect(r.run_id).toBe("R-1");
    expect(prog).toEqual([50]);
    expect(made[0].sent!.get("taps")).toBe("[[1,2],[3,4]]");
    await api.startRun(new File(["x"], "v.mp4", { type: "video/mp4" }), 13, null);
    expect(made[1].sent!.has("video")).toBe(true);
    reply = { status: 415, text: JSON.stringify({ detail: "not an image" }) };
    await expect(api.startRun(img, 13, null)).rejects.toThrow("not an image");
    reply = { status: 422, text: JSON.stringify({ detail: [{ msg: "th" }] }) };
    await expect(api.startRun(img, 13, null)).rejects.toThrow(/th/);
    reply = { status: 500, text: "oops" };
    await expect(api.startRun(img, 13, null)).rejects.toThrow("500");
    reply = "neterr";
    await expect(api.startRun(img, 13, null)).rejects.toThrow(/not reachable/);
  });
});
