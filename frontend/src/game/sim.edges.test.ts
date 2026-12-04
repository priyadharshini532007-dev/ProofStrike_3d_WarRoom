// Engine refusals and rarer battle paths: unknown kinds, missing ids, max level, busy builders, last hut, heroes and
// siege that are not available, Huntress Veil, a Siege Ram breaking open, overlapping layout buildings.
import { describe, expect, it } from "vitest";
import {
  applyStep, canPlace, castSpell, defOf, deploy, destruction, emptyArmy, emptyBase, layoutBase, move, place, remove, starterBase,
  startBattle, stepBattle, upgrade, useAbility, type Base,
} from "./sim";

const withHall = (): Base => starterBase();
const why = (r: ReturnType<typeof place>) => (r.ok ? null : r.reason);

describe("building refusals", () => {
  it("unknown kinds, missing ids, max level, busy builders, last hut", () => {
    const b = withHall();
    expect(defOf({ kind: "hall" }).name).toBe("Command Hall");
    expect(canPlace(b, "nope", 5, 5).ok).toBe(false);
    expect(why(place(b, "nope", 5, 5, 0, 0))).toBe("unknown building");
    expect(why(move(b, "X9", 5, 5, 0))).toBe("no such building");
    expect(why(upgrade(b, "X9", 0))).toBe("no such building");
    expect(why(remove(b, "X9"))).toBe("no such building");
    const max = { ...b, buildings: b.buildings.map((x) => (x.kind === "hall" ? { ...x, level: 5 } : x)) };
    expect(why(upgrade(max, "P1", 0))).toBe("already at max level");
    // two buildings under construction use up both builder huts
    const busy = { ...b, gold: 1e6, mana: 1e6, buildings: [...b.buildings, ...[5, 10].map((x) => ({ id: `C${x}`, kind: "cannon", x, y: 5, rot: 0, level: 1, readyAt: 999, buildStart: 0 }))] };
    expect(why(upgrade(busy, "P1", 0))).toBe("all builders are busy");
    const oneHut = { ...b, buildings: b.buildings.filter((x) => x.id !== "P3") };
    expect(why(remove(oneHut, "P2"))).toMatch(/at least one Builder Hut/);
  });
});

describe("battle refusals and rare paths", () => {
  it("deploying and casting after the end, unknown units, unavailable heroes and siege", () => {
    const def = withHall();
    const bt = startBattle(def, { ...emptyArmy(), troops: { brute: 2 } }, "player");
    expect(deploy(bt, "dragonfly", 0, 0).reason).toBe("unknown unit");
    expect(deploy(bt, "warlord", 0, 0).reason).toMatch(/not available/);
    expect(deploy(bt, "ram", 0, 0).reason).toMatch(/no Siege Ram left/);
    bt.over = true;
    expect(deploy(bt, "brute", 0, 0).reason).toBe("battle is over");
    expect(castSpell(bt, "bolt", 5, 5).reason).toBe("battle is over");
    stepBattle(bt, 0.5); // no-op once over
    expect(destruction({ ...bt, targets: [] })).toBe(0);
  });

  it("Huntress Veil, a raider looking for resources, and a Siege Ram breaking open", () => {
    const def = withHall();
    const army = { ...emptyArmy(), troops: { raider: 3 }, heroes: { huntress: 1, warlord: 1 }, siege: { ram: 1 } };
    const bt = startBattle(def, army, "player");
    expect(deploy(bt, "huntress", 0, 0).ok).toBe(true);
    expect(useAbility(bt, "huntress").ok).toBe(true);
    expect(bt.log.at(-1)!.text).toMatch(/Veil/);
    expect(useAbility(bt, "huntress").reason).toBe("ability already used");
    expect(deploy(bt, "raider", 0, 1).ok).toBe(true);
    expect(deploy(bt, "ram", 1, 0).ok).toBe(true);
    const ram = bt.units.find((u) => u.kind === "ram")!;
    ram.hp = -1;
    stepBattle(bt, 0.1);
    expect(bt.log.some((l) => /Siege Ram broke open/.test(l.text))).toBe(true);
    applyStep(bt, { at: 0, ability: "warlord" } as never);
  });
});

describe("layouts", () => {
  it("nudges a building that overlaps another, and skips unknown kinds", () => {
    const lay = { id: "t", name: "t", source: "test", hall: 2, level: 1, loot: { gold: 1, mana: 1, dusk: 0 }, offset: [0, 0] as [number, number], walls: [],
      buildings: [["hall", 20, 20], ["cannon", 20, 20], ["nope", 1, 1]] as [string, number, number][] };
    const { base, moved } = layoutBase(lay);
    expect(moved).toBe(1);
    expect(base.buildings.some((b) => b.kind === "cannon")).toBe(true);
    expect(emptyBase("rival").buildings).toHaveLength(0);
  });
});
