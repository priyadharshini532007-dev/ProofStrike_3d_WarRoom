/*
 * frontend/src/ui/AgentProfile.tsx - the intelligence profile of the agent you click in the War Room (REQ-MP-003).
 * In:   GET /api/agents/{key} (app/agent_stats.py): identity, capabilities and communication describe the agent's code;
 *       live intelligence and performance are computed by the backend from recorded events at request time.
 * Out:  a side panel with six tabs (Workspace: its recorded tool calls, messages and pipeline stages). A metric with no data shows "not measured yet" and the backend's reason; if the
 *       backend is unreachable the panel says so and shows only the role description (src/ui/roles.ts), labelled.
 */
import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type AgentProfileData } from "../api";
import type { AgentKey } from "../events/types";
import { AGENT_COLOR } from "../three/colors";
import { agentName } from "../state/narrate";
import { useSession } from "../state/session";
import { ROLES } from "./roles";

const TABS = ["Identity", "Capabilities", "Intelligence", "Workspace", "Communication", "Performance"] as const;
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
  const [signedOut, setSignedOut] = useState(false);
  const who = useSession((s) => s.profile?.id);           // signing in (or switching profile) reloads the live part
  const openSignIn = useSession((s) => s.setDialog);
  const load = useCallback(() => {
    setLoading(true);
    api.agent(agent)
      .then((d) => { setData(d); setErr(null); setSignedOut(false); })
      .catch((e: Error) => {
        const out = e instanceof ApiError && e.status === 401;
        setSignedOut(out);
        setData(null);
        setErr(out ? null : e.message);
      })
      .finally(() => setLoading(false));
  }, [agent, who]);  // eslint-disable-line react-hooks/exhaustive-deps -- `who` only triggers the reload
  useEffect(load, [load]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const role = ROLES[agent];
  // WAI-ARIA tabs: Left / Right move between tabs
  const onTabKey = (e: React.KeyboardEvent<HTMLButtonElement>) => {
    const i = TABS.indexOf(tab), n = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!n) return;
    e.preventDefault();
    const next = TABS[(i + n + TABS.length) % TABS.length];
    setTab(next);
    (e.currentTarget.parentElement?.querySelector(`#ap-tab-${next}`) as HTMLElement | null)?.focus();
  };
  return (
    <motion.section className="aprofile" aria-label={`${ROLES[agent].name} agent profile`} style={{ ["--accent" as string]: AGENT_COLOR[agent] }}
      initial={{ opacity: 0, x: 40 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 40 }} transition={{ duration: 0.35, ease: "easeOut" }}>
      <div className="ap-head">
        <span className={`dot st-${data?.intelligence.status ?? "idle"}`} aria-hidden="true" />
        <div>
          <b>{data?.identity.name ?? role.name}</b>
          <small>{data?.identity.role ?? role.short}</small>
        </div>
        <button className="ap-x" onClick={onClose} aria-label="Close profile (Escape)">×</button>
      </div>
      <div className="ap-tabs" role="tablist" aria-label={`${data?.identity.name ?? role.name} profile sections`}>
        {TABS.map((t) => (
          <button key={t} id={`ap-tab-${t}`} role="tab" aria-selected={t === tab} aria-controls="ap-panel" tabIndex={t === tab ? 0 : -1}
            className={t === tab ? "on" : ""} onClick={() => setTab(t)} onKeyDown={onTabKey}>{t}</button>
        ))}
      </div>
      <div className="ap-body" id="ap-panel" role="tabpanel" aria-labelledby={`ap-tab-${tab}`} tabIndex={0}>
        {data?.signed_in === false && (
          <p className="hint ap-signin-note">
            Showing what {data.identity.name} is and does. Its live status, history and measured performance come only
            from runs your profile started. <button onClick={() => openSignIn(true)}>Sign in</button>
          </p>
        )}
        {signedOut && (
          <div className="ap-err ap-signin">
            <p>Sign in to see what {role.name} has done on your runs: its live status, history, tool calls and measured
              performance come only from runs your profile started.</p>
            <button className="primary" onClick={() => openSignIn(true)}>Sign in</button>
            <p className="ap-fallback-label">Role description (static, from the code):</p>
            <p>{role.short}</p>
            <ul>{role.does.map((d) => <li key={d}>{d}</li>)}</ul>
          </div>
        )}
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
        {data && tab === "Workspace" && <Workspace ws={data.workspace} />}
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

function Workspace({ ws }: { ws: AgentProfileData["workspace"] }) {
  if (!ws) return <p className="hint">This backend does not report workspaces yet.</p>;
  return (
    <>
      <div className="ap-list"><h6>Tool latency</h6>
        {ws.tool_stats.length ? (
          <table className="ap-perf"><tbody>{ws.tool_stats.map((t) => (
            <tr key={t.tool}><th>{t.tool}</th><td>{t.calls} calls · median {t.median_ms} ms · max {t.max_ms} ms</td></tr>
          ))}</tbody></table>
        ) : <p className="hint">No tool call recorded yet (recorded from runs made after the 10-stage pipeline was added).</p>}
      </div>
      <div className="ap-list"><h6>Recent tool calls</h6>
        {ws.tools.length ? <ol className="ap-hist">{[...ws.tools].reverse().map((t) => (
          <li key={`${t.run_id}-${t.seq}`} className={t.ok ? "" : "bad"}><span className="mono">{t.run_id} #{t.seq}</span> <b>{t.tool}</b> {t.ms} ms · {t.ok ? t.summary : `failed: ${t.error ?? t.summary}`}</li>
        ))}</ol> : <p className="hint">None yet.</p>}
      </div>
      <div className="ap-list"><h6>Messages sent and received</h6>
        {ws.messages.length ? <ol className="ap-hist">{[...ws.messages].reverse().map((m) => (
          <li key={`${m.run_id}-${m.seq}`}><span className="mono">{m.run_id} #{m.seq}</span> <b>{agentName(m.from)} → {m.to === "all" ? "all" : agentName(m.to)}</b> <em>{m.kind}</em> {m.text}</li>
        ))}</ol> : <p className="hint">None yet.</p>}
      </div>
      <div className="ap-list"><h6>Pipeline stages it ran</h6>
        {ws.stages.length ? <ol className="ap-hist">{[...ws.stages].reverse().map((s) => (
          <li key={`${s.run_id}-${s.seq}`}><span className="mono">{s.run_id}</span> stage {s.stage} {s.name}: <b>{s.status}</b> {s.detail}</li>
        ))}</ol> : <p className="hint">None yet.</p>}
      </div>
    </>
  );
}
