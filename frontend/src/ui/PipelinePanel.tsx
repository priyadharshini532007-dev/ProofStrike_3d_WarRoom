/*
 * frontend/src/ui/PipelinePanel.tsx - the run's 10-stage decision pipeline as the backend recorded it (REQ-MP-018/019/020).
 * In:   reducer state from pipeline.stage, agent.message, agent.tool, scout.tracks, strategy.*, simulation.result and
 *       outcome.recorded events; GET /api/runs/{id}/explain on request; POST /api/runs/{id}/outcome to report the real
 *       result (signed-in profile).
 * Every line restates a recorded event. Attack numbers come from the Proofstrike game model, labelled as such.
 */
import { useState } from "react";
import { api, type RunExplain } from "../api";
import { AGENTS, type AgentKey } from "../events/types";
import { agentName, STAGE_TITLE } from "../state/narrate";
import { useSession } from "../state/session";
import type { WarRoomState } from "../state/warroom";
import { AGENT_COLOR } from "../three/colors";

const color = (a?: string) => (AGENTS as string[]).includes(a ?? "") ? AGENT_COLOR[a as AgentKey] : "#8FA3BF";

export function PipelinePanel({ state, live }: { state: WarRoomState; live: boolean }) {
  const [showTools, setShowTools] = useState(false);
  const [why, setWhy] = useState<RunExplain | null>(null);
  const [whyErr, setWhyErr] = useState<string | null>(null);
  const stages = Array.from({ length: 10 }, (_, i) => state.stages[i + 1] ?? null);
  if (!stages.some(Boolean)) return null;
  const debate = state.messages.filter((m) => m.kind !== "task");
  const done = state.run.status === "finished" || state.run.status === "error";
  const loadWhy = () => {
    if (!state.runId) return;
    setWhyErr(null);
    api.explainRun(state.runId).then(setWhy).catch((e: Error) => setWhyErr(e.message));
  };
  return (
    <section className="pipeline">
      <h2>Decision pipeline <small>10 stages, each recorded in the Proof Ledger before it is shown</small></h2>
      <ol className="pl-stages" aria-label="Decision pipeline: 10 stages" aria-live="polite">
        {stages.map((s, i) => (
          <li key={i} className={`pl-st ${s ? s.status : "pending"}`} title={s?.detail ?? "not reached yet"} style={{ ["--c" as string]: color(s?.agent) }}>
            <span className="pl-n">{i + 1}</span>
            <b>{STAGE_TITLE[i + 1]}</b>
            <small>{s ? `${agentName(s.agent ?? "system")} · ${s.status}` : "waiting"}</small>
            {s && <p>{s.detail}</p>}
          </li>
        ))}
      </ol>
      <div className="pl-grid">
        <div className="pl-box">
          <h3>Agent debate ({debate.length})</h3>
          {debate.length ? (
            <ul className="pl-msgs">
              {debate.map((m) => (
                <li key={m.seq} className={`k-${m.kind}`}>
                  <span style={{ color: color(m.from) }}>{agentName(m.from)}</span> → <span style={{ color: color(m.to) }}>{m.to === "all" ? "all" : agentName(m.to)}</span>
                  <em>{m.kind}</em> {m.text}
                </li>
              ))}
            </ul>
          ) : <p className="hint">No messages yet.</p>}
        </div>
        <div className="pl-box">
          <h3>Attack strategy <small>Proofstrike game model, not the real game's numbers</small></h3>
          {state.candidates ? (
            <>
              <p className="hint">Base rebuilt in the game model: {state.candidates.mapping.mapped} buildings (hall level {state.candidates.mapping.hall}), {state.candidates.mapping.skipped} not placed.
                Estimator: {state.candidates.model.n} past outcomes, mean error {state.candidates.model.mae ?? "n/a"} points.</p>
              <table className="pl-cands">
                <thead><tr><th>#</th><th>army</th><th>side</th><th>predicted</th><th>cover (dps)</th></tr></thead>
                <tbody>
                  {state.candidates.candidates.map((c) => (
                    <tr key={c.rank} className={state.decision && c.style === state.decision.style && c.side === state.decision.side ? "picked" : ""}>
                      <td>{c.rank}</td><td>{c.style}</td><td>{c.side}</td><td>{c.predicted_pct}%</td><td>{c.side_cover}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : <p className="hint">{state.stages[5]?.detail ?? "No candidates yet."}</p>}
          {state.decision && <p className={state.decision.result === "approved" ? "good" : "bad"}>GUARDIAN {state.decision.result}: {state.decision.style} from the {state.decision.side}. {state.decision.reason}
            {" "}({state.decision.checks.housing}/{state.decision.checks.housing_limit} army space, {state.decision.checks.spell_space}/{state.decision.checks.spell_limit} spell space)</p>}
          {state.simulation && <p>Simulated: <b>{state.simulation.stars}★ {state.simulation.pct}%</b> in {state.simulation.time_s} s.</p>}
          {state.outcomes.map((o) => (
            <p key={o.seq} className="hint">Outcome ({o.source}): predicted {o.predicted_pct}% vs {o.actual_pct}% → error {o.abs_error} points;
              estimator now {o.model?.after?.n} outcomes, mean error {o.model?.after?.mae}.</p>
          ))}
          {state.tracks && <p className="hint">Video tracking: {state.tracks.summary.visible} visible, {state.tracks.summary.inferred} inferred, {state.tracks.summary.uncertain} uncertain, {state.tracks.summary.unidentified} unidentified across {state.tracks.frames.length} frames.</p>}
        </div>
      </div>
      <div className="pl-actions">
        <button onClick={() => setShowTools(!showTools)}>{showTools ? "Hide" : "Show"} tool calls ({state.tools.length})</button>
        {done && state.runId && <button onClick={loadWhy}>Why this recommendation?</button>}
      </div>
      {showTools && (
        <table className="pl-tools">
          <thead><tr><th>agent</th><th>tool</th><th>time</th><th>result</th></tr></thead>
          <tbody>{state.tools.map((t) => (
            <tr key={t.seq} className={t.ok ? "" : "bad"}><td style={{ color: color(t.agent) }}>{agentName(t.agent)}</td><td className="mono">{t.tool}</td><td>{t.ms} ms</td><td>{t.summary}</td></tr>
          ))}</tbody>
        </table>
      )}
      {whyErr && <p className="err">Could not load the explanation: {whyErr}</p>}
      {why && (
        <div className="pl-why">
          <h3>Why: {why.verdict}{why.recommendation && ` · ${why.recommendation.style} from the ${why.recommendation.side}`}</h3>
          <ul>{AGENTS.map((a) => <li key={a}><b style={{ color: AGENT_COLOR[a] }}>{agentName(a)}</b> {why.opinions[a]}</li>)}</ul>
          <p className="hint">Confidence: {why.calibration.confidence != null ? `${Math.round(why.calibration.confidence * 100)}%` : "not enough outcomes yet"} ({why.calibration.basis}; {why.calibration.within_10_points} of {why.calibration.outcomes}). {why.note}</p>
        </div>
      )}
      {done && live && state.decision?.result === "approved" && <OutcomeForm runId={state.runId!} />}
    </section>
  );
}

function OutcomeForm({ runId }: { runId: string }) {
  const { profile, setDialog } = useSession();
  const [stars, setStars] = useState(2);
  const [pct, setPct] = useState(70);
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  if (!profile) return <p className="hint">Tried this attack in your own game? <button onClick={() => setDialog(true)}>Choose a profile</button> to report the real result.</p>;
  return (
    <form className="pl-outcome" onSubmit={(e) => {
      e.preventDefault();
      api.reportOutcome(runId, stars, pct, note).then(() => setMsg("Recorded. The estimator learned from it; the outcome event is in the feed."))
        .catch((er: Error) => setMsg(`Not recorded: ${er.message}`));
    }}>
      <b>Report the real result</b> (you played it yourself; Proofstrike never plays):
      <select aria-label="Stars won" value={stars} onChange={(e) => setStars(Number(e.target.value))}>{[0, 1, 2, 3].map((n) => <option key={n} value={n}>{n}★</option>)}</select>
      <input type="number" aria-label="Destruction percent" min={0} max={100} value={pct} onChange={(e) => setPct(Number(e.target.value))} />%
      <input aria-label="Note (optional)" placeholder="note (optional)" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
      <button className="primary">Record</button>
      {msg && <span className="hint">{msg}</span>}
    </form>
  );
}
