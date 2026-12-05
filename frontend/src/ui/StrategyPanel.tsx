/*
 * frontend/src/ui/StrategyPanel.tsx - what MINER, CLOCKTOWER and HEADHUNTER produced, as text.
 * In:  the reducer state (trap.zones, timing.plan, strategy.critique, gate.verdict events); POST /runs/{id}/replan.
 * Out: inferred trap zones (always labelled inferred), the deployment timeline with replanning, the blueprint, the
 *      critic's risks, and a count of GUARDIAN's four verdict states. Every severity and state is written in words
 *      with a symbol, never colour alone.
 */
import { useEffect, useState } from "react";
import { api } from "../api";
import type { CritiquePayload, Timeline, TimingPayload, TrapsPayload } from "../events/types";
import type { WarRoomState } from "../state/warroom";

const MARK = { high: "▲▲", medium: "▲", low: "△" } as const;
export const VERDICT_STATES = [["VERIFIED", "✔"], ["REJECTED", "✖"], ["NEEDS_REVIEW", "▲"], ["INSUFFICIENT_EVIDENCE", "◆"]] as const;

export function TrapsView({ traps }: { traps: TrapsPayload | null }) {
  if (!traps) return <p className="hint">No trap estimate yet.</p>;
  return (
    <>
      <p className="hint">{traps.note}</p>
      {traps.zones.length > 0 && (
        <table className="factstable">
          <caption>Inferred trap zones (not observed)</caption>
          <thead><tr><th scope="col">Zone</th><th scope="col">Tile</th><th scope="col">Rank</th><th scope="col">Why</th><th scope="col">Evidence</th></tr></thead>
          <tbody>
            {traps.zones.map((z) => (
              <tr key={z.id}>
                <th scope="row">{z.id}</th><td>({z.tile[0]},{z.tile[1]})</td><td>{MARK[z.level]} {z.level} ({z.score.toFixed(2)})</td>
                <td>{z.reasons.join("; ")}</td><td>{z.evidence.join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

export function TimelineView({ timeline }: { timeline: Timeline | null }) {
  if (!timeline) return <p className="hint">No timeline yet.</p>;
  return (
    <>
      <p className="hint">{timeline.note}</p>
      <table className="factstable">
        <caption>Deployment timeline, {timeline.duration_s} s</caption>
        <thead><tr><th scope="col">At</th><th scope="col">Phase</th><th scope="col">Deployment</th><th scope="col">After</th></tr></thead>
        <tbody>
          {timeline.events.map((e) => (
            <tr key={e.id}><th scope="row">{e.at.toFixed(1)} s</th><td>{e.phase}</td><td>{e.text}</td><td>{e.depends_on.join(", ") || "-"}</td></tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

export function CritiqueView({ critique }: { critique: CritiquePayload | null }) {
  if (!critique) return <p className="hint">No challenge to the attack yet.</p>;
  return (
    <>
      <p><b>Attack challenged:</b> {critique.style} from the {critique.side}. {critique.action === "revised" ? "Revised after this challenge." : ""}</p>
      {critique.risks.length === 0 ? <p className="hint">Its checks found no risk. That is not a guarantee.</p> : (
        <ul className="risks">
          {critique.risks.map((r) => <li key={r.id}><b>{MARK[r.severity]} {r.severity}</b> {r.reason}. <span className="hint">Fix: {r.recommendation}.</span></li>)}
        </ul>
      )}
    </>
  );
}

function BlueprintView({ plan }: { plan: TimingPayload }) {
  const b = plan.blueprint;
  return (
    <dl className="ap-kv">
      <dt>Entry</dt><dd>{b.style} army from the {b.entry_side}</dd>
      <dt>Funnel</dt><dd>{b.funnel ? `${b.funnel.per_flank} × ${b.funnel.unit} on each flank first` : "none: too few clearing troops to spare"}</dd>
      <dt>Objectives</dt><dd>{b.objectives?.length ? b.objectives.map((o) => `${o.cls.replace(/_/g, " ")} (${o.fact})`).join(", ") : "none identified on the base"}</dd>
      <dt>Spells</dt><dd>{b.spells?.join(", ") || "none"}</dd>
      <dt>Trade-off</dt><dd>{b.tradeoff}</dd>
    </dl>
  );
}

export default function StrategyPanel({ state, live }: { state: WarRoomState; live: boolean }) {
  const [moved, setMoved] = useState<Timeline | null>(null);
  const [after, setAfter] = useState(0);
  const [delay, setDelay] = useState(5);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => { setMoved(null); setNote(null); }, [state.runId, state.timeline]);

  const replan = async () => {
    try {
      const r = await api.replan(state.runId!, after, delay);
      setMoved(r.timeline);
      setNote(`Replanned and recorded in the Proof Ledger, line ${r.ledger_seq}.`);
    } catch (e) {
      setNote(`Could not replan: ${(e as Error).message}`);
    }
  };
  const verdicts = state.claimOrder.map((id) => state.claims[id].verdict?.status).filter(Boolean);

  return (
    <section className="panel strategy" aria-label="Attack plan detail">
      <h3>Attack plan detail</h3>
      <p aria-label="Verdict states">{VERDICT_STATES.map(([s, m]) => <span key={s} className="chip">{m} {s.replace(/_/g, " ")}: {verdicts.filter((v) => v === s).length}</span>)}</p>
      {state.timeline?.blueprint && <><h4>Blueprint (GRAND WARDEN)</h4><BlueprintView plan={state.timeline} /></>}
      <h4>Possible traps (MINER)</h4><TrapsView traps={state.traps} />
      <h4>Challenge (HEADHUNTER)</h4><CritiqueView critique={state.critique} />
      <h4>Timing (CLOCKTOWER)</h4><TimelineView timeline={moved ?? state.timeline} />
      {state.timeline && live && state.run.status === "finished" && (
        <form className="vrow" onSubmit={(e) => { e.preventDefault(); void replan(); }}>
          <label>From second <input type="number" min={0} step={0.1} value={after} onChange={(e) => setAfter(+e.target.value)} /></label>
          <label>Move by (s) <input type="number" min={-60} max={60} step={0.5} value={delay} onChange={(e) => setDelay(+e.target.value)} /></label>
          <button className="primary">Replan the timing</button>
        </form>
      )}
      {note && <p className="hint" role="status">{note}</p>}
    </section>
  );
}
