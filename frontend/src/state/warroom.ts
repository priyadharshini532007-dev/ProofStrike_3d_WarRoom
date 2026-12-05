/*
 * frontend/src/state/warroom.ts - the ONLY place war-room state changes (REQ-WEB-002).
 *
 * In:   actions from src/events/bus.ts: {kind:"event", env} for every validated contract event,
 *       {kind:"connection", status} for the stream's health, {kind:"source", ...} when the user picks live/replay/dev.
 * Out:  WarRoomState read by the 3D scene (src/three/*), the panels (src/ui/*) and the 2D fallback.
 * Used by: src/App.tsx (useReducer), src/state/warroom.test.ts.
 *
 * Rules:
 * - Pure: no timers, no fetches, no randomness. The same events always give the same state.
 * - An agent only changes state because an event said so. No event, no animation ("never fake agent activity").
 * - Events apply strictly in seq order per run: a duplicate is dropped, a gap is NOT applied - it is reported in
 *   `gapAfter` so the bus refetches the missing events, then they arrive in order.
 * - run.started with a new run_id starts a fresh state (the source label is kept).
 */
import type { CritiquePayload, TimingPayload, TrapsPayload,
  AgentKey, ApprovalPayload, CandidatesPayload, ClaimPayload, DecisionPayload, Envelope, FactDetection, MessagePayload,
  ObjectionPayload, OutcomePayload, ReceiptPayload, Ring, SimulationPayload, StagePayload, Tile, ToolPayload, TracksPayload,
  VerdictPayload, VotePayload,
} from "../events/types";
import { AGENTS } from "../events/types";
import { narrate, type FeedItem } from "./narrate";

export type AgentStatus = "idle" | "working" | "done" | "error";
export interface AgentState { status: AgentStatus; stage: string | null; fraction: number | null; outputs: number | null; lastSeq: number | null }

export interface ClaimView extends ClaimPayload {
  objections: ObjectionPayload[];
  vote: VotePayload | null;
  verdict: VerdictPayload | null;
  revisedBy: string | null;
  seq: number;
}

export type SourceKind = "live" | "replay" | "dev_fixture" | "none";
export interface SourceInfo { kind: SourceKind; label: string }

export interface LogEntry { seq: number; type: string; agent: string; ledger_seq: number | null; ledger_hash: string | null }

export interface WarRoomState {
  source: SourceInfo;
  connection: "idle" | "connecting" | "connected" | "lost";
  runId: string | null;
  mode: "live" | "replay" | "dev_fixture" | null;
  rulesVersion: string | null;
  run: { status: "idle" | "running" | "finished" | "error"; error: { agent: string; message: string } | null; durationMs: number | null; receiptHash: string | null };
  lastSeq: number;
  gapAfter: number | null;
  agents: Record<AgentKey, AgentState>;
  facts: Record<string, FactDetection>;
  factOrder: string[];
  scout: { imageHash: string | null; model: string | null; hiddenCount: number | null; gridFit: Record<string, unknown> | null; countWarnings: unknown[]; factsRecorded: number | null };
  rings: Ring[];
  claims: Record<string, ClaimView>;
  claimOrder: string[];
  plan: { accepted: number; struck: number; disputed: number; plan_hash: string } | null;
  ledger: { count: number; blocks: { seq: number; kind: string; hash: string; prev_hash: string }[]; head: string | null };
  receipt: ReceiptPayload | null;
  verify: { ok: boolean; checked: number; broken_at?: number; seq: number } | null;
  approval: (ApprovalPayload & { seq: number; ledger_hash: string | null }) | null;
  traps: TrapsPayload | null;
  timeline: TimingPayload | null;
  critique: CritiquePayload | null;
  log: LogEntry[];
  feed: FeedItem[];
  /** The agent the latest event of a running run came from (drives the camera tour); null when idle/finished. */
  focus: AgentKey | null;
  /** Agents in the order the backend first activated them during this run (the real dependency order). */
  visited: AgentKey[];
  /** The 10-stage decision pipeline, agent-to-agent messages, tool calls and the strategy results of this run. */
  stages: Record<number, StagePayload & { seq: number }>;
  messages: (MessagePayload & { seq: number })[];
  tools: (ToolPayload & { seq: number })[];
  tracks: TracksPayload | null;
  candidates: CandidatesPayload | null;
  decision: DecisionPayload | null;
  simulation: SimulationPayload | null;
  outcomes: (OutcomePayload & { seq: number })[];
}

export type Action =
  | { kind: "event"; env: Envelope }
  | { kind: "connection"; status: WarRoomState["connection"] }
  | { kind: "source"; source: SourceInfo };

const MAX_BLOCKS = 12; // PS_ST_LEDGER_Block_01..12 in the scene contract
const MAX_LOG = 40;
const MAX_FEED = 400;

