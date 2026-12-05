/*
 * frontend/src/ui/KnowledgePage.tsx - #/kb: the knowledge base built from the user's manual (REQ-MP-007, REQ-MP-008).
 * In:  GET /api/kb (chapters and topics of the manual, each linked to Rules Pack entries or marked unknown),
 *      GET /api/kb/lookup?subject&aspect&th (one value: sourced from the Rules Pack, or unknown with the reason).
 * The game model's own value is shown apart and labelled; it is never presented as the real game's rule.
 */
import { useEffect, useState } from "react";
import { api, type KbCoverage, type KbLookup } from "../api";
import { ProfileChip } from "./ProfileChip";
import SkipLink from "./SkipLink";

export default function KnowledgePage({ onExit }: { onExit: () => void }) {
  const [kb, setKb] = useState<Awaited<ReturnType<typeof api.kb>> | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [filter, setFilter] = useState<"all" | "sourced" | "unknown">("all");
  const [open, setOpen] = useState<string | null>(null);
  const [q, setQ] = useState({ subject: "cannon", aspect: "range", th: 13 });
  const [res, setRes] = useState<KbLookup | null>(null);
  useEffect(() => { api.kb().then(setKb).catch((e: Error) => setErr(e.message)); }, []);
  const look = () => api.kbLookup(q.subject, q.aspect, q.th).then(setRes).catch((e: Error) => setErr(e.message));
  const show = (c: KbCoverage["chapters"][number]) => c.topics.filter((t) => filter === "all" || (filter === "sourced" ? t.status !== "unknown" : t.status === "unknown"));
  return (
    <div className="kbpage">
      <SkipLink />
      <header className="wh">
        <button className="back" onClick={onExit}>← Back to the war room</button>
        <div className="brand"><b>PROOFSTRIKE</b> <span>Knowledge base</span></div>
        <a className="wlink" href="#/worlds">Simulation worlds</a>
        <ProfileChip />
      </header>
      <main id="main" tabIndex={-1}>
      {err && <div className="banner bad">{err}</div>}
      <section className="kb-look panel">
        <h3>Look up a rule</h3>
        <form onSubmit={(e) => { e.preventDefault(); void look(); }}>
          <label>subject <input value={q.subject} onChange={(e) => setQ({ ...q, subject: e.target.value })} /></label>
          <label>aspect <input value={q.aspect} onChange={(e) => setQ({ ...q, aspect: e.target.value })} /></label>
          <label>TH <input type="number" min={1} max={17} value={q.th} onChange={(e) => setQ({ ...q, th: +e.target.value })} /></label>
          <button className="primary">Look up</button>
        </form>
        {res && (
          <div className={`kb-res s-${res.status}`}>
            <p><b>{res.subject} · {res.aspect}</b>: {res.status === "unknown" ? <em>unknown</em> : <>{JSON.stringify(res.value)} {res.unit ?? ""}</>}
              {res.rule_id && <small> (Rules Pack {res.rule_id}, {res.status})</small>}</p>
            {res.reason && <p className="hint">Why unknown: {res.reason}</p>}
            {res.sources.map((s, i) => <p key={i} className="hint">Source: <a href={s.url} target="_blank" rel="noreferrer">{s.url}</a>{s.read ? `, read ${s.read}` : ""}: “{s.says}”</p>)}
            {res.manual_refs.length > 0 && <p className="hint">Manual: {res.manual_refs.map((m) => `${m.id} ${m.title}`).join("; ")}</p>}
            {res.model && <p className="hint">Proofstrike game model (not the real game): {res.model.name}, range {res.model.range ?? "-"}, targets {res.model.targets ?? "-"}, size {res.model.size}. {res.model.note}</p>}
          </div>
        )}
      </section>
      {kb && (
        <section className="kb-cov panel">
          <h3>Manual coverage</h3>
          <p className="hint">{kb.source.file} · {kb.source.paragraphs} paragraphs · sha256 {kb.source.sha256.slice(0, 12)}… · built {new Date(kb.source.built_at).toLocaleString()} · Rules Pack {kb.rules_version}</p>
          <p><b>{kb.coverage.sourced}</b> topics backed by a sourced rule, <b>{kb.coverage.unknown}</b> marked unknown (no sourced value yet; never guessed).</p>
          <div className="wbar">{(["all", "sourced", "unknown"] as const).map((f) => <button key={f} className={filter === f ? "on" : ""} onClick={() => setFilter(f)}>{f}</button>)}</div>
          {kb.coverage.chapters.map((c) => {
            const ts = show(c);
            if (!ts.length) return null;
            const src = c.topics.filter((t) => t.status !== "unknown").length;
            return (
              <div key={c.id} className="kb-ch">
                <button className="kb-chh" onClick={() => setOpen(open === c.id ? null : c.id)}>{c.id} {c.title} <small>{src}/{c.topics.length} sourced</small></button>
                {open === c.id && <ul>{ts.map((t, i) => (
                  <li key={i} className={`s-${t.status}`}>{t.topic} {t.subject && <small>({t.subject})</small>} — {t.status}{t.rules.length > 0 && `: ${t.rules.join(", ")}`}</li>
                ))}</ul>}
              </div>
            );
          })}
        </section>
      )}
      </main>
      <footer>This material is unofficial and is not endorsed by Supercell.</footer>
    </div>
  );
}
