import { describe, expect, it } from "vitest";
import { BATTLE_SECS, BUILD_MAX, BUILD_MIN, DEF } from "./catalog";
import { LAYOUTS } from "./layouts";
import {
  armyHousing, armyLimits, builders, canPlace, castSpell, composeArmy, deploy, destruction, emptyArmy, inDeployZone, layoutBase, move,
  place, planAttack, planBase, produce, remove, sideCover, starterBase, startBattle, stars, stepBattle, upgrade, useAbility, type Base,
} from "./sim";

const run = (bt: ReturnType<typeof startBattle>, secs = BATTLE_SECS + 1) => {
  for (let i = 0; i < secs * 10 && !bt.over; i++) stepBattle(bt, 0.1);
};
const put = (b: Base, kind: string, x: number, y: number, level = 1) => {
  const r = place(b, kind, x, y, 0, 0, { free: true, noLimit: true, level });
  if (!r.ok) throw new Error(r.reason);
  return r.base;
};

describe("base rules", () => {
  it("places inside the base area only, never overlapping, within hall limits and cost", () => {
    let b = starterBase();
    expect(canPlace(b, "cannon", 23, 23)).toEqual({ ok: false, reason: "overlaps Command Hall" });
    expect(canPlace(b, "cannon", 0, 0).ok).toBe(false);
    expect(canPlace(b, "cannon", BUILD_MAX - 2, 10).ok).toBe(false);
    const r = place(b, "cannon", 10, 10, 1, 0);
    if (!r.ok) throw new Error(r.reason);
    b = r.base;
    expect(b.gold).toBe(3000 - 250);
    expect(b.buildings.at(-1)).toMatchObject({ kind: "cannon", x: 10, y: 10, rot: 1, level: 1 });
    expect(place({ ...b, gold: 10 }, "bow", 14, 10, 0, 10)).toEqual({ ok: false, reason: "not enough gold (300 needed)" });
    expect(place(b, "mortar", 4, 4, 0, 10)).toEqual({ ok: false, reason: "needs Command Hall level 2" });
    expect(place(b, "hall", 4, 4, 0, 10)).toEqual({ ok: false, reason: "limit reached: 1 Command Hall at Hall 1" });
  });

  it("one job per builder hut", () => {
    let b = starterBase(); // 2 huts
    expect(builders(b, 0)).toEqual({ total: 2, busy: 0, free: 2 });
    for (const x of [6, 10]) { const r = place(b, "cannon", x, 6, 0, 0); if (!r.ok) throw new Error(r.reason); b = r.base; }
    expect(place(b, "bow", 14, 6, 0, 1)).toEqual({ ok: false, reason: "all builders are busy" });
    expect(place(b, "bow", 14, 6, 0, 10).ok).toBe(true); // both finished by t = 10
  });

  it("moves onto its own tiles, refuses overlaps; upgrades only after construction and below the hall level", () => {
    let b = starterBase();
    const r = place(b, "bow", 10, 10, 0, 0);
    if (!r.ok) throw new Error(r.reason);
    b = r.base;
    expect(move(b, r.id!, 11, 10, 0).ok).toBe(true);
    expect(move(b, r.id!, 22, 22, 0).ok).toBe(false);
    expect(upgrade(b, r.id!, 1)).toEqual({ ok: false, reason: "still under construction" });
    expect(upgrade(b, r.id!, 10)).toMatchObject({ ok: false, reason: expect.stringMatching(/Command Hall first/) });
    const h = upgrade({ ...b, gold: 5000 }, "P1", 10);
    if (!h.ok) throw new Error(h.reason);
    const u = upgrade(h.base, r.id!, 10); // hall now level 2 and one of the two builders is still free
    expect(u.ok && u.base.buildings.find((x) => x.id === r.id)!.level).toBe(2);
    if (!u.ok) return;
    expect(upgrade(put(u.base, "mine", 30, 30), "P4", 10)).toMatchObject({ ok: false });
  });

  it("production fills storage up to capacity; the hall cannot be removed", () => {
    let b = put(starterBase(), "mine", 5, 5);
    b = { ...b, gold: 4390 };
    b = produce(b, 1000, 1000);
    expect(b.gold).toBe(4400); // hall level 1 holds 4000, the mine 400
    expect(remove(b, "P1").ok).toBe(false);
  });

  it("army space, troop, spell and hero unlocks follow the army buildings", () => {
    let b = starterBase();
    expect(armyLimits(b)).toMatchObject({ housing: 10, troops: ["brute", "ranger"], spellSpace: 0, spells: [], heroes: {}, siege: [] });
    b = put(put(put(put(b, "camp", 4, 4, 2), "barracks", 10, 4, 3), "forge", 14, 4, 2), "altar", 18, 4, 3);
    const l = armyLimits(b);
    expect(l.housing).toBe(30);
    expect(l.troops).toEqual(["brute", "ranger", "breaker", "raider", "titan", "glider"]);
    expect(l.spellSpace).toBe(5);
    expect(l.spells).toEqual(["bolt", "mend", "surge", "leap"]);
    expect(l.heroes).toEqual({ warlord: 3 });
    const a = composeArmy(l, "ground");
    expect(armyHousing(a)).toBeLessThanOrEqual(30);
  });
});