const idleAgent = (): AgentState => ({ status: "idle", stage: null, fraction: null, outputs: null, lastSeq: null });

export function initialState(source: SourceInfo = { kind: "none", label: "no source" }): WarRoomState {
  return {
    source,
    connection: "idle",
    runId: null,
    mode: null,
    rulesVersion: null,
    run: { status: "idle", error: null, durationMs: null, receiptHash: null },
    lastSeq: 0,
    gapAfter: null,
    agents: Object.fromEntries(AGENTS.map((a) => [a, idleAgent()])) as Record<AgentKey, AgentState>,
    facts: {},
    factOrder: [],
    scout: { imageHash: null, model: null, hiddenCount: null, gridFit: null, countWarnings: [], factsRecorded: null },
    rings: [],
    claims: {},
    claimOrder: [],
    plan: null,
    ledger: { count: 0, blocks: [], head: null },
    receipt: null,
    verify: null,
    approval: null,
    log: [],
    feed: [],
    focus: null,
    visited: [],
    stages: {},
    messages: [],
    tools: [],
    tracks: null,
    candidates: null,
    decision: null,
    traps: null,
    timeline: null,
    critique: null,
    simulation: null,
    outcomes: [],
  };
}

function setAgent(s: WarRoomState, a: string, patch: Partial<AgentState>, seq: number): WarRoomState {
  if (!(AGENTS as string[]).includes(a)) return s;
  const k = a as AgentKey;
  return { ...s, agents: { ...s.agents, [k]: { ...s.agents[k], ...patch, lastSeq: seq } } };
}

function patchClaim(s: WarRoomState, id: string, f: (c: ClaimView) => ClaimView): WarRoomState {
  const c = s.claims[id];
  if (!c) return s; // event about a claim we never saw: ignore (the bus refetches gaps, so this means a bad stream)
  return { ...s, claims: { ...s.claims, [id]: f(c) } };
}

export function reduce(state: WarRoomState, action: Action): WarRoomState {
  switch (action.kind) {
    case "connection":
      return { ...state, connection: action.status };
    case "source":
      return { ...initialState(action.source), connection: state.connection };
    case "event":
      return applyEvent(state, action.env);
  }
}

function applyEvent(state: WarRoomState, env: Envelope): WarRoomState {
  let s = state;
  if (env.type === "run.started" && env.run_id !== s.runId) {
    s = { ...initialState(s.source), connection: s.connection };
  } else if (s.runId === null) {
    // first event of a run we joined mid-way: nothing can be applied until seq 1 (run.started) arrives
    return { ...s, runId: env.run_id, gapAfter: 0 };
  } else if (env.run_id !== s.runId) {
    return s; // event from another run while one is shown: ignored
  }
  if (env.seq <= s.lastSeq) return s; // duplicate
  if (env.seq !== s.lastSeq + 1) return { ...s, gapAfter: s.lastSeq }; // gap: wait for refetch, apply nothing
  s = {
    ...s,
    runId: env.run_id,
    lastSeq: env.seq,
    gapAfter: null,
    log: [...s.log, { seq: env.seq, type: env.type, agent: env.agent, ledger_seq: env.ledger_seq, ledger_hash: env.ledger_hash }].slice(-MAX_LOG),
  };
  const next = trackFocus(applyPayload(s, env), env);
  const item = narrate(env, next);
  return item ? { ...next, feed: [...next.feed, item].slice(-MAX_FEED) } : next;
}

