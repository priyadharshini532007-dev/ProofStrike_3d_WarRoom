/*
 * frontend/src/App.tsx - the Proofstrike war room page.
 *
 * Flow: upload a screenshot -> POST /api/runs -> follow that run's live events (src/events/bus.ts) -> the reducer
 * (src/state/warroom.ts) updates the 3D room, the live reasoning feed and the panels -> when the review is sealed,
 * verify the chain in the browser and make the final decision (approve / reject), which is written to the ledger.
 * Source badge is always visible: LIVE, "REPLAY of run <id>, recorded <time>", or DEV FIXTURE.
 */
import { Component, Suspense, lazy, useCallback, useEffect, useMemo, useReducer, useRef, useState, type ReactNode } from "react";
import { api, type Baseline, type RulesInfo } from "./api";
import { LiveSource, ReplaySource, type BusStats, type RecordedRun } from "./events/bus";
import type { LedgerLine } from "./events/types";
import Blueprint2D from "./fallback/Blueprint2D";
import { initialState, reduce } from "./state/warroom";
import type { Quality } from "./three/WarRoom";
import {
  ApprovalPanel, ClaimsPanel, ConnectionBanner, DebugCorner, EvidenceDrawer, LiveFeed, ReceiptPanel, TwoSystemPanel, UploadPanel,
} from "./ui/Panels";

const WarRoom = lazy(() => import("./three/WarRoom"));
const DISCLAIMER = "This material is unofficial and is not endorsed by Supercell.";

function hasWebGL2(): boolean {
  try {
    return !!document.createElement("canvas").getContext("webgl2");
  } catch {
    return false;
  }
}

