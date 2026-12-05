/*
 * frontend/src/ui/VillagePage.tsx - #/village: village time (REQ-X2-002, REQ-X2-004).
 * The player enters what the game shows (builders' and the Laboratory's timers, resources, the upgrades they want with
 * the durations the game lists) and optionally a clan tag; the Upgrade & Economy agent plans it, GUARDIAN re-checks
 * every hard rule, and the plan is sealed in the Proof Ledger. Hero levels can be loaded from the official API.
 * Nothing here is estimated: an empty duration is refused, a missing value is never filled in.
 */
import { useState } from "react";
import { api, type UpgradeIn, type VillagePlan, type WarWindow } from "../api";
import { useSession } from "../state/session";
import { ProfileChip } from "./ProfileChip";
import SkipLink from "./SkipLink";

type Row = UpgradeIn & { key: number; costRes: "" | "gold" | "elixir" | "dark"; costAmount: number; after: string; by: number };
let nextKey = 1;
const row = (p: Partial<Row> = {}): Row => ({ key: nextKey++, name: "", kind: "building", hours: 0, priority: 3, costRes: "", costAmount: 0, after: "", by: 0, ...p });
const fmtH = (h: number) => (h >= 24 ? `day ${Math.floor(h / 24) + 1}, ${(h % 24).toFixed(1).replace(/\.0$/, "")} h` : `${h.toFixed(1).replace(/\.0$/, "")} h`);

