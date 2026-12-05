/*
 * frontend/src/state/narrate.ts - turns one contract event into one plain-language line for the live feed
 * ("what each agent interpreted and how it reasoned"). Pure; called by the reducer after the event is applied.
 * Text only restates what the event carries - it never adds a conclusion the backend did not make.
 */
import type { Envelope, FactDetection } from "../events/types";
import type { WarRoomState } from "./warroom";

export type Tone = "info" | "good" | "bad" | "warn" | "you";
export interface FeedItem { seq: number; agent: string; tone: Tone; title: string; detail?: string; claimId?: string; ts: string }

const NAME: Record<string, string> = {
  scout: "ARCHER", trapper: "MINER", tactician: "GRAND WARDEN", timing: "CLOCKTOWER", critic: "HEADHUNTER", reviewer: "GUARDIAN", ledger: "SCRIBE", system: "System",
};
export const agentName = (a: string) => NAME[a] ?? (a === "user" ? "You" : a);
export const STAGE_TITLE: Record<number, string> = {
  1: "Perception", 2: "State reconstruction", 3: "Knowledge retrieval", 4: "Agent analysis", 5: "Strategy generation",
  6: "Agent debate", 7: "Decision verification", 8: "Simulation", 9: "Outcome evaluation", 10: "Improvement",
};
const label = (cls: string) => cls.replace(/_/g, " ");
/** The model's wording, or the typed claim itself when the model gave none. */
export const claimText = (c: { text: string; template: string; args: Record<string, unknown> }) =>
  c.text?.trim() || `${c.template}(${Object.entries(c.args).map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`).join(", ")})`;
const short = (h?: string | null) => (h ? h.slice(0, 10) + "…" : "-");

function countBy(facts: FactDetection[]): string {
  const m = new Map<string, number>();
  for (const f of facts) m.set(f.cls, (m.get(f.cls) ?? 0) + 1);
  return [...m.entries()].sort((a, b) => b[1] - a[1]).map(([c, n]) => `${n} ${label(c)}`).join(", ");
}

export function narrate(env: Envelope, s: WarRoomState): FeedItem | null {
  const p = env.payload as any;
  const base = { seq: env.seq, agent: env.agent, ts: env.ts };
  switch (env.type) {
    case "run.started":
      return { ...base, tone: "info", title: `Run ${env.run_id} started (${p.mode})`, detail: `Rules Pack ${p.rules_version}. Screenshot hash ${short(p.input_hash)}.` };
    case "agent.started":
      return { ...base, agent: p.agent, tone: "info", title: `${agentName(p.agent)} started` };
    case "agent.progress":
      return { ...base, agent: p.agent, tone: "info", title: `${agentName(p.agent)}: ${p.stage}${p.fraction != null ? ` (${Math.round(p.fraction * 100)}%)` : ""}` };
    case "scout.detection_done": {
      const facts = p.facts as FactDetection[];
      const confirm = facts.filter((f) => f.status === "confirm").length;
      const warn = (p.count_warnings as { cls: string; detected: number; expected_max: number }[])
        .map((w) => `${w.detected} ${label(w.cls)} seen, up to ${w.expected_max} allowed at this Town Hall`).join("; ");
      return {
        ...base, tone: confirm ? "warn" : "info",
        title: `ARCHER read the screenshot: ${facts.length} buildings placed on the 44×44 grid`,
        detail: `${countBy(facts)}. ${confirm} need your confirmation, ${p.hidden_count} low-confidence detections hidden. ` +
          `Grid fit: ${p.grid_fit?.method ?? "?"} (score ${p.grid_fit?.score ?? "?"}). Detector: ${p.model}.` + (warn ? ` Count check: ${warn}.` : ""),
      };
    }
    case "scout.correction":
      return { ...base, tone: "you", title: `You corrected ${p.fact_id}: now ${label(p.new_cls)} (${p.new_status})` };
    case "grid.ranges_ready":
      return { ...base, tone: "info", title: `ARCHER drew ${p.rings.length} defence range rings from the Rules Pack` };
    case "facts.recorded":
      return { ...base, tone: "info", title: `${p.count} facts written to the Proof Ledger`, detail: `Kinds: ${(p.kinds as string[]).join(", ")}` };
    case "tactician.claim": {
      const who = agentName(p.agent);
      return {
        ...base, agent: p.agent, tone: "info", claimId: p.claim_id,
        title: `${who} claims (${p.claim_id}): ${claimText(p)}`,
        detail: `Template ${p.template}(${Object.entries(p.args).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ")}), cites ${p.cites.join(", ") || "nothing"}` +
          (p.revision_of ? `. Revision of ${p.revision_of} after HEADHUNTER's evidence.` : ""),
      };
    }
    case "critic.objection":
      return {
        ...base, tone: "bad", claimId: p.claim_id,
        title: `HEADHUNTER objects to ${p.claim_id} (${p.kind === "path_trace" ? "path trace" : "rule check"})`,
        detail: p.reason + (p.approximate ? " (approximate: Proofstrike's own A* path model, not the game's troop AI)" : ""),
      };
    case "verifier.vote":
      return { ...base, tone: p.vote === "supported" ? "good" : p.vote === "not_supported" ? "bad" : "warn", claimId: p.claim_id, title: `Second model (${p.provider} ${p.model}) on ${p.claim_id}: ${p.vote.replace("_", " ")}` };
    case "gate.verdict": {
      const tone = p.result === "accepted" ? "good" : p.result === "struck" ? "bad" : "warn";
      return {
        ...base, tone, claimId: p.claim_id,
        title: `GUARDIAN: ${p.claim_id} ${p.result.toUpperCase()}${p.status ? ` (${p.status.replace(/_/g, " ")})` : ""}`,
        detail: `${p.reason}. Code check: ${p.code_check}. Claimed ${p.template_expr}; recomputed ${p.recomputed ?? "not checkable"}. Facts checked: ${p.checked_facts.join(", ") || "none"}.`,
      };
    }
    case "plan.reviewed":
      return { ...base, tone: "info", title: `Whole plan reviewed: ${p.accepted} accepted, ${p.struck} struck, ${p.disputed} disputed`, detail: `Plan hash ${short(p.plan_hash)}` };
    case "ledger.appended":
      return null; // one per ledger line; shown by the Ledger station and the debug corner, not the feed
    case "receipt.ready":
      return { ...base, tone: "info", title: `Receipt sealed: ${short(p.receipt_hash)}`, detail: `${p.fact_hashes.length} fact hashes, ${p.verdict_hashes.length} verdict hashes, rules ${short(p.rules_hash)}` };
    case "ledger.verify":
      return p.ok
        ? { ...base, tone: "good", title: `SCRIBE verified the Proof Ledger: ${p.checked} lines, chain intact` }
        : { ...base, tone: "bad", title: `SCRIBE: Proof Ledger chain BROKEN at line ${p.broken_at}`, detail: `${p.checked} lines checked before the break` };
    case "agent.done":
      return { ...base, agent: p.agent, tone: "info", title: `${agentName(p.agent)} finished (${p.outputs} outputs)` };
    case "run.error":
      return { ...base, agent: p.agent, tone: "bad", title: `Error in ${agentName(p.agent)}`, detail: p.message };
    case "run.finished":
      return {
        ...base, tone: "info", title: `Run finished in ${(p.duration_ms / 1000).toFixed(1)} s`,
        detail: s.approval ? undefined : "Waiting for your decision: review the evidence, then approve or reject the plan.",
      };
    case "pipeline.stage":
      return {
        ...base, agent: p.agent ?? env.agent, tone: p.status === "failed" ? "bad" : p.status === "skipped" ? "warn" : "info",
        title: `Stage ${p.stage}/10 · ${STAGE_TITLE[p.stage] ?? p.name}: ${p.status}`, detail: p.detail,
      };
    case "agent.message":
      return {
        ...base, agent: p.from, tone: p.kind === "challenge" || p.kind === "rejection" ? "warn" : p.kind === "approval" ? "good" : "info",
        title: `${agentName(p.from)} → ${p.to === "all" ? "all" : agentName(p.to)} (${p.kind})`, detail: p.text,
      };
    case "agent.tool":
      return null;                                   // tool calls are listed in the pipeline panel, not the feed
    case "scout.tracks":
      return { ...base, tone: "info", title: `ARCHER tracked ${p.tracks.length} objects across ${p.frames.length} video frames`,
        detail: `${p.summary.visible} visible, ${p.summary.inferred} inferred (seen in other frames), ${p.summary.uncertain} uncertain, ${p.summary.unidentified} unidentified. ${p.method}.` };
    case "strategy.candidates":
      return { ...base, tone: "info", title: `GRAND WARDEN generated ${p.candidates.length} attack candidates`,
        detail: `Best predicted: ${p.candidates[0]?.style} army from the ${p.candidates[0]?.side} at ${p.candidates[0]?.predicted_pct}%. ${p.note}` };
    case "strategy.decision":
      return { ...base, tone: p.result === "approved" ? "good" : "bad", title: `GUARDIAN ${p.result} the attack: ${p.style} from the ${p.side}`, detail: p.reason };
    case "trap.zones":
      return { ...base, tone: "warn", title: `MINER inferred ${p.zones.length} possible trap zone(s): none is observed`, detail: p.note };
    case "timing.plan":
      return { ...base, tone: "info", title: `CLOCKTOWER timed ${p.events.length} deployments over ${p.duration_s} s${p.revision > 1 ? ` (revision ${p.revision})` : ""}`, detail: p.note };
    case "strategy.critique":
      return { ...base, tone: p.risks.length ? "warn" : "good", title: `HEADHUNTER challenged the ${p.style} attack from the ${p.side}: ${p.risks.length} risk(s)${p.action === "revised" ? ", plan revised" : ""}`,
        detail: p.risks.map((r: { severity: string; reason: string }) => `${r.severity}: ${r.reason}`).join("; ") || "No risk found by its checks." };
    case "simulation.result":
      return { ...base, tone: "info", title: `HEADHUNTER simulated it: ${p.stars}★ ${p.pct}% in ${p.time_s} s`, detail: p.note };
    case "outcome.recorded":
      return { ...base, tone: "info", title: `SCRIBE recorded the ${p.source} outcome: predicted ${p.predicted_pct}% vs ${p.actual_pct}%`,
        detail: `Error ${p.abs_error} points; the estimator now has ${p.model?.after?.n} outcomes, mean error ${p.model?.after?.mae}.` };
    case "human.approval":
      return {
        ...base, tone: "you", title: `You ${p.decision} the plan`,
        detail: `${p.note ? `Note: "${p.note}". ` : ""}Recorded in the Proof Ledger against receipt ${short(p.receipt_hash)}.`,
      };
  }
  return null;
}
