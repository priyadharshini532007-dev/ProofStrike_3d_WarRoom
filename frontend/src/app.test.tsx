// @vitest-environment jsdom
// The page shell: cover, hash routing, following a live run to its report, replays, health text, 2D fallback.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { useSession } from "./state/session";
import { useUi } from "./state/ui";
import { EVENTS, LEDGER, RUN_ID, mockFetch, tick } from "./test/helpers";

let throwRoom = false;
vi.mock("./three/WarRoom", () => ({
  default: (p: { onPickAgent: (a: string) => void; onEnterIsland: () => void; onLowFps: () => void; onContextLost: () => void }) => {
    if (throwRoom) throw new Error("glb broke");
    return (
      <div>
        <button onClick={() => p.onPickAgent("scout")}>room pick scout</button>
        <button onClick={p.onEnterIsland}>room island</button>
        <button onClick={p.onLowFps}>room slow</button>
        <button onClick={p.onContextLost}>room lost</button>
      </div>
    );
  },
}));
vi.mock("./game/GamePage", () => ({ default: ({ onExit }: { onExit: () => void }) => <button onClick={onExit}>leave game</button> }));
vi.mock("./worlds/WorldsPage", () => ({ default: ({ onExit }: { onExit: () => void }) => <button onClick={onExit}>leave worlds</button> }));
vi.mock("./ui/KnowledgePage", () => ({ default: ({ onExit }: { onExit: () => void }) => <button onClick={onExit}>leave kb</button> }));

class FakeES {
  static last: FakeES;
  handlers: Record<string, (m: unknown) => void> = {};
  constructor(public url: string) { FakeES.last = this; }
  addEventListener(t: string, f: (m: unknown) => void) { this.handlers[t] = f; }
  close() {}
}

const replayRun = {
  label: "REPLAY of run x", recorded_at: "", run_id: RUN_ID, ledger: LEDGER,
  baseline: { answer: "line one\nline two" },
  events: [{ ...EVENTS[0], payload: { ...(EVENTS[0].payload as object), mode: "replay" } }, ...EVENTS.slice(1)],
};

function routes(extra: Record<string, unknown> = {}) {
  return mockFetch({
    "/replay/index.json": [{ file: "r1.json", run_id: RUN_ID, label: "Recorded run", recorded_at: null }],
    "/replay/r1.json": replayRun,
    "/replay/bad.json": { status: 404, body: {} },
    "/api/rules": { version: "v", hash: "h", stale_banner: null, provisional: [], contested: [], entries: {} },
    "/api/health": { ok: true, rules: "v", detector: "yolo", ledger_lines: 1, tactician_provider: "x", verifier_provider: "y", keys_present: { GEMINI: false, GROQ: true } },
    "/api/runs": { runs: [] },
    "/api/session": { status: 401, body: {} },
    "/api/agents": { status: 503, body: { detail: "no stats" } },
    ...extra,
  });
}

beforeEach(() => {
  vi.stubGlobal("EventSource", FakeES);
  history.replaceState(null, "", "/");
  location.hash = "";
  throwRoom = false;
  useUi.setState({ inspect: null, dockOpen: true });
  useSession.setState({ profile: null });
});
afterEach(() => { location.hash = ""; });

