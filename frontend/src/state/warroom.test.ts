// Reducer tests for every event type + duplicate, gap, error and no-event idle (REQ-TEST-001).
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { Envelope, EventType } from "../events/types";
import { AGENTS } from "../events/types";
import { initialState, reduce, visibleClaims, type WarRoomState } from "./warroom";
import { validateEnvelope } from "../events/schema";

const H = (c: string) => c.repeat(64);
let n = 0;
function ev(type: EventType, agent: Envelope["agent"], payload: object, seq: number, run = "R-20261204-0009", ledger = true): Envelope {
  n += 1;
  return {
    v: 1, seq, run_id: run, ts: `2026-12-04T10:00:${String(n % 60).padStart(2, "0")}Z`, type, agent, payload,
    ledger_seq: ledger ? seq : null, ledger_hash: ledger ? H("a") : null,
  };
}
const feed = (s: WarRoomState, es: Envelope[]) => es.reduce((acc, env) => reduce(acc, { kind: "event", env }), s);

const fact = { fact_id: "B-001", cls: "inferno_tower", level: null, tile: [10, 12], size: 2, conf: 0.9, status: "accepted" };
const claim = { claim_id: "C-001", agent: "tactician", template: "count", args: { cls: "inferno_tower", zone: "all", n: 1 }, cites: ["B-001"], text: "1 inferno" };
const verdict = { claim_id: "C-001", result: "struck", template_expr: "count(...) = 1", recomputed: "count(...) = 2", code_check: "disagree", reason: "2 found", checked_facts: ["B-001"] };

function fullRun(): Envelope[] {
  let q = 0;
  const s = () => ++q;
  return [
    ev("run.started", "system", { input_hash: H("b"), rules_version: "rp-x", mode: "live" }, s()),
    ev("agent.started", "scout", { agent: "scout" }, s(), undefined, false),
    ev("agent.progress", "scout", { agent: "scout", stage: "detecting", fraction: 0.5 }, s(), undefined, false),
    ev("scout.detection_done", "scout", { facts: [fact], image_hash: H("c"), model: "m", hidden_count: 0, grid_fit: { method: "two_tap", score: 1 }, count_warnings: [] }, s()),
    ev("scout.correction", "scout", { fact_id: "B-001", new_cls: "inferno_tower", new_status: "accepted" }, s()),
    ev("grid.ranges_ready", "scout", { rings: [{ fact_id: "B-001", radius_tiles: 9, rule_id: "R-013" }] }, s()),
    ev("facts.recorded", "scout", { count: 1, kinds: ["B"] }, s()),
    ev("agent.done", "scout", { agent: "scout", outputs: 1 }, s()),
    ev("tactician.claim", "tactician", claim, s()),
    ev("critic.objection", "critic", { claim_id: "C-001", kind: "rule_check", reason: "2 found", approximate: false }, s()),
    ev("verifier.vote", "reviewer", { claim_id: "C-001", vote: "not_supported", provider: "gemini", model: "g" }, s()),
    ev("gate.verdict", "reviewer", verdict, s()),
    ev("plan.reviewed", "reviewer", { accepted: 0, struck: 1, disputed: 0, plan_hash: H("d") }, s()),
    ev("ledger.appended", "ledger", { seq: 7, kind: "verdict", hash: H("e"), prev_hash: H("f") }, s()),
    ev("receipt.ready", "ledger", { receipt_hash: H("1"), fact_hashes: [H("2")], verdict_hashes: [H("3")], rules_hash: H("4") }, s()),
    ev("ledger.verify", "ledger", { ok: true, checked: 7 }, s()),
    ev("run.finished", "system", { duration_ms: 1234, receipt_hash: H("1") }, s()),
    ev("human.approval", "system", { decision: "approved", receipt_hash: H("1"), accepted: 0, struck: 1, disputed: 0 }, s()),
  ];
}

