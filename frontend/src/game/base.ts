/*
 * frontend/src/game/base.ts - the village: buildings on the 50x50 grid, placement rules, builders, upgrades, production
 * and what an army may field (armyLimits).
 * Part of the game engine split out of sim.ts (which re-exports everything, so imports of ./sim keep working).
 */
import {
  BUILD_MAX, BUILD_MIN, DEF, HERO_ALTAR, SIEGES, SPELL, SPELLS, TROOP, TROOPS, capAt, forgeSpace, housingAt, limitAt, prodAt, upgradeCostOf, type Res,
} from "./catalog";

/* ================================================================== base */

export interface Building {
  id: string;
  kind: string;
  x: number;          // min corner tile
  y: number;
  rot: number;        // 0..3 quarter turns (visual)
  level: number;
  /** construction / upgrade finishes at this game time (seconds); active when time >= readyAt */
  readyAt: number;
  buildStart: number;
}

export interface Base {
  owner: "player" | "rival";
  buildings: Building[];
  gold: number;
  mana: number;
  dusk: number;
  nextId: number;
}

export const defOf = (b: { kind: string }) => DEF[b.kind];
export const isReady = (b: Building, now: number) => now >= b.readyAt;
export const hallLevel = (base: Base) => base.buildings.find((b) => b.kind === "hall")?.level ?? 1;

export function emptyBase(owner: Base["owner"]): Base {
  return { owner, buildings: [], gold: 3000, mana: 3000, dusk: 0, nextId: 1 };
}

/** New player: a Command Hall in the middle, two Builder Huts, and resources to build around them. */
export function starterBase(): Base {
  const b = emptyBase("player");
  b.buildings.push(
    { id: "P1", kind: "hall", x: 23, y: 23, rot: 0, level: 1, readyAt: 0, buildStart: 0 },
    { id: "P2", kind: "hut", x: 20, y: 24, rot: 0, level: 1, readyAt: 0, buildStart: 0 },
    { id: "P3", kind: "hut", x: 28, y: 24, rot: 0, level: 1, readyAt: 0, buildStart: 0 },
  );
  b.nextId = 4;
  return b;
}

export function count(base: Base, kind: string) {
  return base.buildings.filter((b) => b.kind === kind).length;
}

export type PlaceCheck = { ok: true } | { ok: false; reason: string };

/** Can a `kind` building go with its min corner at (x, y)? `ignoreId` lets a building be moved onto its own tiles. */
export function canPlace(base: Base, kind: string, x: number, y: number, ignoreId?: string): PlaceCheck {
  const d = DEF[kind];
  if (!d) return { ok: false, reason: "unknown building" };
  if (x < BUILD_MIN || y < BUILD_MIN || x + d.size > BUILD_MAX || y + d.size > BUILD_MAX)
    return { ok: false, reason: "outside the base area (the outer ring is for deploying troops)" };
  for (const o of base.buildings) {
    if (o.id === ignoreId) continue;
    const s = DEF[o.kind].size;
    if (x < o.x + s && o.x < x + d.size && y < o.y + s && o.y < y + d.size) return { ok: false, reason: `overlaps ${DEF[o.kind].name}` };
  }
  return { ok: true };
}

/** Builders: one per Builder Hut. A builder is busy while a building it started is still under construction. */
export function builders(base: Base, now: number) {
  const total = Math.max(1, count(base, "hut"));
  const busy = base.buildings.filter((b) => b.readyAt > now && DEF[b.kind].buildSecs > 0).length;
  return { total, busy, free: Math.max(0, total - busy) };
}

export function capacity(base: Base, res: Res, now = Infinity): number {
  let c = 0;
  for (const b of base.buildings) if (isReady(b, now) || b.level > 1) c += capAt(DEF[b.kind], res, b.level);
  return Math.max(c, res === "dusk" ? 0 : 1000);
}

export type Result = { ok: true; base: Base; id?: string } | { ok: false; reason: string };

export interface PlaceOpts { free?: boolean; noLimit?: boolean; level?: number }

export function place(base: Base, kind: string, x: number, y: number, rot: number, now: number, opts: PlaceOpts = {}): Result {
  const d = DEF[kind];
  if (!d) return { ok: false, reason: "unknown building" };
  const hall = hallLevel(base);
  if (!opts.noLimit) {
    if (kind !== "hall" && d.hall > hall) return { ok: false, reason: `needs Command Hall level ${d.hall}` };
    const lim = limitAt(d, hall);
    if (count(base, kind) >= lim) return { ok: false, reason: lim ? `limit reached: ${lim} ${d.name} at Hall ${hall}` : `needs a higher Command Hall` };
  }
  const chk = canPlace(base, kind, x, y);
  if (!chk.ok) return chk;
  if (!opts.free && base[d.cost.res] < d.cost.amount) return { ok: false, reason: `not enough ${d.cost.res} (${d.cost.amount} needed)` };
  if (!opts.free && d.buildSecs > 0 && builders(base, now).free === 0) return { ok: false, reason: "all builders are busy" };
  const id = `${base.owner === "player" ? "P" : "R"}${base.nextId}`;
  const level = opts.level ?? 1;
  const secs = opts.free ? 0 : d.buildSecs;
  const b: Building = { id, kind, x, y, rot: rot & 3, level, buildStart: now, readyAt: now + secs };
  return {
    ok: true, id,
    base: { ...base, nextId: base.nextId + 1, buildings: [...base.buildings, b], [d.cost.res]: base[d.cost.res] - (opts.free ? 0 : d.cost.amount) },
  };
}

