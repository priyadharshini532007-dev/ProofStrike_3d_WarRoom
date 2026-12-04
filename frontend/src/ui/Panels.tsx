/*
 * frontend/src/ui/Panels.tsx - the panels around the war room (REQ-WEB-011..015, REQ-WEB-018, REQ-WEB-020/021).
 *   UploadPanel     screenshot + Town Hall level (+ optional two corner taps) -> POST /api/runs, then follow it live
 *   LiveFeed        plain-language line per event: what each agent saw, claimed, objected to, decided
 *   ClaimsPanel     every visible claim: template, cited facts, verdict colour, reason; click selects
 *   EvidenceDrawer  the selected claim: fact rows, detector crop from your screenshot, rule source and date
 *   ReceiptPanel    receipt hash + Verify (the browser recomputes the whole chain itself) + server verify
 *   TwoSystemPanel  the ordinary AI's answer on the same facts beside the verdicts
 *   ApprovalPanel   your final approve / reject, written to the Proof Ledger
 *   ConnectionBanner, DebugCorner
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { api, type Baseline, type RulesInfo } from "../api";
import type { LedgerLine } from "../events/types";
import { verifyChain, type ChainResult } from "../ledger/verifyChain";
import { agentName, claimText, type FeedItem } from "../state/narrate";
import { claimShown, visibleClaims, type ClaimView, type WarRoomState } from "../state/warroom";
import { AGENT_COLOR, VERDICT_COLOR } from "../three/colors";

/* ------------------------------------------------------------------ upload */

