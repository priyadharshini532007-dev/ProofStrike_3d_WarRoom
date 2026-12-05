/*
 * frontend/src/worlds/WorldsPage.tsx - #/worlds: the game running on the server (REQ-MP-010 .. REQ-MP-015).
 * Player world and opponent world side by side (split), or one at a time, or an overview of every world.
 * Every change is an action through the API (POST /api/worlds/{id}/actions). Before a building is placed the backend
 * explains it (POST /explain): verdict, each agent's opinion, confidence and better tiles; the rationale is written to the
 * Proof Ledger before the action runs. Attacks: POST /api/worlds/{player}/attack/{opponent} - candidates, the agents'
 * debate, GUARDIAN's check, the simulation and predicted vs simulated destruction.
 * All numbers are the Proofstrike game model (original rules and stats), not the real game's.
 */
import { useCallback, useEffect, useState } from "react";
import { api, type AttackResult, type PlaceExplanation, type WorldState, type WorldSummary } from "../api";
import { BUILDINGS, BUILD_MAX, BUILD_MIN, DEF } from "../game/catalog";
import { agentName } from "../state/narrate";
import { useSession } from "../state/session";
import { ProfileChip } from "../ui/ProfileChip";
import { BuildingList, WorldMap, type Overlays } from "./WorldMap";
import { Notice, useDialog } from "../ui/a11y";
import SkipLink from "../ui/SkipLink";

type Mode = "split" | "player" | "opponent" | "overview";
const PALETTE = BUILDINGS.filter((b) => b.cat !== "core" && b.cat !== "wall").map((b) => b.kind);