export default function VillagePage({ onExit }: { onExit: () => void }) {
  const profile = useSession((s) => s.profile);
  const setDialog = useSession((s) => s.setDialog);
  const [builders, setBuilders] = useState<number[]>([0, 0]);
  const [lab, setLab] = useState(0);
  const [res, setRes] = useState({ gold: 0, elixir: 0, dark: 0 });
  const [caps, setCaps] = useState({ gold: 0, elixir: 0, dark: 0 });
  const [wars, setWars] = useState<WarWindow[]>([]);
  const [clan, setClan] = useState("");
  const [tag, setTag] = useState("");
  const [rows, setRows] = useState<Row[]>([row()]);
  const [out, setOut] = useState<VillagePlan | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const setRow = (k: number, p: Partial<Row>) => setRows((rs) => rs.map((r) => (r.key === k ? { ...r, ...p } : r)));
  const setBuilderCount = (n: number) => setBuilders((b) => (n > b.length ? [...b, ...Array(n - b.length).fill(0)] : b.slice(0, n)));

  const loadHeroes = async () => {
    setErr(null);
    try {
      const acc = await api.account(tag);
      const heroes = acc.facts.filter((f) => f.kind === "account.hero_level");
      if (!heroes.length) return setErr("The official API listed no heroes for that player.");
      setRows((rs) => [...rs.filter((r) => r.name), ...heroes.map((h) => {
        const v = h.value as { level: number; max: number | null };
        return row({ name: `${h.subject} ${v.level} → ${v.level + 1}`, kind: "hero", priority: 4 });
      })]);
    } catch (e) {
      setErr(`Could not load heroes: ${(e as Error).message}`);
    }
  };

  const plan = async () => {
    setErr(null);
    const missing = rows.filter((r) => !r.name.trim() || !(r.hours > 0));
    if (missing.length) return setErr("Every upgrade needs a name and the duration in hours the game shows (nothing is estimated).");
    setBusy(true);
    try {
      setOut(await api.villagePlan({
        builders, lab_h: lab, resources: res, wars, clan_tag: clan.trim() || null,
        caps: Object.fromEntries(Object.entries(caps).filter(([, n]) => n > 0)),
        upgrades: rows.map((r) => ({ name: r.name.trim(), kind: r.kind, hours: r.hours, priority: r.priority,
          cost: r.costRes ? { res: r.costRes, amount: r.costAmount } : null,
          requires: r.after.split(";").map((x) => x.trim()).filter(Boolean), due_h: r.by > 0 ? r.by : null })),
      }));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const days = out ? Array.from(new Set(out.plan.map((p) => Math.floor(p.start_h / 24)))).sort((a, b) => a - b) : [];
  return (
    <div className="kbpage village">
      <SkipLink />
      <header className="wh">
        <button className="back" onClick={onExit}>← Back to the war room</button>
        <div className="brand"><b>PROOFSTRIKE</b> <span>Village time: upgrade planner</span></div>
        <a className="wlink" href="#/worlds">Simulation worlds</a>
        <ProfileChip />
      </header>
      <main id="main" tabIndex={-1}>
      <p className="hint">Enter what the game shows. The Upgrade &amp; Economy agent plans builders, Laboratory and heroes so no hero is
        down on a war day; GUARDIAN re-checks every rule; the plan is sealed in the Proof Ledger. Durations and timers are yours or the
        official API's: nothing is estimated.</p>
      {err && <div className="banner bad" role="alert">{err}</div>}

      <form className="panel vform" onSubmit={(e) => { e.preventDefault(); void plan(); }}>
        <fieldset>
          <legend>Builders and Laboratory</legend>
          <label>Builders <input type="number" min={1} max={7} value={builders.length} onChange={(e) => setBuilderCount(Math.max(1, Math.min(7, +e.target.value)))} /></label>
          {builders.map((b, i) => (
            <label key={i}>Builder {i + 1} free in (h) <input type="number" min={0} step={0.1} value={b}
              onChange={(e) => setBuilders((bs) => bs.map((x, j) => (j === i ? +e.target.value : x)))} /></label>
          ))}
          <label>Laboratory free in (h) <input type="number" min={0} step={0.1} value={lab} onChange={(e) => setLab(+e.target.value)} /></label>
        </fieldset>
        <fieldset>
          <legend>Resources on hand</legend>
          {(["gold", "elixir", "dark"] as const).map((k) => (
            <label key={k}>{k} <input type="number" min={0} value={res[k]} onChange={(e) => setRes({ ...res, [k]: +e.target.value })} /></label>
          ))}
        </fieldset>
        <fieldset>
          <legend>Storage capacity (optional; 0 = not given)</legend>
          {(["gold", "elixir", "dark"] as const).map((k) => (
            <label key={k}>{k} cap <input type="number" min={0} value={caps[k]} onChange={(e) => setCaps({ ...caps, [k]: +e.target.value })} /></label>
          ))}
        </fieldset>
        <fieldset>
          <legend>War days (heroes must be home)</legend>
          <label>Clan tag (reads the current war or Clan War League from the official API) <input value={clan} placeholder="#CLANTAG" onChange={(e) => setClan(e.target.value)} /></label>
          {wars.map((w, i) => (
            <div key={i} className="vrow">
              <label>Label <input value={w.label} onChange={(e) => setWars(wars.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))} /></label>
              <label>Starts in (h) <input type="number" min={0} value={w.start_h} onChange={(e) => setWars(wars.map((x, j) => (j === i ? { ...x, start_h: +e.target.value } : x)))} /></label>
              <label>Ends in (h) <input type="number" min={0} value={w.end_h} onChange={(e) => setWars(wars.map((x, j) => (j === i ? { ...x, end_h: +e.target.value } : x)))} /></label>
              <button type="button" onClick={() => setWars(wars.filter((_, j) => j !== i))} aria-label={`Remove war day ${w.label}`}>Remove</button>
            </div>
          ))}
          <button type="button" onClick={() => setWars([...wars, { label: `war ${wars.length + 1}`, start_h: 24, end_h: 48 }])}>+ Add a war day</button>
        </fieldset>
        <fieldset>
          <legend>Upgrades you want</legend>
          <div className="vrow">
            <label>Player tag <input value={tag} placeholder="#PLAYERTAG" onChange={(e) => setTag(e.target.value)} /></label>
            <button type="button" disabled={!tag.trim()} onClick={() => void loadHeroes()}>Load my heroes (official API)</button>
          </div>
          {rows.map((r, i) => (
            <div key={r.key} className="vrow">
              <label>Upgrade {i + 1} <input value={r.name} placeholder="e.g. Archer Queen 90 → 91" onChange={(e) => setRow(r.key, { name: e.target.value })} /></label>
              <label>Kind <select value={r.kind} onChange={(e) => setRow(r.key, { kind: e.target.value as Row["kind"] })}>
                <option value="building">building</option><option value="hero">hero</option><option value="lab">research</option></select></label>
              <label>Hours (as the game shows) <input type="number" min={0} step={0.1} value={r.hours} onChange={(e) => setRow(r.key, { hours: +e.target.value })} /></label>
              <label>Priority <select value={r.priority} onChange={(e) => setRow(r.key, { priority: +e.target.value })}>
                {[5, 4, 3, 2, 1].map((p) => <option key={p} value={p}>{p}{p === 5 ? " (highest)" : p === 1 ? " (lowest)" : ""}</option>)}</select></label>
              <label>Cost in <select value={r.costRes} onChange={(e) => setRow(r.key, { costRes: e.target.value as Row["costRes"] })}>
                <option value="">not given</option><option value="gold">gold</option><option value="elixir">elixir</option><option value="dark">dark elixir</option></select></label>
              {r.costRes && <label>Amount <input type="number" min={0} value={r.costAmount} onChange={(e) => setRow(r.key, { costAmount: +e.target.value })} /></label>}
              <label>Requires (names, ; between) <input value={r.after} onChange={(e) => setRow(r.key, { after: e.target.value })} /></label>
              <label>Needed by (h, 0 = no deadline) <input type="number" min={0} value={r.by} onChange={(e) => setRow(r.key, { by: +e.target.value })} /></label>
              <button type="button" onClick={() => setRows(rows.filter((x) => x.key !== r.key))} disabled={rows.length === 1} aria-label={`Remove upgrade ${i + 1}`}>Remove</button>
            </div>
          ))}
          <button type="button" onClick={() => setRows([...rows, row()])}>+ Add an upgrade</button>
        </fieldset>
        {profile
          ? <button className="primary" disabled={busy}>{busy ? "Planning…" : "Plan and verify"}</button>
          : <button type="button" className="primary" onClick={() => setDialog(true)}>Choose a profile to plan</button>}
      </form>

      {out && (
        <section className="panel vout" aria-label="Upgrade plan">
          <h3>Plan <span className={`st st-${out.verification.result === "approved" ? "accepted" : "struck"}`}>{out.verification.result === "approved" ? "✔ approved by GUARDIAN" : "✖ rejected by GUARDIAN"}</span></h3>
          {out.alerts.length > 0 && <ul className="valerts">{out.alerts.map((a) => <li key={a}>{a}</li>)}</ul>}
          {out.infeasible && out.infeasible.length > 0 && <p className="banner bad" role="alert">✖ {out.infeasible.length} upgrade(s) cannot be scheduled: the reasons are listed above.</p>}
          {out.method && <p className="hint">Method: {out.method}.</p>}
          {out.war_source && <p className="hint">War days: {out.war_source}.</p>}
          {days.map((d) => (
            <table key={d} className="factstable">
              <caption>Day {d + 1}</caption>
              <thead><tr><th scope="col">Upgrade</th><th scope="col">Who</th><th scope="col">Start</th><th scope="col">Done</th><th scope="col">Cost</th><th scope="col">Why</th></tr></thead>
              <tbody>
                {out.plan.filter((p) => Math.floor(p.start_h / 24) === d).map((p) => (
                  <tr key={p.id}>
                    <th scope="row">{p.name}{p.kind === "hero" ? " (hero)" : ""}</th>
                    <td>{p.worker}</td><td>{fmtH(p.start_h)}</td><td>{fmtH(p.end_h)}</td>
                    <td>{p.affordable === null ? "not given" : p.affordable ? "✔ on hand" : `✖ short ${p.short?.amount} ${p.short?.res}`}</td>
                    <td>{p.why.join("; ") || "earliest free slot, by priority"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ))}
          <h4>GUARDIAN's checks</h4>
          <ul>{out.verification.checks.map((c) => <li key={c.rule}>{c.ok ? "✔" : "✖"} <b>{c.rule}</b>: {c.detail}</li>)}</ul>
          <h4>Against a naive plan ({out.baseline.name})</h4>
          <table className="factstable">
            <thead><tr><th scope="col">Measure</th><th scope="col">This plan</th><th scope="col">Naive</th></tr></thead>
            <tbody>
              <tr><th scope="row">Heroes down on a war day</th><td>{out.metrics.hero_war_conflicts}</td><td>{out.baseline.metrics.hero_war_conflicts}</td></tr>
              <tr><th scope="row">Idle builder hours</th><td>{out.metrics.idle_builder_hours}</td><td>{out.baseline.metrics.idle_builder_hours}</td></tr>
              <tr><th scope="row">All done after</th><td>{fmtH(out.metrics.finish_h)}</td><td>{fmtH(out.baseline.metrics.finish_h)}</td></tr>
            </tbody>
          </table>
          <h4>Agent messages</h4>
          <ol className="vmsgs">{out.messages.map((m, i) => <li key={i}><b>{m.from === "economy" ? "PLANNER" : "GUARDIAN"}</b> ({m.kind}): {m.text}</li>)}</ol>
          <p className="hint">Sealed in the Proof Ledger: line {out.ledger_seq}, <span className="mono">{out.ledger_hash.slice(0, 16)}…</span> · {out.note}</p>
        </section>
      )}
      </main>
      <footer className="cover-foot">This material is unofficial and is not endorsed by Supercell.</footer>
    </div>
  );
}
