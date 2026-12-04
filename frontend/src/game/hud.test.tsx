// @vitest-environment jsdom
// The game HUD and page: menus, shop, selected building, army panel, opponent panel, agent log, both battle HUDs.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import GameHud from "./GameHud";
import GamePage from "./GamePage";
import { starterBase } from "./sim";
import { useGame } from "./store";

vi.mock("./GameScene", () => ({
  default: ({ onContextLost }: { onContextLost: () => void }) => <button onClick={onContextLost}>lose context</button>,
}));

const g = useGame.getState;
const click = (name: string | RegExp) => fireEvent.click(screen.getAllByRole("button", { name })[0]);
const free = (k: string, x: number, y: number, level = 1) => ({ id: `X${k}${x}`, kind: k, x, y, rot: 0, level, readyAt: 0, buildStart: 0 });

beforeEach(() => {
  g().resetBase();
  useGame.setState({ battle: null, rival: null, opponent: null, rivalQueue: [], aiLog: [], result: null, planning: false, viewing: "player", toast: null, armyOpen: false, prediction: null });
});

describe("GamePage", () => {
  it("shows the scene, recovers from a lost context and exits", async () => {
    const onExit = vi.fn();
    render(<GamePage onExit={onExit} />);
    fireEvent.click(await screen.findByText("lose context"));
    expect(screen.getByText(/dropped the 3D view/)).toBeTruthy();
    click("Try again");
    expect(await screen.findByText("lose context")).toBeTruthy();
  });
});