class GlbBoundary extends Component<{ onError: (e: Error) => void; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(e: Error) {
    this.props.onError(e);
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

interface ReplayIndexItem { file: string; run_id: string | null; label: string; recorded_at: string | null }

export default function App() {
  const params = new URLSearchParams(location.search);
  const [state, dispatch] = useReducer(reduce, undefined, () => initialState());
  const [selected, setSelected] = useState<string | null>(null);
  const [mode2d, setMode2d] = useState<string | null>(params.get("mode") === "2d" ? "you asked for the 2D view (?mode=2d)" : !hasWebGL2() ? "this browser has no WebGL2" : null);
  const [lowFps, setLowFps] = useState(false);
  const [quality, setQuality] = useState<Quality>(params.get("quality") === "low" ? "low" : "high");
  const [stats, setStats] = useState<BusStats>({ received: 0, rejected: 0, refetches: 0, lastError: null });
  const [imgUrl, setImgUrl] = useState<string | null>(null);
  const [replay, setReplay] = useState<RecordedRun | null>(null);
  const [replays, setReplays] = useState<ReplayIndexItem[]>([]);
  const [rules, setRules] = useState<RulesInfo | null>(null);
  const [health, setHealth] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const live = useRef<LiveSource | null>(null);
  const player = useRef<ReplaySource | null>(null);

  useEffect(() => {
    live.current = new LiveSource(dispatch, setStats);
    player.current = new ReplaySource(dispatch, setStats);
    fetch("/replay/index.json").then((r) => (r.ok ? r.json() : [])).then(setReplays).catch(() => setReplays([]));
    api.rules().then(setRules).catch(() => setRules(null));
    const checkHealth = () =>
      api.health()
        .then((h) => {
          const keys = Object.entries(h.keys_present).filter(([, v]) => !v).map(([k]) => k);
          setHealth(`Backend up · detector ${h.detector} · rules ${h.rules}` + (keys.length ? ` · missing keys: ${keys.join(", ")} (local fallback model, claims stay disputed without a second verifier)` : ""));
        })
        .catch(() => setHealth("Backend not reachable: start it with  python -m uvicorn app.main:app --port 8000  (replays still work)."));
    checkHealth();
    const healthTimer = setInterval(checkHealth, 15000);
    return () => {
      clearInterval(healthTimer);
      live.current?.stop();
      player.current?.stop();
    };
  }, []);

  const followLive = useCallback((runId: string, url: string | null) => {
    player.current?.stop();
    setReplay(null);
    setSelected(null);
    setImgUrl(url);
    dispatch({ kind: "source", source: { kind: "live", label: "LIVE" } });
    live.current?.start(runId);
  }, []);

  const playReplay = useCallback(async (file: string, speed = 1) => {
    live.current?.stop();
    setSelected(null);
    setImgUrl(null);
    try {
      const run = await ReplaySource.load(`/replay/${file}`);
      setReplay(run);
      dispatch({ kind: "source", source: { kind: "replay", label: run.label } });
      player.current?.play(run, speed);
    } catch (e) {
      setToast(String((e as Error).message));
    }
  }, []);

  const playDev = useCallback(async (file: string) => {
    live.current?.stop();
    const run = await ReplaySource.load(`/dev/${file}`);
    setReplay(run);
    dispatch({ kind: "source", source: { kind: "dev_fixture", label: "DEV FIXTURE" } });
    player.current?.play(run, 2, "dev_fixture");
  }, []);
  void playDev; // dev fixtures are wired but fixtures/dev is empty: nothing to offer in the menu yet

  const isLive = state.source.kind === "live";
  const busy = isLive && state.run.status === "running";
  const claim = selected ? state.claims[selected] ?? null : null;
  const replayLedger: LedgerLine[] | null = replay?.ledger ?? null;
  const recordedBaseline: Baseline | null = useMemo(
    () => (replay?.baseline ? { statements: replay.baseline.answer.split("\n"), provider: replay.baseline.provider ?? "", model: replay.baseline.model ?? "", label: "recorded", cached: true } : null),
    [replay],
  );

  const badge =
    state.source.kind === "live" ? <span className="srcbadge live">LIVE{state.runId ? ` · ${state.runId}` : ""}</span>
      : state.source.kind === "replay" ? <span className="srcbadge replay">{state.source.label}</span>
        : state.source.kind === "dev_fixture" ? <span className="srcbadge dev">DEV FIXTURE</span>
          : <span className="srcbadge none">No run yet</span>;

  return (
    <div className="app">
      <header>
        <div className="brand"><b>PROOFSTRIKE</b> <span>No call reaches you unproven.</span></div>
        {badge}
        <div className="hdr-right">
          <select value="" onChange={(e) => e.target.value && playReplay(e.target.value)} title="Play a recorded run">
            <option value="">Play a recorded run…</option>
            {replays.map((r) => <option key={r.file} value={r.file}>{r.label}</option>)}
          </select>
          {!mode2d && (
            <button onClick={() => setQuality(quality === "high" ? "low" : "high")} title="Effects quality">{quality === "high" ? "Quality: high" : "Quality: low"}</button>
          )}
          <button onClick={() => setMode2d(mode2d ? null : "you switched to 2D")}>{mode2d ? "3D view" : "2D view"}</button>
        </div>
      </header>
      <ConnectionBanner state={state} />
      {lowFps && !mode2d && (
        <div className="banner warn">
          The 3D view is running slowly on this device.
          <button onClick={() => { setMode2d("low frame rate"); setLowFps(false); }}>Switch to 2D</button>
          <button onClick={() => { setQuality("low"); setLowFps(false); }}>Lower quality</button>
        </div>
      )}
      {toast && <div className="banner bad" onClick={() => setToast(null)}>{toast} (click to dismiss)</div>}

      <main>
        <aside className="left">
          <UploadPanel onStarted={(id, url) => followLive(id, url)} busy={busy} health={health}
            needTaps={isLive && state.run.error?.message.startsWith("NeedTwoTap") ? state.run.error.message : null} />
          <ClaimsPanel state={state} selected={selected} onSelect={setSelected} />
        </aside>

        <section className="stage">
          {mode2d ? (
            <>
              <p className="hint twodhint">2D view: {mode2d}. <button onClick={() => setMode2d(null)}>Try 3D again</button></p>
              <Blueprint2D state={state} selected={selected} />
            </>
          ) : (
            <GlbBoundary onError={(e) => setMode2d(`the 3D models failed to load (${e.message})`)}>
              <Suspense fallback={<div className="loading">Loading the war room…</div>}>
                <WarRoom state={state} selected={selected} quality={quality} onLowFps={() => setLowFps(true)}
                  onContextLost={() => setMode2d("the graphics card dropped the 3D view (often because a local AI model is using it)")} />
              </Suspense>
            </GlbBoundary>
          )}
          <div className="stage-status">
            {state.run.status === "idle" && "Upload a screenshot to start. Stations stay dark until the backend reports work."}
            {state.run.status === "running" && "Agents working: every glow you see is a real backend event."}
            {state.run.status === "finished" && `Review sealed${state.run.durationMs ? ` in ${(state.run.durationMs / 1000).toFixed(1)} s` : ""}.`}
            {state.run.status === "error" && `Run stopped: ${state.run.error?.message}`}
          </div>
          <DebugCorner state={state} rejected={stats.rejected} />
        </section>

        <aside className="right">
          <LiveFeed feed={state.feed} onSelect={setSelected} />
        </aside>
      </main>

      <section className="bottom">
        <EvidenceDrawer state={state} claim={claim} imgUrl={imgUrl} rules={rules} />
        <ReceiptPanel state={state} replayLedger={replayLedger} live={isLive} />
        <ApprovalPanel state={state} live={isLive} onError={setToast} />
        <TwoSystemPanel state={state} live={isLive} recorded={recordedBaseline} />
      </section>

      <footer>{DISCLAIMER} Read-only: Proofstrike never taps, automates or reads the game's memory.</footer>
    </div>
  );
}