export function move(base: Base, id: string, x: number, y: number, rot: number): Result {
  const b = base.buildings.find((o) => o.id === id);
  if (!b) return { ok: false, reason: "no such building" };
  const chk = canPlace(base, b.kind, x, y, id);
  if (!chk.ok) return chk;
  return { ok: true, base: { ...base, buildings: base.buildings.map((o) => (o.id === id ? { ...o, x, y, rot: rot & 3 } : o)) } };
}

export const upgradeRes = (b: Building): Res => (b.kind === "hall" || DEF[b.kind].cat === "wall" ? "gold" : DEF[b.kind].cost.res);
export const upgradeCost = (b: Building) => upgradeCostOf(DEF[b.kind], b.level);

export function upgrade(base: Base, id: string, now: number): Result {
  const b = base.buildings.find((o) => o.id === id);
  if (!b) return { ok: false, reason: "no such building" };
  const d = DEF[b.kind];
  if (b.level >= d.maxLevel) return { ok: false, reason: "already at max level" };
  if (!isReady(b, now)) return { ok: false, reason: "still under construction" };
  if (b.kind !== "hall" && b.level >= hallLevel(base)) return { ok: false, reason: `upgrade the Command Hall first (level ${b.level + 1} needs Hall ${b.level + 1})` };
  if (d.buildSecs > 0 && builders(base, now).free === 0) return { ok: false, reason: "all builders are busy" };
  const res = upgradeRes(b);
  const cost = upgradeCost(b);
  if (base[res] < cost) return { ok: false, reason: `not enough ${res} (${cost} needed)` };
  return {
    ok: true,
    base: {
      ...base, [res]: base[res] - cost,
      buildings: base.buildings.map((o) => (o.id === id ? { ...o, level: o.level + 1, buildStart: now, readyAt: now + d.buildSecs * (o.level + 1) } : o)),
    },
  };
}

export function remove(base: Base, id: string): Result {
  const b = base.buildings.find((o) => o.id === id);
  if (!b) return { ok: false, reason: "no such building" };
  if (b.kind === "hall") return { ok: false, reason: "the Command Hall cannot be removed" };
  if (b.kind === "hut" && count(base, "hut") <= 1) return { ok: false, reason: "you need at least one Builder Hut" };
  return { ok: true, base: { ...base, buildings: base.buildings.filter((o) => o.id !== id) } };
}

/** Advance the economy by dt seconds: every ready producer adds into storage, capped by capacity. */
export function produce(base: Base, dt: number, now: number): Base {
  const add: Record<Res, number> = { gold: 0, mana: 0, dusk: 0 };
  let any = false;
  for (const b of base.buildings) {
    const p = DEF[b.kind].produces;
    if (!p || !isReady(b, now)) continue;
    add[p.res] += prodAt(DEF[b.kind], b.level) * dt;
    any = true;
  }
  if (!any) return base;
  const cap = (r: Res) => Math.min(base[r] + add[r], Math.max(base[r], capacity(base, r, now)));
  return { ...base, gold: cap("gold"), mana: cap("mana"), dusk: cap("dusk") };
}

/* ================================================================== army */

export interface Army {
  troops: Record<string, number>;
  spells: Record<string, number>;
  heroes: Record<string, number>;   // kind -> level
  siege: Record<string, number>;
}
export const emptyArmy = (): Army => ({ troops: {}, spells: {}, heroes: {}, siege: {} });
export const armyHousing = (a: Army) => Object.entries(a.troops).reduce((s, [k, n]) => s + TROOP[k].housing * n, 0);
export const armySpellSpace = (a: Army) => Object.entries(a.spells).reduce((s, [k, n]) => s + SPELL[k].housing * n, 0);

/** What the base can field: army space (camps), unlocked troops (best barracks), spell space and spells (forge),
 * heroes (ready altars) and siege machines (yard). */
export function armyLimits(base: Base, now = Infinity) {
  let housing = 0, barracks = 0, forge = 0, yard = false;
  const heroes: Record<string, number> = {};
  for (const b of base.buildings) {
    if (!isReady(b, now) && b.level <= 1) continue;
    const d = DEF[b.kind];
    if (d.housing) housing += housingAt(d, b.level);
    if (b.kind === "barracks") barracks = Math.max(barracks, b.level);
    if (b.kind === "forge") forge = Math.max(forge, b.level);
    if (b.kind === "yard") yard = true;
    for (const [hero, altar] of Object.entries(HERO_ALTAR)) if (b.kind === altar) heroes[hero] = b.level;
  }
  housing = Math.max(housing, 10);
  return {
    housing,
    troops: TROOPS.filter((t) => t.barracks <= Math.max(1, barracks)).map((t) => t.kind),
    spellSpace: forgeSpace(forge),
    spells: SPELLS.filter((s) => s.forge <= forge).map((s) => s.kind),
    heroes,
    siege: yard ? SIEGES.map((s) => s.kind) : [],
  };
}