describe("warroom reducer", () => {
  it("no events: every agent idle, nothing on the battlefield", () => {
    const s = initialState();
    expect(AGENTS.every((a) => s.agents[a].status === "idle")).toBe(true);
    expect(s.factOrder).toEqual([]);
    expect(s.claimOrder).toEqual([]);
  });

  it("every event in the test run is contract-valid", () => {
    for (const e of fullRun()) expect(validateEnvelope(e).ok, e.type).toBe(true);
  });

  it("applies every event type", () => {
    const s = feed(initialState(), fullRun());
    expect(s.mode).toBe("live");
    expect(s.agents.scout.status).toBe("done");
    expect(s.agents.scout.outputs).toBe(1);
    expect(s.facts["B-001"].tile).toEqual([10, 12]);
    expect(s.rings).toHaveLength(1);
    expect(s.scout.factsRecorded).toBe(1);
    const c = s.claims["C-001"];
    expect(c.objections).toHaveLength(1);
    expect(c.vote?.vote).toBe("not_supported");
    expect(c.verdict?.result).toBe("struck");
    expect(s.plan?.struck).toBe(1);
    expect(s.ledger.count).toBe(1);
    expect(s.ledger.head).toBe(H("e"));
    expect(s.receipt?.receipt_hash).toBe(H("1"));
    expect(s.verify?.ok).toBe(true);
    expect(s.run.status).toBe("finished");
    expect(s.run.durationMs).toBe(1234);
    expect(s.approval?.decision).toBe("approved");
    expect(s.lastSeq).toBe(18);
  });

  it("agent progress marks only that agent as working", () => {
    const s = feed(initialState(), fullRun().slice(0, 3));
    expect(s.agents.scout.status).toBe("working");
    expect(s.agents.scout.stage).toBe("detecting");
    expect(s.agents.tactician.status).toBe("idle");
  });

  it("drops duplicates", () => {
    const run = fullRun();
    const once = feed(initialState(), run.slice(0, 9));
    const twice = feed(once, run.slice(5, 9));
    expect(twice).toBe(once);
  });

  it("refuses a gap and reports it, then continues once the missing events arrive", () => {
    const run = fullRun();
    let s = feed(initialState(), run.slice(0, 4));
    s = reduce(s, { kind: "event", env: run[6] });
    expect(s.lastSeq).toBe(4);
    expect(s.gapAfter).toBe(4);
    expect(s.rings).toHaveLength(0);
    s = feed(s, run.slice(4));
    expect(s.gapAfter).toBeNull();
    expect(s.run.status).toBe("finished");
  });

  it("joining mid-run applies nothing until seq 1 arrives", () => {
    const run = fullRun();
    const s = reduce(initialState(), { kind: "event", env: run[5] });
    expect(s.gapAfter).toBe(0);
    expect(s.rings).toHaveLength(0);
  });

  it("run.error marks the run and the agent", () => {
    const run = fullRun();
    const s = feed(initialState(), [...run.slice(0, 8), ev("run.error", "system", { agent: "tactician", message: "model down" }, 9)]);
    expect(s.run.status).toBe("error");
    expect(s.agents.tactician.status).toBe("error");
    expect(s.run.error?.message).toBe("model down");
  });

  it("a new run resets the state but keeps the source label", () => {
    const src = { kind: "replay" as const, label: "REPLAY of run X" };
    let s = feed(initialState(src), fullRun());
    s = reduce(s, { kind: "event", env: ev("run.started", "system", { input_hash: H("b"), rules_version: "rp-y", mode: "live" }, 1, "R-20261204-0010") });
    expect(s.runId).toBe("R-20261204-0010");
    expect(s.claimOrder).toEqual([]);
    expect(s.source).toEqual(src);
  });

  it("a revision hides the claim it replaces", () => {
    const run = fullRun().slice(0, 9);
    const rev = ev("tactician.claim", "tactician", { ...claim, claim_id: "C-002", revision_of: "C-001", text: "2 inferno" }, 10);
    const s = feed(initialState(), [...run, rev]);
    expect(visibleClaims(s).map((c) => c.claim_id)).toEqual(["C-002"]);
  });

  it("connection status never changes agent state", () => {
    const s = feed(initialState(), fullRun().slice(0, 3));
    const t = reduce(s, { kind: "connection", status: "lost" });
    expect(t.agents).toBe(s.agents);
    expect(t.connection).toBe("lost");
  });

  it("the recorded replay reduces to a finished run", () => {
    const r = JSON.parse(readFileSync(join(__dirname, "../../../fixtures/replay/R-20261204-0001.json"), "utf8"));
    for (const e of r.events) expect(validateEnvelope(e).ok).toBe(true);
    const s = feed(initialState(), r.events);
    expect(s.run.status).toBe("finished");
    expect(s.lastSeq).toBe(r.events.length);
    expect(s.claimOrder.length).toBe(18);
    expect(Object.values(s.claims).every((c) => c.verdict !== null)).toBe(true);
    expect(s.run.receiptHash).toBe(r.receipt_hash);
  });
});

describe("agent tour (focus)", () => {
  it("follows the backend's own agent order, ignores ledger.appended, clears on finish", () => {
    const evs = fullRun();
    let s = initialState();
    const seen: (string | null)[] = [];
    for (const e of evs) {
      const before = s.focus;
      s = reduce(s, { kind: "event", env: e });
      if (e.type === "ledger.appended") expect(s.focus).toBe(before);
      seen.push(s.focus);
    }
    expect(s.visited[0]).toBe("scout");
    expect(s.visited).toContain("reviewer");
    expect(s.visited.indexOf("scout")).toBeLessThan(s.visited.indexOf("reviewer"));
    expect(s.focus).toBeNull();
    expect(feed(initialState(), []).focus).toBeNull();
  });

  it("the recorded replay visits all five agents in dependency order", () => {
    const r = JSON.parse(readFileSync(join(__dirname, "../../../fixtures/replay/R-20261204-0001.json"), "utf8"));
    const s = feed(initialState(), r.events);
    expect(s.visited).toEqual(["scout", "tactician", "critic", "reviewer", "ledger"]);
  });
});

describe("live feed", () => {
  it("narrates what each agent did, in order, without ledger noise", () => {
    const s = feed(initialState(), fullRun());
    const titles = s.feed.map((f) => f.title);
    expect(titles[0]).toMatch(/^Run R-20261204-0009 started/);
    expect(titles.some((t) => t.startsWith("Scout read the screenshot: 1 buildings"))).toBe(true);
    expect(titles.some((t) => t.startsWith("Critic objects to C-001"))).toBe(true);
    expect(titles.some((t) => t === "Chief Reviewer: C-001 STRUCK")).toBe(true);
    expect(titles.at(-1)).toBe("You approved the plan");
    expect(s.feed.every((f) => !f.title.startsWith("ledger"))).toBe(true);
    expect(s.feed.map((f) => f.seq)).toEqual([...s.feed.map((f) => f.seq)].sort((a, b) => a - b));
  });
});