function applyPayload(s: WarRoomState, env: Envelope): WarRoomState {
  const p = env.payload as any;
  switch (env.type) {
    case "run.started":
      return { ...s, mode: p.mode, rulesVersion: p.rules_version, run: { ...s.run, status: "running" } };
    case "agent.started":
      return setAgent(s, p.agent, { status: "working", stage: null, fraction: null }, env.seq);
    case "agent.progress":
      return setAgent(s, p.agent, { status: "working", stage: p.stage, fraction: p.fraction ?? null }, env.seq);
    case "agent.done":
      return setAgent(s, p.agent, { status: "done", outputs: p.outputs, stage: null, fraction: null }, env.seq);
    case "scout.detection_done": {
      const facts: Record<string, FactDetection> = {};
      const order: string[] = [];
      for (const f of p.facts as FactDetection[]) {
        facts[f.fact_id] = f;
        order.push(f.fact_id);
      }
      return {
        ...s, facts, factOrder: order,
        scout: { ...s.scout, imageHash: p.image_hash, model: p.model, hiddenCount: p.hidden_count, gridFit: p.grid_fit, countWarnings: p.count_warnings },
      };
    }
    case "scout.correction": {
      const f = s.facts[p.fact_id];
      if (!f) return s;
      return { ...s, facts: { ...s.facts, [p.fact_id]: { ...f, cls: p.new_cls, status: p.new_status, ...(p.tile ? { tile: p.tile as Tile } : {}) } } };
    }
    case "grid.ranges_ready":
      return { ...s, rings: p.rings as Ring[] };
    case "facts.recorded":
      return { ...s, scout: { ...s.scout, factsRecorded: p.count } };
    case "tactician.claim": {
      const c: ClaimView = { ...(p as ClaimPayload), objections: [], vote: null, verdict: null, revisedBy: null, seq: env.seq };
      let next: WarRoomState = { ...s, claims: { ...s.claims, [c.claim_id]: c }, claimOrder: [...s.claimOrder, c.claim_id] };
      if (c.revision_of) next = patchClaim(next, c.revision_of, (old) => ({ ...old, revisedBy: c.claim_id }));
      return next;
    }
    case "critic.objection":
      return patchClaim(s, p.claim_id, (c) => ({ ...c, objections: [...c.objections, p as ObjectionPayload] }));
    case "verifier.vote":
      return patchClaim(s, p.claim_id, (c) => ({ ...c, vote: p as VotePayload }));
    case "gate.verdict":
      return patchClaim(s, p.claim_id, (c) => ({ ...c, verdict: p as VerdictPayload }));
    case "plan.reviewed":
      return { ...s, plan: { accepted: p.accepted, struck: p.struck, disputed: p.disputed, plan_hash: p.plan_hash } };
    case "ledger.appended":
      return {
        ...s,
        ledger: {
          count: s.ledger.count + 1,
          head: p.hash,
          blocks: [...s.ledger.blocks, { seq: p.seq, kind: p.kind, hash: p.hash, prev_hash: p.prev_hash }].slice(-MAX_BLOCKS),
        },
      };
    case "receipt.ready":
      return { ...s, receipt: p as ReceiptPayload };
    case "ledger.verify":
      return { ...s, verify: { ok: p.ok, checked: p.checked, ...(p.broken_at ? { broken_at: p.broken_at } : {}), seq: env.seq } };
    case "run.error": {
      const next = { ...s, run: { ...s.run, status: "error" as const, error: { agent: p.agent, message: p.message } } };
      return setAgent(next, p.agent, { status: "error" }, env.seq);
    }
    case "human.approval":
      return { ...s, approval: { ...(p as ApprovalPayload), seq: env.seq, ledger_hash: env.ledger_hash } };
    case "run.finished":
      return { ...s, run: { ...s.run, status: "finished", durationMs: p.duration_ms, receiptHash: p.receipt_hash } };
    case "pipeline.stage":
      return { ...s, stages: { ...s.stages, [p.stage]: { ...(p as StagePayload), seq: env.seq } } };
    case "agent.message":
      return { ...s, messages: [...s.messages, { ...(p as MessagePayload), seq: env.seq }].slice(-300) };
    case "agent.tool":
      return { ...s, tools: [...s.tools, { ...(p as ToolPayload), seq: env.seq }].slice(-300) };
    case "scout.tracks":
      return { ...s, tracks: p as TracksPayload };
    case "strategy.candidates":
      return { ...s, candidates: p as CandidatesPayload };
    case "strategy.decision":
      return { ...s, decision: p as DecisionPayload };
    case "trap.zones":
      return { ...s, traps: p as TrapsPayload };
    case "timing.plan":
      return { ...s, timeline: p as TimingPayload };
    case "strategy.critique":
      return { ...s, critique: p as CritiquePayload };
    case "simulation.result":
      return { ...s, simulation: p as SimulationPayload };
    case "outcome.recorded":
      return { ...s, outcomes: [...s.outcomes, { ...(p as OutcomePayload), seq: env.seq }] };
  }
  return s;
}

/** Which agent is "on stage": only events of a running run move the focus; ledger.appended (written for every
 * agent's records) and system events never do. When the run ends the focus clears (the camera pulls back). */
function trackFocus(s: WarRoomState, env: Envelope): WarRoomState {
  if (env.type === "run.finished") return { ...s, focus: null };
  if (s.run.status !== "running" && env.type !== "run.error") return s;
  if (env.type === "ledger.appended") return s;
  const p = env.payload as any;
  const who = (env.type.startsWith("agent.") || env.type === "run.error" ? p.agent : env.agent) as string;
  if (!(AGENTS as string[]).includes(who)) return s;
  const a = who as AgentKey;
  return { ...s, focus: a, visited: s.visited.includes(a) ? s.visited : [...s.visited, a] };
}

/* ---------------------------------------------------------------- selectors (pure) */

export type ClaimShown = "pending" | "accepted" | "struck" | "disputed";
export function claimShown(c: ClaimView): ClaimShown {
  return c.verdict ? c.verdict.result : "pending";
}

export function visibleClaims(s: WarRoomState): ClaimView[] {
  return s.claimOrder.map((id) => s.claims[id]).filter((c) => !c.revisedBy);
}