describe("battle", () => {
  it("deploys only in the outer ring and only what the army holds", () => {
    const bt = startBattle(starterBase(), { ...emptyArmy(), troops: { brute: 3 } }, "player");
    expect(inDeployZone(1, 20)).toBe(true);
    expect(inDeployZone(20, 20)).toBe(false);
    expect(deploy(bt, "brute", 20.5, 20.5).ok).toBe(false);
    expect(deploy(bt, "titan", 0.5, 0.5)).toEqual({ ok: false, reason: "no Titan left" });
    for (let i = 0; i < 3; i++) expect(deploy(bt, "brute", 0.5, 10.5).ok).toBe(true);
    expect(deploy(bt, "brute", 0.5, 10.5)).toEqual({ ok: false, reason: "no Brute left" });
  });

  it("troops destroy an undefended base for 3 stars", () => {
    const bt = startBattle(starterBase(), { ...emptyArmy(), troops: { brute: 10 } }, "player");
    for (let i = 0; i < 10; i++) deploy(bt, "brute", 0.5, 24.5);
    run(bt);
    expect(destruction(bt)).toBe(100);
    expect(stars(bt)).toBe(3);
    expect(bt.log.at(-1)!.text).toMatch(/100% destroyed, 3 star/);
  });

  it("ground troops walk round a wall with a gap instead of breaking it", () => {
    let b = put(starterBase(), "wall", 2, 2);
    // a wall line x = 15 from y = 2..45 with a gap at y = 40..47 (open south end)
    for (let y = 2; y < 40; y++) b = put(b, "wall", 15, y);
    const bt = startBattle(b, { ...emptyArmy(), troops: { brute: 1 } }, "player");
    deploy(bt, "brute", 0.5, 20.5);
    run(bt);
    expect(bt.targets.filter((t) => t.kind === "wall" && t.dead)).toHaveLength(0);
    expect(bt.targets.find((t) => t.kind === "hall")!.dead).toBe(true);
  });

  it("an enclosed core makes troops break a wall", () => {
    let b = starterBase();
    for (let x = 18; x <= 32; x++) { b = put(b, "wall", x, 18); b = put(b, "wall", x, 32); }
    for (let y = 19; y < 32; y++) { b = put(b, "wall", 18, y); b = put(b, "wall", 32, y); }
    const bt = startBattle(b, { ...emptyArmy(), troops: { brute: 8 } }, "player");
    for (let i = 0; i < 8; i++) deploy(bt, "brute", 0.5, 25.5);
    run(bt);
    expect(bt.targets.some((t) => t.kind === "wall" && t.dead)).toBe(true);
    expect(bt.targets.find((t) => t.kind === "hall")!.dead).toBe(true);
  });

  it("Sky Lance hits flyers but not ground troops; the hidden coil reveals itself", () => {
    const b = put(put(starterBase(), "lance", 10, 22, 1), "coil", 6, 30, 1);
    const bt = startBattle(b, { ...emptyArmy(), troops: { glider: 1, brute: 1 } }, "player");
    expect(bt.targets.find((t) => t.kind === "coil")!.revealed).toBe(false);
    deploy(bt, "glider", 0.5, 23.5);
    deploy(bt, "brute", 0.5, 31.5);
    run(bt, 30);
    const g = bt.units.find((u) => u.kind === "glider")!;
    expect(g.hp).toBeLessThan(g.maxHp);
    expect(bt.targets.find((t) => t.kind === "coil")!.revealed).toBe(true);
  });

  it("spells: Bolt damages buildings, Frost stops a defence; hero ability works once", () => {
    const b = put(starterBase(), "cannon", 10, 10);
    const bt = startBattle(b, { ...emptyArmy(), spells: { bolt: 1, frost: 1 }, heroes: { warlord: 1 } }, "player");
    const c = bt.targets.find((t) => t.kind === "cannon")!;
    castSpell(bt, "bolt", 11.5, 11.5);
    expect(c.hp).toBeLessThan(c.maxHp);
    castSpell(bt, "frost", 11.5, 11.5);
    expect(c.frozenUntil).toBeGreaterThan(0);
    expect(castSpell(bt, "bolt", 1, 1).ok).toBe(false);
    expect(deploy(bt, "warlord", 0.5, 11.5).ok).toBe(true);
    expect(useAbility(bt, "warlord").ok).toBe(true);
    expect(useAbility(bt, "warlord").ok).toBe(false);
    expect(bt.units.filter((u) => u.kind === "brute")).toHaveLength(4);
  });

  it("loot comes from destroyed storages", () => {
    const b = put(starterBase(), "vault", 6, 6);
    const bt = startBattle(b, { ...emptyArmy(), troops: { brute: 10 } }, "player", { loot: { gold: 1000, mana: 0, dusk: 0 } });
    for (let i = 0; i < 10; i++) deploy(bt, "brute", 0.5, 7.5);
    run(bt);
    expect(Math.round(bt.loot.gold)).toBe(1000);
  });

  it("one ranger against a full base loses when the clock runs out", () => {
    const { base } = planBase();
    const bt = startBattle(base, { ...emptyArmy(), troops: { ranger: 1 } }, "player");
    deploy(bt, "ranger", 0.5, 20.5);
    run(bt);
    expect(bt.over).toBe(true);
    expect(bt.units[0].dead).toBe(true);
    expect(destruction(bt)).toBeLessThan(50);
  });
});

