// @vitest-environment jsdom
// Village time (planner form, hero load, refusals, result tables) and live raid callouts (timed, +5 s, skip, stop,
// tournament mode, refusals).
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { CalloutScript, VillagePlan } from "../api";
import { useSession } from "../state/session";
import { mockFetch, tick } from "../test/helpers";
import LiveCallouts from "./LiveCallouts";
import VillagePage from "./VillagePage";

const M = { items: 3, hero_war_conflicts: 0, idle_builder_hours: 41, lab_idle_hours: 0, finish_h: 130, unaffordable_now: 1 };
const PLAN: VillagePlan = {
  plan: [
    { id: "U1", name: "Archer Queen 90", kind: "hero", worker: "builder 1", start_h: 48, end_h: 120, affordable: false, short: { res: "dark", amount: 200000 }, why: ["home for war day"] },
    { id: "U2", name: "Cannon 20", kind: "building", worker: "builder 2", start_h: 2, end_h: 14, affordable: true, why: [] },
    { id: "U3", name: "Golem 10", kind: "lab", worker: "lab", start_h: 0, end_h: 60, affordable: null, why: [] },
  ] as VillagePlan["plan"],
  alerts: ["Laboratory is idle now."],
  verification: { result: "approved", checks: [{ rule: "heroes home for every war window", ok: true, detail: "ok" }, { rule: "x", ok: false, detail: "bad" }] },
  metrics: M, baseline: { name: "naive", metrics: { ...M, hero_war_conflicts: 1, idle_builder_hours: 55, finish_h: 20 }, hero_war_conflicts: 1 },
  messages: [{ from: "economy", to: "reviewer", kind: "proposal", text: "here" }, { from: "reviewer", to: "economy", kind: "approval", text: "ok" }],
  note: "Greedy scheduler.", wars: [], war_source: "official API: 1 battle day(s)", planned_at: "", ledger_seq: 7, ledger_hash: "ab".repeat(32),
};

const type = (label: RegExp | string, value: string | number, i = 0) =>
  fireEvent.change(screen.getAllByLabelText(label)[i], { target: { value: String(value) } });

