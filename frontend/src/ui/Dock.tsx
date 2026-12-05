/*
 * frontend/src/ui/Dock.tsx - the floating glass upload dock at the bottom of the war room.
 * In:   one or more screenshots (PNG/JPG) and/or gameplay videos (MP4/WebM/MOV/AVI/MKV), the Town Hall level, and for a
 *       single screenshot optional two corner taps.
 * Out:  one POST /api/runs per file, sent one after another: each upload shows its real byte progress (XHR), then the
 *       run's status from GET /api/runs/{id} until the backend reports finished or error. The first run opens the
 *       analysis page; later ones appear in History, which lists every recorded run from GET /api/runs.
 * Phases it sets in the UI store: INPUT_SELECTED when a valid file is picked, VALIDATING while an upload is checked
 * and accepted by the backend. From then on the phase comes from backend events only (src/state/ui.ts phaseOf).
 * A video is analysed by the backend on its sharpest sampled frame (vision/video.py); which frame is written to the
 * Proof Ledger and shown here once the backend returns it.
 * Live stream: "Share screen" uses the browser's own screen-share prompt (getDisplayMedia); "Grab frame" turns the
 * current frame of the shared window into a PNG screenshot and queues it like any upload. Read-only: it only sees
 * what the player chose to share, and sends nothing to the game.
 */
import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, type RunRow } from "../api";
import { useSession } from "../state/session";
import { useUi } from "../state/ui";

const MAX_IMG = 15 * 1024 * 1024;
const MAX_VID = 80 * 1024 * 1024;
const MAX_FILES = 10;
const VIDEO_TYPES = ["video/mp4", "video/webm", "video/quicktime", "video/x-msvideo", "video/x-matroska"];
const ACCEPT = `image/png,image/jpeg,${VIDEO_TYPES.join(",")}`;

interface Item {
  key: string; file: File; url: string; video: boolean;
  status: "queued" | "uploading" | "running" | "finished" | "error";
  pct: number; runId?: string; msg?: string;
}

/** Why a file cannot be sent, or null if it is fine (same limits as app/main.py and vision/video.py). */
export function rejectReason(f: { name: string; type: string; size: number }): string | null {
  const video = VIDEO_TYPES.includes(f.type);
  if (!video && !["image/png", "image/jpeg"].includes(f.type)) return `${f.name} is not a PNG/JPG screenshot or an MP4/WebM/MOV video.`;
  if (f.size === 0) return `${f.name} is empty.`;
  if (f.size > (video ? MAX_VID : MAX_IMG)) return `${f.name} is larger than ${video ? 80 : 15} MB.`;
  return null;
}

const CloudIcon = () => (
  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
    <path d="M7 18a5 5 0 0 1-.6-9.96A6 6 0 0 1 18 9a4.5 4.5 0 0 1-.5 9" /><path d="M12 12v8M8.5 15.5 12 12l3.5 3.5" />
  </svg>
);
const FilmIcon = () => (
  <svg width="40" height="34" viewBox="0 0 40 34" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
    <rect x="2" y="3" width="36" height="28" rx="3" /><path d="M8 3v28M32 3v28M2 10h6M2 17h6M2 24h6M32 10h6M32 17h6M32 24h6" />
    <path d="M17 12v10l8-5z" fill="currentColor" />
  </svg>
);

const STATUS_TEXT: Record<Item["status"], string> = { queued: "queued", uploading: "uploading", running: "agents working", finished: "finished", error: "error" };

