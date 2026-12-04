/*
 * frontend/src/ui/AgentHolo.tsx - the floating holographic panel for the agent on stage (or the one the user revisits).
 * Every number and line here is read from the reducer state, which only backend events change:
 *   Scout          detections drawn on your screenshot (box_px), confidence per building, grid fit, hidden count, rings
 *   Tactician      typed claims as they arrive, with cited facts and revisions
 *   Critic         objections: rule checks and approximate path traces
 *   Chief Reviewer code check, recomputed value, second-model vote, verdict per claim
 *   Proof Ledger   hash-chain blocks, receipt, verification
 * Nothing is invented: when a value is missing the panel says so.
 */
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useRef } from "react";
import type { AgentKey, FactDetection } from "../events/types";
import { agentName, claimText } from "../state/narrate";
import { claimShown, visibleClaims, type WarRoomState } from "../state/warroom";
import { AGENT_COLOR, VERDICT_COLOR } from "../three/colors";

const ROLE: Record<AgentKey, string> = {
  scout: "Reads the screenshot · places buildings on the 44×44 grid · draws defence ranges",
  tactician: "Proposes typed attack claims that cite recorded facts",
  critic: "Checks claims against the Rules Pack and an approximate path model",
  reviewer: "Recomputes every claim in code · asks a second model · gives the verdict",
  ledger: "Hash-chains every record · seals the receipt · verifies the chain",
};

export function AgentHolo({ agent, state, imgUrl, revisiting, onClose }: { agent: AgentKey | null; state: WarRoomState; imgUrl: string | null; revisiting: boolean; onClose: () => void }) {
  return (
    <AnimatePresence mode="wait">
      {agent && (
        <motion.section
          key={agent}
          className="holo"
          style={{ ["--accent" as string]: AGENT_COLOR[agent] }}
          initial={{ opacity: 0, x: 40, scale: 0.96 }}
          animate={{ opacity: 1, x: 0, scale: 1 }}
          exit={{ opacity: 0, x: 40, scale: 0.96 }}
          transition={{ duration: 0.45, ease: "easeOut" }}
        >
          <div className="holo-head">
            <span className={`dot st-${state.agents[agent].status}`} />
            <b>{agentName(agent)}</b>
            <span className="status">{state.agents[agent].status}{state.agents[agent].stage ? ` · ${state.agents[agent].stage}` : ""}</span>
            {revisiting && <button onClick={onClose}>close</button>}
          </div>
          <p className="role">{ROLE[agent]}</p>
          <div className="holo-body">
            {agent === "scout" && <ScoutView state={state} imgUrl={imgUrl} />}
            {agent === "tactician" && <TacticianView state={state} />}
            {agent === "critic" && <CriticView state={state} />}
            {agent === "reviewer" && <ReviewerView state={state} />}
            {agent === "ledger" && <LedgerView state={state} />}
          </div>
          <h5>Event log</h5>
          <ol className="holo-log">
            {state.feed.filter((f) => f.agent === agent).slice(-7).map((f) => (
              <li key={f.seq} className={`tone-${f.tone}`}><span className="mono">#{f.seq}</span> {f.title}</li>
            ))}
            {!state.feed.some((f) => f.agent === agent) && <li className="hint">No events from this agent yet.</li>}
          </ol>
        </motion.section>
      )}
    </AnimatePresence>
  );
}

/* ------------------------------------------------------------------ Scout */

function ScoutView({ state, imgUrl }: { state: WarRoomState; imgUrl: string | null }) {
  const facts = state.factOrder.map((id) => state.facts[id]);
  if (!facts.length) return <p className="hint">Waiting for the detector's result…</p>;
  const byConf = [...facts].sort((a, b) => b.conf - a.conf).slice(0, 10);
  const gf = state.scout.gridFit as { method?: string; score?: number } | null;
  return (
    <>
      {imgUrl ? <BoxedShot url={imgUrl} facts={facts} /> : <p className="hint">Replays do not carry the screenshot, so boxes cannot be drawn.</p>}
      <div className="kv">
        <span>Buildings placed</span><b>{facts.length}</b>
        <span>Low-confidence hidden</span><b>{state.scout.hiddenCount ?? "-"}</b>
        <span>Grid fit</span><b>{gf ? `${gf.method ?? "?"} · score ${gf.score ?? "?"}` : "-"}</b>
        <span>Range rings</span><b>{state.rings.length}</b>
        <span>Detector</span><b className="mono">{state.scout.model ?? "-"}</b>
      </div>
      <h5>Detector confidence (top {byConf.length})</h5>
      {byConf.map((f) => (
        <div key={f.fact_id} className="bar">
          <span>{f.cls.replace(/_/g, " ")} <i>({f.tile[0]},{f.tile[1]})</i></span>
          <div><i style={{ width: `${f.conf * 100}%` }} /></div>
          <b>{f.conf.toFixed(2)}</b>
        </div>
      ))}
    </>
  );
}