export default function WorldsPage({ onExit }: { onExit: () => void }) {
  const { profile, loaded, refresh, setDialog } = useSession();
  const [list, setList] = useState<WorldSummary[]>([]);
  const [mine, setMine] = useState<WorldState | null>(null);
  const [rival, setRival] = useState<WorldState | null>(null);
  const [mode, setMode] = useState<Mode>("split");
  const [overlays, setOverlays] = useState<Overlays>({ ranges: true, attack: true, observations: true });
  const [err, setErr] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [kind, setKind] = useState<string | null>(null);
  const [hover, setHover] = useState<{ x: number; y: number } | null>(null);
  const [pending, setPending] = useState<{ x: number; y: number; exp: PlaceExplanation } | null>(null);
  const [attack, setAttack] = useState<AttackResult | null>(null);

  useEffect(() => { void refresh(); }, [refresh]);
  const load = useCallback(async () => {
    if (!profile) return;
    try {
      const ws = await api.worlds();
      setList(ws);
      const p = ws.filter((w) => w.role === "player").at(-1), o = ws.filter((w) => w.role === "opponent").at(-1);
      setMine(p ? await api.world(p.id) : null);
      setRival(o ? await api.world(o.id) : null);
    } catch (e) { setErr((e as Error).message); }
  }, [profile]);
  useEffect(() => { void load(); }, [load]);

  const run = async <T,>(f: () => Promise<T>): Promise<T | null> => {
    setBusy(true); setErr(null);
    try { return await f(); } catch (e) { setErr((e as Error).message); return null; } finally { setBusy(false); }
  };
  const create = (role: "player" | "opponent", source: "starter" | "plan" | "run", extra: { hall?: number; style?: string; run_id?: string; th?: number } = {}) =>
    run(async () => {
      const r = await api.createWorld({ name: `${role === "player" ? "My base" : "Opponent"} (${source})`, role, source, ...extra });
      setNote(r.note);
      await load();
    });
  const pick = async (id: string) => {
    const w = await run(() => api.world(id));
    if (w) (w.role === "player" ? setMine : setRival)(w);
  };
  const explain = (x: number, y: number) => {
    if (!mine || !kind) return;
    void run(async () => setPending({ x, y, exp: await api.explainPlace(mine.id, kind, x, y) }));
  };
  const confirm = () => {
    if (!mine || !kind || !pending) return;
    void run(async () => {
      const r = await api.act(mine.id, { type: "place", kind, x: pending.x, y: pending.y });
      setNote(r.ok ? `Placed. Rationale recorded first (${r.decision_hash?.slice(0, 10)}…), then the action (${r.ledger_hash.slice(0, 10)}…).` : `Refused by the engine: ${r.reason}`);
      setPending(null);
      setMine(await api.world(mine.id));
    });
  };
  const remove = (id: string) => mine && void run(async () => {
    const r = await api.act(mine.id, { type: "remove", id });
    setNote(r.ok ? "Removed." : `Refused: ${r.reason}`);
    setMine(await api.world(mine.id));
  });
  const doAttack = () => mine && rival && void run(async () => setAttack(await api.attack(mine.id, rival.id)));

  if (!loaded) return <div className="worlds"><p className="hint center">Checking your profile…</p></div>;
  if (!profile)
    return (
      <div className="worlds">
        <WorldsHeader onExit={onExit} />
        <main id="main" tabIndex={-1} className="w-empty"><p>Choose a local profile to keep your worlds apart.</p><button className="primary" onClick={() => setDialog(true)}>Choose a profile</button></main>
      </div>
    );

  const ghost = kind && hover ? { kind, x: hover.x, y: hover.y, ok: hover.x >= BUILD_MIN && hover.y >= BUILD_MIN && hover.x + DEF[kind].size <= BUILD_MAX && hover.y + DEF[kind].size <= BUILD_MAX } : null;
  const shownPending = pending && kind ? { kind, x: pending.x, y: pending.y, ok: pending.exp.verdict !== "invalid" } : ghost;

  const playerPane = (
    <section className="wpane">
      <h3>Your world {mine && <small>{mine.name} · hall {mine.hall ?? "?"} · {mine.buildings} buildings</small>}</h3>
      {mine ? (
        <>
          <WorldMap label="Your world map" buildings={mine.base.buildings} cover={mine.cover} overlays={overlays} ghost={shownPending}
            alternatives={pending?.exp.explanation.alternatives} onHover={(x, y) => !pending && setHover({ x, y })}
            onTile={(x, y) => {
              if (kind) return explain(x, y);
              const b = mine.base.buildings.find((q) => x >= q.x && y >= q.y && x < q.x + DEF[q.kind].size && y < q.y + DEF[q.kind].size);
              if (b && b.kind !== "hall" && window.confirm(`Remove ${DEF[b.kind].name}? (an action through the API, recorded in the ledger)`)) remove(b.id);
            }} />
          <BuildingList buildings={mine.base.buildings} onRemove={(id, name) => window.confirm(`Remove ${name}? (an action through the API, recorded in the ledger)`) && remove(id)} />
          <div className="wres">Gold {Math.round(mine.base.gold)} · Mana {Math.round(mine.base.mana)} · army space {mine.limits.housing} · spell space {mine.limits.spellSpace}</div>
          <div className="wpal" role="group" aria-label="Build palette">
            <span aria-hidden="true">Build:</span>
            {PALETTE.map((k) => (
              <button key={k} className={kind === k ? "on" : ""} aria-pressed={kind === k} style={{ borderColor: DEF[k].color }} onClick={() => { setKind(kind === k ? null : k); setPending(null); }}>
                {DEF[k].name}
              </button>
            ))}
          </div>
          <p className="hint" aria-live="polite">{kind ? `Click a tile (or Tab to the map, move with the arrow keys and press Enter) to ask the agents about a ${DEF[kind].name} there. Nothing changes until you confirm.` : "Pick a building to place, or click a building to remove it."}</p>
        </>
      ) : <NewWorld side="player" busy={busy} onCreate={create} />}
    </section>
  );
  const rivalPane = (
    <section className="wpane">
      <h3>Opponent world {rival && <small>{rival.name} · hall {rival.hall ?? "?"} · {rival.buildings} buildings</small>}</h3>
      {rival ? (
        <>
          <WorldMap label="Opponent world map" buildings={rival.base.buildings} cover={rival.cover} overlays={overlays} attack={attack?.steps ?? null} />
          <BuildingList buildings={rival.base.buildings} />
          <div className="wres">Weakest ground side cover {rival.cover.weakest_ground} · weakest air side cover {rival.cover.weakest_air}</div>
          <button className="primary" disabled={busy || !mine} onClick={doAttack}>{mine ? "Plan and simulate an attack from your world" : "Create your world first"}</button>
        </>
      ) : <NewWorld side="opponent" busy={busy} onCreate={create} />}
    </section>
  );

  return (
    <div className="worlds">
      <WorldsHeader onExit={onExit} />
      <main id="main" tabIndex={-1}>
      <div className="wbar" role="toolbar" aria-label="View and overlays">
        {(["split", "player", "opponent", "overview"] as Mode[]).map((m) => (
          <button key={m} className={mode === m ? "on" : ""} aria-pressed={mode === m} onClick={() => setMode(m)}>{m === "split" ? "Split screen" : m === "player" ? "Your world" : m === "opponent" ? "Opponent" : "All worlds"}</button>
        ))}
        <span className="sep" />
        {(Object.keys(overlays) as (keyof Overlays)[]).map((k) => (
          <label key={k}><input type="checkbox" checked={overlays[k]} onChange={(e) => setOverlays({ ...overlays, [k]: e.target.checked })} />
            {k === "ranges" ? "defence ranges" : k === "attack" ? "attack path" : "agent observations"}</label>
        ))}
      </div>
      {err && <Notice tone="bad" onClose={() => setErr(null)}>{err}</Notice>}
      {note && <Notice onClose={() => setNote(null)}>{note}</Notice>}

      {mode === "overview" ? (
        <section className="wover">
          <table className="pl-table"><thead><tr><th>World</th><th>Role</th><th>Source</th><th>Hall</th><th>Buildings</th><th>Updated</th><th /></tr></thead>
            <tbody>{list.map((w) => (
              <tr key={w.id}><td>{w.name}</td><td>{w.role}</td><td>{w.source}</td><td>{w.hall ?? "?"}</td><td>{w.buildings}</td><td>{new Date(w.updated_at).toLocaleString()}</td>
                <td><button onClick={() => { void pick(w.id); setMode("split"); }}>open</button></td></tr>
            ))}</tbody></table>
          {list.length === 0 && <p className="hint">No worlds yet.</p>}
          <div className="wnew-row"><NewWorld side="player" busy={busy} onCreate={create} /><NewWorld side="opponent" busy={busy} onCreate={create} /></div>
        </section>
      ) : (
        <div className={`wsplit ${mode}`}>
          {mode !== "opponent" && playerPane}
          {mode !== "player" && rivalPane}
        </div>
      )}

      {pending && kind && <Explain exp={pending.exp} kind={kind} busy={busy} onPlace={confirm} onCancel={() => setPending(null)} />}
      {attack && <AttackReport r={attack} onClose={() => setAttack(null)} />}
      </main>
      <footer>Proofstrike game model (original rules and stats); an approximation, not the real game's numbers. This material is unofficial and is not endorsed by Supercell.</footer>
    </div>
  );
}