describe("GameHud", () => {
  it("mode menu: build, opponents, back, attack, defend, exit", () => {
    const onExit = vi.fn();
    const { unmount } = render(<GameHud onExit={onExit} />);
    click(/CHOOSE AN OPPONENT/);
    expect(screen.getByText("CHOOSE YOUR OPPONENT")).toBeTruthy();
    click("← Modes");
    click(/CHOOSE AN OPPONENT/);
    click(/Rival AI base/);
    expect(g().opponent?.id).toBe("ai");
    click("Modes");
    if (screen.queryByRole("button", { name: "← Modes" })) click("← Modes");
    click(/BUILD YOUR BASE/);
    expect(g().viewing).toBe("player");
    click("Modes");
    click("← Back to the war room");
    expect(onExit).toHaveBeenCalled();
    click("Modes");
    click(/^ATTACK/);
    expect(g().battle).not.toBeNull();
    act(() => g().endBattle());
    unmount();
    render(<GameHud onExit={onExit} />);
    vi.stubGlobal("Worker", undefined);
    click(/DEFEND YOUR BASE/);
    expect(g().planning).toBe(true);
    expect(screen.getByText(/simulating candidate attacks/)).toBeTruthy();
    useGame.setState({ planning: false });
  });

  it("shop, placing, keyboard, selected building and toast", () => {
    vi.useFakeTimers();
    const { container } = render(<GameHud onExit={() => {}} />);
    click(/BUILD YOUR BASE/);
    for (const t of ["Walls & traps", "Economy", "Army", "Defence"]) click(t);
    vi.stubGlobal("confirm", () => false);
    click("Reset");
    vi.stubGlobal("confirm", () => true);
    click("Reset");
    fireEvent.click(container.querySelector(".gcard:not([disabled])")!);
    expect(screen.getByText(/Placing/)).toBeTruthy();
    fireEvent.keyDown(window, { key: "r" });
    expect(g().placing?.rot).toBe(1);
    fireEvent.keyDown(window, { key: "Escape" });
    expect(g().placing).toBeNull();
    // a building with every kind of stat, under construction
    const p = starterBase();
    p.buildings.push(free("mortar", 5, 5, 2), { ...free("cannon", 10, 5), readyAt: 50 });
    const kinds = ["bomb", "hidden", "mine", "storage", "camp", "lance"];
    act(() => useGame.setState({ player: { ...p, gold: 1e6 }, now: 0 }));
    for (const id of ["Xmortar5", "Xcannon10", "P1", "P2"]) {
      act(() => g().select(id));
      expect(container.querySelector(".gsel")).toBeTruthy();
    }
    void kinds;
    act(() => g().select("P1"));
    click(/Upgrade/);
    act(() => g().select("Xmortar5"));
    click("Move");
    expect(g().placing?.moveId).toBe("Xmortar5");
    act(() => g().select("Xmortar5"));
    fireEvent.keyDown(window, { key: "Delete" });
    expect(g().player.buildings.some((b) => b.id === "Xmortar5")).toBe(false);
    act(() => g().select("P2"));
    click("Remove");
    act(() => g().select("P1"));
    click("×");
    const input = document.createElement("input");
    document.body.appendChild(input);
    fireEvent.keyDown(input, { key: "r" });
    act(() => g().say("hello"));
    expect(screen.getByText("hello")).toBeTruthy();
    act(() => { vi.advanceTimersByTime(3000); });
    expect(g().toast).toBeNull();
    vi.useRealTimers();
  });

  it("every building's stats render in the selected panel", () => {
    const { container } = render(<GameHud onExit={() => {}} />);
    click(/BUILD YOUR BASE/);
    const kinds = Object.keys((await_catalog()).DEF).filter((k) => k !== "hall");
    const p = starterBase();
    kinds.forEach((k, i) => p.buildings.push(free(k, 2 + (i % 9) * 5, 2 + Math.floor(i / 9) * 5)));
    act(() => useGame.setState({ player: p }));
    for (const k of kinds) {
      act(() => g().select(`X${k}${2 + (kinds.indexOf(k) % 9) * 5}`));
      expect(container.querySelector(".gsel")).toBeTruthy();
    }
  });

  it("army panel trains, researches and closes", () => {
    render(<GameHud onExit={() => {}} />);
    click(/BUILD YOUR BASE/);
    const p = starterBase();
    p.buildings.push(free("barracks", 5, 5, 5), free("camp", 10, 5), free("forge", 15, 5, 3), free("lab", 20, 5), free("altar", 25, 5), free("altar2", 30, 5), free("yard", 35, 5));
    act(() => useGame.setState({ player: { ...p, mana: 1e6, gold: 1e6, dusk: 1e5 } }));
    click("⚑ Army");
    const panel = document.querySelector(".garmy") as HTMLElement;
    fireEvent.click(within(panel).getAllByRole("button", { name: "+" })[0]);
    fireEvent.click(within(panel).getAllByRole("button", { name: "−" })[0]);
    fireEvent.click(within(panel).getAllByRole("button", { name: /Lv 1/ })[0]);
    fireEvent.click(panel);
    click("Close");
    click("⚑ Army");
    fireEvent.click(document.querySelector(".gmenu")!);
    expect(g().armyOpen).toBe(false);
    act(() => useGame.setState({ player: starterBase() }));
    click("⚑ Army");
    click("⚔ Attack with this army");
    expect(g().battle).not.toBeNull();
  });

  it("opponent panel, agent log, player battle with heroes and spells, result card", () => {
    render(<GameHud onExit={() => {}} />);
    click(/CHOOSE AN OPPONENT/);
    click(/Your screenshot 1/);
    expect(screen.getAllByText(/wall tiles/).length).toBeGreaterThan(0);
    click(/Your screenshot 2/);
    click("Your base");
    act(() => g().view("rival"));
    click("GAME PLANNER LOG");
    click("GAME PLANNER LOG");
    const p = starterBase();
    p.buildings.push(free("altar", 5, 5), free("altar2", 10, 5), free("yard", 15, 5), free("forge", 20, 5));
    act(() => useGame.setState({ player: p, army: { troops: { brute: 5 }, spells: { bolt: 1 }, heroes: {}, siege: { ram: 1 } } }));
    click("⚔ Attack this base");
    expect(screen.getByText(/YOUR ATTACK/)).toBeTruthy();
    const troops = document.querySelectorAll(".gtroop");
    troops.forEach((t) => fireEvent.click(t));
    act(() => { g().setPick("warlord"); g().deployAt(0, 0); g().setPick("brute"); g().deployAt(0, 1); });
    for (const b of screen.queryAllByRole("button", { name: /Rally|Veil/ })) fireEvent.click(b);
    act(() => g().tick(0.5));
    act(() => { useGame.setState({ battle: { ...g().battle!, over: true }, version: g().version + 1 }); });
    expect(screen.getByText(/VICTORY|DEFEAT/)).toBeTruthy();
    click("Return home");
    const card = document.querySelector(".glast") as HTMLElement;
    expect(card.textContent).toMatch(/Attack/);
    fireEvent.click(card);
    expect(document.querySelector(".glast")).toBeNull();
  });

  it("the rival's attack: prediction, stop, defence result", () => {
    render(<GameHud onExit={() => {}} />);
    click(/BUILD YOUR BASE/);
    act(() => g().chooseOpponent("fortress"));
    const { startBattle } = require_sim();
    act(() => useGame.setState({
      battle: startBattle(g().player, { troops: { brute: 3 }, spells: {}, heroes: {}, siege: {} }, "rival", {}),
      prediction: { stars: 1, pct: 40 }, viewing: "player", mode: "attack",
    }));
    expect(screen.getByText(/ATTACKING your base/)).toBeTruthy();
    expect(screen.getByText(/predicted 1★ 40%/)).toBeTruthy();
    act(() => { useGame.setState({ battle: { ...g().battle!, over: true }, version: g().version + 1 }); });
    expect(screen.getByText(/DEFENCE HELD|YOUR BASE FELL/)).toBeTruthy();
    click("Return home");
    expect(document.querySelector(".glast")!.textContent).toMatch(/Defence/);
    act(() => useGame.setState({ battle: startBattle(g().player, { troops: { brute: 1 }, spells: {}, heroes: {}, siege: {} }, "rival", {}), prediction: null }));
    click("Stop");
    expect(g().battle).toBeNull();
  });
});

// sync access to modules already loaded by the HUD
import * as catalog from "./catalog";
import * as sim from "./sim";
function await_catalog() { return catalog; }
function require_sim() { return sim; }