export function Dock({ onStarted, onOpenRun, busy, health, needTaps, replays = [], onReplay }: {
  onStarted: (runId: string, imgUrl: string) => void; onOpenRun: (runId: string) => void; busy: boolean; health: string | null; needTaps: string | null;
  replays?: { file: string; label: string }[]; onReplay?: (file: string) => void;
}) {
  const { dockOpen, setDock, setLocal } = useUi();
  const { profile, setDialog } = useSession();
  const [items, setItems] = useState<Item[]>([]);
  const [th, setTh] = useState(13);
  const [taps, setTaps] = useState<[number, number][]>([]);
  const [errs, setErrs] = useState<string[]>([]);
  const [sending, setSending] = useState(false);
  const [showTaps, setShowTaps] = useState(false);
  const [drag, setDrag] = useState(false);
  const [frameInfo, setFrameInfo] = useState<string | null>(null);
  const [history, setHistory] = useState<RunRow[] | null>(null);
  const [historyErr, setHistoryErr] = useState<string | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const imgRef = useRef<HTMLImageElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [sharing, setSharing] = useState(false);

  const share = async () => {
    try {
      const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
      const v = document.createElement("video");
      v.muted = true;
      v.srcObject = stream;
      await v.play();
      streamRef.current = stream;
      videoRef.current = v;
      stream.getVideoTracks()[0]?.addEventListener("ended", () => stopShare());
      setSharing(true);
    } catch (e) {
      setErrs([`Screen sharing did not start: ${(e as Error).message}`]);
    }
  };
  const stopShare = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    videoRef.current = null;
    setSharing(false);
  };
  useEffect(() => () => streamRef.current?.getTracks().forEach((t) => t.stop()), []);
  const grab = () => {
    const v = videoRef.current;
    if (!v || !v.videoWidth) return setErrs(["The shared screen has no frame yet: try again in a moment."]);
    const c = document.createElement("canvas");
    c.width = v.videoWidth;
    c.height = v.videoHeight;
    c.getContext("2d")!.drawImage(v, 0, 0);
    c.toBlob((b) => {
      if (b) add([new File([b], `live-frame-${new Date().toISOString().replace(/[:.]/g, "-")}.png`, { type: "image/png" })]);
    }, "image/png");
  };
  // the one file corner taps apply to: the only file, or the only one queued (e.g. a failed file sent again)
  const queuedItems = items.filter((x) => x.status === "queued");
  const single = queuedItems.length === 1 ? queuedItems[0] : items.length === 1 ? items[0] : null;

  const patch = (key: string, p: Partial<Item>) => setItems((xs) => xs.map((x) => (x.key === key ? { ...x, ...p } : x)));

  const loadHistory = useCallback(() => {
    api.runs().then((r) => { setHistory(r); setHistoryErr(null); }).catch((e: Error) => setHistoryErr(e.message));
  }, []);
  useEffect(() => { if (dockOpen) loadHistory(); }, [dockOpen, loadHistory]);

  const add = (list: FileList | File[] | null) => {
    if (!list || sending) return;
    const bad: string[] = [];
    const ok: Item[] = [];
    for (const f of Array.from(list)) {
      const why = rejectReason(f);
      if (why) bad.push(why);
      else ok.push({ key: `${f.name}-${f.size}-${f.lastModified}-${Math.random()}`, file: f, url: URL.createObjectURL(f), video: VIDEO_TYPES.includes(f.type), status: "queued", pct: 0 });
    }
    // a new pick replaces the finished / failed list from the previous batch
    const keep = items.filter((x) => x.status === "queued");
    const next = [...keep, ...ok];
    if (next.length > MAX_FILES) bad.push(`Up to ${MAX_FILES} files at a time: ${next.length - MAX_FILES} not added.`);
    for (const x of items) if (!keep.includes(x)) URL.revokeObjectURL(x.url);
    setItems(next.slice(0, MAX_FILES));
    setErrs(bad);
    setTaps([]);
    setFrameInfo(null);
    setLocal(next.length ? "INPUT_SELECTED" : "IDLE");
  };

  const drop = (key: string) => setItems((xs) => {
    const x = xs.find((i) => i.key === key);
    if (x) URL.revokeObjectURL(x.url);
    const rest = xs.filter((i) => i.key !== key);
    if (!rest.length) setLocal("IDLE");
    return rest;
  });

  const tap = (e: React.MouseEvent<HTMLImageElement>) => {
    const img = imgRef.current;
    if (!img) return;
    const r = img.getBoundingClientRect();
    const x = ((e.clientX - r.left) / r.width) * img.naturalWidth;
    const y = ((e.clientY - r.top) / r.height) * img.naturalHeight;
    setTaps((t) => (t.length >= 2 ? [[x, y]] : [...t, [x, y]]));
  };

  /** Send the queued files one at a time; wait for each run to end before the next, so runs never compete. */
  const run = async () => {
    const queue = items.filter((x) => x.status === "queued");
    if (!queue.length) return;
    setSending(true);
    setErrs([]);
    let first = true;
    for (const it of queue) {
      setLocal("VALIDATING");
      patch(it.key, { status: "uploading", pct: 0 });
      try {
        const r = await api.startRun(it.file, th, single?.key === it.key && taps.length === 2 ? taps : null, (pct) => patch(it.key, { pct }));
        patch(it.key, { status: "running", pct: 100, runId: r.run_id });
        if (r.source) {
          const info = `${it.file.name}: frame ${r.source.frame_index}${r.source.time_s != null ? ` (${r.source.time_s.toFixed(1)} s)` : ""}, the sharpest of ${r.source.frames_sampled} sampled.`;
          setFrameInfo(info);
          patch(it.key, { msg: info });
        }
        if (first) {
          onStarted(r.run_id, it.video ? "" : it.url);
          first = false;
        }
        const end = await api.waitRun(r.run_id);
        patch(it.key, { status: end.status === "finished" ? "finished" : "error", msg: end.error ?? undefined });
      } catch (e) {
        patch(it.key, { status: "error", msg: String((e as Error).message) });
        if (first) setLocal("INPUT_SELECTED");
      }
      loadHistory();
    }
    setSending(false);
  };

  const queued = items.filter((x) => x.status === "queued").length;
  const tapsVisible = !!single && !single.video && single.status === "queued" && (showTaps || !!needTaps);

  return (
    <>
      <AnimatePresence>
        {dockOpen && (
          <motion.div
            className="dock"
            initial={{ y: 140, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: 140, opacity: 0 }}
            transition={{ type: "spring", stiffness: 160, damping: 22 }}
          >
            {tapsVisible && (
              <div className="dock-taps">
                <p>
                  {needTaps ? <b className="err">ARCHER could not find the grid by itself ({needTaps.replace("NeedTwoTap: ", "")}). </b> : null}
                  Click the grass area's <b>top corner</b>, then its <b>right corner</b> ({taps.length}/2).
                </p>
                <div className="tapbox">
                  {/* pointing at two spots on a picture has no keyboard equivalent; without taps the backend's automatic grid fit is used */}
                  {/* eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-noninteractive-element-interactions */}
                  <img ref={imgRef} src={single!.url} alt="Your screenshot: click its top corner, then its right corner" onClick={tap} />
                  {taps.map(([x, y], i) => {
                    const img = imgRef.current;
                    if (!img) return null;
                    return <span key={i} className="tapdot" style={{ left: `${(x / img.naturalWidth) * 100}%`, top: `${(y / img.naturalHeight) * 100}%` }}>{i + 1}</span>;
                  })}
                </div>
              </div>
            )}
            {showHistory && (
              <div className="dock-history">
                <div className="dh-head"><b>Analysis history</b><button onClick={loadHistory}>refresh</button><button onClick={() => setShowHistory(false)}>×</button></div>
                {historyErr && <p className="err">Could not read the run list: {historyErr}</p>}
                {history && !history.length && <p className="hint">No runs recorded yet.</p>}
                {history && history.length > 0 && (
                  <ul>
                    {history.slice(0, 12).map((r) => (
                      <li key={r.run_id}>
                        <button onClick={() => onOpenRun(r.run_id)} title="Open this run's analysis page">
                          <span className="mono">{r.run_id}</span>
                          <span className={`dh-st ${r.status}`}>{r.status}</span>
                          <span>{r.started_at ? new Date(r.started_at).toLocaleString() : ""}</span>
                          {r.receipt_hash && <span className="dh-rc" title={r.receipt_hash}>receipt</span>}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
            <div className="dock-title"><CloudIcon /> UPLOAD BATTLE FOOTAGE</div>
            <div className="dock-frame">
              {!items.length ? (
                <label
                  className={`dropzone${drag ? " over" : ""}`}
                  onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
                  onDragLeave={() => setDrag(false)}
                  onDrop={(e) => { e.preventDefault(); setDrag(false); add(e.dataTransfer.files); }}
                >
                  <input type="file" accept={ACCEPT} multiple onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
                  <FilmIcon />
                  <span className="dz-main">Drop your screenshots or gameplay recordings here</span>
                  <span className="dz-sub">PNG · JPG · MP4 · MOV · WEBM · up to {MAX_FILES} files</span>
                </label>
              ) : (
                <div className="dock-files"
                  onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
                  onDrop={(e) => { e.preventDefault(); setDrag(false); add(e.dataTransfer.files); }}>
                  {items.map((it) => (
                    <div key={it.key} className={`dock-row st-${it.status}`}>
                      {it.video ? <video className="thumb" src={it.url} muted controls={!!single} preload="metadata" /> : <img className="thumb" src={it.url} alt="" />}
                      <div className="fname">
                        <b>{it.file.name}</b>
                        <span>
                          {it.video ? "gameplay video" : "screenshot"} · {(it.file.size / 1024 / 1024).toFixed(1)} MB · {STATUS_TEXT[it.status]}
                          {it.status === "uploading" && ` ${it.pct}%`}
                          {it.runId && <> · <button className="linkish" onClick={() => onOpenRun(it.runId!)}>{it.runId}</button></>}
                        </span>
                        {(it.status === "uploading" || it.status === "running") && (
                          <i className="dock-bar"><i style={{ width: `${it.status === "running" ? 100 : it.pct}%` }} className={it.status === "running" ? "busy" : ""} /></i>
                        )}
                        {it.msg && it.status === "error" && <span className="err-inline">{it.msg}</span>}
                      </div>
                      {it.status === "error" && !sending && <button className="linkish" onClick={() => { patch(it.key, { status: "queued", pct: 0, msg: undefined, runId: undefined }); setTaps([]); setShowTaps(true); }} title="Queue this file again; with one file queued you can give the two grid corners">retry</button>}
                      {it.status === "queued" && !sending && <button className="ghost x" onClick={() => drop(it.key)} title="Remove from the list">×</button>}
                    </div>
                  ))}
                  <div className="dock-opts">
                    <label className="th">
                      Town Hall
                      <select value={th} onChange={(e) => setTh(Number(e.target.value))} disabled={sending}>
                        {Array.from({ length: 9 }, (_, i) => 9 + i).map((n) => <option key={n} value={n}>{n}</option>)}
                      </select>
                    </label>
                    {single && !single.video && single.status === "queued" && <button onClick={() => setShowTaps(!showTaps)}>{tapsVisible ? "Hide corners" : `Corners ${taps.length}/2`}</button>}
                    {items.length > 1 && <span className="hint-inline">Files are analysed one after another; corner taps work when one screenshot is queued (use retry on a file that needs them).</span>}
                  </div>
                </div>
              )}
              <div className="dock-actions">
                <label className="selectbtn">
                  <input type="file" accept={ACCEPT} multiple disabled={sending} onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
                  + {items.length ? "ADD FILES" : "SELECT GAMEPLAY FILES"}
                </label>
                {!sharing
                  ? <button className="ghost" onClick={() => void share()} disabled={sending} title="Share your game window (browser prompt), then grab frames from it">LIVE: SHARE SCREEN</button>
                  : <>
                    <button className="ghost" onClick={grab} disabled={sending}>GRAB FRAME</button>
                    <button className="ghost" onClick={stopShare}>STOP SHARING</button>
                  </>}
                {queued > 0 && !profile && (
                  <button className="launch" onClick={() => setDialog(true)} title="Analyses are saved under a local profile">CHOOSE A PROFILE TO ANALYSE</button>
                )}
                {queued > 0 && profile && (
                  <button className="launch" disabled={sending || busy} onClick={run}>
                    {sending ? "SENDING…" : busy ? "RUN IN PROGRESS…" : queued > 1 ? `ANALYSE ${queued} FILES` : "START ANALYSIS"}
                  </button>
                )}
              </div>
              <button className="ghost hide" onClick={() => setDock(false)} title="Hide the upload console">▾</button>
            </div>
            {errs.map((e) => <p key={e} className="err">{e}</p>)}
            {items.some((x) => x.video) && !frameInfo && <p className="hint">Video: the backend samples it and analyses the sharpest frame; the frame it used is written to the Proof Ledger.</p>}
            {frameInfo && <p className="hint">{frameInfo}</p>}
            <p className="hint">
              <a href="#/worlds">World simulator</a> · <a href="#/kb">Knowledge base</a> · Click any agent station to see its profile · <button className="linkish" onClick={() => setShowHistory(!showHistory)}>history{history ? ` (${history.length})` : ""}</button>
              {replays.length > 0 && onReplay && (
                <> · <select className="replaysel" aria-label="Watch a recorded run" value="" onChange={(e) => e.target.value && onReplay(e.target.value)}>
                  <option value="">watch a recorded run…</option>
                  {replays.map((r) => <option key={r.file} value={r.file}>{r.label}</option>)}
                </select></>
              )}
            </p>
            <p className="hint" title={health ?? ""}>
              {health ? health.replace(/ · missing keys:.*$/, " · API keys missing: local model, claims stay disputed") : "Checking the backend…"} · The base on the island is an illustrative layout
            </p>
          </motion.div>
        )}
      </AnimatePresence>
      {!dockOpen && (
        <button className="dock-tab" onClick={() => setDock(true)}>▴ UPLOAD BATTLE FOOTAGE</button>
      )}
    </>
  );
}
