/*
 * frontend/src/ui/Dock.tsx - the floating glass upload dock at the bottom of the war room (replaces the old left
 * UploadPanel). Screenshot (PNG/JPG) + Town Hall level + optional two corner taps -> POST /api/runs.
 * Phases it sets in the UI store: INPUT_SELECTED when a valid file is picked, VALIDATING while the upload is checked
 * and accepted by the backend. From then on the phase comes from backend events only (src/state/ui.ts phaseOf).
 * A gameplay video is sent as `video`: the backend (vision/video.py) samples it, analyses the sharpest frame and
 * writes which frame it used to the Proof Ledger; the dock shows that frame info once the backend returns it.
 */
import { AnimatePresence, motion } from "framer-motion";
import { useRef, useState } from "react";
import { api } from "../api";
import { useUi } from "../state/ui";

const MAX_IMG = 15 * 1024 * 1024;
const MAX_VID = 80 * 1024 * 1024;
const VIDEO_TYPES_LIST = ["video/mp4", "video/webm", "video/quicktime", "video/x-msvideo", "video/x-matroska"];
const VIDEO_TYPES = VIDEO_TYPES_LIST;
const ACCEPT = `image/png,image/jpeg,${VIDEO_TYPES.join(",")}`;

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

export function Dock({ onStarted, busy, health, needTaps }: { onStarted: (runId: string, imgUrl: string) => void; busy: boolean; health: string | null; needTaps: string | null }) {
  const { dockOpen, setDock, setLocal } = useUi();
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [th, setTh] = useState(13);
  const [taps, setTaps] = useState<[number, number][]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [showTaps, setShowTaps] = useState(false);
  const [drag, setDrag] = useState(false);
  const [frameInfo, setFrameInfo] = useState<string | null>(null);
  const isVideo = !!file && file.type.startsWith("video/");
  const imgRef = useRef<HTMLImageElement>(null);

  const pick = (f: File | null) => {
    setErr(null);
    setTaps([]);
    if (url) URL.revokeObjectURL(url);
    setFrameInfo(null);
    const video = !!f && VIDEO_TYPES.includes(f.type);
    const bad = f && !video && !["image/png", "image/jpeg"].includes(f.type) ? `${f.name} is not a PNG/JPG screenshot or an MP4/WebM/MOV video.`
      : f && f.size > (video ? MAX_VID : MAX_IMG) ? `${f.name} is larger than ${video ? 80 : 15} MB.` : null;
    if (bad) {
      setFile(null);
      setUrl(null);
      setLocal("IDLE");
      setErr(bad);
      return;
    }
    setFile(f);
    setUrl(f ? URL.createObjectURL(f) : null);
    setLocal(f ? "INPUT_SELECTED" : "IDLE");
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
    setLocal("VALIDATING");
    try {
      const r = await api.startRun(file, th, taps.length === 2 ? taps : null);
      if (r.source) setFrameInfo(`Analysing frame ${r.source.frame_index}${r.source.time_s != null ? ` (${r.source.time_s.toFixed(1)} s)` : ""}, the sharpest of ${r.source.frames_sampled} sampled.`);
      onStarted(r.run_id, isVideo ? "" : url!);
      setDock(false);
    } catch (e) {
      setErr(String((e as Error).message));
      setLocal("INPUT_SELECTED");
    } finally {
      setSending(false);
    }
  };

  const tapsVisible = !!url && !isVideo && (showTaps || !!needTaps);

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
                  {needTaps ? <b className="err">Scout could not find the grid by itself ({needTaps.replace("NeedTwoTap: ", "")}). </b> : null}
                  Click the grass area's <b>top corner</b>, then its <b>right corner</b> ({taps.length}/2).
                </p>
                <div className="tapbox">
                  <img ref={imgRef} src={url!} alt="your screenshot" onClick={tap} />
                  {taps.map(([x, y], i) => {
                    const img = imgRef.current;
                    if (!img) return null;
                    return <span key={i} className="tapdot" style={{ left: `${(x / img.naturalWidth) * 100}%`, top: `${(y / img.naturalHeight) * 100}%` }}>{i + 1}</span>;
                  })}
                </div>
              </div>
            )}
            <div className="dock-title"><CloudIcon /> UPLOAD BATTLE FOOTAGE</div>
            <div className="dock-frame">
              {!file ? (
                <label
                  className={`dropzone${drag ? " over" : ""}`}
                  onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
                  onDragLeave={() => setDrag(false)}
                  onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files?.[0] ?? null); }}
                >
                  <input type="file" accept={ACCEPT} onChange={(e) => pick(e.target.files?.[0] ?? null)} />
                  <FilmIcon />
                  <span className="dz-main">Drop your screenshot or gameplay recording here</span>
                  <span className="dz-sub">PNG · JPG · MP4 · MOV · WEBM</span>
                </label>
              ) : (
                <div className="dock-row">
                  {isVideo ? <video className="thumb" src={url!} muted /> : <img className="thumb" src={url!} alt="" />}
                  <div className="fname"><b>{file.name}</b><span>{isVideo ? "gameplay video" : "screenshot"} · {(file.size / 1024 / 1024).toFixed(1)} MB</span></div>
                  <label className="th">
                    Town Hall
                    <select value={th} onChange={(e) => setTh(Number(e.target.value))}>
                      {Array.from({ length: 9 }, (_, i) => 9 + i).map((n) => <option key={n} value={n}>{n}</option>)}
                    </select>
                  </label>
                  {!isVideo && <button onClick={() => setShowTaps(!showTaps)}>{tapsVisible ? "Hide corners" : `Corners ${taps.length}/2`}</button>}
                </div>
              )}
              <div className="dock-actions">
                <label className="selectbtn">
                  <input type="file" accept={ACCEPT} onChange={(e) => pick(e.target.files?.[0] ?? null)} />
                  + {file ? "CHANGE FILE" : "SELECT GAMEPLAY FILE"}
                </label>
                {file && (
                  <button className="launch" disabled={sending || busy} onClick={run}>
                    {sending ? "VALIDATING…" : busy ? "RUN IN PROGRESS…" : "START ANALYSIS"}
                  </button>
                )}
              </div>
              <button className="ghost hide" onClick={() => setDock(false)} title="Hide the upload console">▾</button>
            </div>
            {err && <p className="err">Could not start: {err}</p>}
            {isVideo && !frameInfo && <p className="hint">Video: the backend samples it and analyses the sharpest frame; the frame it used is written to the Proof Ledger.</p>}
            {frameInfo && <p className="hint">{frameInfo}</p>}
            <p className="hint" title={health ?? ""}>
              {health ? health.replace(/ · missing keys:.*$/, " · API keys missing: local model, claims stay disputed") : "Checking the backend…"}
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
