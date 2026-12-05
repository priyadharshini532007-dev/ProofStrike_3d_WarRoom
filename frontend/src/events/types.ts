/*
 * frontend/src/events/types.ts - TypeScript view of contracts/events.schema.json (the contract is the source of truth;
 * src/events/schema.ts validates every envelope against it at runtime).
 */
export type AgentKey = "scout" | "trapper" | "tactician" | "timing" | "critic" | "reviewer" | "ledger";
/** The seven agents in pipeline order. Keys are stable; display names live in state/narrate.ts. */
export const AGENTS: AgentKey[] = ["scout", "trapper", "tactician", "timing", "critic", "reviewer", "ledger"];
export type Tile = [number, number];

export type EventType =
  | "run.started" | "agent.started" | "agent.progress" | "scout.detection_done" | "scout.correction"
  | "grid.ranges_ready" | "facts.recorded" | "tactician.claim" | "critic.objection" | "verifier.vote"
  | "gate.verdict" | "plan.reviewed" | "ledger.appended" | "receipt.ready" | "ledger.verify" | "agent.done"
  | "run.error" | "run.finished" | "human.approval"
  | "pipeline.stage" | "agent.message" | "agent.tool" | "scout.tracks" | "strategy.candidates" | "strategy.decision"
  | "simulation.result" | "outcome.recorded" | "trap.zones" | "timing.plan" | "strategy.critique";

export type Who = AgentKey | "system" | "user";
export interface StagePayload { stage: number; name: string; status: "done" | "skipped" | "failed"; detail: string; agent?: Who; data?: Record<string, unknown> }
export interface MessagePayload { from: Who; to: Who | "all"; kind: "task" | "observation" | "proposal" | "challenge" | "revision" | "approval" | "rejection"; text: string; refs?: string[] }
export interface ToolPayload { agent: AgentKey; tool: string; ok: boolean; ms: number; summary: string }
export interface TracksPayload { method: string; frames: number[]; summary: Record<"visible" | "inferred" | "uncertain" | "unidentified", number>; tracks: { track_id: string; cls: string; status: string; frames_seen?: number; frames_total?: number; mean_conf?: number }[] }
export interface CandidateRow { rank: number; style: "ground" | "air"; side: string; predicted_pct: number; side_cover?: number; mean_cover?: number; defences?: number; housing?: number; spell_space?: number }
export interface CandidatesPayload { note: string; mapping: { hall: number; mapped: number; skipped: number }; candidates: CandidateRow[]; model: { n: number; mae: number | null } }
export interface DecisionPayload { style: string; side: string; predicted_pct: number; result: "approved" | "rejected"; reason: string; checks: Record<string, number> }
export interface SimulationPayload { style: string; side: string; stars: number; pct: number; time_s: number; note: string }
export interface OutcomePayload { source: "simulation" | "reported"; predicted_pct: number; actual_pct: number; actual_stars?: number | null; abs_error: number; model: any; note?: string }

export interface TrapZone { id: string; tile: Tile; score: number; level: "high" | "medium" | "low"; status: "inferred"; evidence: string[]; reasons: string[] }
export interface TrapsPayload { zones: TrapZone[]; evidence_level: "heuristic" | "insufficient"; method: string; note: string }
export interface TimelineEvent { id: string; at: number; phase: string; text: string; unit?: string | null; depends_on: string[] }
export interface Timeline { phases: { phase: string; label: string; start_s: number; end_s: number; events: string[] }[]; events: TimelineEvent[]; duration_s: number; note: string }
export interface Blueprint { entry_side: string; style: string; funnel: { unit: string; per_flank: number } | null; objectives: { fact: string; cls: string; tile: Tile }[]; spells: string[]; tradeoff: string }
export interface TimingPayload extends Timeline { revision: number; blueprint: Blueprint }
export interface Risk { id: string; kind: string; severity: "high" | "medium" | "low"; reason: string; recommendation: string; evidence: string[] }
export interface CritiquePayload { style: string; side: string; action: "keep" | "revised"; risks: Risk[] }

export interface Envelope<P = any> {
  v: 1;
  seq: number;
  run_id: string;
  ts: string;
  type: EventType;
  agent: AgentKey | "system";
  payload: P;
  ledger_seq: number | null;
  ledger_hash: string | null;
}

export interface FactDetection {
  fact_id: string; cls: string; level?: number | null; tile: Tile; size: number; conf: number;
  status: "accepted" | "confirm" | "unknown"; box_px?: number[];
}
export interface Ring { fact_id: string; radius_tiles: number; min_tiles?: number; rule_id?: string }
export type Template = "count" | "level" | "entry_exposure" | "path_crosses" | "rule_allows" | "hidden_risk" | "opinion";
export interface ClaimPayload {
  claim_id: string; agent: "scout" | "tactician" | "critic"; template: Template; args: Record<string, unknown>;
  cites: string[]; text: string; path_tiles?: Tile[]; revision_of?: string;
}
export interface ObjectionPayload {
  claim_id: string; kind: "rule_check" | "path_trace"; reason: string; approximate: boolean; trace_tiles?: Tile[];
  defenses?: string[]; exposure_tiles?: number; rule_id?: string;
}
export interface VotePayload { claim_id: string; vote: "supported" | "not_supported" | "cant_tell"; provider: string; model: string }
export interface VerdictPayload { status?: "VERIFIED" | "REJECTED" | "NEEDS_REVIEW" | "INSUFFICIENT_EVIDENCE"; confidence?: number | null;
  claim_id: string; result: "accepted" | "struck" | "disputed"; template_expr: string; recomputed: string | null;
  code_check: "agree" | "disagree" | "not_checkable" | "contested" | "stale"; reason: string; checked_facts: string[];
  verifier_vote?: VotePayload["vote"];
}
export interface ReceiptPayload { receipt_hash: string; fact_hashes: string[]; verdict_hashes: string[]; rules_hash: string; image_hash?: string }
export interface LedgerLine {
  seq: number; ts: string; run_id: string | null; kind: string; ref: string | null; body: unknown; prev_hash: string; hash: string;
  /** Set by the backend on another profile's line: only seq, prev_hash and hash are sent. */
  redacted?: boolean;
}
export interface ApprovalPayload {
  decision: "approved" | "rejected"; note?: string; receipt_hash: string; accepted: number; struck: number; disputed: number;
}