/** Same areas as vision/redact.py REDACT_AREAS: names, chat and resources are blurred here too, so the panel never
 * shows what the backend hid from the agents. */
const REDACT_AREAS: [number, number, number, number][] = [
  [0.0, 0.0, 0.36, 0.22], [0.62, 0.0, 1.0, 0.2], [0.0, 0.25, 0.06, 0.75], [0.0, 0.82, 0.22, 1.0], [0.8, 0.82, 1.0, 1.0],
];

function BoxedShot({ url, facts }: { url: string; facts: FactDetection[] }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const img = new Image();
    img.onload = () => {
      const c = ref.current;
      if (!c) return;
      const k = 320 / img.naturalWidth;
      c.width = 320;
      c.height = Math.round(img.naturalHeight * k);
      const g = c.getContext("2d")!;
      g.drawImage(img, 0, 0, c.width, c.height);
      for (const [x0, y0, x1, y1] of REDACT_AREAS) {
        const [x, y, w, h] = [x0 * c.width, y0 * c.height, (x1 - x0) * c.width, (y1 - y0) * c.height];
        g.save();
        g.beginPath();
        g.rect(x, y, w, h);
        g.clip();
        g.filter = "blur(8px)";
        g.drawImage(img, 0, 0, c.width, c.height);
        g.restore();
      }
      g.lineWidth = 1.5;
      g.font = "9px Consolas, monospace";
      for (const f of facts) {
        if (!f.box_px) continue;
        const [x1, y1, x2, y2] = f.box_px.map((v) => v * k);
        g.strokeStyle = f.status === "confirm" ? "#FFB020" : "#9B6BFF";
        g.strokeRect(x1, y1, x2 - x1, y2 - y1);
        g.fillStyle = g.strokeStyle;
        g.fillText(`${f.cls.slice(0, 8)} ${f.conf.toFixed(2)}`, x1, Math.max(8, y1 - 2));
      }
    };
    img.src = url;
  }, [url, facts]);
  return <canvas ref={ref} className="shot" />;
}

/* ------------------------------------------------------------------ Tactician */

function TacticianView({ state }: { state: WarRoomState }) {
  const claims = state.claimOrder.map((id) => state.claims[id]).filter((c) => c.agent === "tactician" || !c.agent);
  if (!claims.length) return <p className="hint">{state.agents.tactician.stage === "failed_safely" ? "The model's answer failed the schema; the run continues without its claims." : "Waiting for the first claim…"}</p>;
  return (
    <ul className="cards">
      {claims.map((c) => (
        <li key={c.claim_id} className={c.revisedBy ? "dim" : ""}>
          <b>{c.claim_id}</b> <span className="tpl">{c.template}</span>{c.revision_of && <span className="tag">revises {c.revision_of}</span>}
          <div>{claimText(c)}</div>
          <div className="hint">cites {c.cites.join(", ") || "nothing"}</div>
        </li>
      ))}
    </ul>
  );
}

/* ------------------------------------------------------------------ Critic */

function CriticView({ state }: { state: WarRoomState }) {
  const rows = state.claimOrder.flatMap((id) => state.claims[id].objections.map((o, i) => ({ id, o, i })));
  const checked = state.agents.critic.status !== "idle";
  if (!rows.length) return <p className="hint">{checked ? "No objections so far." : "Waiting for claims to check…"}</p>;
  return (
    <ul className="cards">
      {rows.map(({ id, o, i }) => (
        <li key={`${id}-${i}`} className="objection-card">
          <b>{id}</b> <span className="tag">{o.kind === "path_trace" ? "path trace" : "rule check"}</span>{o.approximate && <span className="tag">approximate</span>}
          <div>{o.reason}</div>
          {o.trace_tiles && <div className="hint">trace of {o.trace_tiles.length} tiles drawn on the battlefield (dashed red)</div>}
        </li>
      ))}
    </ul>
  );
}

