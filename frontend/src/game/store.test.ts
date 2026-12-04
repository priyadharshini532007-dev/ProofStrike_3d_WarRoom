// @vitest-environment jsdom
// The game store: saves and old saves, building, training, research, the rival builder, both kinds of battle.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { starterBase } from "./sim";

type Store = typeof import("./store");
async function fresh(save?: Record<string, string>): Promise<Store> {
  localStorage.clear();
  for (const [k, v] of Object.entries(save ?? {})) localStorage.setItem(k, v);
  vi.resetModules();
  return import("./store");
}

beforeEach(() => localStorage.clear());
afterEach(() => vi.useRealTimers());

describe("loading saves", () => {
  it("starts fresh, restores a v2 save, migrates a v1 save and survives a corrupt one", async () => {
    let s = await fresh();
    expect(s.useGame.getState().player.buildings.some((b) => b.kind === "hall")).toBe(true);

    const base = starterBase();
    base.buildings[0].readyAt = 99;
    s = await fresh({ "proofstrike-game-v2": JSON.stringify({ player: { ...base, dusk: undefined }, army: { troops: { brute: 2 } } }) });
    const g = s.useGame.getState();
    expect(g.player.buildings[0].readyAt).toBe(0);
    expect(g.player.dusk).toBe(0);
    expect(g.army.troops.brute).toBe(2);
    expect(g.trophies).toBe(0);

    const old = { gold: 500, buildings: [{ kind: "hall", x: 18, y: 18, level: 9 }, { kind: "hall", x: 2, y: 2 }, { kind: "nope", x: 1, y: 1 }, { kind: "cannon", x: 10, y: 10 }] };
    s = await fresh({ "proofstrike-game-base-v1": JSON.stringify(old) });
    const m = s.useGame.getState().player;
    expect(m.gold).toBe(500);
    expect(m.buildings.filter((b) => b.kind === "hall")).toHaveLength(1);
    expect(m.buildings.some((b) => b.kind === "cannon")).toBe(true);

    s = await fresh({ "proofstrike-game-v2": "{not json" });
    expect(s.useGame.getState().trophies).toBe(0);
    expect(s.nameOf("cannon")).toBe("Cannon");
    expect(s.nameOf("brute")).toBe("Brute");
    expect(s.nameOf("bolt")).toBe("Bolt");
    expect(s.nameOf("zzz")).toBe("zzz");
  });
});

describe("building", () => {
  it("places, moves, rotates, upgrades, removes and reports refusals", async () => {
    const { useGame } = await fresh();
    const g = useGame.getState;
    g().setMode("build");
    g().view("player");
    g().rotate(); // nothing being placed: no-op
    g().startPlacing("cannon");
    g().rotate();
    expect(g().placing?.rot).toBe(1);
    g().confirmPlace(23, 23); // on top of the hall
    expect(g().toast).toBeTruthy();
    g().confirmPlace(10, 10);
    const id = g().selected!;
    expect(g().player.buildings.find((b) => b.id === id)?.kind).toBe("cannon");
    g().startPlacing("wall");
    g().confirmPlace(5, 5);
    expect(g().placing?.kind).toBe("wall"); // walls keep placing
    g().cancel();
    g().confirmPlace(1, 1); // nothing placing
    g().startMove("nope");
    expect(g().placing).toBeNull();
    g().startMove(id);
    g().confirmPlace(14, 14);
    expect(g().player.buildings.find((b) => b.id === id)?.x).toBe(14);
    g().select(null);
    g().upgradeSel();
    g().removeSel();
    g().select(id);
    g().upgradeSel();
    g().select("P1");
    g().removeSel(); // the hall cannot be removed
    expect(g().toast).toBeTruthy();
    g().select(id);
    g().removeSel();
    expect(g().player.buildings.some((b) => b.id === id)).toBe(false);
    g().setHover([3, 3]);
    g().say("hi");
    expect(g().toast).toBe("hi");
    g().setArmyOpen(true);
    g().resetBase();
    expect(g().player.buildings).toHaveLength(3);
  });

  it("upgrade refusal when gold runs out", async () => {
    const { useGame } = await fresh();
    useGame.setState({ player: { ...useGame.getState().player, gold: 0 } });
    useGame.getState().select("P1");
    useGame.getState().upgradeSel();
    expect(useGame.getState().toast).toBeTruthy();
  });
});

