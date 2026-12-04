/*
 * frontend/src/ui/LiveCallouts.tsx - live raid callouts (REQ-X3-001, REQ-X3-002).
 * In:  GET /api/runs/{id}/callouts - a script precomputed from the VERIFIED plan only: accepted warnings first, then
 *      each timed step with its real-game role and the player's own unit levels.
 * Out: on Go, each callout is shown and spoken (Web Speech, if the browser has it) at its time from the deploy;
 *      +5 s delays the rest, Skip says the next one now, Stop ends it. Tournament mode turns callouts off.
 * Read-only: it only speaks to the player; nothing is sent to the game. It is not real-time coaching.
 */
import { useEffect, useRef, useState } from "react";
import { api, type CalloutScript } from "../api";

const TOURNAMENT_KEY = "proofstrike-tournament-mode";
const say = (text: string) => {
  if (typeof speechSynthesis === "undefined" || typeof SpeechSynthesisUtterance === "undefined") return;
  speechSynthesis.speak(new SpeechSynthesisUtterance(text));
};

export default function LiveCallouts({ runId, ready }: { runId: string | null; ready: boolean }) {
  const [script, setScript] = useState<CalloutScript | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [tournament, setTournament] = useState(() => localStorage.getItem(TOURNAMENT_KEY) === "1");
  const [running, setRunning] = useState(false);
  const [next, setNext] = useState(0);
  const [shift, setShift] = useState(0);
  const [said, setSaid] = useState<string | null>(null);
  const t0 = useRef(0);
  const nextRef = useRef(0);

  useEffect(() => {
    if (!runId || !ready) return;
    api.callouts(runId).then((s) => {
      if (!Array.isArray(s?.callouts)) throw new Error("The callout script from the server was not readable.");
      setScript(s); setErr(null);
    }).catch((e: Error) => setErr(e.message));
  }, [runId, ready]);

  const speak = (i: number) => {
    const c = script!.callouts[i];
    const text = c.kind === "warning" ? `Warning: ${c.text}` : c.text + (c.real_units?.length ? ` (${c.role}: ${c.real_units.join(" or ")})` : "");
    setSaid(text);
    say(text);
    nextRef.current = i + 1;
    setNext(i + 1);
  };

  useEffect(() => {
    if (!running || !script) return;
    const id = setInterval(() => {
      const elapsed = (Date.now() - t0.current) / 1000;
      const i = nextRef.current;
      if (i >= script.callouts.length) setRunning(false);
      else if (elapsed >= script.callouts[i].at + shift) speak(i);
    }, 100);
    return () => clearInterval(id);
  // speak only reads the current script; re-running on it would restart the clock
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running, script, shift]);

  const toggleTournament = () => {
    const v = !tournament;
    localStorage.setItem(TOURNAMENT_KEY, v ? "1" : "0");
    setTournament(v);
    if (v) setRunning(false);
  };
  const go = () => { t0.current = Date.now(); nextRef.current = 0; setShift(0); setNext(0); setSaid(null); setRunning(true); };
  const stop = () => { setRunning(false); if (typeof speechSynthesis !== "undefined") speechSynthesis.cancel(); };

  return (
    <section className="panel callouts" aria-label="Live raid callouts">
      <h3>Live raid callouts</h3>
      <label className="hint"><input type="checkbox" checked={tournament} onChange={toggleTournament} /> Tournament mode (callouts off)</label>
      {err && <p className="hint">{err}</p>}
      {!ready && <p className="hint">Available once the review is sealed.</p>}
      {tournament && <p className="hint">Tournament mode is on: callouts are turned off.</p>}
      {script && !tournament && (
        <>
          <p className="hint">{script.label} Attack: {script.style} army from the {script.side}.</p>
          <div className="gsel-actions">
            <button className="primary" onClick={go} disabled={running}>Go</button>
            <button onClick={() => setShift((s) => s + 5)} disabled={!running}>+5 s</button>
            <button onClick={() => next < script.callouts.length && speak(next)} disabled={!running}>Skip</button>
            <button onClick={stop} disabled={!running}>Stop</button>
          </div>
          <p role="status" aria-live="assertive" className="callout-now">{said ?? (running ? "Waiting for the first callout…" : "")}</p>
          <ol className="callout-list">
            {script.callouts.map((c, i) => (
              <li key={i} className={i < next ? "done" : ""}>
                <b>{c.kind === "warning" ? "before deploy" : `${c.at.toFixed(1)} s`}</b> {c.text}
                {c.role && <span className="hint"> · {c.role}{c.real_units?.length ? `: ${c.real_units.join(", ")}` : ""}
                  {c.yours && Object.keys(c.yours).length ? ` · yours: ${Object.entries(c.yours).map(([n, l]) => `${n} L${l}`).join(", ")}` : ""}</span>}
              </li>
            ))}
          </ol>
          <p className="hint">{script.role_note}</p>
        </>
      )}
    </section>
  );
}
