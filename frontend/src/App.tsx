/*
 * frontend/src/App.tsx - the Proofstrike war room page.
 *
 * Three pages:
 *   cover    the 3D war room (always idle - run data never reaches it) + the upload console; click a station to read
 *            what that agent does.
 *   analysis #/run/<id>: after an upload (or a recorded run) - one card per agent in the backend's real order, the
 *            selected agent's live work, the reasoning feed, then the report (claims, map, evidence, receipt, your
 *            approve / reject decision written to the ledger, ordinary-AI comparison).
 *   game     #/game: click the island on the cover - the camera dives in and the strategy game opens (frontend only).
 *   worlds   #/worlds: the same game engine on the server - player and opponent worlds, split screen, explained actions.
 *   kb       #/kb: the knowledge base built from the manual (sourced rules or "unknown").
 *   village  #/village: village time - the Upgrade & Economy agent's verified upgrade plan.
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
  ApprovalPanel, ClaimsPanel, ConnectionBanner, DebugCorner, EvidenceDrawer, LiveFeed, ReceiptPanel, TwoSystemPanel,
} from "./ui/Panels";
import { Dock } from "./ui/Dock";
import { AgentHolo, AgentCards } from "./ui/AgentHolo";
import { AgentProfile } from "./ui/AgentProfile";
import { PipelinePanel } from "./ui/PipelinePanel";
import { ProfileChip, ProfileDialog } from "./ui/ProfileChip";
import { ROLES } from "./ui/roles";
import { AGENTS } from "./events/types";
import StrategyPanel from "./ui/StrategyPanel";
import type { AgentKey } from "./events/types";
import { useSession } from "./state/session";
import { useUi } from "./state/ui";
import { AGENT_COLOR } from "./three/colors";
import { Notice } from "./ui/a11y";
import FactsTable from "./ui/FactsTable";
import LiveCallouts from "./ui/LiveCallouts";
import LiveStatus from "./ui/LiveStatus";
import SkipLink from "./ui/SkipLink";

const WarRoom = lazy(() => import("./three/WarRoom"));
const GamePage = lazy(() => import("./game/GamePage"));
const WorldsPage = lazy(() => import("./worlds/WorldsPage"));
const KnowledgePage = lazy(() => import("./ui/KnowledgePage"));
const VillagePage = lazy(() => import("./ui/VillagePage"));
const DISCLAIMER = "This material is unofficial and is not endorsed by Supercell.";

function hasWebGL2(): boolean {
  try {
    const gl = document.createElement("canvas").getContext("webgl2");
    gl?.getExtension("WEBGL_lose_context")?.loseContext(); // release the probe context at once
    return !!gl;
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

type View = "home" | "run" | "game" | "worlds" | "kb" | "village";
/** One page title per view (WCAG 2.4.2): screen readers announce it and it names the browser tab. */
const TITLES: Record<View, string> = {
  home: "Proofstrike War Room", run: "Analysis · Proofstrike", game: "Strategy game · Proofstrike",
  worlds: "Simulation worlds · Proofstrike", kb: "Knowledge base · Proofstrike", village: "Village planner · Proofstrike",
};
const runHash = () => (location.hash.startsWith("#/run/") ? location.hash.slice(6) : null);
const hashView = (): View => (runHash() ? "run" : location.hash === "#/game" ? "game" : location.hash === "#/worlds" ? "worlds" : location.hash === "#/kb" ? "kb" : location.hash === "#/village" ? "village" : "home");

interface ReplayIndexItem { file: string; run_id: string | null; label: string; recorded_at: string | null }