describe("army and research", () => {
  it("trains, untrains and refuses what the base cannot hold", async () => {
    const { useGame, researchCost, labLevel } = await fresh();
    const g = useGame.getState;
    g().train("nope", 1);
    g().train("wyrm", 1);
    expect(g().toast).toMatch(/Barracks/);
    g().train("bolt", 1);
    expect(g().toast).toMatch(/Spell Forge/);
    g().train("ranger", -1);
    expect(g().army.troops.ranger).toBe(3);
    g().train("raider", -1); // none to remove
    useGame.setState({ army: { ...g().army, spells: { bolt: 1 } } });
    g().train("bolt", -1);
    expect(g().army.spells.bolt).toBe(0);
    // the starter base may have no barracks; give it one and a camp, then fill it
    const base = g().player;
    const free = (k: string, x: number, y: number) => ({ id: `X${x}`, kind: k, x, y, rot: 0, level: 1, readyAt: 0, buildStart: 0 });
    useGame.setState({ player: { ...base, mana: 0, buildings: [...base.buildings, free("barracks", 5, 5), free("camp", 10, 5), free("forge", 15, 5)] } });
    g().train("brute", 1);
    expect(g().toast).toBeTruthy();
    useGame.setState({ player: { ...g().player, mana: 1e6 } });
    for (let i = 0; i < 200; i++) g().train("brute", 1);
    expect(g().toast).toMatch(/full|Barracks/);
    for (let i = 0; i < 20; i++) g().train("bolt", 1);
    expect(g().toast).toBeTruthy();

    // research
    useGame.setState({ player: starterBase(), research: {} });
    g().doResearch("brute");
    expect(g().toast).toMatch(/Research Lab first/);
    const p = g().player;
    useGame.setState({ player: { ...p, mana: 0, buildings: [...p.buildings, free("lab", 5, 5)] } });
    expect(labLevel(g().player)).toBe(1);
    g().doResearch("brute");
    expect(g().toast).toMatch(/Not enough mana/);
    useGame.setState({ player: { ...g().player, mana: 1e6 } });
    g().doResearch("brute");
    expect(g().research.brute).toBe(2);
    g().doResearch("brute");
    expect(g().toast).toMatch(/Upgrade the Research Lab/);
    expect(researchCost(2)).toBe(1600);
  });
});

describe("opponents and battles", () => {
  it("loads a screenshot map, attacks it, deploys, casts, uses abilities and ends the battle", async () => {
    const { useGame } = await fresh();
    const g = useGame.getState;
    g().chooseOpponent("fortress");
    expect(g().opponent?.id).toBe("fortress");
    expect(g().aiLog).toHaveLength(4);
    g().deployAt(0, 0); // no battle yet
    g().ability("warlord");
    g().attackRival();
    expect(g().battle?.attacker).toBe("player");
    g().setPick("brute");
    g().deployAt(25, 25); // outside the deploy ring
    expect(g().toast).toBeTruthy();
    g().deployAt(0, 0);
    useGame.setState({ army: { ...g().army, spells: { bolt: 1 } } });
    g().setPick("bolt");
    g().deployAt(25, 25);
    g().ability("warlord");
    for (let i = 0; i < 30; i++) g().tick(0.5);
    g().endBattle();
    expect(g().result?.attacker).toBe("player");
    expect(g().battle).toBeNull();
    g().endBattle(); // no battle: back to select
    expect(g().mode).toBe("select");
  });

  it("refuses an attack with an empty army, and finishes the rival's build first", async () => {
    const { useGame } = await fresh();
    const g = useGame.getState;
    useGame.setState({ army: { troops: {}, spells: {}, heroes: {}, siege: {} } });
    g().attackRival(); // no rival yet: picks crossroads, then refuses
    expect(g().opponent?.id).toBe("crossroads");
    expect(g().toast).toMatch(/army is empty/);
    g().chooseOpponent("ai");
    expect(g().rivalQueue.length).toBeGreaterThan(0);
    for (let i = 0; i < 5; i++) g().tick(0.5); // builder places a few steps
    expect(g().rival!.buildings.length).toBeGreaterThan(0);
    useGame.setState({ army: { troops: { brute: 3 }, spells: {}, heroes: {}, siege: {} } });
    g().attackRival();
    expect(g().rivalQueue).toHaveLength(0);
    expect(g().battle).not.toBeNull();
  });

  it("the rival attacks the player: worker answer, worker error, and no worker", async () => {
    const { useGame } = await fresh();
    const g = useGame.getState;
    class FakeWorker {
      onmessage: ((e: { data: unknown }) => void) | null = null;
      onerror: (() => void) | null = null;
      static mode: "ok" | "err" = "ok";
      terminate() {}
      postMessage(msg: { defender: never; limits: never }) {
        setTimeout(async () => {
          if (FakeWorker.mode === "err") return this.onerror?.();
          const { planAttack } = await import("./sim");
          this.onmessage?.({ data: planAttack(msg.defender, msg.limits) });
        }, 0);
      }
    }
    vi.stubGlobal("Worker", FakeWorker);
    g().rivalAttacks();
    expect(g().planning).toBe(true);
    await vi.waitFor(() => expect(g().battle?.attacker).toBe("rival"), { timeout: 20000 });
    for (let i = 0; i < 40; i++) g().tick(0.5);
    g().endBattle();
    expect(g().result?.attacker).toBe("rival");
    expect(g().aiLog.some((l) => l.text.startsWith("Prediction vs result"))).toBe(true);

    FakeWorker.mode = "err";
    g().rivalAttacks();
    await vi.waitFor(() => expect(g().battle?.attacker).toBe("rival"), { timeout: 20000 });
    g().endBattle();

    vi.stubGlobal("Worker", undefined);
    g().chooseOpponent("ai"); // rival still building: the attacker uses a planned base
    g().rivalAttacks();
    await vi.waitFor(() => expect(g().battle?.attacker).toBe("rival"), { timeout: 20000 });
    // cancelled plans are ignored
    g().endBattle();
    g().rivalAttacks();
    useGame.setState({ planning: false });
    await new Promise((r) => setTimeout(r, 200));
    expect(g().battle).toBeNull();
  }, 60000);
});