describe("opponents from the user's screenshots", () => {
  for (const lay of LAYOUTS) {
    it(`${lay.name}: every building and wall of the map is placed inside the base area`, () => {
      const { base } = layoutBase(lay);
      const kinds = base.buildings.filter((b) => b.kind !== "wall");
      expect(kinds.length).toBeGreaterThanOrEqual(lay.buildings.length - 2);
      expect(base.buildings.filter((b) => b.kind === "hall")).toHaveLength(1);
      expect(base.buildings.filter((b) => b.kind === "wall").length).toBeGreaterThan(40);
      for (const b of base.buildings) {
        const s = DEF[b.kind].size;
        expect(b.x >= BUILD_MIN && b.y >= BUILD_MIN && b.x + s <= BUILD_MAX && b.y + s <= BUILD_MAX).toBe(true);
      }
    });
  }
});

describe("rival AI", () => {
  it("builds a complete, valid base, explains each step, and is deterministic", () => {
    const { steps, base } = planBase();
    expect(base.buildings.filter((b) => b.kind === "hall")).toHaveLength(1);
    expect(base.buildings.filter((b) => b.kind === "wall").length).toBeGreaterThan(40);
    expect(base.buildings.filter((b) => DEF[b.kind].cat === "defense").length).toBeGreaterThanOrEqual(10);
    expect(steps[0].agent).toBe("scout");
    expect(steps.filter((s) => s.kind && s.kind !== "wall").every((s) => s.text.length > 0)).toBe(true);
    expect(Math.min(...Object.values(sideCover(base)))).toBeGreaterThan(0);
    expect(planBase().base).toEqual(base);
  });

  it("simulates candidate armies, verifies the army fits, records a prediction", () => {
    const { base } = layoutBase(LAYOUTS[1]);
    let me = starterBase();
    me = put(put(put(me, "camp", 4, 4, 5), "camp", 4, 9, 5), "barracks", 10, 4, 4);
    const lim = armyLimits(me);
    const plan = planAttack(base, lim);
    expect(plan.steps.map((s) => s.agent).slice(0, 5)).toEqual(["scout", "tactician", "critic", "reviewer", "ledger"]);
    expect(plan.steps[2].text).toMatch(/Simulated both/);
    expect(armyHousing(plan.army)).toBeLessThanOrEqual(lim.housing);
    expect(plan.predicted.pct).toBeGreaterThanOrEqual(0);
  });
});
