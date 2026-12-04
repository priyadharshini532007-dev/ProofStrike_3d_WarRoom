/*
 * frontend/src/ui/AgentProfile.tsx - the intelligence profile of the agent you click in the War Room (REQ-MP-003).
 * In:   GET /api/agents/{key} (app/agent_stats.py): identity, capabilities and communication describe the agent's code;
 *       live intelligence and performance are computed by the backend from recorded events at request time.
 * Out:  a side panel with five tabs. A metric with no data shows "not measured yet" and the backend's reason; if the
 *       backend is unreachable the panel says so and shows only the role description (src/ui/roles.ts), labelled.
 */
import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useState } from "react";
import { api, type AgentProfileData } from "../api";
import type { AgentKey } from "../events/types";
import { AGENT_COLOR } from "../three/colors";
import { ROLES } from "./roles";

const TABS = ["Identity", "Capabilities", "Intelligence", "Communication", "Performance"] as const;
type Tab = (typeof TABS)[number];

export function AgentProfile({ agent, onClose }: { agent: AgentKey | null; onClose: () => void }) {
  return (
    <AnimatePresence>
      {agent && <Panel key={agent} agent={agent} onClose={onClose} />}
    </AnimatePresence>
  );
}

function Panel({ agent, onClose }: { agent: AgentKey; onClose: () => void }) {
  const [tab, setTab] = useState<Tab>("Identity");
  const [data, setData] = useState<AgentProfileData | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const load = useCallback(() => {
    setLoading(true);
    api.agent(agent).then((d) => { setData(d); setErr(null); }).catch((e: Error) => setErr(e.message)).finally(() => setLoading(false));
  }, [agent]);
  useEffect(load, [load]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const role = ROLES[agent];
  return (
    <motion.section className="aprofile" style={{ ["--accent" as string]: AGENT_COLOR[agent] }}
      initial={{ opacity: 0, x: 40 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 40 }} transition={{ duration: 0.35, ease: "easeOut" }}>
      <div className="ap-head">
        <span className={`dot st-${data?.intelligence.status ?? "idle"}`} />
        <div>
          <b>{data?.identity.name ?? role.name}</b>
          <small>{data?.identity.role ?? role.short}</small>
        </div>
        <button className="ap-x" onClick={onClose} aria-label="Close profile">×</button>
      </div>
      <nav className="ap-tabs">
        {TABS.map((t) => <button key={t} className={t === tab ? "on" : ""} onClick={() => setTab(t)}>{t}</button>)}
      </nav>
      <div className="ap-body">
        {err && (
          <div className="ap-err">
            Live profile unavailable: {err}. The backend (<code>uvicorn app.main:app</code>) computes it from recorded runs.
            <button onClick={load}>Retry</button>
            <p className="ap-fallback-label">Role description (static, from the code):</p>
            <p>{role.short}</p>
            <ul>{role.does.map((d) => <li key={d}>{d}</li>)}</ul>
          </div>
        )}
        {!data && loading && !err && <p className="hint">Reading this agent's record from the backend…</p>}
        {data && tab === "Identity" && (
          <dl className="ap-kv">
            <dt>Name</dt><dd>{data.identity.name}</dd>
            <dt>Role</dt><dd>{data.identity.role}</dd>
            <dt>Mission</dt><dd>{data.identity.mission}</dd>
            <dt>Category</dt><dd>{data.identity.category}</dd>
            <dt>Responsibility</dt><dd>{data.identity.responsibility}</dd>
            <dt>Safeguard</dt><dd>{role.guard}</dd>
          </dl>
        )}
        {data && tab === "Capabilities" && (
          <>
            {([["Perceives", "perceives"], ["Processes", "processes"], ["Models and algorithms", "algorithms"], ["Decisions it can make", "decisions"],
              ["Tools (code it calls)", "tools"], ["Produces", "produces"]] as const).map(([label, k]) => (
              <div key={k} className="ap-list"><h6>{label}</h6><ul>{data.capabilities[k].map((x) => <li key={x}>{x}</li>)}</ul></div>
            ))}
          </>
        )}
        {data && tab === "Intelligence" && (
          <>
            <div className="ap-list"><h6>Status</h6><p className={`ap-status st-${data.intelligence.status}`}>{data.intelligence.status}
              {data.intelligence.last_active && <small> · last active {new Date(data.intelligence.last_active).toLocaleString()}</small>}</p></div>
            <div className="ap-list"><h6>Current observations</h6>
              {data.intelligence.current.length ? <ul>{data.intelligence.current.map((x) => <li key={x}>{x}</li>)}</ul> : <p className="hint">No run recorded yet: upload a screenshot to give this agent work.</p>}
            </div>
            <div className="ap-list"><h6>Decision history (recorded events)</h6>
              {data.intelligence.history.length ? (
                <ol className="ap-hist">
                  {[...data.intelligence.history].reverse().map((h) => (
                    <li key={`${h.run_id}-${h.seq}`}><span className="mono">{h.run_id} #{h.seq}</span> {h.text}</li>
                  ))}
                </ol>
              ) : <p className="hint">Nothing recorded yet.</p>}
            </div>
          </>
        )}
        {data && tab === "Communication" && (
          <>
            {([["Receives from", "receives_from"], ["Sends to", "sends_to"], ["Conflicts it raises", "conflicts"]] as const).map(([label, k]) => (
              <div key={k} className="ap-list"><h6>{label}</h6><ul>{data.communication[k].map((x) => <li key={x}>{x}</li>)}</ul></div>
            ))}
            <div className="ap-list"><h6>Part in the collective decision</h6><p>{data.communication.collective_role}</p></div>
          </>
        )}
        {data && tab === "Performance" && (
          <table className="ap-perf">
            <tbody>
              {data.performance.map((m) => (
                <tr key={m.label} title={m.basis}>
                  <th>{m.label}</th>
                  <td>{m.value === null ? <span className="na">not measured yet</span> : String(m.value)}<small>{m.basis}</small></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {data && (
        <footer className="ap-foot">
          Computed from {data_runs(data)} at {new Date(data.generated_at).toLocaleTimeString()} · <button onClick={load} disabled={loading}>{loading ? "refreshing…" : "refresh"}</button>
        </footer>
      )}
    </motion.section>
  );
}

const data_runs = (d: AgentProfileData) => `${d.runs} recorded live run${d.runs === 1 ? "" : "s"}`;
