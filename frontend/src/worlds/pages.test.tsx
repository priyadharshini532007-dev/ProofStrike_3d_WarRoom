// @vitest-environment jsdom
// Worlds page, knowledge base page, profile chip and dialog, agent profile, a11y helpers - against a stubbed API.
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import { handle } from "../game/engine_cli";
import { useSession } from "../state/session";
import { tileToWorld, tilesToMetres } from "../three/grid";
import { Notice, useDialog } from "../ui/a11y";
import { AgentProfile } from "../ui/AgentProfile";
import KnowledgePage from "../ui/KnowledgePage";
import { ProfileChip, ProfileDialog } from "../ui/ProfileChip";
import { mockFetch, tick } from "../test/helpers";
import { BuildingList, WorldMap } from "./WorldMap";
import WorldsPage from "./WorldsPage";

const PROFILE = { id: "P-1", name: "Tester", player_tag: "#2PP", created_at: "2026-12-05T00:00:00Z" };
const base = handle({ op: "plan_base", hall: 3, style: "balanced" }).base;
const cover = handle({ op: "cover", base });
const world = (id: string, role: "player" | "opponent") => ({
  id, name: role === "player" ? "My base" : "Opponent", role, source: "plan", updated_at: "2026-12-05T00:00:00Z",
  buildings: base.buildings.length, hall: 3, now: 0, base, cover, limits: { housing: 100, spellSpace: 5 }, note: "model",
});
const EXPLAIN = {
  verdict: "good", confidence: 0.75, confidence_basis: "share", reason: undefined,
  opinions: { scout: "cover up", tactician: "better", critic: "6 of 8", reviewer: "valid", ledger: "recorded" },
  explanation: { valid: true, kind: "cannon", name: "Cannon", cost: { res: "gold", amount: 250, have: 100, affordable: false },
    before: { cover, attack: { best: { style: "air", side: "north", stars: 2, pct: 60 } } },
    after: { cover, attack: { best: null } }, alternatives: [{ x: 4, y: 4, cover, attack: { style: "air", side: "north", stars: 1, pct: 40 } }], note: "model" },
};
const ATTACK = {
  ok: true, pick: { style: "air", side: "north", predicted_pct: 50, side_cover: 100, housing: 100, spell_space: 5 },
  candidates: [{ rank: 1, style: "air", side: "north", predicted_pct: 50, side_cover: 100 }, { rank: 2, style: "ground", side: "west", predicted_pct: 40, side_cover: 200 }],
  debate: [{ from: "tactician", to: "critic", kind: "proposal", text: "go north" }, { from: "critic", to: "all", kind: "approval", text: "ok" }],
  verification: { result: "approved", reason: "fits" }, simulation: { stars: 1, pct: 45, time_s: 90, log: [], note: "model" },
  outcome: { predicted_pct: 50, actual_pct: 45, abs_error: 5, model_after: { n: 3, mae: 10 } },
  steps: [{ troop: "x", px: 1, py: 1, at: 0 }, { spell: "bolt", px: 5, py: 5, at: 1 }, { at: 2 }], decision_hash: "d".repeat(64),
};

function worldRoutes(extra: Record<string, unknown> = {}) {
  return mockFetch({
    "/api/session": { profile: PROFILE },
    "/api/profiles": { profiles: [PROFILE] },
    "/api/worlds/W-P/explain": EXPLAIN,
    "/api/worlds/W-P/actions": { ok: true, rationale: EXPLAIN, decision_hash: "a".repeat(64), ledger_hash: "b".repeat(64) },
    "/api/worlds/W-P/attack/W-O": ATTACK,
    "/api/worlds/W-P": world("W-P", "player"),
    "/api/worlds/W-O": world("W-O", "opponent"),
    "/api/worlds": (url: string, init?: RequestInit) => init?.method === "POST" ? { world: world("W-P", "player"), note: "planned" }
      : { worlds: [world("W-P", "player"), world("W-O", "opponent")] },
    ...extra,
  });
}

beforeEach(() => { useSession.setState({ profile: null, loaded: false, dialog: false }); });

