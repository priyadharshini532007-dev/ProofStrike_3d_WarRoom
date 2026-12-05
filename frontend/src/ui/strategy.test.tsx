// @vitest-environment jsdom
// MINER, CLOCKTOWER and HEADHUNTER on screen: reducer, narration, the strategy panel, replanning, the 2D zones.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { validateEnvelope } from "../events/schema";
import { AGENTS, type Envelope } from "../events/types";
import Blueprint2D from "../fallback/Blueprint2D";
import { agentName, narrate } from "../state/narrate";
import { initialState, reduce, type WarRoomState } from "../state/warroom";
import { mockFetch, tick } from "../test/helpers";
import { AgentCards, AgentHolo } from "./AgentHolo";
import { ROLES } from "./roles";
import StrategyPanel from "./StrategyPanel";

const TRAPS = { zones: [{ id: "Z-01", tile: [20, 20], score: 0.81, level: "high", status: "inferred", evidence: ["B-001"], reasons: ["empty pocket"] }], evidence_level: "heuristic", method: "geometry", note: "Inferred, not observed." };
const TIMING = { revision: 2, duration_s: 6, note: "Planned order.", phases: [{ phase: "main", label: "main troops", start_s: 1, end_s: 6, events: ["T-01", "T-02"] }],
  events: [{ id: "T-01", at: 1, phase: "main", text: "Deploy rangers", unit: "ranger", depends_on: [] }, { id: "T-02", at: 6, phase: "spells", text: "Rage", unit: "surge", depends_on: ["T-01"] }],
  blueprint: { entry_side: "north", style: "ground", funnel: { unit: "ranger", per_flank: 2 }, objectives: [{ fact: "B-001", cls: "town_hall", tile: [1, 1] }], spells: ["surge"], tradeoff: "Next best: east." } };
const CRITIQUE = { style: "ground", side: "north", action: "revised", risks: [{ id: "K-01", kind: "weak_entry", severity: "high", reason: "heavy cover", recommendation: "go east", evidence: [] }] };
const env = (seq: number, type: string, agent: string, payload: unknown) =>
  ({ v: 1, seq, run_id: "R-20261205-0001", ts: "2026-12-05T10:00:00Z", type, agent, payload, ledger_seq: seq, ledger_hash: "a".repeat(64) }) as Envelope;
const START = env(1, "run.started", "system", { input_hash: "c".repeat(64), rules_version: "rp", mode: "live" });
const EVENTS = [env(2, "trap.zones", "trapper", TRAPS), env(3, "timing.plan", "timing", TIMING), env(4, "strategy.critique", "critic", CRITIQUE)];
const state = (): WarRoomState => [START, ...EVENTS].reduce((s, e) => reduce(s, { kind: "event", env: e }), reduce(initialState(), { kind: "source", source: { kind: "live", label: "LIVE" } }));

describe("seven agents", () => {
  it("are named exactly, in pipeline order, each with a role", () => {
    expect(AGENTS.map(agentName)).toEqual(["ARCHER", "MINER", "GRAND WARDEN", "CLOCKTOWER", "HEADHUNTER", "GUARDIAN", "SCRIBE"]);
    expect(AGENTS.map((a) => ROLES[a].name)).toEqual(AGENTS.map(agentName));
  });

  it("their new events pass the contract, reach the state and are narrated", () => {
    for (const e of EVENTS) expect(validateEnvelope(e)).toMatchObject({ ok: true });
    const s = state();
    expect(s.traps?.zones[0].id).toBe("Z-01");
    expect(s.timeline?.revision).toBe(2);
    expect(s.critique?.action).toBe("revised");
    const titles = EVENTS.map((e) => narrate(e, s)!.title).join(" | ");
    expect(titles).toMatch(/MINER inferred 1/);
    expect(titles).toMatch(/CLOCKTOWER timed 2 deployments over 6 s \(revision 2\)/);
    expect(titles).toMatch(/HEADHUNTER challenged .* 1 risk\(s\), plan revised/);
    expect(narrate(env(5, "strategy.critique", "critic", { ...CRITIQUE, action: "keep", risks: [] }), s)!.detail).toMatch(/No risk/);
  });

  it("the 2D blueprint marks trap zones as inferred; agent cards and holograms show their work", () => {
    const s = state();
    render(<><Blueprint2D state={s} selected={null} /><AgentCards state={s} active={null} onPick={() => {}} /></>);
    expect(document.body.textContent).toMatch(/Z-01 possible trap \(inferred, high\)/);
    expect(document.querySelectorAll(".agentcard")).toHaveLength(7);
    for (const [agent, text] of [["trapper", /Inferred trap zones/], ["timing", /Deployment timeline/], ["critic", /heavy cover/]] as const) {
      const r = render(<AgentHolo agent={agent} state={s} imgUrl={null} revisiting onClose={() => {}} />);
      expect(r.container.textContent).toMatch(text);
      r.unmount();
    }
  });
});

describe("StrategyPanel", () => {
  it("shows empty states honestly", () => {
    render(<StrategyPanel state={initialState()} live />);
    for (const t of [/No trap estimate/, /No timeline/, /No challenge/]) expect(screen.getByText(t)).toBeTruthy();
    expect(screen.queryByText("Replan the timing")).toBeNull();
  });

  it("shows zones, blueprint, risks, timeline and verdict counts, and replans through the API", async () => {
    const s = state();
    s.run = { ...s.run, status: "finished" };
    s.runId = "R-20261205-0001";
    s.claimOrder = ["C-001"];
    s.claims = { "C-001": { verdict: { status: "INSUFFICIENT_EVIDENCE" } } } as unknown as WarRoomState["claims"];
    render(<StrategyPanel state={s} live />);
    expect(screen.getByText(/INSUFFICIENT EVIDENCE: 1/)).toBeTruthy();
    expect(screen.getByText(/2 × ranger on each flank/)).toBeTruthy();
    expect(screen.getByText(/▲▲ high \(0.81\)/)).toBeTruthy();
    expect(screen.getByText(/Revised after this challenge/)).toBeTruthy();
    const moved = { ...TIMING, duration_s: 11 };
    const calls = mockFetch({ "/replan": { timeline: moved, ledger_seq: 9, ledger_hash: "b".repeat(64) } });
    fireEvent.change(screen.getByLabelText("From second"), { target: { value: "6" } });
    fireEvent.change(screen.getByLabelText("Move by (s)"), { target: { value: "5" } });
    fireEvent.click(screen.getByText("Replan the timing"));
    await act(() => tick(10));
    expect(JSON.parse(String(calls[0].init!.body))).toEqual({ after_s: 6, delay_s: 5 });
    expect(screen.getByText("Deployment timeline, 11 s")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toMatch(/line 9/);
    mockFetch({ "/replan": { status: 401, body: { detail: "sign in" } } });
    fireEvent.click(screen.getByText("Replan the timing"));
    await act(() => tick(10));
    expect(screen.getByRole("status").textContent).toMatch(/sign in/);
  });

  it("shows a plan with no funnel, objectives or risks", () => {
    const s = state();
    s.timeline = { ...s.timeline!, blueprint: { ...TIMING.blueprint, funnel: null, objectives: [], spells: [] } as never };
    s.critique = { ...s.critique!, action: "keep", risks: [] };
    s.traps = { ...s.traps!, zones: [] };
    render(<StrategyPanel state={s} live={false} />);
    expect(screen.getByText(/too few clearing troops/)).toBeTruthy();
    expect(screen.getByText(/not a guarantee/)).toBeTruthy();
    expect(screen.getByText("none identified on the base")).toBeTruthy();
  });
});
