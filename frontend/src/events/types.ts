/*
 * frontend/src/events/types.ts - TypeScript view of contracts/events.schema.json (the contract is the source of truth;
 * src/events/schema.ts validates every envelope against it at runtime).
 */
export type AgentKey = "scout" | "tactician" | "critic" | "reviewer" | "ledger";
export const AGENTS: AgentKey[] = ["scout", "tactician", "critic", "reviewer", "ledger"];
export type Tile = [number, number];

export type EventType =
  | "run.started" | "agent.started" | "agent.progress" | "scout.detection_done" | "scout.correction"
  | "grid.ranges_ready" | "facts.recorded" | "tactician.claim" | "critic.objection" | "verifier.vote"
  | "gate.verdict" | "plan.reviewed" | "ledger.appended" | "receipt.ready" | "ledger.verify" | "agent.done"
  | "run.error" | "run.finished" | "human.approval";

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
export interface VerdictPayload {
  claim_id: string; result: "accepted" | "struck" | "disputed"; template_expr: string; recomputed: string | null;
  code_check: "agree" | "disagree" | "not_checkable" | "contested" | "stale"; reason: string; checked_facts: string[];
  verifier_vote?: VotePayload["vote"];
}
export interface ReceiptPayload { receipt_hash: string; fact_hashes: string[]; verdict_hashes: string[]; rules_hash: string; image_hash?: string }
export interface LedgerLine {
  seq: number; ts: string; run_id: string | null; kind: string; ref: string | null; body: unknown; prev_hash: string; hash: string;
}
export interface ApprovalPayload {
  decision: "approved" | "rejected"; note?: string; receipt_hash: string; accepted: number; struck: number; disputed: number;
}