describe("worlds page", () => {
  it("asks for a profile when signed out", async () => {
    mockFetch({ "/api/session": { status: 401, body: {} } });
    render(<WorldsPage onExit={() => {}} />);
    await waitFor(() => expect(screen.getAllByText(/Choose a profile/).length).toBeGreaterThan(0));
    fireEvent.click(screen.getAllByRole("button", { name: /Choose a profile/ })[0]);
    expect(useSession.getState().dialog).toBe(true);
  });

  it("split screen: explain, place, remove, attack, overlays and modes", async () => {
    const calls = worldRoutes();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    const onExit = vi.fn();
    render(<WorldsPage onExit={onExit} />);
    await waitFor(() => expect(screen.getByText("Your world map", { exact: false })).toBeTruthy(), { timeout: 3000 }).catch(() => {});
    await act(async () => { await tick(20); });
    // build: choose Cannon, ask about a tile with the keyboard, then place it
    fireEvent.click(screen.getByRole("button", { name: "Cannon" }));
    const map = screen.getByRole("button", { name: /Your world map/ });
    fireEvent.focus(map);
    fireEvent.keyDown(map, { key: "ArrowRight" });
    fireEvent.keyDown(map, { key: "ArrowDown", shiftKey: true });
    fireEvent.keyDown(map, { key: "ArrowUp" });
    fireEvent.keyDown(map, { key: "ArrowLeft" });
    fireEvent.keyDown(map, { key: "x" });
    fireEvent.mouseMove(map, { clientX: 5, clientY: 5 });
    await act(async () => { fireEvent.keyDown(map, { key: "Enter" }); await tick(10); });
    expect(screen.getByRole("dialog", { name: /Cannon here/ })).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Place it/ })); await tick(10); });
    expect(calls.some((c) => c.url.endsWith("/actions"))).toBe(true);
    // explain again, then cancel with the button and with Escape
    await act(async () => { fireEvent.click(map, { clientX: 10, clientY: 10 }); await tick(10); });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await act(async () => { fireEvent.click(map, { clientX: 10, clientY: 10 }); await tick(10); });
    fireEvent.keyDown(window, { key: "Escape" });
    fireEvent.blur(map);
    // deselect, then click a building on the map to remove it, and remove from the text list
    fireEvent.click(screen.getByRole("button", { name: "Cannon" }));
    const b = base.buildings.find((x: any) => x.kind !== "hall")!;
    vi.spyOn(HTMLCanvasElement.prototype, "getBoundingClientRect").mockReturnValue({ left: 0, top: 0, width: 50, height: 50, right: 50, bottom: 50, x: 0, y: 0, toJSON: () => ({}) });
    await act(async () => { fireEvent.click(map, { clientX: b.x + 0.5, clientY: b.y + 0.5 }); await tick(10); });
    await act(async () => { fireEvent.click(screen.getAllByRole("button", { name: /^Remove / })[0]); await tick(10); });
    expect(confirm).toHaveBeenCalled();
    // overlays off and on, all view modes
    for (const cb of screen.getAllByRole("checkbox")) { fireEvent.click(cb); fireEvent.click(cb); }
    for (const m of ["Your world", "Opponent", "All worlds", "Split screen"]) fireEvent.click(screen.getByRole("button", { name: m }));
    // attack from the player world, read the report, close it
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Plan and simulate/ })); await tick(10); });
    expect(screen.getByRole("dialog", { name: /Attack simulated/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Close the attack report/ }));
    // overview: open a world, create worlds of every kind
    fireEvent.click(screen.getByRole("button", { name: "All worlds" }));
    await act(async () => { fireEvent.click(screen.getAllByRole("button", { name: "open" })[1]); await tick(10); });
    fireEvent.click(screen.getByRole("button", { name: "All worlds" }));
    for (const sel of screen.getAllByRole("combobox")) fireEvent.change(sel, { target: { value: sel.querySelector("option:last-child")!.getAttribute("value") ?? "5" } });
    for (const inp of screen.getAllByPlaceholderText("R-2026…")) fireEvent.change(inp, { target: { value: "R-20261204-0009" } });
    for (const n of screen.getAllByRole("spinbutton")) fireEvent.change(n, { target: { value: "14" } });
    for (const name of ["Starter base", "Planned base", "Rebuild from ARCHER's facts"])
      for (const btn of screen.getAllByRole("button", { name })) await act(async () => { fireEvent.click(btn); await tick(5); });
    // notes and errors are dismissible
    for (const x of screen.queryAllByRole("button", { name: "Dismiss message" })) fireEvent.click(x);
    fireEvent.click(screen.getByRole("button", { name: /Back to the war room/ }));
    expect(onExit).toHaveBeenCalled();
  });

  it("shows server refusals and errors", async () => {
    worldRoutes({
      "/api/worlds/W-P/explain": { ...EXPLAIN, verdict: "invalid", reason: "overlaps", explanation: { valid: false, reason: "overlaps" } },
      "/api/worlds/W-P/actions": { ok: false, reason: "not enough gold", rationale: null, decision_hash: null, ledger_hash: "b".repeat(64) },
      "/api/worlds/W-P/attack/W-O": { ok: false, reason: "army too big", debate: [], decision_hash: "d".repeat(64) },
    });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<WorldsPage onExit={() => {}} />);
    await act(async () => { await tick(30); });
    fireEvent.click(screen.getByRole("button", { name: "Cannon" }));
    const map = screen.getByRole("button", { name: /Your world map/ });
    await act(async () => { fireEvent.click(map); await tick(10); });
    expect(screen.getByText(/INVALID/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await act(async () => { fireEvent.click(screen.getAllByRole("button", { name: /^Remove / })[0]); await tick(10); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Plan and simulate/ })); await tick(10); });
    expect(screen.getByText("army too big")).toBeTruthy();
    mockFetch({ "/api/session": { profile: PROFILE }, "/api/worlds": { status: 500, body: { detail: "db down" } } });
    render(<WorldsPage onExit={() => {}} />);
    await act(async () => { await tick(30); });
    expect(screen.getAllByText(/db down/).length).toBeGreaterThan(0);
  });

  it("empty account: new-world forms on both sides", async () => {
    mockFetch({ "/api/session": { profile: PROFILE }, "/api/worlds": { worlds: [] } });
    render(<WorldsPage onExit={() => {}} />);
    await act(async () => { await tick(30); });
    expect(screen.getAllByText(/New .* world/).length).toBe(2);
    fireEvent.click(screen.getByRole("button", { name: "All worlds" }));
    expect(screen.getByText("No worlds yet.")).toBeTruthy();
  });

  it("map and list stand alone", () => {
    render(<WorldMap label="m" buildings={base.buildings} overlays={{ ranges: true, attack: true, observations: false }} attack={null}
      ghost={{ kind: "cannon", x: 1, y: 1, ok: false }} alternatives={[{ x: 2, y: 2 }]} />);
    render(<WorldMap label="n" buildings={[{ id: "z", kind: "no_such_kind", x: 1, y: 1, rot: 0, level: 1, readyAt: 0 }]} overlays={{ ranges: true, attack: false, observations: false }} />);
    render(<BuildingList buildings={base.buildings} />);
  });
});