describe("VillagePage", () => {
  beforeEach(() => useSession.setState({ profile: { id: "P-1", name: "me", player_tag: null, created_at: "" }, loaded: true }));

  it("refuses missing durations, then plans, shows the verified plan and the naive comparison", async () => {
    const calls = mockFetch({ "/api/village/plan": PLAN });
    const exit = vi.fn();
    render(<VillagePage onExit={exit} />);
    fireEvent.click(screen.getByText("Plan and verify"));
    expect(screen.getByRole("alert").textContent).toMatch(/nothing is estimated/);

    type(/^Builders/, 3);
    type(/^Builders/, 9);                                    // clamped to 7
    expect(screen.getAllByLabelText(/free in \(h\)/).length).toBe(8);   // 7 builders + lab
    type(/^Builders/, 2);
    type(/Builder 2 free in/, 3);
    type(/Laboratory free in/, 1);
    type(/^gold/, 1000000);
    type(/^Clan tag/, " #2PP ");
    fireEvent.click(screen.getByText("+ Add a war day"));
    type(/^Label/, "war A");
    type(/^Starts in/, 10);
    type(/^Ends in/, 34);
    fireEvent.click(screen.getByText("+ Add a war day"));
    fireEvent.click(screen.getByLabelText("Remove war day war 2"));
    type(/^Upgrade 1/, "Archer Queen 90");
    fireEvent.change(screen.getByLabelText("Kind"), { target: { value: "hero" } });
    type(/^Hours/, 72);
    fireEvent.change(screen.getByLabelText("Priority"), { target: { value: "5" } });
    fireEvent.change(screen.getByLabelText("Cost in"), { target: { value: "dark" } });
    type(/^Amount/, 200000);
    fireEvent.click(screen.getByText("+ Add an upgrade"));
    fireEvent.click(screen.getByLabelText("Remove upgrade 2"));
    fireEvent.click(screen.getByText("Plan and verify"));
    await act(() => tick(10));

    const body = JSON.parse(String(calls.find((c) => c.url.includes("/village/plan"))!.init!.body));
    expect(body).toMatchObject({ builders: [0, 3], lab_h: 1, clan_tag: "#2PP", wars: [{ label: "war A", start_h: 10, end_h: 34 }],
      upgrades: [{ name: "Archer Queen 90", kind: "hero", hours: 72, priority: 5, cost: { res: "dark", amount: 200000 } }] });
    expect(screen.getByText("✔ approved by GUARDIAN")).toBeTruthy();
    expect(screen.getByText("Day 1")).toBeTruthy();
    expect(screen.getByText("Day 3")).toBeTruthy();
    expect(screen.getByText("✖ short 200000 dark")).toBeTruthy();
    expect(screen.getByText("✔ on hand")).toBeTruthy();
    expect(screen.getAllByText("not given").length).toBeGreaterThan(1);
    expect(screen.getByText("day 3, 0 h")).toBeTruthy();
    expect(screen.getByText(/War days: official API/)).toBeTruthy();
    expect(screen.getByText("Laboratory is idle now.")).toBeTruthy();
    expect(screen.getByText("PLANNER")).toBeTruthy();
    expect(screen.getByText(/line 7/)).toBeTruthy();
    fireEvent.click(screen.getByText("← Back to the war room"));
    expect(exit).toHaveBeenCalled();
  });

  it("shows a rejected plan and a server error", async () => {
    const me = { profile: { id: "P-1", name: "me", player_tag: null, created_at: "" } };
    mockFetch({ "/api/session": me, "/api/village/plan": { ...PLAN, alerts: [], war_source: null, verification: { result: "rejected", checks: [] } } });
    render(<VillagePage onExit={() => {}} />);
    type(/^Upgrade 1/, "Cannon");
    type(/^Hours/, 5);
    fireEvent.click(screen.getByText("Plan and verify"));
    await act(() => tick(10));
    expect(screen.getByText("✖ rejected by GUARDIAN")).toBeTruthy();
    mockFetch({ "/api/session": me, "/api/village/plan": { status: 503, body: { detail: "COC_API_TOKEN is not set" } } });
    fireEvent.click(await screen.findByText("Plan and verify"));
    await act(() => tick(10));
    expect(screen.getByRole("alert").textContent).toMatch(/COC_API_TOKEN/);
  });

  it("loads heroes from the official API, and says when there are none or the API fails", async () => {
    const hero = { kind: "account.hero_level", subject: "Archer Queen", value: { level: 90, max: 95 } };
    mockFetch({ "/api/account": { mode: "live", facts: [hero, { kind: "account.troop_level", subject: "Golem", value: { level: 10 } }] } });
    render(<VillagePage onExit={() => {}} />);
    expect((screen.getByText("Load my heroes (official API)") as HTMLButtonElement).disabled).toBe(true);
    type(/^Player tag/, "#P");
    fireEvent.click(screen.getByText("Load my heroes (official API)"));
    await act(() => tick(10));
    expect((screen.getByLabelText(/^Upgrade 1/) as HTMLInputElement).value).toBe("Archer Queen 90 → 91");
    mockFetch({ "/api/account": { mode: "live", facts: [] } });
    fireEvent.click(screen.getByText("Load my heroes (official API)"));
    await act(() => tick(10));
    expect(screen.getByRole("alert").textContent).toMatch(/no heroes/);
    mockFetch({ "/api/account": { status: 503, body: { detail: "down" } } });
    fireEvent.click(screen.getByText("Load my heroes (official API)"));
    await act(() => tick(10));
    expect(screen.getByRole("alert").textContent).toMatch(/Could not load heroes: down/);
  });

  it("asks for a profile before planning", () => {
    const setDialog = vi.fn();
    useSession.setState({ profile: null, setDialog });
    render(<VillagePage onExit={() => {}} />);
    fireEvent.click(screen.getByText("Choose a profile to plan"));
    expect(setDialog).toHaveBeenCalledWith(true);
  });
});