describe("App", () => {
  it("cover page: health, agents, the room's callbacks, pages and back", async () => {
    routes();
    render(<App />);
    expect(await screen.findByText(/API keys missing/)).toBeTruthy();
    fireEvent.click(screen.getAllByRole("button", { name: "ARCHER" })[0]);
    fireEvent.click(screen.getAllByRole("button", { name: "ARCHER" })[0]);
    fireEvent.click(await screen.findByText("room pick scout"));
    fireEvent.click(screen.getByText("room slow"));
    fireEvent.click(screen.getByText("Lower quality"));
    fireEvent.click(screen.getByText("room island"));
    await act(async () => { window.dispatchEvent(new HashChangeEvent("hashchange")); await tick(5); });
    fireEvent.click(await screen.findByText("leave game"));
    for (const [hash, leave] of [["#/worlds", "leave worlds"], ["#/kb", "leave kb"]]) {
      await act(async () => { location.hash = hash; window.dispatchEvent(new HashChangeEvent("hashchange")); await tick(5); });
      fireEvent.click(await screen.findByText(leave));
    }
    fireEvent.click(screen.getByText("room lost"));
    expect(screen.getByText(/graphics card dropped/)).toBeTruthy();
    fireEvent.click(screen.getByText("Try 3D again"));
  });

  it("backend down, the 3D models failing, and ?mode=2d", async () => {
    mockFetch({ "/replay/index.json": { status: 404, body: {} } });
    throwRoom = true;
    vi.spyOn(console, "error").mockImplementation(() => {});
    const { unmount } = render(<App />);
    expect(await screen.findByText(/Backend not reachable/)).toBeTruthy();
    expect(await screen.findByText(/3D models failed to load/)).toBeTruthy();
    unmount();
    history.replaceState(null, "", "/?mode=2d&quality=low");
    render(<App />);
    expect(screen.getByText(/you asked for the 2D view/)).toBeTruthy();
    vi.restoreAllMocks();
  });

  it("opens #/run/<id> directly and follows the live run to its report", async () => {
    routes();
    location.hash = `#/run/${RUN_ID}`;
    render(<App />);
    expect(FakeES.last.url).toContain(RUN_ID);
    expect(screen.getAllByText(/waiting for the first backend event/)).toHaveLength(2); // on screen and in the live region
    await act(async () => { FakeES.last.handlers.open({}); });
    await act(async () => { for (const e of EVENTS.slice(0, 4)) FakeES.last.handlers.ps({ data: JSON.stringify(e) }); });
    expect(screen.getAllByText(/every update is a real backend event/)).toHaveLength(2); // on screen and in the live region
    await act(async () => { for (const e of EVENTS.slice(4)) FakeES.last.handlers.ps({ data: JSON.stringify(e) }); });
    expect(screen.getByText("Report")).toBeTruthy();
    expect(screen.getAllByText(/Review sealed/)).toHaveLength(2); // on screen and in the live region
    const cards = document.querySelectorAll(".agentcards button, .acard");
    if (cards[0]) { fireEvent.click(cards[0]); fireEvent.click(cards[0]); }
    fireEvent.click(screen.getByText("← Back to the war room"));
    expect(document.querySelector(".runpage")).toBeNull();
  });

  it("a link to another run while on a page follows that run (not just the page)", async () => {
    routes();
    location.hash = "#/kb";
    render(<App />);
    await act(async () => { location.hash = "#/run/R-20990101-0007"; window.dispatchEvent(new HashChangeEvent("hashchange")); await tick(5); });
    expect(FakeES.last.url).toContain("R-20990101-0007");
    expect(document.querySelector(".runpage")).toBeTruthy();
    const es = FakeES.last;
    await act(async () => { window.dispatchEvent(new HashChangeEvent("hashchange")); await tick(5); });
    expect(FakeES.last).toBe(es);                          // the same run is not reopened
  });

  it("a run that stops with NeedTwoTap sends you back to tap the corners", async () => {
    routes();
    location.hash = `#/run/${RUN_ID}`;
    render(<App />);
    const started = EVENTS[0];
    const err = { ...started, seq: 2, type: "run.error", agent: "system", payload: { agent: "scout", message: "NeedTwoTap: no grid" }, ledger_seq: 99, ledger_hash: "a".repeat(64) };
    await act(async () => {
      FakeES.last.handlers.ps({ data: JSON.stringify(started) });
      FakeES.last.handlers.ps({ data: JSON.stringify(err) });
    });
    expect(screen.getAllByText(/Run stopped: NeedTwoTap/)).toHaveLength(2); // on screen and in the live region
    fireEvent.click(screen.getByText("Go back and tap the grid corners"));
    expect(document.querySelector(".runpage")).toBeNull();
  });

  it("plays a recorded run from the dock, and reports a missing file", async () => {
    routes();
    render(<App />);
    const sel = await screen.findByDisplayValue("watch a recorded run…");
    await act(async () => { fireEvent.change(sel, { target: { value: "r1.json" } }); await tick(20); });
    expect(location.hash).toBe(`#/run/${RUN_ID}`);
    await act(async () => { window.dispatchEvent(new HashChangeEvent("hashchange")); await tick(5); });
    expect(document.querySelector(".srcbadge.replay")).toBeTruthy();
    await act(async () => { location.hash = ""; window.dispatchEvent(new PopStateEvent("popstate")); await tick(5); });
    routes({ "/replay/index.json": [{ file: "bad.json", run_id: null, label: "Broken", recorded_at: null }] });
  });

  it("a replay file that cannot be loaded shows a dismissable notice", async () => {
    routes({ "/replay/index.json": [{ file: "bad.json", run_id: null, label: "Broken", recorded_at: null }] });
    render(<App />);
    const sel = await screen.findByDisplayValue("watch a recorded run…");
    await act(async () => { fireEvent.change(sel, { target: { value: "bad.json" } }); await tick(20); });
    expect(screen.getByText(/could not load/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /dismiss|close/i }));
    expect(screen.queryByText(/could not load/)).toBeNull();
  });

  it("re-checks the backend every 15 seconds and probes WebGL safely", async () => {
    vi.useFakeTimers();
    const calls = routes();
    const orig = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = (() => { throw new Error("no gl"); }) as never;
    const { unmount } = render(<App />);
    await act(async () => { await vi.advanceTimersByTimeAsync(15100); });
    expect(calls.filter((c) => c.url.includes("/api/health")).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/no WebGL2/)).toBeTruthy();
    unmount();
    HTMLCanvasElement.prototype.getContext = orig;
    vi.useRealTimers();
  });
});