describe("knowledge base page", () => {
  const KB = {
    source: { file: "manual.docx", sha256: "a".repeat(64), built_at: "2026-12-05T00:00:00Z", paragraphs: 700 }, rules_version: "rp-1",
    coverage: { built: true, sourced: 1, unknown: 1, chapters: [
      { id: "M-C01", title: "Defences", topics: [{ topic: "Cannon", subject: "cannon", rules: ["R-010"], status: "sourced" }, { topic: "Mortar", subject: null, rules: [], status: "unknown" }] },
      { id: "M-C02", title: "Empty", topics: [{ topic: "Lore", subject: null, rules: [], status: "unknown" }] },
    ] },
  };
  it("looks up a rule and filters coverage", async () => {
    mockFetch({
      "/api/kb/lookup": (url: string) => url.includes("subject=mortar")
        ? { subject: "mortar", aspect: "range", rule: null, status: "unknown", value: null, unit: null, rule_id: null, sources: [], manual_refs: [], model: null, reason: "no rule" }
        : { subject: "cannon", aspect: "range", rule: "range", status: "confirmed", value: 9, unit: "tiles", rule_id: "R-010",
          sources: [{ url: "https://example.test/cannon", read: "2026-12-04", says: "Range 9" }], manual_refs: [{ id: "M-C01", title: "Defences" }],
          model: { name: "Cannon", range: 9, targets: "ground", size: 3, note: "model" } },
      "/api/kb": KB,
    });
    const onExit = vi.fn();
    render(<KnowledgePage onExit={onExit} />);
    await act(async () => { await tick(20); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Look up" })); await tick(10); });
    expect(screen.getByText(/R-010/)).toBeTruthy();
    const [subject] = screen.getAllByRole("textbox");
    fireEvent.change(subject, { target: { value: "mortar" } });
    fireEvent.change(screen.getAllByRole("textbox")[1], { target: { value: "range" } });
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "12" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Look up" })); await tick(10); });
    expect(screen.getByText(/Why unknown/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /M-C01 Defences/ }));
    for (const f of ["sourced", "unknown", "all"]) fireEvent.click(screen.getByRole("button", { name: f }));
    fireEvent.click(screen.getByRole("button", { name: /M-C01 Defences/ }));
    fireEvent.click(screen.getByRole("button", { name: /Back to the war room/ }));
    expect(onExit).toHaveBeenCalled();
  });
  it("says when the knowledge base is not built", async () => {
    mockFetch({ "/api/kb": { status: 503, body: { detail: "knowledge base not built" } } });
    render(<KnowledgePage onExit={() => {}} />);
    await act(async () => { await tick(20); });
    expect(screen.getByText(/not built/)).toBeTruthy();
    mockFetch({ "/api/kb/lookup": { status: 500, body: { detail: "lookup failed" } } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Look up" })); await tick(10); });
  });
});

describe("profile chip and dialog", () => {
  it("signs in with an existing or a new profile, switches and signs out", async () => {
    const calls = mockFetch({
      "/api/session": (url: string, init?: RequestInit) => init?.method === "POST" ? { profile: PROFILE } : init?.method === "DELETE" ? {} : { status: 401, body: {} },
      "/api/profiles": { profiles: [PROFILE, { ...PROFILE, id: "P-2", player_tag: null }] },
    });
    render(<><ProfileChip /><ProfileDialog /></>);
    await act(async () => { await tick(10); });
    fireEvent.click(screen.getByRole("button", { name: "Choose a profile" }));
    await act(async () => { await tick(10); });
    const dialog = screen.getByRole("dialog");
    fireEvent.keyDown(window, { key: "Tab" });
    fireEvent.keyDown(window, { key: "Tab", shiftKey: true });
    const items = dialog.querySelectorAll<HTMLElement>("button, input");
    items[items.length - 1].focus();
    fireEvent.keyDown(window, { key: "Tab" });
    items[0].focus();
    fireEvent.keyDown(window, { key: "Tab", shiftKey: true });
    fireEvent.click(screen.getAllByRole("button", { name: /Tester/ })[0]);
    fireEvent.change(screen.getByLabelText(/^Passphrase for/), { target: { value: "test-passphrase" } });
    await act(async () => { fireEvent.submit(screen.getByRole("form", { name: "Sign in" })); await tick(10); });
    expect(JSON.parse(String(calls.find((c) => c.init?.method === "POST")!.init!.body))).toEqual({ profile_id: "P-1", passphrase: "test-passphrase" });
    expect(useSession.getState().profile?.id).toBe("P-1");
    fireEvent.click(screen.getByRole("button", { name: "Switch profile" }));
    await act(async () => { await tick(10); });
    fireEvent.change(screen.getAllByRole("textbox")[0], { target: { value: "New one" } });
    fireEvent.change(screen.getAllByRole("textbox")[1], { target: { value: "#ABC" } });
    fireEvent.change(screen.getByLabelText(/^New passphrase/), { target: { value: "another-passphrase" } });
    await act(async () => { fireEvent.submit(screen.getByRole("form", { name: "New profile" })); await tick(10); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "sign out" })); await tick(10); });
    expect(useSession.getState().profile).toBeNull();
    expect(calls.some((c) => c.init?.method === "DELETE")).toBe(true);
  });
  it("shows errors and closes by backdrop, button and Escape", async () => {
    mockFetch({ "/api/profiles": { status: 500, body: { detail: "offline" } }, "/api/session": { status: 409, body: { detail: "name taken" } } });
    useSession.setState({ loaded: true, dialog: true });
    render(<ProfileDialog />);
    await act(async () => { await tick(10); });
    expect(screen.getByText(/Backend not reachable/)).toBeTruthy();
    fireEvent.change(screen.getAllByRole("textbox")[0], { target: { value: "x" } });
    await act(async () => { fireEvent.submit(document.querySelector("form")!); await tick(10); });
    expect(screen.getByRole("alert").textContent).toMatch(/name taken/);
    fireEvent.click(screen.getByRole("dialog"));                       // inside: stays open
    fireEvent.click(document.querySelector(".pdlg-back")!);            // backdrop: closes
    expect(useSession.getState().dialog).toBe(false);
    act(() => useSession.setState({ dialog: true }));
    fireEvent.click(screen.getByRole("button", { name: /Close the profile dialog/ }));
    act(() => useSession.setState({ dialog: true }));
    fireEvent.keyDown(window, { key: "Escape" });
    expect(useSession.getState().dialog).toBe(false);
  });
  it("session store survives a failing backend", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new Error("down"); }));
    await useSession.getState().refresh();
    expect(useSession.getState().loaded).toBe(true);
  });
});