const SCRIPT: CalloutScript = {
  run_id: "R-1", side: "east", style: "ground", label: "Precomputed from the verified plan.", role_note: "Role analogue.",
  army: [],
  callouts: [
    { at: 0, kind: "warning", text: "hidden trap near the core" },
    { at: 1, kind: "step", text: "Deploy titans", unit: "titan", role: "tank", real_units: ["Giant", "Golem"], yours: { Golem: 10 } },
    { at: 3, kind: "step", text: "Drop frost", unit: "frost", role: "freeze spell", real_units: [], yours: {} },
    { at: 4, kind: "step", text: "Send the rest" },
  ],
} as unknown as CalloutScript;

describe("LiveCallouts", () => {
  let spoken: string[];
  beforeEach(() => {
    localStorage.clear();
    spoken = [];
    vi.stubGlobal("SpeechSynthesisUtterance", class { constructor(public text: string) {} });
    vi.stubGlobal("speechSynthesis", { speak: (u: { text: string }) => spoken.push(u.text), cancel: vi.fn() });
  });
  afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

  it("waits for the sealed review, then speaks each callout on time; +5 s, Skip and Stop work", async () => {
    mockFetch({ "/callouts": SCRIPT });
    const { rerender } = render(<LiveCallouts runId="R-1" ready={false} />);
    expect(screen.getByText(/once the review is sealed/)).toBeTruthy();
    rerender(<LiveCallouts runId="R-1" ready />);
    await act(() => tick(10));
    expect(screen.getByText(/ground army from the east/)).toBeTruthy();
    expect(screen.getByText(/yours: Golem L10/)).toBeTruthy();

    vi.useFakeTimers();
    fireEvent.click(screen.getByText("Go"));
    expect(screen.getByRole("status").textContent).toBe("Waiting for the first callout…");
    await act(async () => { vi.advanceTimersByTime(1200); });
    expect(spoken).toEqual(["Warning: hidden trap near the core", "Deploy titans (tank: Giant or Golem)"]);
    fireEvent.click(screen.getByText("+5 s"));
    await act(async () => { vi.advanceTimersByTime(3000); });
    expect(spoken).toHaveLength(2);                       // frost is now due at 8 s
    fireEvent.click(screen.getByText("Skip"));
    expect(spoken[2]).toBe("Drop frost");
    await act(async () => { vi.advanceTimersByTime(6000); });
    expect(spoken[3]).toBe("Send the rest");
    await act(async () => { vi.advanceTimersByTime(200); });
    expect((screen.getByText("Go") as HTMLButtonElement).disabled).toBe(false);   // finished
    fireEvent.click(screen.getByText("Go"));
    fireEvent.click(screen.getByText("Stop"));
    expect((globalThis as unknown as { speechSynthesis: { cancel: () => void } }).speechSynthesis.cancel).toHaveBeenCalled();
  });

  it("tournament mode turns callouts off and is remembered; errors are shown; no speech API is fine", async () => {
    vi.unstubAllGlobals();
    mockFetch({ "/callouts": SCRIPT });
    render(<LiveCallouts runId="R-1" ready />);
    await act(() => tick(10));
    fireEvent.click(screen.getByText("Go"));
    fireEvent.click(screen.getByLabelText(/Tournament mode/));
    expect(screen.getByText(/callouts are turned off/)).toBeTruthy();
    expect(localStorage.getItem("proofstrike-tournament-mode")).toBe("1");
    fireEvent.click(screen.getByLabelText(/Tournament mode/));
    expect(localStorage.getItem("proofstrike-tournament-mode")).toBe("0");
    fireEvent.click(screen.getByText("Go"));
    fireEvent.click(screen.getByText("Skip"));            // no speechSynthesis: still shown
    expect(screen.getByRole("status").textContent).toMatch(/Warning/);
    fireEvent.click(screen.getByText("Stop"));

    mockFetch({ "/callouts": { status: 409, body: { detail: "this run has no verified attack plan to call out" } } });
    render(<LiveCallouts runId="R-2" ready />);
    await act(() => tick(10));
    expect(screen.getByText(/no verified attack plan/)).toBeTruthy();
    mockFetch({ "/callouts": { run_id: "R-3" } });
    render(<LiveCallouts runId="R-3" ready />);
    await act(() => tick(10));
    expect(screen.getByText(/not readable/)).toBeTruthy();
  });
});