function WorldsHeader({ onExit }: { onExit: () => void }) {
  return (
    <>
    <SkipLink />
    <header className="wh">
      <button className="back" onClick={onExit}>← Back to the war room</button>
      <div className="brand"><b>PROOFSTRIKE</b> <span>Simulation worlds on the server</span></div>
      <a className="wlink" href="#/kb">Knowledge base</a>
      <ProfileChip />
    </header>
    </>
  );
}

function NewWorld({ side: role, busy, onCreate }: { side: "player" | "opponent"; busy: boolean;
  onCreate: (role: "player" | "opponent", source: "starter" | "plan" | "run", extra?: { hall?: number; style?: string; run_id?: string; th?: number }) => void }) {
  const [hall, setHall] = useState(3);
  const [style, setStyle] = useState("balanced");
  const [runId, setRunId] = useState("");
  const [th, setTh] = useState(13);
  return (
    <div className="wnew">
      <b>New {role === "player" ? "player" : "opponent"} world</b>
      {role === "player" && <button disabled={busy} onClick={() => onCreate(role, "starter")}>Starter base</button>}
      <div>
        <label>hall <select value={hall} onChange={(e) => setHall(+e.target.value)}>{[1, 2, 3, 4, 5].map((h) => <option key={h}>{h}</option>)}</select></label>
        <label>style <select value={style} onChange={(e) => setStyle(e.target.value)}>{["balanced", "anti-air", "anti-ground"].map((s) => <option key={s}>{s}</option>)}</select></label>
        <button disabled={busy} onClick={() => onCreate(role, "plan", { hall, style })}>Planned base</button>
      </div>
      <div>
        <label>from analysis run <input value={runId} placeholder="R-2026…" onChange={(e) => setRunId(e.target.value.trim())} /></label>
        <label>TH <input type="number" min={1} max={17} value={th} onChange={(e) => setTh(+e.target.value)} /></label>
        <button disabled={busy || !runId} onClick={() => onCreate(role, "run", { run_id: runId, th })}>Rebuild from ARCHER's facts</button>
      </div>
    </div>
  );
}