describe("agent profile panel", () => {
  const PROFILE_DATA = {
    runs: 3, generated_at: "2026-12-05T00:00:00Z",
    agents: { scout: {
      key: "scout", identity: { name: "ARCHER", role: "r", mission: "m", category: "c", responsibility: "x" },
      capabilities: { perceives: ["a"], processes: ["b"], algorithms: ["c"], decisions: ["d"], tools: ["e"], produces: ["f"] },
      communication: { receives_from: ["g"], sends_to: ["h"], conflicts: ["i"], collective_role: "j" },
      intelligence: { status: "working", current: ["now"], last_active: "2026-12-05T00:00:00Z", history: [{ run_id: "R", seq: 1, ts: "t", type: "x", text: "did" }] },
      performance: [{ label: "Runs", value: 3, basis: "b" }, { label: "Recall", value: null, basis: "none" }],
      workspace: {
        tools: [{ run_id: "R", seq: 1, ts: "t", tool: "detector", ok: true, ms: 40, summary: "12 boxes" }, { run_id: "R", seq: 2, ts: "t", tool: "grid", ok: false, ms: 5, summary: "x", error: "no grid" }],
        tool_stats: [{ tool: "detector", calls: 1, median_ms: 40, max_ms: 40 }],
        messages: [{ run_id: "R", seq: 3, ts: "t", from: "scout", to: "all", kind: "observation", text: "26 buildings" }],
        stages: [{ run_id: "R", seq: 4, ts: "t", stage: 1, name: "perception", status: "done", detail: "ok" }],
      },
    } },
  };
  it("every tab, keyboard tab switching, refresh and close", async () => {
    mockFetch({ "/api/agents": PROFILE_DATA });
    const onClose = vi.fn();
    render(<AgentProfile agent="scout" onClose={onClose} />);
    await act(async () => { await tick(10); });
    for (const t of ["Capabilities", "Intelligence", "Workspace", "Communication", "Performance", "Identity"])
      fireEvent.click(screen.getByRole("tab", { name: t }));
    const first = screen.getByRole("tab", { name: "Identity" });
    fireEvent.keyDown(first, { key: "ArrowLeft" });
    fireEvent.keyDown(screen.getByRole("tab", { name: "Performance" }), { key: "ArrowRight" });
    fireEvent.keyDown(screen.getByRole("tab", { name: "Identity" }), { key: "Home" });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "refresh" })); await tick(10); });
    fireEvent.keyDown(window, { key: "Escape" });
    fireEvent.click(screen.getByRole("button", { name: /Close profile/ }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });
  it("empty workspace and intelligence; backend down with retry", async () => {
    const empty = structuredClone(PROFILE_DATA);
    Object.assign(empty.agents.scout, { workspace: undefined, intelligence: { status: "idle", current: [], last_active: null, history: [] } });
    mockFetch({ "/api/agents": empty });
    render(<AgentProfile agent="scout" onClose={() => {}} />);
    await act(async () => { await tick(10); });
    fireEvent.click(screen.getByRole("tab", { name: "Workspace" }));
    fireEvent.click(screen.getByRole("tab", { name: "Intelligence" }));
    const bare = structuredClone(PROFILE_DATA);
    bare.agents.scout.workspace = { tools: [], tool_stats: [], messages: [], stages: [] } as any;
    mockFetch({ "/api/agents": bare });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "refresh" })); await tick(10); });
    fireEvent.click(screen.getByRole("tab", { name: "Workspace" }));
    mockFetch({ "/api/agents": { status: 500, body: { detail: "down" } } });
    render(<AgentProfile agent="critic" onClose={() => {}} />);
    await act(async () => { await tick(10); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Retry" })); await tick(10); });
    render(<AgentProfile agent={null} onClose={() => {}} />);
  });
  it("asks you to sign in, not to restart the backend, when the live part needs a session", async () => {
    useSession.setState({ profile: null, loaded: true, dialog: false });
    mockFetch({ "/api/agents": { status: 401, body: { detail: "sign in with a local profile first" } } });
    render(<AgentProfile agent="scout" onClose={() => {}} />);
    await act(async () => { await tick(10); });
    expect(screen.getByText(/Sign in to see what ARCHER has done on your runs/)).toBeTruthy();
    expect(screen.queryByText(/Live profile unavailable/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(useSession.getState().dialog).toBe(true);
    mockFetch({ "/api/agents": PROFILE_DATA });
    await act(async () => { useSession.setState({ profile: { id: "P-1", name: "me", created_at: "" }, dialog: false }); await tick(10); });
    expect(screen.queryByText(/Sign in to see what/)).toBeNull();
  });
  it("shows every agent's description before sign-in, and says where the live part comes from", async () => {
    mockFetch({ "/api/agents": { ...structuredClone(PROFILE_DATA), runs: 0, signed_in: false } });
    render(<AgentProfile agent="scout" onClose={() => {}} />);
    await act(async () => { await tick(10); });
    expect(screen.getByText(/Showing what ARCHER is and does/)).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Capabilities" }));
    expect(screen.queryByText(/Live profile unavailable/)).toBeNull();
  });
});

describe("small helpers", () => {
  it("notice tones, dialog hook without focusable children, grid maths", () => {
    render(<Notice tone="warn">careful</Notice>);
    render(<Notice>plain</Notice>);
    function Empty() { const ref = useDialog<HTMLDivElement>(true, () => {}); return <div ref={ref} tabIndex={-1}>empty</div>; }
    render(<Empty />);
    fireEvent.keyDown(window, { key: "Tab" });
    fireEvent.keyDown(window, { key: "a" });
    expect(tileToWorld(21.5, 21.5)[0]).toBe(0);
    expect(tilesToMetres(10)).toBeCloseTo(2.4);
  });
  it("api helpers report the server's message", async () => {
    mockFetch({ "/api/health": { status: 500, body: { detail: { why: "x" } } }, "/api/about": { status: 502, body: "plain" } });
    await expect(api.health()).rejects.toThrow('{"why":"x"}');
    vi.stubGlobal("fetch", vi.fn(async () => new Response("<html>", { status: 503 })));
    await expect(api.rules()).rejects.toThrow("503");
  });
});