export default function App() {
  const params = new URLSearchParams(location.search);
  const [state, dispatch] = useReducer(reduce, undefined, () => initialState());
  const [selected, setSelected] = useState<string | null>(null);
  // lazy initialiser: hasWebGL2() opens a WebGL context, so it must run once - not on every render (each extra
  // context counts towards the browser's limit, and past it the browser drops the oldest one: the war room's)
  const [mode2d, setMode2d] = useState<string | null>(() => (params.get("mode") === "2d" ? "you asked for the 2D view (?mode=2d)" : !hasWebGL2() ? "this browser has no WebGL2" : null));
  const [lowFps, setLowFps] = useState(false);
  const [quality, setQuality] = useState<Quality>(params.get("quality") === "low" ? "low" : "high");
  const [stats, setStats] = useState<BusStats>({ received: 0, rejected: 0, refetches: 0, lastError: null });
  const [imgUrl, setImgUrl] = useState<string | null>(null);
  const [replay, setReplay] = useState<RecordedRun | null>(null);
  const [replays, setReplays] = useState<ReplayIndexItem[]>([]);
  const [rules, setRules] = useState<RulesInfo | null>(null);
  const [health, setHealth] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [pickedRole, setPickedRole] = useState<AgentKey | null>(null);
  // two pages: "home" (the room + upload console) and "run" (#/run/<id>: the agents at work, then the report)
  const [view, setView] = useState<View>(hashView);
  // the 3D room is loaded only once the home page has been shown: opening #/worlds or #/kb directly never downloads it
  const [roomWanted, setRoomWanted] = useState(view === "home");
  useEffect(() => { if (view === "home") setRoomWanted(true); }, [view]);
  useEffect(() => { document.title = TITLES[view]; }, [view]);
  const inspect = useUi((u) => u.inspect);
  const setInspect = useUi((u) => u.setInspect);
  const live = useRef<LiveSource | null>(null);
  const player = useRef<ReplaySource | null>(null);
  const following = useRef<string | null>(null);   // the run the live source follows now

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
    useUi.getState().setInspect(null);
    if (location.hash !== `#/run/${runId}`) location.hash = `#/run/${runId}`;
    player.current?.stop();
    setReplay(null);
    setSelected(null);
    setImgUrl(url);
    dispatch({ kind: "source", source: { kind: "live", label: "LIVE" } });
    following.current = runId;
    live.current?.start(runId);
  }, []);

  const playReplay = useCallback(async (file: string, speed = 1) => {
    live.current?.stop();
    setSelected(null);
    setImgUrl(null);
    try {
      const run = await ReplaySource.load(`/replay/${file}`);
      useUi.getState().setInspect(null);
      following.current = run.run_id ?? "replay";
      location.hash = `#/run/${run.run_id ?? "replay"}`;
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

  // back to the room: stop following the run (a NeedTwoTap error is kept so the console can ask for the corners)
  const goHome = useCallback((keepRun = false) => {
    if (location.hash) history.pushState(null, "", location.pathname + location.search);
    setView("home");
    useUi.getState().setInspect(null);
    useUi.getState().setDock(true);
    setPickedRole(null);
    if (!keepRun) {
      following.current = null;
      live.current?.stop();
      player.current?.stop();
      setReplay(null);
      setSelected(null);
      dispatch({ kind: "source", source: { kind: "none", label: "no source" } });
    }
  }, []);

  useEffect(() => {
    const onHash = () => {
      const v = hashView();
      const id = runHash();
      if (v === "home") goHome();
      // a link to another run (e.g. from the village planner or a pasted URL): follow that run, not just switch page
      else {
        if (id && id !== "replay" && id !== following.current) followLive(id, null);
        setView(v);
      }
    };
    window.addEventListener("hashchange", onHash);
    window.addEventListener("popstate", onHash);
    // opened directly on #/run/<id>: follow that run from its first event
    const id = runHash();
    if (id && id !== "replay") followLive(id, null);
    return () => {
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("popstate", onHash);
    };
  }, [goHome, followLive]);

  const isLive = state.source.kind === "live";
  const busy = isLive && state.run.status === "running";
  const claim = selected ? state.claims[selected] ?? null : null;
  const replayLedger: LedgerLine[] | null = replay?.ledger ?? null;
  const recordedBaseline: Baseline | null = useMemo(
    () => (replay?.baseline ? { statements: replay.baseline.answer.split("\n"), provider: replay.baseline.provider ?? "", model: replay.baseline.model ?? "", label: "recorded", cached: true } : null),
    [replay],
  );

  const onRun = view === "run";
  // a run can only be read by its signed-in profile: after signing in, follow the open run again
  const session = useSession();
  const signedOut = session.loaded && !session.profile;
  const wasSignedOut = useRef(false);
  useEffect(() => {
    if (signedOut) wasSignedOut.current = true;
    else if (session.profile && wasSignedOut.current) {
      wasSignedOut.current = false;
      const id = runHash();
      if (id && id !== "replay" && isLive) followLive(id, null);
    }
  }, [signedOut, session.profile, isLive, followLive]);

  const onGame = view === "game";
  const onPage = view === "worlds" || view === "kb" || view === "village";
  const enterGame = useCallback(() => { setPickedRole(null); location.hash = "#/game"; }, []);
  const running = state.run.status === "running";
  const reviewDone = state.run.status === "finished" || state.run.status === "error";
  const needTaps = isLive && state.run.error?.message.startsWith("NeedTwoTap") ? state.run.error.message : null;
  // run page: the agent shown is the one you clicked, else the one the backend says is working, else the last one
  const shownAgent = inspect ?? state.focus ?? state.visited.at(-1) ?? null;

  const runStatus =
    state.run.status === "idle" ? "Upload accepted · waiting for the first backend event…"
      : running ? `${state.focus ? ROLES[state.focus].name : "Agents"} working · every update is a real backend event`
        : state.run.status === "finished" ? `Review sealed${state.run.durationMs ? ` in ${(state.run.durationMs / 1000).toFixed(1)} s` : ""}`
          : `Run stopped: ${state.run.error?.message}`;

  const badge =
    state.source.kind === "live" ? <span className="srcbadge live">LIVE{state.runId ? ` · ${state.runId}` : ""}</span>
      : state.source.kind === "replay" ? <span className="srcbadge replay">{state.source.label}</span>
        : state.source.kind === "dev_fixture" ? <span className="srcbadge dev">DEV FIXTURE</span>
          : <span className="srcbadge none">No run yet</span>;

  /* ------------------------------------------------------------ cover page: the 3D war room + upload console only.
   * It stays mounted (hidden, render loop paused) while the analysis page is open, so the room comes back exactly as
   * it was and its graphics context is never torn down. */
  const cover = (
    <>
      <div className={`cover${pickedRole ? " focused" : ""}`} style={onRun || onGame || onPage ? { display: "none" } : undefined}>
        <SkipLink targetId="upload" />
        {mode2d ? (
          <div className="cover-2d">
            <p className="hint">2D view: {mode2d}. <button onClick={() => setMode2d(null)}>Try 3D again</button></p>
          </div>
        ) : !roomWanted ? null : (
          <GlbBoundary onError={(e) => setMode2d(`the 3D models failed to load (${e.message})`)}>
            <Suspense fallback={<div className="loading" role="status">Loading the war room…</div>}>
              {/* the cover room never shows run data: it always gets the idle state, so analysis cannot disturb it */}
              {/* clicking an agent flies the camera to its station, highlights it and dims the rest; click it again to return */}
              <WarRoom state={COVER_STATE} selected={null} focus={pickedRole} spotlight={pickedRole} quality={quality} paused={onRun || onGame || onPage}
                onPickAgent={(a) => setPickedRole((cur) => (cur === a ? null : a))} onEnterIsland={enterGame}
                onLowFps={() => setLowFps(true)}
                onContextLost={() => setMode2d("the graphics card dropped the 3D view (often because a local AI model is using it)")} />
            </Suspense>
          </GlbBoundary>
        )}
        <div className={`cover-dim${pickedRole ? " on" : ""}`} />
        <nav className="cover-top" aria-label="Pages and profile"><a href="#/village">Village planner</a><a href="#/worlds">Simulation worlds</a><a href="#/kb">Knowledge base</a><ProfileChip /></nav>
        {/* the same agents as the 3D stations, as buttons: works with keyboard and screen readers and on narrow screens */}
        <nav className="cover-agents" aria-label="Agents">
          {AGENTS.map((a) => (
            <button key={a} aria-pressed={pickedRole === a} className={pickedRole === a ? "on" : ""} style={{ ["--accent" as string]: AGENT_COLOR[a] }}
              onClick={() => setPickedRole((cur) => (cur === a ? null : a))}>{ROLES[a].name}</button>
          ))}
        </nav>
        <AgentProfile agent={pickedRole} onClose={() => setPickedRole(null)} />
        {lowFps && !mode2d && (
          <div className="cover-note">3D running slowly. <button onClick={() => { setQuality("low"); setLowFps(false); }}>Lower quality</button></div>
        )}
        {toast && <Notice className="cover-note" tone="bad" onClose={() => setToast(null)}>{toast}</Notice>}
        <main className="cover-main" aria-label="Analyse a base">
          <div id="upload" tabIndex={-1} className="upload-anchor" />
          <Dock onStarted={(id, url) => followLive(id, url || null)} onOpenRun={(id) => followLive(id, null)} busy={busy} health={health} needTaps={needTaps}
            replays={replays} onReplay={playReplay} />
        </main>
        <footer className="cover-foot">{DISCLAIMER}</footer>
      </div>
      <ProfileDialog />
    </>
  );
  if (onGame)
    return (
      <>
        {cover}
        <Suspense fallback={<div className="loading">Landing on the island…</div>}>
          <GamePage onExit={() => goHome(true)} />
        </Suspense>
      </>
    );
  if (onPage)
    return (
      <>
        {cover}
        <Suspense fallback={<div className="loading">Loading…</div>}>
          {view === "worlds" ? <WorldsPage onExit={() => goHome(true)} />
            : view === "village" ? <VillagePage onExit={() => goHome(true)} /> : <KnowledgePage onExit={() => goHome(true)} />}
        </Suspense>
      </>
    );
  if (!onRun) return cover;

  /* ------------------------------------------------------------ analysis page: the agents at work, then the report */
  return (
    <>
    {cover}
    <div className="runpage">
      <SkipLink targetId="main" />
      {/* the status line, read out by screen readers each time the agent on stage or the run state changes */}
      <LiveStatus message={runStatus} />
      <header>
        <button className="back" onClick={() => goHome()}>← Back to the war room</button>
        <div className="brand"><b>PROOFSTRIKE</b> <span>No call reaches you unproven.</span></div>
        {badge}
        <div className="hdr-right">
          <span className="runstatus">{runStatus}</span>
        </div>
      </header>
      <ConnectionBanner state={state} />
      {isLive && signedOut && (
        <div className="banner warn" role="status">
          Only the profile that started a run can read it. <button className="primary" onClick={() => session.setDialog(true)}>Sign in</button>
        </div>
      )}
      {toast && <Notice tone="bad" onClose={() => setToast(null)}>{toast}</Notice>}
      {needTaps && (
        <div className="banner warn">
          ARCHER could not find the grid by itself. <button className="primary" onClick={() => goHome(true)}>Go back and tap the grid corners</button>
        </div>
      )}

      <AgentCards state={state} active={shownAgent} onPick={(a) => setInspect(inspect === a ? null : a)} />

      <section className="run-main" id="main" tabIndex={-1}>
        <div className="run-agent">
          {shownAgent ? (
            <AgentHolo agent={shownAgent} state={state} imgUrl={imgUrl} revisiting={!!inspect} onClose={() => setInspect(null)} />
          ) : (
            <p className="hint center">Waiting for the first agent to start…</p>
          )}
        </div>
        <LiveFeed feed={state.feed} onSelect={setSelected} />
      </section>

      <PipelinePanel state={state} live={isLive} />

      {reviewDone && (
        <section className="report">
          <h2>Report</h2>
          <div className="report-grid">
            <ClaimsPanel state={state} selected={selected} onSelect={setSelected} />
            <div className="panel map"><h3>Battlefield map (from ARCHER's facts)</h3><Blueprint2D state={state} selected={selected} /></div>
            <EvidenceDrawer state={state} claim={claim} imgUrl={imgUrl} rules={rules} />
            <ReceiptPanel state={state} replayLedger={replayLedger} live={isLive} />
            <ApprovalPanel state={state} live={isLive} onError={setToast} />
            <TwoSystemPanel state={state} live={isLive} recorded={recordedBaseline} />
            <StrategyPanel state={state} live={isLive} />
            <LiveCallouts runId={state.runId} ready={state.run.status === "finished"} />
            <div className="panel facts"><h3>Facts (text view)</h3><FactsTable facts={Object.values(state.facts)} /></div>
          </div>
        </section>
      )}
      <DebugCorner state={state} rejected={stats.rejected} />
      <footer>{DISCLAIMER} Read-only: Proofstrike never taps, automates or reads the game's memory.</footer>
    </div>
    </>
  );
}

const COVER_STATE = initialState();