function Explain({ exp, kind, busy, onPlace, onCancel }: { exp: PlaceExplanation; kind: string; busy: boolean; onPlace: () => void; onCancel: () => void }) {
  const ref = useDialog<HTMLElement>(true, onCancel);
  const e = exp.explanation;
  const best = (s?: { attack: { best: { style: string; side: string; stars: number; pct: number } | null } }) =>
    s?.attack.best ? `${s.attack.best.style} from the ${s.attack.best.side}: ${s.attack.best.stars}★ ${s.attack.best.pct}%` : "no attack possible";
  return (
    <aside className={`wexplain v-${exp.verdict}`} ref={ref} role="dialog" aria-modal="false" aria-labelledby="wexplain-title">
      <h3 id="wexplain-title">{DEF[kind]?.name} here: <b>{exp.verdict.toUpperCase()}</b></h3>
      {exp.reason && <p>{exp.reason}</p>}
      <p className="hint">Confidence: {exp.confidence == null ? "not measured yet" : `${Math.round(exp.confidence * 100)}%`}{exp.confidence_basis ? ` (${exp.confidence_basis})` : ""}</p>
      {e.valid && (
        <table className="pl-table"><tbody>
          {e.cost && <tr><td>Cost</td><td colSpan={2}>{e.cost.amount} {e.cost.res} (you have {e.cost.have}){e.cost.affordable ? "" : " - not enough"}</td></tr>}
          <tr><th /><th>Before</th><th>After</th></tr>
          <tr><td>Weakest ground side</td><td>{e.before?.cover.weakest_ground}</td><td>{e.after?.cover.weakest_ground}</td></tr>
          <tr><td>Weakest air side</td><td>{e.before?.cover.weakest_air}</td><td>{e.after?.cover.weakest_air}</td></tr>
          <tr><td>Best reference attack</td><td>{best(e.before)}</td><td>{best(e.after)}</td></tr>
        </tbody></table>
      )}
      <ul className="wops">
        {Object.entries(exp.opinions).map(([a, t]) => <li key={a}><b>{agentName(a)}</b> {t}</li>)}
      </ul>
      {e.alternatives && e.alternatives.length > 0 && (
        <p className="hint">Alternatives (dashed green on the map): {e.alternatives.map((a) => `(${a.x}, ${a.y})${a.attack ? ` → ${a.attack.pct}%` : ""}`).join(" · ")}</p>
      )}
      {e.note && <p className="hint">{e.note}</p>}
      <div className="wbtns">
        <button className="primary" disabled={busy || exp.verdict === "invalid"} onClick={onPlace}>Place it (rationale is recorded first)</button>
        <button onClick={onCancel}>Cancel</button>
      </div>
    </aside>
  );
}

function AttackReport({ r, onClose }: { r: AttackResult; onClose: () => void }) {
  const ref = useDialog<HTMLElement>(true, onClose);
  return (
    <aside className="wattack" ref={ref} role="dialog" aria-modal="false" aria-labelledby="wattack-title">
      <button className="ghost pdlg-x" onClick={onClose} aria-label="Close the attack report">×</button>
      <h3 id="wattack-title">Attack {r.ok ? "simulated" : "stopped"}</h3>
      {!r.ok && <p className="err" role="alert">{r.reason}</p>}
      {r.candidates && (
        <table className="pl-table"><caption className="sr-only">Attack candidates, best first</caption><thead><tr><th>#</th><th>Army</th><th>Side</th><th>Side cover</th><th>Predicted</th></tr></thead>
          <tbody>{r.candidates.map((c) => <tr key={c.rank} className={c.rank === 1 ? "pick" : ""}><td>{c.rank}</td><td>{c.style}</td><td>{c.side}</td><td>{c.side_cover}</td><td>{c.predicted_pct}%</td></tr>)}</tbody></table>
      )}
      <ol className="pl-debate">{r.debate.map((m, i) => <li key={i}><b>{agentName(m.from)} → {m.to === "all" ? "all" : agentName(m.to)}</b> <em>{m.kind}</em> {m.text}</li>)}</ol>
      {r.verification && <p><b>GUARDIAN:</b> {r.verification.result}: {r.verification.reason}</p>}
      {r.simulation && (
        <p><b>Simulation:</b> {r.simulation.stars}★ {r.simulation.pct}% in {r.simulation.time_s} s.
          {r.outcome && <> Predicted {r.outcome.predicted_pct}%, error {r.outcome.abs_error} points; the estimator now has {r.outcome.model_after.n} outcomes (mean error {r.outcome.model_after.mae ?? "-"}).</>}
          <br /><span className="hint">{r.simulation.note}</span></p>
      )}
      <p className="hint">Decision recorded before the simulation: {r.decision_hash.slice(0, 12)}…</p>
    </aside>
  );
}