export function UploadPanel({ onStarted, busy, health, needTaps }: { onStarted: (runId: string, imgUrl: string) => void; busy: boolean; health: string | null; needTaps: string | null }) {
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [th, setTh] = useState(13);
  const [taps, setTaps] = useState<[number, number][]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const imgRef = useRef<HTMLImageElement>(null);

  const pick = (f: File | null) => {
    setFile(f);
    setTaps([]);
    setErr(null);
    if (url) URL.revokeObjectURL(url);
    setUrl(f ? URL.createObjectURL(f) : null);
  };

  const tap = (e: React.MouseEvent<HTMLImageElement>) => {
    const img = imgRef.current;
    if (!img) return;
    const r = img.getBoundingClientRect();
    const x = ((e.clientX - r.left) / r.width) * img.naturalWidth;
    const y = ((e.clientY - r.top) / r.height) * img.naturalHeight;
    setTaps((t) => (t.length >= 2 ? [[x, y]] : [...t, [x, y]]));
  };

  const run = async () => {
    if (!file) return;
    setSending(true);
    setErr(null);
    try {
      const r = await api.startRun(file, th, taps.length === 2 ? taps : null);
      onStarted(r.run_id, url!);
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setSending(false);
    }
  };

  return (
    <section className="panel upload">
      <h3>1 · Upload your base</h3>
      <label className="file">
        <input type="file" accept="image/png,image/jpeg" onChange={(e) => pick(e.target.files?.[0] ?? null)} />
        {file ? file.name : "Choose a screenshot (PNG or JPG)"}
      </label>
      {url && (
        <div className="tapbox">
          <img ref={imgRef} src={url} alt="your screenshot" onClick={tap} />
          {taps.map(([x, y], i) => {
            const img = imgRef.current;
            if (!img) return null;
            return <span key={i} className="tapdot" style={{ left: `${(x / img.naturalWidth) * 100}%`, top: `${(y / img.naturalHeight) * 100}%` }}>{i + 1}</span>;
          })}
        </div>
      )}
      {needTaps && url && (
        <p className="err">Scout could not find the grid by itself ({needTaps.replace("NeedTwoTap: ", "")}). Click the grass area's <b>top corner</b>, then its <b>right corner</b> on your screenshot, and run again.</p>
      )}
      {url && <p className="hint">{needTaps ? "" : "Optional: "}if the grid is not found automatically, click the grid's <b>top corner</b>, then its <b>right corner</b> ({taps.length}/2).</p>}
      <div className="row">
        <label>
          Town Hall
          <select value={th} onChange={(e) => setTh(Number(e.target.value))}>
            {Array.from({ length: 9 }, (_, i) => 9 + i).map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <button className="primary" disabled={!file || sending || busy} onClick={run}>
          {sending ? "Uploading…" : busy ? "Run in progress…" : "Run the five agents"}
        </button>
      </div>
      {err && <p className="err">Could not start: {err}</p>}
      {health && <p className="hint">{health}</p>}
      <p className="hint">Read-only: names and chat are blurred before anything else. Proofstrike never touches the game.</p>
    </section>
  );
}

/* ------------------------------------------------------------------ live feed */

export function LiveFeed({ feed, onSelect }: { feed: FeedItem[]; onSelect: (claimId: string) => void }) {
  const box = useRef<HTMLElement>(null);
  useEffect(() => {
    const el = box.current;
    if (el) el.scrollTop = el.scrollHeight; // scroll the feed itself, never the page
  }, [feed.length]);
  return (
    <section className="panel feed" ref={box}>
      <h3>2 · Live reasoning</h3>
      {feed.length === 0 && <p className="hint">Nothing yet. Each agent's work appears here as it happens, from real backend events only.</p>}
      <ol>
        {feed.map((f) => (
          <li key={f.seq} className={`tone-${f.tone}`} onClick={() => f.claimId && onSelect(f.claimId)} style={{ cursor: f.claimId ? "pointer" : "default" }}>
            <span className="who" style={{ color: AGENT_COLOR[f.agent] ?? "#8FA3BF" }}>{agentName(f.agent)}</span>
            <span className="what">{f.title}</span>
            {f.detail && <span className="detail">{f.detail}</span>}
          </li>
        ))}
      </ol>
    </section>
  );
}

/* ------------------------------------------------------------------ claims + evidence */

export function ClaimsPanel({ state, selected, onSelect }: { state: WarRoomState; selected: string | null; onSelect: (id: string) => void }) {
  const claims = visibleClaims(state);
  return (
    <section className="panel claims">
      <h3>3 · Claims and verdicts</h3>
      {claims.length === 0 && <p className="hint">No claims yet.</p>}
      <ul>
        {claims.map((c) => {
          const shown = claimShown(c);
          return (
            <li key={c.claim_id} className={c.claim_id === selected ? "sel" : ""} onClick={() => onSelect(c.claim_id)}>
              <span className="badge" style={{ background: VERDICT_COLOR[shown] }}>{shown}</span>
              <b>{c.claim_id}</b> <span className="tpl">{c.template}</span> {claimText(c)}
              {c.verdict && <div className="reason">{c.verdict.reason}</div>}
            </li>
          );
        })}
      </ul>
      <p className="hint">Advice, not a guarantee. Accepted means the code recomputed it from cited facts and a second model agreed.</p>
    </section>
  );
}

export function EvidenceDrawer({ state, claim, imgUrl, rules }: { state: WarRoomState; claim: ClaimView | null; imgUrl: string | null; rules: RulesInfo | null }) {
  if (!claim) return <section className="panel evidence"><h3>Evidence</h3><p className="hint">Click a claim to see its evidence.</p></section>;
  const ruleIds = new Set<string>();
  if (typeof claim.args.rule_id === "string") ruleIds.add(claim.args.rule_id);
  claim.objections.forEach((o) => o.rule_id && ruleIds.add(o.rule_id));
  claim.cites.filter((c) => c.startsWith("R-")).forEach((c) => ruleIds.add(c));
  return (
    <section className="panel evidence">
      <h3>Evidence for {claim.claim_id}</h3>
      <p><b>Claim:</b> {claimText(claim)}</p>
      <p className="mono">{claim.template}({Object.entries(claim.args).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ")})</p>
      {claim.verdict && (
        <p>
          <span className="badge" style={{ background: VERDICT_COLOR[claim.verdict.result] }}>{claim.verdict.result}</span>{" "}
          code check <b>{claim.verdict.code_check}</b>; recomputed <span className="mono">{claim.verdict.recomputed ?? "not checkable"}</span>
          {claim.vote && <> · second model: <b>{claim.vote.vote.replace("_", " ")}</b> ({claim.vote.provider})</>}
        </p>
      )}
      {claim.objections.map((o, i) => (
        <p key={i} className="objection">Critic ({o.kind}{o.approximate ? ", approximate" : ""}): {o.reason}</p>
      ))}
      <table>
        <thead><tr><th>Fact</th><th>What</th><th>Tile</th><th>Conf</th><th>Status</th><th>Crop</th></tr></thead>
        <tbody>
          {claim.cites.map((id) => {
            const f = state.facts[id];
            if (!f) return <tr key={id}><td>{id}</td><td colSpan={5} className="hint">{id.startsWith("R-") ? "rule (below)" : "account / other fact"}</td></tr>;
            return (
              <tr key={id}>
                <td>{id}</td><td>{f.cls.replace(/_/g, " ")}</td><td>({f.tile[0]},{f.tile[1]})</td><td>{f.conf.toFixed(2)}</td><td>{f.status}</td>
                <td>{imgUrl && f.box_px ? <Crop url={imgUrl} box={f.box_px} /> : <span className="hint">-</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {[...ruleIds].map((rid) => {
        const e = rules?.entries[rid];
        if (!e) return <p key={rid} className="hint">{rid}: rule details not loaded</p>;
        return (
          <div key={rid} className="rule">
            <b>{rid}</b> {e.rule} {e.subject}: {JSON.stringify(e.value)} {e.unit ?? ""} <span className={`st st-${e.status}`}>{e.status}</span>
            {e.sources.map((s, i) => <div key={i} className="hint">source: {s.url} · read {s.read ?? "not yet"} · says "{s.says}"</div>)}
          </div>
        );
      })}
      {!imgUrl && <p className="hint">Detector crops are shown for your own uploads; replays do not carry the screenshot.</p>}
    </section>
  );
}

function Crop({ url, box }: { url: string; box: number[] }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const img = new Image();
    img.onload = () => {
      const c = ref.current;
      if (!c) return;
      const [x1, y1, x2, y2] = box;
      const w = Math.max(1, x2 - x1), h = Math.max(1, y2 - y1);
      c.width = 64;
      c.height = Math.round((64 * h) / w);
      c.getContext("2d")!.drawImage(img, x1, y1, w, h, 0, 0, c.width, c.height);
    };
    img.src = url;
  }, [url, box]);
  return <canvas ref={ref} className="crop" />;
}

/* ------------------------------------------------------------------ receipt + verify */

export function ReceiptPanel({ state, replayLedger, live }: { state: WarRoomState; replayLedger: LedgerLine[] | null; live: boolean }) {
  const [res, setRes] = useState<ChainResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const verify = async () => {
    setBusy(true);
    setErr(null);
    try {
      const lines = replayLedger ?? (await api.ledgerLines()).lines;
      setRes(await verifyChain(lines));
      if (live && state.runId) await api.verifyServer(state.runId); // the server's own check also lands as a ledger.verify event
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  };
  const rh = state.receipt?.receipt_hash ?? state.run.receiptHash;
  return (
    <section className="panel receipt">
      <h3>4 · Proof receipt</h3>
      {rh ? <p className="mono break">{rh}</p> : <p className="hint">The receipt appears when the review is sealed.</p>}
      {state.plan && <p>{state.plan.accepted} accepted · {state.plan.struck} struck · {state.plan.disputed} disputed</p>}
      <button disabled={busy || (!replayLedger && !live)} onClick={verify}>{busy ? "Recomputing…" : "Verify in this browser"}</button>
      {res && (
        <p className={res.ok ? "ok" : "bad"}>
          {res.ok ? `Chain intact: ${res.checked} lines recomputed here, head ${res.head?.slice(0, 12)}…` : `Chain BROKEN at line ${res.broken_at}: ${res.reason}`}
        </p>
      )}
      {err && <p className="err">{err}</p>}
      <p className="hint">This proves the record was not changed after it was written. It does not prove the facts were right.</p>
    </section>
  );
}

/* ------------------------------------------------------------------ two systems */

export function TwoSystemPanel({ state, live, recorded }: { state: WarRoomState; live: boolean; recorded: Baseline | null }) {
  const [b, setB] = useState<Baseline | null>(recorded);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setB(recorded);
  }, [recorded, state.runId]);
  const ask = async () => {
    if (!state.runId) return;
    setBusy(true);
    setErr(null);
    try {
      setB(await api.baseline(state.runId));
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  };
  const claims = visibleClaims(state);
  return (
    <section className="panel twosys">
      <h3>Ordinary AI vs Proofstrike</h3>
      <div className="cols">
        <div>
          <h4>Ordinary AI (same facts, no checks)</h4>
          {b ? <ul>{b.statements.map((s, i) => <li key={i}>{s}</li>)}</ul> : <p className="hint">{live ? "Not asked yet." : "Not recorded for this replay."}</p>}
          {b && <p className="hint">{b.provider} {b.model}</p>}
          {live && !b && <button disabled={busy || state.run.status !== "finished"} onClick={ask}>{busy ? "Asking…" : "Ask the ordinary AI"}</button>}
          {err && <p className="err">{err}</p>}
        </div>
        <div>
          <h4>Proofstrike (checked)</h4>
          <ul>{claims.map((c) => <li key={c.claim_id}><span className="badge" style={{ background: VERDICT_COLOR[claimShown(c)] }}>{claimShown(c)}</span> {claimText(c)}</li>)}</ul>
        </div>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ human approval */

export function ApprovalPanel({ state, live, onError }: { state: WarRoomState; live: boolean; onError: (m: string) => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const counts = useMemo(() => {
    const c = { accepted: 0, struck: 0, disputed: 0, pending: 0 };
    visibleClaims(state).forEach((x) => (c[claimShown(x)] += 1));
    return c;
  }, [state]);
  const decide = async (d: "approved" | "rejected") => {
    if (!state.runId) return;
    setBusy(true);
    try {
      await api.approve(state.runId, d, note); // the decision comes back as a human.approval event; the panel updates from it
    } catch (e) {
      onError(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  };
  if (state.approval)
    return (
      <section className={`panel approval done-${state.approval.decision}`}>
        <h3>5 · Your decision</h3>
        <p>You <b>{state.approval.decision}</b> this plan. Recorded in the Proof Ledger (event {state.approval.seq}, line hash {state.approval.ledger_hash?.slice(0, 12)}…).</p>
        {state.approval.note && <p>Note: {state.approval.note}</p>}
      </section>
    );
  const ready = state.run.status === "finished";
  return (
    <section className="panel approval">
      <h3>5 · Your decision</h3>
      {!ready && <p className="hint">Available when the review has finished and the receipt is sealed.</p>}
      {ready && (
        <>
          <p>{counts.accepted} accepted · {counts.struck} struck · {counts.disputed} disputed. Struck claims are never part of the plan; disputed ones need your judgement.</p>
          {!live && <p className="hint">This is a replay: decisions can only be made on your own live runs.</p>}
          <textarea placeholder="Optional note (why you approve or reject)" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} disabled={!live} />
          <div className="row">
            <button className="good" disabled={!live || busy} onClick={() => decide("approved")}>Approve plan</button>
            <button className="bad" disabled={!live || busy} onClick={() => decide("rejected")}>Reject plan</button>
          </div>
        </>
      )}
    </section>
  );
}

/* ------------------------------------------------------------------ banner + debug */

export function ConnectionBanner({ state }: { state: WarRoomState }) {
  if (state.connection !== "lost") return null;
  return <div className="banner">Connection lost. The war room is frozen at event {state.lastSeq}; it resumes from the next event when the stream reconnects.</div>;
}

export function DebugCorner({ state, rejected }: { state: WarRoomState; rejected: number }) {
  const [open, setOpen] = useState(false);
  return (
    <div className={`debug ${open ? "open" : ""}`}>
      <button onClick={() => setOpen(!open)}>{open ? "hide" : "events"}</button>
      {open && (
        <div>
          <div>run {state.runId ?? "-"} · seq {state.lastSeq} · rejected {rejected}{state.gapAfter !== null ? ` · gap after ${state.gapAfter}` : ""}</div>
          {state.log.slice(-14).map((l) => (
            <div key={l.seq} className="mono">#{l.seq} {l.type} {l.ledger_seq ? `L${l.ledger_seq} ${l.ledger_hash?.slice(0, 10)}` : "(no ledger)"}</div>
          ))}
        </div>
      )}
    </div>
  );
}