/* ------------------------------------------------------------------ Chief Reviewer */

function ReviewerView({ state }: { state: WarRoomState }) {
  const claims = visibleClaims(state).filter((c) => c.verdict || c.vote);
  const n = { accepted: 0, struck: 0, disputed: 0 };
  visibleClaims(state).forEach((c) => c.verdict && (n[c.verdict.result] += 1));
  const total = n.accepted + n.struck + n.disputed;
  return (
    <>
      {total > 0 && (
        <div className="stack">
          {(["accepted", "disputed", "struck"] as const).map((k) => n[k] ? <i key={k} style={{ flex: n[k], background: VERDICT_COLOR[k] }} title={`${n[k]} ${k}`}>{n[k]}</i> : null)}
        </div>
      )}
      {!claims.length && <p className="hint">Waiting for verdicts…</p>}
      <table className="vt">
        <tbody>
          {claims.map((c) => (
            <tr key={c.claim_id}>
              <td><b>{c.claim_id}</b></td>
              <td>code {c.verdict?.code_check ?? "…"}</td>
              <td className="mono">{c.verdict?.recomputed ?? "-"}</td>
              <td>{c.vote ? `${c.vote.vote.replace("_", " ")}` : "no 2nd model"}</td>
              <td><span className="badge" style={{ background: VERDICT_COLOR[claimShown(c)] }}>{claimShown(c)}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

/* ------------------------------------------------------------------ Proof Ledger */

function LedgerView({ state }: { state: WarRoomState }) {
  return (
    <>
      <div className="chain">
        {state.ledger.blocks.map((b) => (
          <div key={b.seq} className="blk" title={`${b.kind} ${b.hash}`}>
            <span>L{b.seq}</span><i>{b.kind}</i><code>{b.hash.slice(0, 6)}</code>
          </div>
        ))}
      </div>
      <div className="kv">
        <span>Lines this run</span><b>{state.ledger.count}</b>
        <span>Head</span><b className="mono">{state.ledger.head ? state.ledger.head.slice(0, 16) + "…" : "-"}</b>
        <span>Receipt</span><b className="mono">{state.receipt ? state.receipt.receipt_hash.slice(0, 16) + "…" : "not sealed yet"}</b>
        <span>Verify</span><b className={state.verify ? (state.verify.ok ? "ok" : "bad") : ""}>{state.verify ? (state.verify.ok ? `intact · ${state.verify.checked} lines` : `BROKEN at ${state.verify.broken_at}`) : "-"}</b>
      </div>
    </>
  );
}

/* ------------------------------------------------------------------ pipeline rail */

const ALL: AgentKey[] = ["scout", "tactician", "critic", "reviewer", "ledger"];

/** The five agents in the order the backend actually activated them (then the ones not reached yet). Status comes from
 * the reducer; clicking an agent revisits it (camera + its panel). */
export function AgentRail({ state, active, onPick }: { state: WarRoomState; active: AgentKey | null; onPick: (a: AgentKey) => void }) {
  const order = [...state.visited, ...ALL.filter((a) => !state.visited.includes(a))];
  return (
    <nav className="rail">
      {order.map((a, i) => {
        const st = state.agents[a].status;
        return (
          <span key={a} className="rail-step">
            {i > 0 && <i className={`rail-link${state.agents[order[i - 1]].status === "done" ? " on" : ""}`} />}
            <button className={`rail-agent st-${st}${a === active ? " active" : ""}`} style={{ ["--accent" as string]: AGENT_COLOR[a] }} onClick={() => onPick(a)}>
              <span className="n">{i + 1}</span>
              <span className="nm">{agentName(a)}</span>
              <span className="s">{st === "working" ? state.agents[a].stage ?? "working" : st}</span>
            </button>
          </span>
        );
      })}
    </nav>
  );
}
