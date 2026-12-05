/*
 * frontend/src/game/sim.ts - the game's rules, all pure TypeScript (no React, no three.js), so they are unit-tested
 * (src/game/sim.test.ts) and the 3D scene only draws what this module computes.
 *
 *   Base      buildings on a 50x50 grid; placement (buildable area, no overlap, per-hall-level limits and unlocks),
 *             builders (one job per Builder Hut), upgrades, production into storage, army / spell / hero capacity
 *   Battle    ground troops path with A* round buildings and through walls (walls cost the time to break them; Leap
 *             makes them free), air troops fly straight; defences pick ground / air targets; splash; hidden Storm
 *             Coils; ramping Arc Pylon beam; Storm Artillery wakes on a big deployment; traps; spells; heroes with
 *             abilities; Siege Ram; Ally Keep guards; loot; destruction %, stars
 *   Rival AI  planBase(): builds a base step by step, each step explained by one of the war room agents
 *             planAttack(): scouts the base, chooses an army and a side, SIMULATES the candidate plans with this same
 *             engine, verifies the army fits, and records the prediction (compared with the real result afterwards)
 *   Layouts   layoutBase(): the two opponent maps transcribed from the user's screenshots (src/game/layouts.ts)
 */
import {
  BATTLE_SECS, BUILD_MAX, BUILD_MIN, DEF, GRID, HEROES, HERO_ALTAR, MAX_HALL, SIEGES, SPELL, SPELLS, TROOP, TROOPS, UNIT,
  capAt, dpsAt, forgeSpace, housingAt, hpAt, limitAt, prodAt, researchMult, upgradeCostOf, type Res,
} from "./catalog";
import type { Layout } from "./layouts";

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

/* ================================================================== battle */

export interface BTarget {
  id: string; kind: string; cat: string; x: number; y: number; size: number; hp: number; maxHp: number; level: number;
  dead: boolean; revealed: boolean; cooldown: number; frozenUntil: number; lockId: number; lockTime: number;
  loot: Record<Res, number>;
}
export interface Unit {
  id: number; kind: string; side: "atk" | "def"; x: number; y: number; hp: number; maxHp: number; mult: number; air: boolean;
  target: string | null; foe: number | null; wall: string | null; cooldown: number; dead: boolean;
  path: number[]; pathI: number; pathStamp: number; repathAt: number;
  hero: boolean; abilityUsed: boolean; buffUntil: number; buffMult: number; invisibleUntil: number; carried: number;
}
export interface Shot { from: [number, number]; to: [number, number]; t: number; dur: number; kind: string }
export interface CastSpell { kind: string; x: number; y: number; r: number; start: number; until: number }
export interface BattleLog { t: number; who: string; text: string }

export interface Battle {
  attacker: "player" | "rival";
  time: number;
  targets: BTarget[];
  units: Unit[];
  shots: Shot[];
  spells: CastSpell[];
  nextUnit: number;
  army: Army;                       // what is still waiting to be deployed / cast
  research: Record<string, number>;
  deployedHousing: number;
  totalHousing: number;
  over: boolean;
  log: BattleLog[];
  loot: Record<Res, number>;        // stolen so far
  wallAt: Int32Array;               // live wall target index per tile, or -1
  blockAt: Int32Array;              // live building (not wall / trap) index per tile, or -1
  wallVersion: number;
  keepOpened: boolean;
  traps: BTarget[];
  defences: BTarget[];
  pathCache: Map<string, number[]>;     // shared A* results, cleared when a wall falls
  autoAbility: boolean;             // use hero abilities automatically (the rival AI and predictions)
}

const T = (x: number, y: number) => y * GRID + x;
const counts = (t: BTarget) => t.kind !== "wall" && t.cat !== "trap";
const centre = (t: { x: number; y: number; size: number }): [number, number] => [t.x + t.size / 2, t.y + t.size / 2];
function distToRect(px: number, py: number, t: { x: number; y: number; size: number }) {
  const dx = Math.max(t.x - px, 0, px - (t.x + t.size));
  const dy = Math.max(t.y - py, 0, py - (t.y + t.size));
  return Math.hypot(dx, dy);
}

export interface BattleOpts { now?: number; loot?: Record<Res, number>; research?: Record<string, number>; autoAbility?: boolean }

/** Start a battle on `defender` with `army`. `loot` is what the defender can lose in total (spread over its
 * resource buildings by capacity); each building's share goes to the attacker when it is destroyed. */
export function startBattle(defender: Base, army: Army, attacker: Battle["attacker"], o: BattleOpts = {}): Battle {
  const now = o.now ?? Infinity;
  const live = defender.buildings.filter((b) => isReady(b, now) || b.level > 1);
  const weight: Record<Res, number> = { gold: 0, mana: 0, dusk: 0 };
  for (const b of live) for (const r of ["gold", "mana", "dusk"] as Res[]) weight[r] += capAt(DEF[b.kind], r, b.level);
  const targets: BTarget[] = live.map((b) => {
    const d = DEF[b.kind];
    const loot = { gold: 0, mana: 0, dusk: 0 };
    for (const r of ["gold", "mana", "dusk"] as Res[]) if (weight[r] > 0) loot[r] = ((o.loot?.[r] ?? 0) * capAt(d, r, b.level)) / weight[r];
    return {
      id: b.id, kind: b.kind, cat: d.cat, x: b.x, y: b.y, size: d.size, hp: hpAt(d, b.level), maxHp: hpAt(d, b.level), level: b.level,
      dead: false, revealed: d.cat !== "trap" && !d.hidden, cooldown: 0, frozenUntil: 0, lockId: -1, lockTime: 0, loot,
    };
  });
  const a: Army = { troops: { ...army.troops }, spells: { ...army.spells }, heroes: { ...army.heroes }, siege: { ...army.siege } };
  const bt: Battle = {
    attacker, time: 0, targets, units: [], shots: [], spells: [], nextUnit: 1, army: a, research: o.research ?? {},
    deployedHousing: 0, totalHousing: Math.max(1, armyHousing(a)), over: false, log: [], loot: { gold: 0, mana: 0, dusk: 0 },
    wallAt: new Int32Array(GRID * GRID).fill(-1), blockAt: new Int32Array(GRID * GRID).fill(-1), wallVersion: 0, keepOpened: false,
    traps: targets.filter((t) => t.cat === "trap"), defences: targets.filter((t) => t.cat === "defense"), pathCache: new Map(),
    autoAbility: o.autoAbility ?? attacker === "rival",
  };
  targets.forEach((t, i) => {
    if (t.kind === "wall") bt.wallAt[T(t.x, t.y)] = i;
    else if (t.cat !== "trap") for (let y = t.y; y < t.y + t.size; y++) for (let x = t.x; x < t.x + t.size; x++) bt.blockAt[T(x, y)] = i;
  });
  return bt;
}

export const inDeployZone = (x: number, y: number) =>
  x >= 0 && y >= 0 && x < GRID && y < GRID && (x < BUILD_MIN || y < BUILD_MIN || x >= BUILD_MAX || y >= BUILD_MAX);

function spawn(bt: Battle, kind: string, x: number, y: number, side: Unit["side"], level = 1): Unit {
  const d = UNIT[kind];
  const mult = d.barracks > 0 ? researchMult(bt.research[kind] ?? 1) : 1 + 0.12 * (level - 1);
  const u: Unit = {
    id: bt.nextUnit++, kind, side, x, y, hp: d.hp * mult, maxHp: d.hp * mult, mult, air: d.air, target: null, foe: null, wall: null,
    cooldown: 0.3, dead: false, path: [], pathI: 0, pathStamp: -1, repathAt: 0, hero: d.barracks === 0 && d.kind !== "ram",
    abilityUsed: false, buffUntil: 0, buffMult: 1, invisibleUntil: 0, carried: kind === "ram" ? 6 : 0,
  };
  bt.units.push(u);
  return u;
}

/** Deploy a troop, hero or siege machine from the waiting army (outer ring only). */
export function deploy(bt: Battle, kind: string, x: number, y: number): { ok: boolean; reason?: string } {
  if (bt.over) return { ok: false, reason: "battle is over" };
  if (!inDeployZone(Math.floor(x), Math.floor(y))) return { ok: false, reason: "deploy in the outer ring only" };
  const d = UNIT[kind];
  if (!d) return { ok: false, reason: "unknown unit" };
  if (d.barracks > 0) {
    if (!(bt.army.troops[kind] > 0)) return { ok: false, reason: `no ${d.name} left` };
    bt.army.troops[kind]--;
    bt.deployedHousing += d.housing;
    spawn(bt, kind, x, y, "atk");
  } else if (HEROES.some((h) => h.kind === kind)) {
    if (!bt.army.heroes[kind]) return { ok: false, reason: `${d.name} is not available` };
    const lvl = bt.army.heroes[kind];
    delete bt.army.heroes[kind];
    spawn(bt, kind, x, y, "atk", lvl);
  } else {
    if (!(bt.army.siege[kind] > 0)) return { ok: false, reason: `no ${d.name} left` };
    bt.army.siege[kind]--;
    spawn(bt, kind, x, y, "atk");
  }
  return { ok: true };
}

/** Cast a spell from the waiting army anywhere on the map. */
export function castSpell(bt: Battle, kind: string, x: number, y: number): { ok: boolean; reason?: string } {
  if (bt.over) return { ok: false, reason: "battle is over" };
  const s = SPELL[kind];
  if (!s || !(bt.army.spells[kind] > 0)) return { ok: false, reason: `no ${s?.name ?? kind} spell left` };
  bt.army.spells[kind]--;
  bt.spells.push({ kind, x, y, r: s.radius, start: bt.time, until: bt.time + s.secs });
  const mult = researchMult(bt.research[kind] ?? 1);
  if (kind === "bolt") {
    for (const t of bt.targets) if (!t.dead && counts(t) && distToRect(x, y, t) <= s.radius) damage(bt, t, 480 * mult, "spell");
  } else if (kind === "frost") {
    for (const t of bt.targets) if (!t.dead && (t.cat === "defense" || t.cat === "trap") && distToRect(x, y, t) <= s.radius) t.frozenUntil = bt.time + s.secs * mult;
  } else if (kind === "leap") { bt.wallVersion++; bt.pathCache.clear(); for (const u of bt.units) if (!u.air) u.pathStamp = -1; }
  bt.log.push({ t: bt.time, who: "attack", text: `${s.name} spell cast` });
  return { ok: true };
}

/** Hero ability: Warlord Rally (heal, rage, four Brutes) / Huntress Veil (invisible, heal, double damage). */
export function useAbility(bt: Battle, kind: string): { ok: boolean; reason?: string } {
  const h = bt.units.find((u) => u.kind === kind && u.side === "atk" && !u.dead);
  if (!h) return { ok: false, reason: "hero is not on the field" };
  if (h.abilityUsed) return { ok: false, reason: "ability already used" };
  h.abilityUsed = true;
  if (kind === "warlord") {
    h.hp = Math.min(h.maxHp, h.hp + h.maxHp * 0.5);
    h.buffUntil = bt.time + 8; h.buffMult = 1.6;
    for (let i = 0; i < 4; i++) spawn(bt, "brute", h.x + Math.cos(i * 1.6) * 0.8, h.y + Math.sin(i * 1.6) * 0.8, "atk");
    bt.log.push({ t: bt.time, who: "attack", text: "Warlord used Rally: healed, enraged, four Brutes joined" });
  } else {
    h.hp = Math.min(h.maxHp, h.hp + h.maxHp * 0.3);
    h.invisibleUntil = bt.time + 4; h.buffUntil = bt.time + 4; h.buffMult = 2;
    bt.log.push({ t: bt.time, who: "attack", text: "Huntress used Veil: invisible for 4 s, double damage" });
  }
  return { ok: true };
}

export function destruction(bt: Battle): number {
  const all = bt.targets.filter(counts);
  if (!all.length) return 0;
  return Math.round((100 * all.filter((t) => t.dead).length) / all.length);
}

export function stars(bt: Battle): number {
  const pct = destruction(bt);
  const hall = bt.targets.find((t) => t.kind === "hall");
  return (pct >= 50 ? 1 : 0) + (hall?.dead ? 1 : 0) + (pct >= 100 ? 1 : 0);
}

function damage(bt: Battle, t: BTarget, amount: number, who: string) {
  if (t.dead) return;
  t.hp -= amount;
  if (t.hp > 0) return;
  t.hp = 0;
  t.dead = true;
  if (t.kind === "wall") {
    bt.wallAt[T(t.x, t.y)] = -1;
    bt.wallVersion++;
    bt.pathCache.clear();
    return;
  }
  for (let y = t.y; y < t.y + t.size; y++) for (let x = t.x; x < t.x + t.size; x++) if (bt.blockAt[T(x, y)] >= 0) bt.blockAt[T(x, y)] = -1;
  for (const r of ["gold", "mana", "dusk"] as Res[]) bt.loot[r] += t.loot[r];
  if (t.cat !== "trap") bt.log.push({ t: bt.time, who, text: `${DEF[t.kind].name} destroyed (${destruction(bt)}%)` });
}

/* ---------------------------------------------------------------- pathfinding */

const leapAt = (bt: Battle, x: number, y: number) =>
  bt.spells.some((s) => s.kind === "leap" && bt.time < s.until && Math.hypot(x + 0.5 - s.x, y + 0.5 - s.y) <= s.r);

/**
 * A* over the tile grid for a ground unit. Buildings are solid; a wall tile costs roughly the seconds it takes this
 * unit to break it, converted to tiles of walking (so troops prefer an opening, and break through when the detour is
 * longer). Inside a Leap ring walls cost nothing. The goal is any tile from which the target is in range.
 */
function findPath(bt: Battle, u: Unit, t: { x: number; y: number; size: number }, range: number): number[] {
  const d = UNIT[u.kind];
  const sx = Math.min(GRID - 1, Math.max(0, Math.floor(u.x))), sy = Math.min(GRID - 1, Math.max(0, Math.floor(u.y)));
  const wallCost = (i: number) => {
    const w = bt.targets[bt.wallAt[i]];
    const per = Math.max(1, d.dps * u.mult * (d.wallMult ?? 1));
    return Math.min(80, (w.hp / per) * d.speed);
  };
  const N = GRID * GRID;
  const g = new Float32Array(N).fill(Infinity);
  const from = new Int32Array(N).fill(-1);
  const heap: [number, number][] = [];
  const push = (f: number, i: number) => {
    heap.push([f, i]);
    let k = heap.length - 1;
    while (k > 0) { const p = (k - 1) >> 1; if (heap[p][0] <= heap[k][0]) break; [heap[p], heap[k]] = [heap[k], heap[p]]; k = p; }
  };
  const pop = () => {
    const top = heap[0], last = heap.pop()!;
    if (heap.length) {
      heap[0] = last;
      let k = 0;
      for (;;) {
        const l = 2 * k + 1, r = l + 1;
        let m = k;
        if (l < heap.length && heap[l][0] < heap[m][0]) m = l;
        if (r < heap.length && heap[r][0] < heap[m][0]) m = r;
        if (m === k) break;
        [heap[m], heap[k]] = [heap[k], heap[m]]; k = m;
      }
    }
    return top;
  };
  const h = (x: number, y: number) => Math.max(0, distToRect(x + 0.5, y + 0.5, t) - range);
  const s = T(sx, sy);
  g[s] = 0;
  push(h(sx, sy), s);
  let goal = -1, iter = 0;
  while (heap.length && iter++ < 6000) {
    const [, i] = pop();
    const x = i % GRID, y = (i / GRID) | 0;
    if (distToRect(x + 0.5, y + 0.5, t) <= range) { goal = i; break; }
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
      if (!dx && !dy) continue;
      const nx = x + dx, ny = y + dy;
      if (nx < 0 || ny < 0 || nx >= GRID || ny >= GRID) continue;
      const j = T(nx, ny);
      if (bt.blockAt[j] >= 0) continue;
      if (dx && dy && (bt.blockAt[T(x + dx, y)] >= 0 || bt.blockAt[T(x, y + dy)] >= 0)) continue; // no corner cutting
      let c = dx && dy ? 1.414 : 1;
      if (bt.wallAt[j] >= 0 && !leapAt(bt, nx, ny)) c += wallCost(j);
      const ng = g[i] + c;
      if (ng < g[j]) { g[j] = ng; from[j] = i; push(ng + h(nx, ny), j); }
    }
  }
  if (goal < 0) return [];
  const path: number[] = [];
  for (let i = goal; i !== s && i >= 0; i = from[i]) path.push(i);
  return path.reverse();
}

/* ---------------------------------------------------------------- targeting */

function pickTarget(bt: Battle, u: Unit): BTarget | null {
  const d = UNIT[u.kind];
  const live = bt.targets.filter((t) => !t.dead && t.revealed && t.cat !== "trap");
  const buildings = live.filter((t) => t.kind !== "wall");
  let pool: BTarget[] = [];
  if (d.prefers === "hall") pool = buildings.filter((t) => t.kind === "hall");
  else if (d.prefers === "defense") pool = buildings.filter((t) => t.cat === "defense");
  else if (d.prefers === "resource") pool = buildings.filter((t) => t.cat === "resource" || t.cat === "storage");
  else if (d.prefers === "wall") pool = live.filter((t) => t.kind === "wall");
  if (!pool.length) pool = buildings;
  let best: BTarget | null = null, bd = Infinity;
  for (const t of pool) {
    const dd = distToRect(u.x, u.y, t);
    if (dd < bd) { bd = dd; best = t; }
  }
  return best;
}

function nearestFoe(bt: Battle, u: Unit, side: Unit["side"], within: number, groundOnly: boolean): Unit | null {
  let best: Unit | null = null, bd = within;
  for (const o of bt.units) {
    if (o.dead || o.side !== side || (groundOnly && o.air) || o.invisibleUntil > bt.time) continue;
    const dd = Math.hypot(o.x - u.x, o.y - u.y);
    if (dd < bd) { bd = dd; best = o; }
  }
  return best;
}

/* ---------------------------------------------------------------- step */

const SHOT_DUR: Record<string, number> = { mortar: 0.9, artillery: 1.2, trap: 0.4, barrel: 0.5, skymine: 0.4 };

function strike(bt: Battle, u: Unit, tgt: BTarget, dmg: number) {
  const d = UNIT[u.kind];
  if (d.splash) {
    const [cx, cy] = centre(tgt);
    for (const t of bt.targets) {
      if (t.dead || t.cat === "trap") continue;
      if (t.kind === "wall" && !d.wallMult) continue;
      if (distToRect(cx, cy, t) <= d.splash) damage(bt, t, dmg * (t.kind === "wall" ? d.wallMult ?? 1 : 1), "attack");
    }
  } else {
    const m = (tgt.kind === "wall" ? d.wallMult ?? 1 : 1) * ((tgt.cat === "resource" || tgt.cat === "storage") ? d.resMult ?? 1 : 1);
    damage(bt, tgt, dmg * m, "attack");
  }
}

/** Advance the battle by dt seconds (call with small steps, e.g. 1/30 s; predictions use 0.1 s). */
export function stepBattle(bt: Battle, dt: number) {
  if (bt.over) return;
  bt.time += dt;
  bt.shots = bt.shots.filter((s) => (s.t -= dt) > 0);
  const now = bt.time;
  // expired Leap rings make walls solid again
  for (const s of bt.spells) if (s.kind === "leap" && s.until <= now && s.until > now - dt) { bt.wallVersion++; bt.pathCache.clear(); }
  bt.spells = bt.spells.filter((s) => s.until > now - 0.5);

  // spells over time: Mend heals, Surge enrages
  for (const u of bt.units) {
    if (u.dead || u.side !== "atk") continue;
    for (const s of bt.spells) {
      if (now > s.until || Math.hypot(u.x - s.x, u.y - s.y) > s.r) continue;
      if (s.kind === "mend") u.hp = Math.min(u.maxHp, u.hp + 45 * researchMult(bt.research.mend ?? 1) * dt);
      if (s.kind === "surge") { u.buffUntil = Math.max(u.buffUntil, now + 0.2); u.buffMult = Math.max(u.buffMult, 1.8); }
    }
  }

  // Ally Keep: guards come out the first time an attacker gets close
  const keep = bt.targets.find((t) => t.kind === "keep" && !t.dead);
  if (keep && !bt.keepOpened) {
    const [kx, ky] = centre(keep);
    if (bt.units.some((u) => !u.dead && u.side === "atk" && Math.hypot(u.x - kx, u.y - ky) < 6)) {
      bt.keepOpened = true;
      const n = 1 + keep.level;
      for (let i = 0; i < n; i++) spawn(bt, i % 2 ? "ranger" : "brute", kx + Math.cos(i) * 1.5, ky + Math.sin(i) * 1.5, "def");
      bt.log.push({ t: now, who: "defense", text: `Ally Keep released ${n} guards` });
    }
  }

  for (const u of bt.units) {
    if (u.dead) continue;
    const d = UNIT[u.kind];
    const buff = u.buffUntil > now ? u.buffMult : 1;
    const speed = d.speed * (buff > 1 && u.buffMult >= 1.8 ? 1.5 : 1);
    u.cooldown -= dt;

    // hero abilities used automatically (rival AI / predictions) when the hero drops below half health
    if (bt.autoAbility && u.hero && !u.abilityUsed && u.hp < u.maxHp * 0.5) useAbility(bt, u.kind);

    // --- defender guards: chase the nearest ground attacker
    if (u.side === "def") {
      const foe = nearestFoe(bt, u, "atk", 14, d.range < 1.5);
      if (!foe) continue;
      const dist = Math.hypot(foe.x - u.x, foe.y - u.y);
      if (dist <= Math.max(d.range, 0.8)) {
        if (u.cooldown <= 0) { u.cooldown = d.rate; foe.hp -= d.dps * d.rate; if (d.range > 1.5) bt.shots.push({ from: [u.x, u.y], to: [foe.x, foe.y], t: 0.25, dur: 0.25, kind: "guard" }); }
      } else {
        u.x += ((foe.x - u.x) / dist) * d.speed * dt;
        u.y += ((foe.y - u.y) / dist) * d.speed * dt;
      }
      continue;
    }

    // --- Mender: follow the nearest ground ally, heal everyone around
    if (d.heal) {
      let best: Unit | null = null, bd = Infinity;
      for (const o of bt.units) {
        if (o.dead || o.side !== "atk" || o.air || o === u) continue;
        const dd = Math.hypot(o.x - u.x, o.y - u.y) - (o.hp < o.maxHp ? 4 : 0);
        if (dd < bd) { bd = dd; best = o; }
      }
      for (const o of bt.units) if (!o.dead && o.side === "atk" && !o.air && Math.hypot(o.x - u.x, o.y - u.y) <= 2.5) o.hp = Math.min(o.maxHp, o.hp + d.heal * u.mult * dt);
      if (best) {
        const dist = Math.hypot(best.x - u.x, best.y - u.y);
        if (dist > 1.5) { u.x += ((best.x - u.x) / dist) * speed * dt; u.y += ((best.y - u.y) / dist) * speed * dt; }
      }
      continue;
    }

    // --- fight guards that come within reach (ground attackers, not the Ram or Breakers)
    if (!u.air && d.prefers !== "hall" && d.prefers !== "wall") {
      const g = u.foe !== null ? bt.units.find((o) => o.id === u.foe && !o.dead) ?? null : nearestFoe(bt, u, "def", Math.max(2.5, d.range + 0.5), false);
      if (g && Math.hypot(g.x - u.x, g.y - u.y) <= Math.max(2.5, d.range + 0.5)) {
        u.foe = g.id;
        const dist = Math.hypot(g.x - u.x, g.y - u.y);
        if (dist <= Math.max(d.range, 0.9)) {
          if (u.cooldown <= 0) { u.cooldown = d.rate; g.hp -= d.dps * d.rate * u.mult * buff; }
        } else { u.x += ((g.x - u.x) / dist) * speed * dt; u.y += ((g.y - u.y) / dist) * speed * dt; }
        continue;
      }
      u.foe = null;
    }

    // --- choose a building
    let tgt = u.target ? bt.targets.find((t) => t.id === u.target && !t.dead) ?? null : null;
    if (!tgt) {
      tgt = pickTarget(bt, u);
      u.target = tgt?.id ?? null;
      u.path = []; u.pathStamp = -1; u.wall = null;
    }
    if (!tgt) continue;

    // currently breaking a wall that blocks the path?
    const wallT = u.wall ? bt.targets.find((t) => t.id === u.wall && !t.dead) ?? null : null;
    if (u.wall && !wallT) { u.wall = null; u.pathStamp = -1; u.path = []; }

    const hitting = wallT ?? tgt;
    const reach = hitting === wallT ? Math.max(d.range, 0.8) : d.range;
    if (distToRect(u.x, u.y, hitting) <= reach + (hitting === tgt && !u.air ? 0.2 : 0)) {
      if (u.cooldown <= 0) {
        u.cooldown = d.rate;
        const dmg = d.dps * d.rate * u.mult * buff;
        if (d.suicide) {
          // Breaker: one blast that hits every wall around it hard, then it is gone
          for (const t of bt.targets) if (!t.dead && t.kind === "wall" && distToRect(u.x, u.y, t) <= (d.splash ?? 1.5)) damage(bt, t, dmg * (d.wallMult ?? 1), "attack");
          u.dead = true; u.hp = 0;
          bt.shots.push({ from: [u.x, u.y], to: [u.x, u.y], t: 0.4, dur: 0.4, kind: "blast" });
        } else strike(bt, u, hitting, dmg);
        if (d.range > 1.5) bt.shots.push({ from: [u.x, u.y], to: centre(hitting), t: 0.3, dur: 0.3, kind: u.air ? "air" : "troop" });
      }
      continue;
    }

    // --- move: air straight, ground along the A* path
    if (u.air) {
      const [cx, cy] = centre(tgt);
      const dx = cx - u.x, dy = cy - u.y, len = Math.hypot(dx, dy) || 1;
      u.x += (dx / len) * speed * dt; u.y += (dy / len) * speed * dt;
    } else {
      // plan a route when the target changes or the route ran out (walls falling only make routes cheaper, so a
      // live route stays valid); units that start on the same tile for the same target share one search
      if (u.pathStamp < 0 || (u.pathI >= u.path.length && now >= u.repathAt)) {
        const key = `${Math.floor(u.x)},${Math.floor(u.y)},${tgt.id},${u.kind},${u.mult}`;
        if (bt.pathCache.size > 400) bt.pathCache.clear();
        let p = bt.pathCache.get(key);
        if (!p) { p = findPath(bt, u, tgt, d.range); bt.pathCache.set(key, p); }
        u.path = p;
        u.pathI = 0; u.pathStamp = bt.wallVersion; u.repathAt = now + 0.6;
      }
      if (u.pathI < u.path.length) {
        const i = u.path[u.pathI];
        const nx = (i % GRID) + 0.5, ny = ((i / GRID) | 0) + 0.5;
        const wi = bt.wallAt[i];
        if (wi >= 0 && !leapAt(bt, i % GRID, (i / GRID) | 0) && distToRect(u.x, u.y, bt.targets[wi]) <= 1.2) {
          u.wall = bt.targets[wi].id; // blocked: break this wall
          continue;
        }
        const dx = nx - u.x, dy = ny - u.y, len = Math.hypot(dx, dy);
        if (len < 0.12) u.pathI++;
        else { const st = Math.min(len, speed * dt); u.x += (dx / len) * st; u.y += (dy / len) * st; }
      } else {
        // no path found (fully enclosed): walk straight and break whatever wall is in the way
        const [cx, cy] = centre(tgt);
        const dx = cx - u.x, dy = cy - u.y, len = Math.hypot(dx, dy) || 1;
        const nx = u.x + (dx / len) * speed * dt, ny = u.y + (dy / len) * speed * dt;
        const wi = bt.wallAt[T(Math.floor(nx), Math.floor(ny))];
        if (wi >= 0) u.wall = bt.targets[wi].id;
        else { u.x = nx; u.y = ny; }
      }
    }

    // --- traps under the unit
    for (const t of bt.traps) {
      if (t.dead || t.frozenUntil > now) continue;
      const air = t.kind === "skymine";
      if (air !== u.air) continue;
      if (Math.hypot(u.x - (t.x + 0.5), u.y - (t.y + 0.5)) > 0.9) continue;
      const td = DEF[t.kind];
      const dmg = dpsAt(td, t.level);
      t.revealed = true; t.dead = true;
      if (td.splash) {
        for (const o of bt.units) if (!o.dead && o.side === "atk" && !o.air && Math.hypot(o.x - u.x, o.y - u.y) <= td.splash) o.hp -= dmg;
      } else u.hp -= dmg;
      bt.shots.push({ from: [t.x + 0.5, t.y + 0.5], to: [u.x, u.y], t: SHOT_DUR[t.kind] ?? 0.4, dur: SHOT_DUR[t.kind] ?? 0.4, kind: t.kind });
      bt.log.push({ t: now, who: "defense", text: `${td.name} sprang on a ${d.name}` });
    }
  }

  // --- defences
  const artilleryAwake = bt.deployedHousing >= Math.min(30, bt.totalHousing * 0.5);
  for (const t of bt.defences) {
    const d = DEF[t.kind];
    if (t.dead) continue;
    const [cx, cy] = centre(t);
    if (!t.revealed) {
      if (bt.units.some((u) => !u.dead && u.side === "atk" && Math.hypot(u.x - cx, u.y - cy) <= (d.reveal ?? 6))) {
        t.revealed = true;
        bt.log.push({ t: now, who: "defense", text: `${d.name} revealed itself` });
      } else continue;
    }
    if (t.frozenUntil > now) continue;
    if (t.kind === "artillery" && !artilleryAwake) continue;
    t.cooldown -= dt;
    if (t.cooldown > 0) continue;
    let best: Unit | null = null, bd = Infinity;
    for (const u of bt.units) {
      if (u.dead || u.side !== "atk" || u.invisibleUntil > now) continue;
      if ((d.targets === "ground" && u.air) || (d.targets === "air" && !u.air)) continue;
      const dd = Math.hypot(u.x - cx, u.y - cy);
      if (dd <= d.range! + t.size / 2 && dd >= (d.minRange ?? 0) && dd < bd) { bd = dd; best = u; }
    }
    if (!best) { t.lockId = -1; t.lockTime = 0; continue; }
    const rate = d.rate ?? 1;
    t.cooldown = rate;
    let mult = 1;
    if (t.kind === "pylon") {
      if (t.lockId === best.id) t.lockTime += rate; else { t.lockId = best.id; t.lockTime = 0; }
      mult = t.lockTime > 3.5 ? 6 : t.lockTime > 1.5 ? 3 : 1;
    }
    const dmg = dpsAt(d, t.level) * rate * mult;
    if (d.splash) {
      for (const u of bt.units) {
        if (u.dead || u.side !== "atk") continue;
        if ((d.targets === "ground" && u.air) || (d.targets === "air" && !u.air)) continue;
        if (Math.hypot(u.x - best.x, u.y - best.y) <= d.splash) u.hp -= dmg;
      }
    } else best.hp -= dmg;
    const dur = SHOT_DUR[t.kind] ?? 0.25;
    bt.shots.push({ from: [cx, cy], to: [best.x, best.y], t: dur, dur, kind: t.kind });
  }

  // deaths; a broken Siege Ram releases the Brutes it carries
  for (const u of bt.units) {
    if (u.dead || u.hp > 0) continue;
    u.dead = true; u.hp = 0;
    if (u.carried) {
      for (let i = 0; i < u.carried; i++) spawn(bt, "brute", u.x + Math.cos(i) * 0.7, u.y + Math.sin(i) * 0.7, "atk");
      bt.log.push({ t: now, who: "attack", text: `Siege Ram broke open: ${u.carried} Brutes jump out` });
      u.carried = 0;
    }
  }
  // the Siege Ram opens on its own once the Command Hall falls
  if (bt.targets.find((t) => t.kind === "hall")?.dead) for (const u of bt.units) if (!u.dead && u.carried) u.hp = Math.min(u.hp, 0.0001);

  const anyAlive = bt.units.some((u) => !u.dead && u.side === "atk");
  const waiting = Object.values(bt.army.troops).some((n) => n > 0) || Object.keys(bt.army.heroes).length > 0 || Object.values(bt.army.siege).some((n) => n > 0);
  if (now >= BATTLE_SECS || destruction(bt) >= 100 || (!anyAlive && !waiting && bt.units.some((u) => u.side === "atk"))) {
    bt.over = true;
    bt.log.push({ t: now, who: "system", text: `Battle over: ${destruction(bt)}% destroyed, ${stars(bt)} star(s)` });
  }
}

/* ================================================================== layouts from the user's screenshots */

/** Build the opponent base for a transcribed layout. Buildings keep their tile; any that would fall outside the
 * buildable area or overlap is nudged to the nearest free spot (reported in `moved`). Walls fill the listed lines
 * except where a building stands. */
export function layoutBase(lay: Layout): { base: Base; moved: number } {
  let base = emptyBase("rival");
  base.gold = lay.loot.gold * 5; base.mana = lay.loot.mana * 5; base.dusk = lay.loot.dusk * 5;
  let moved = 0;
  const [ox, oy] = lay.offset;
  const order = [...lay.buildings].sort((a, b) => (a[0] === "hall" ? -1 : b[0] === "hall" ? 1 : 0));
  for (const [kind, bx, by] of order) {
    const d = DEF[kind];
    if (!d) continue;
    const level = kind === "hall" ? lay.hall : Math.min(d.maxLevel, lay.level);
    const x = Math.min(BUILD_MAX - d.size, Math.max(BUILD_MIN, bx + ox)), y = Math.min(BUILD_MAX - d.size, Math.max(BUILD_MIN, by + oy));
    let r = place(base, kind, x, y, 0, 0, { free: true, noLimit: true, level });
    if (!r.ok) {
      const spot = nearestFree(base, kind, x, y, 4);
      if (spot) { r = place(base, kind, spot[0], spot[1], 0, 0, { free: true, noLimit: true, level }); moved++; }
    }
    if (r.ok) base = r.base;
  }
  for (const [x0, y0, x1, y1] of lay.walls)
    for (let x = Math.min(x0, x1); x <= Math.max(x0, x1); x++)
      for (let y = Math.min(y0, y1); y <= Math.max(y0, y1); y++) {
        const r = place(base, "wall", x + ox, y + oy, 0, 0, { free: true, noLimit: true, level: Math.min(5, lay.level) });
        if (r.ok) base = r.base;
      }
  return { base, moved };
}

/* ================================================================== rival AI: builder */

export interface AiStep { agent: "scout" | "tactician" | "critic" | "reviewer" | "ledger"; text: string; kind?: string; x?: number; y?: number; level?: number }

const C = GRID / 2;
const SIDES = ["north", "east", "south", "west"] as const;
export type Side = (typeof SIDES)[number];
const sidePoint = (s: Side, i: number): [number, number] =>
  s === "north" ? [BUILD_MIN + i, BUILD_MIN] : s === "east" ? [BUILD_MAX, BUILD_MIN + i] : s === "south" ? [BUILD_MIN + i, BUILD_MAX] : [BUILD_MIN, BUILD_MIN + i];

/** Damage per second that the base's defences put on each side's approach, for ground or air attackers. */
export function sideCover(base: Base, kind: "ground" | "air" = "ground"): Record<Side, number> {
  const out = {} as Record<Side, number>;
  const span = BUILD_MAX - BUILD_MIN;
  for (const s of SIDES) {
    let total = 0;
    for (let i = 2; i < span; i += 4) {
      let [px, py] = sidePoint(s, i);
      px += (C - px) * 0.35; py += (C - py) * 0.35;
      for (const b of base.buildings) {
        const d = DEF[b.kind];
        if (d.cat !== "defense" || (d.targets !== "both" && d.targets !== kind)) continue;
        const [cx, cy] = [b.x + d.size / 2, b.y + d.size / 2];
        if (Math.hypot(px - cx, py - cy) <= d.range! + d.size / 2) total += Math.round(dpsAt(d, b.level));
      }
    }
    out[s] = total;
  }
  return out;
}

function nearestFree(base: Base, kind: string, tx: number, ty: number, maxDist = Infinity): [number, number] | null {
  let best: [number, number] | null = null, bd = Infinity;
  for (let y = BUILD_MIN; y < BUILD_MAX; y++)
    for (let x = BUILD_MIN; x < BUILD_MAX; x++) {
      const d = Math.hypot(x - tx, y - ty);
      if (d >= bd || d > maxDist) continue;
      if (!canPlace(base, kind, x, y).ok) continue;
      bd = d; best = [x, y];
    }
  return best;
}

export interface BuildPlanOpts { hall?: number; style?: "balanced" | "anti-air" | "anti-ground" }

/**
 * The rival's builder. Returns every step (agent + reason, and for build steps the building, tile and level) and
 * the finished base. Deterministic for the same options. The store applies the steps one by one so the player
 * watches the base go up.
 */
export function planBase(o: BuildPlanOpts = {}): { steps: AiStep[]; base: Base } {
  const hall = o.hall ?? 4;
  const style = o.style ?? "balanced";
  let base = emptyBase("rival");
  base.gold = base.mana = 1e9; base.dusk = 1e7;
  const steps: AiStep[] = [];
  const lvl = (k: string) => (k === "hall" ? hall : Math.min(DEF[k].maxLevel, hall));
  const left = (k: string) => limitAt(DEF[k], hall) - count(base, k);
  const put = (kind: string, tx: number, ty: number, agent: AiStep["agent"], why: string) => {
    if (kind !== "hall" && (DEF[kind].hall > hall || left(kind) <= 0)) return false;
    const spot = nearestFree(base, kind, tx, ty);
    if (!spot) return false;
    const r = place(base, kind, spot[0], spot[1], 0, 0, { free: true, noLimit: true, level: lvl(kind) });
    if (!r.ok) return false;
    base = r.base;
    steps.push({ agent, text: why.replace("@", `(${spot[0]},${spot[1]})`), kind, x: spot[0], y: spot[1], level: lvl(kind) });
    return true;
  };
  steps.push({ agent: "scout", text: `Analysing space: ${BUILD_MAX - BUILD_MIN}×${BUILD_MAX - BUILD_MIN} buildable tiles, deployment ring on all four sides. Plan: Hall ${hall}, ${style} layout.` });
  put("hall", C - 2, C - 2, "tactician", "Command Hall in the exact centre @: the farthest point from every deployment edge.");
  put("keep", C - 1, C + 3, "tactician", "Ally Keep next to the hall @: its guards come out right where attackers converge.");
  put("vault", C - 6, C - 1, "tactician", "Gold Vault beside the hall @: storage soaks up attacker time near the core.");
  put("tank", C + 3, C - 1, "tactician", "Mana Tank on the other side @, so no single side holds all the loot.");
  put("duskvault", C - 1, C - 6, "tactician", "Dusk Vault deep inside @: the rarest loot gets the most protection.");
  put("artillery", C - 2, C + 7, "tactician", "Storm Artillery near the core @: its 16-tile reach covers every side.");
  put("pylon", C + 3, C + 3, "tactician", "Arc Pylon by the hall @: its ramping beam melts heroes and tanks that reach the core.");
  put("pylon", C - 5, C - 5, "tactician", "Second Arc Pylon on the opposite corner @.");
  put("mortar", C - 1, C - 9, "tactician", "Mortar inside @: splash on ground crowds; the hall covers its blind spot.");
  put("ballista", C + 6, C + 5, "tactician", "Ballista @: 13-tile reach on ground and air.");
  // anti-air core: Sky Lances spread so one Wyrm cannot take two
  const lances: [number, number][] = [[C - 8, C - 8], [C + 6, C - 8], [C - 8, C + 6], [C + 6, C + 6]];
  const nLance = style === "anti-ground" ? 1 : style === "anti-air" ? 4 : 2;
  lances.slice(0, nLance).forEach(([x, y], i) => put("lance", x, y, "tactician", `Sky Lance ${i + 1} @: air cover, spread apart so flyers cannot stack on them.`));
  // ground / air coverage loop: always reinforce the weakest side
  const ring: Record<Side, [number, number]> = { north: [C - 1, C - 13], east: [C + 11, C - 1], south: [C - 1, C + 11], west: [C - 13, C - 1] };
  const kinds = style === "anti-air" ? ["bow", "spire", "coil", "bow", "cannon", "coil", "spire", "bow"] : ["cannon", "bow", "spire", "cannon", "coil", "bow", "mortar", "cannon", "coil", "bow"];
  let k = 0;
  for (let n = 0; n < 12 && k < kinds.length * 2; n++) {
    const which = style === "anti-air" || n % 3 === 2 ? "air" : "ground";
    const cover = sideCover(base, which);
    const weakest = (Object.entries(cover) as [Side, number][]).sort((a, b) => a[1] - b[1])[0];
    steps.push({ agent: "critic", text: `Coverage check (${which}): ${Object.entries(cover).map(([s, v]) => `${s} ${v}`).join(", ")} dps. Weakest: ${weakest[0]}.` });
    let placed = false;
    for (let tries = 0; tries < kinds.length && !placed; tries++, k++) {
      const kind = kinds[k % kinds.length];
      const [tx, ty] = ring[weakest[0]];
      const j = (n % 3) * 4 - 4;
      placed = put(kind, tx + (weakest[0] === "north" || weakest[0] === "south" ? j : 0), ty + (weakest[0] === "east" || weakest[0] === "west" ? j : 0),
        "tactician", `${DEF[kind].name} on the ${weakest[0]} side @ to close the ${which} gap.`);
    }
    if (!placed) break;
  }
  // walls: inner core box and an outer ring, joined by spokes that make compartments
  let minX = GRID, minY = GRID, maxX = 0, maxY = 0;
  for (const b of base.buildings) {
    const s = DEF[b.kind].size;
    minX = Math.min(minX, b.x); minY = Math.min(minY, b.y); maxX = Math.max(maxX, b.x + s); maxY = Math.max(maxY, b.y + s);
  }
  minX = Math.max(BUILD_MIN, minX - 1); minY = Math.max(BUILD_MIN, minY - 1); maxX = Math.min(BUILD_MAX - 1, maxX); maxY = Math.min(BUILD_MAX - 1, maxY);
  const wallsLeft = () => limitAt(DEF.wall, hall) - count(base, "wall");
  const wall = (x: number, y: number) => {
    if (wallsLeft() <= 0) return;
    const r = place(base, "wall", x, y, 0, 0, { free: true, noLimit: true, level: lvl("wall") });
    if (r.ok) { base = r.base; steps.push({ agent: "tactician", text: "", kind: "wall", x, y, level: lvl("wall") }); }
  };
  const rect = (x0: number, y0: number, x1: number, y1: number) => {
    for (let x = x0; x <= x1; x++) { wall(x, y0); wall(x, y1); }
    for (let y = y0 + 1; y < y1; y++) { wall(x0, y); wall(x1, y); }
  };
  steps.push({ agent: "tactician", text: `Core walls round the hall, then the outer ring (${minX},${minY})–(${maxX},${maxY}) with spokes: attackers must break several compartments.` });
  rect(C - 4, C - 4, C + 5, C + 8);
  rect(minX, minY, maxX, maxY);
  for (const [x0, y0, x1, y1] of [[C, minY, C, C - 5], [C, C + 9, C, maxY], [minX, C, C - 5, C], [C + 6, C, maxX, C]])
    for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) wall(x, y);
  // traps where the critic expects the attack
  const gw = (Object.entries(sideCover(base, "ground")) as [Side, number][]).sort((a, b) => a[1] - b[1])[0][0];
  const aw = (Object.entries(sideCover(base, "air")) as [Side, number][]).sort((a, b) => a[1] - b[1])[0][0];
  const outside: Record<Side, [number, number]> = { north: [C, minY - 2], east: [maxX + 2, C], south: [C, maxY + 2], west: [minX - 2, C] };
  const inside: Record<Side, [number, number]> = { north: [C, minY + 3], east: [maxX - 3, C], south: [C, maxY - 3], west: [minX + 3, C] };
  for (let i = 0; i < 4; i++) put("trap", outside[gw][0] + i * 2 - 3, outside[gw][1], "critic", `Spike Trap @ on the ${gw} approach: weakest ground side gets hidden damage.`);
  for (let i = 0; i < 2; i++) put("barrel", inside[gw][0] + i * 3 - 1, inside[gw][1], "critic", `Blast Barrel @ just inside the ${gw} wall, where troops bunch up breaking it.`);
  for (let i = 0; i < 3; i++) put("skymine", inside[aw][0] + i * 3 - 3, inside[aw][1] + 1, "critic", `Sky Mine @ on the ${aw} air lane.`);
  // economy and army outside the walls
  const outer: [string, number, number][] = [
    ["mine", 4, 4], ["well", 43, 43], ["mine", 43, 4], ["well", 4, 43], ["drill", 22, 3], ["mine", 3, 22], ["well", 44, 22], ["drill", 22, 44],
    ["camp", 8, 3], ["camp", 38, 3], ["camp", 3, 38], ["barracks", 38, 44], ["forge", 12, 44], ["lab", 44, 12], ["altar", 3, 12], ["altar2", 44, 32], ["yard", 32, 44],
    ["hut", 16, 3], ["hut", 30, 3], ["hut", 3, 30], ["hut", 44, 16],
  ];
  for (const [kind, x, y] of outer) put(kind, x, y, "tactician", `${DEF[kind].name} outside the walls @: cheap to lose, buys time while attackers stop to break it.`);
  const g = sideCover(base, "ground"), a = sideCover(base, "air");
  steps.push({ agent: "reviewer", text: `Final cover: ground ${Object.entries(g).map(([s, v]) => `${s} ${v}`).join(", ")}; air ${Object.entries(a).map(([s, v]) => `${s} ${v}`).join(", ")} dps; ${base.buildings.length} structures, all within Hall ${hall} limits.` });
  steps.push({ agent: "ledger", text: "Base sealed." });
  base.gold = 6000 * hall; base.mana = 6000 * hall; base.dusk = hall >= 3 ? 300 * hall : 0;
  return { steps, base };
}

/* ================================================================== rival AI: attacker */

export interface PlanStep extends AiStep { at: number; troop?: string; spell?: string; ability?: string; px?: number; py?: number }
export interface AttackPlan { steps: PlanStep[]; army: Army; side: Side; style: "ground" | "air"; predicted: { stars: number; pct: number } }

/** An army that fills `housing` with what `limits` unlocks, ground- or air-focused (the army optimiser). */
export function composeArmy(limits: ReturnType<typeof armyLimits>, style: "ground" | "air"): Army {
  const army = emptyArmy();
  let left = limits.housing;
  const add = (k: string, n: number) => {
    if (!limits.troops.includes(k)) return;
    const h = TROOP[k].housing;
    const m = Math.min(n, Math.floor(left / h));
    if (m > 0) { army.troops[k] = (army.troops[k] ?? 0) + m; left -= m * h; }
  };
  if (style === "air") { add("mender", 1); add("wyrm", Math.ceil(limits.housing / 50)); add("glider", 6); add("ranger", 999); }
  else { add("titan", Math.max(2, Math.floor(limits.housing / 30))); add("mender", 1); add("breaker", 4); add("ranger", Math.floor(left / 3)); add("brute", 999); }
  let space = limits.spellSpace;
  const spell = (k: string) => { if (limits.spells.includes(k) && SPELL[k].housing <= space) { army.spells[k] = (army.spells[k] ?? 0) + 1; space -= SPELL[k].housing; } };
  for (const k of style === "air" ? ["frost", "surge", "bolt", "mend", "bolt"] : ["leap", "surge", "mend", "frost", "bolt"]) spell(k);
  army.heroes = { ...limits.heroes };
  for (const s of limits.siege) if (style === "ground") army.siege[s] = 1;
  return army;
}

export function schedule(defender: Base, army: Army, side: Side): PlanStep[] {
  const steps: PlanStep[] = [];
  const edge = (i: number): [number, number] => {
    const o = C - 6 + (i % 7) * 2;
    return side === "north" ? [o, 0.8] : side === "south" ? [o, GRID - 0.8] : side === "west" ? [0.8, o] : [GRID - 0.8, o];
  };
  const inward = (dist: number): [number, number] =>
    side === "north" ? [C, BUILD_MIN + dist] : side === "south" ? [C, BUILD_MAX - dist] : side === "west" ? [BUILD_MIN + dist, C] : [BUILD_MAX - dist, C];
  let t = 0.5, i = 0;
  const order = ["titan", "glider", "wyrm", "breaker", "brute", "ranger", "raider", "mender"];
  for (const k of order) {
    const n = army.troops[k] ?? 0;
    for (let j = 0; j < n; j++) {
      const [px, py] = edge(i++);
      steps.push({ at: t, agent: j === 0 ? "tactician" : "ledger", text: j === 0 ? `${n} × ${TROOP[k].name} from the ${side}` : "", troop: k, px, py });
      t += k === "brute" || k === "ranger" ? 0.15 : 0.4;
    }
    if (n) t += k === "titan" || k === "glider" || k === "wyrm" ? 2.5 : 0.6;
  }
  for (const s of Object.keys(army.siege)) { const [px, py] = edge(3); steps.push({ at: 2, agent: "tactician", text: "Siege Ram straight at the Command Hall", troop: s, px, py }); }
  for (const h of Object.keys(army.heroes)) { const [px, py] = edge(i++); steps.push({ at: t, agent: "tactician", text: `${UNIT[h].name} follows the main army`, troop: h, px, py }); t += 0.5; }
  // spells: Leap on the first wall line, Frost on the strongest defence on the way in, Surge / Bolt at the core
  const strongest = defender.buildings.filter((b) => DEF[b.kind].cat === "defense")
    .sort((a, b) => dpsAt(DEF[b.kind], b.level) - dpsAt(DEF[a.kind], a.level))
    .map((b) => [b.x + DEF[b.kind].size / 2, b.y + DEF[b.kind].size / 2] as [number, number])
    .sort((a, b) => Math.hypot(a[0] - inward(0)[0], a[1] - inward(0)[1]) - Math.hypot(b[0] - inward(0)[0], b[1] - inward(0)[1]))[0] ?? [C, C];
  const spellAt: Record<string, [number, number, number]> = {
    leap: [...inward(5), 6], frost: [...strongest, 14], mend: [...inward(8), 16], surge: [C, C, 24], bolt: [...strongest, 10],
  };
  for (const [k, n] of Object.entries(army.spells)) for (let j = 0; j < n; j++) {
    const [x, y, at] = spellAt[k];
    steps.push({ at: at + j * 6, agent: "tactician", text: `${SPELL[k].name} at (${Math.round(x)},${Math.round(y)})`, spell: k, px: x, py: y });
  }
  return steps.sort((a, b) => a.at - b.at);
}

/** Run a plan to the end with the battle engine (dt 0.1 s). Used for the Critic's predictions. */
export function simulatePlan(defender: Base, army: Army, steps: PlanStep[], research: Record<string, number> = {}): Battle {
  const bt = startBattle(defender, army, "rival", { research, autoAbility: true });
  let k = 0;
  for (let n = 0; n < BATTLE_SECS * 10 + 5 && !bt.over; n++) {
    while (k < steps.length && steps[k].at <= bt.time) applyStep(bt, steps[k++]);
    stepBattle(bt, 0.1);
  }
  return bt;
}

export function applyStep(bt: Battle, s: PlanStep) {
  if (s.troop) deploy(bt, s.troop, s.px!, s.py!);
  if (s.spell) castSpell(bt, s.spell, s.px!, s.py!);
  if (s.ability) useAbility(bt, s.ability);
}

/**
 * The game's rival attacker; five of the seven war room roles speak in it:
 *   Scout      reads the base: ground and air cover per side, where the hall is
 *   Tactician  builds a ground and an air army (army optimiser) and picks each one's weakest side
 *   Critic     SIMULATES both candidate plans with the battle engine and reports the predicted result
 *   Reviewer   verifies the chosen army fits the army and spell space (no invalid recommendation)
 *   Ledger     records the prediction; the store compares it with the real result after the battle
 */
export function planAttack(defender: Base, limits: ReturnType<typeof armyLimits>, research: Record<string, number> = {}): AttackPlan {
  const g = sideCover(defender, "ground"), a = sideCover(defender, "air");
  const fmt = (c: Record<string, number>) => Object.entries(c).map(([s, v]) => `${s} ${v}`).join(", ");
  const head: PlanStep[] = [
    { at: 0, agent: "scout", text: `Scouting: ground cover ${fmt(g)} dps; air cover ${fmt(a)} dps. ${defender.buildings.filter((b) => DEF[b.kind].cat === "defense").length} defences, ${defender.buildings.filter((b) => b.kind === "wall").length} walls.` },
  ];
  const cands = (["ground", "air"] as const).map((style) => {
    const cover = style === "ground" ? g : a;
    const side = (Object.entries(cover) as [Side, number][]).sort((x, y) => x[1] - y[1])[0][0];
    const army = composeArmy(limits, style);
    const steps = schedule(defender, army, side);
    const bt = simulatePlan(defender, army, steps, research);
    return { style, side, army, steps, stars: stars(bt), pct: destruction(bt) };
  }).filter((c) => armyHousing(c.army) > 0);
  cands.sort((x, y) => y.stars - x.stars || y.pct - x.pct);
  const best = cands[0];
  const desc = (c: typeof best) => `${c.style} army from the ${c.side} → predicted ${c.stars}★ ${c.pct}%`;
  head.push({ at: 0.2, agent: "tactician", text: `Candidates: ${cands.map((c) => `${c.style} (${Object.entries(c.army.troops).map(([k, n]) => `${n} ${TROOP[k].name}`).join(", ")})`).join(" vs ")}.` });
  head.push({ at: 0.3, agent: "critic", text: `Simulated both with the battle engine: ${cands.map(desc).join("; ")}.` });
  const hs = armyHousing(best.army), ss = armySpellSpace(best.army);
  head.push({ at: 0.4, agent: "reviewer", text: `Verified: ${hs}/${limits.housing} army space, ${ss}/${limits.spellSpace} spell space${Object.keys(best.army.heroes).length ? `, heroes ${Object.keys(best.army.heroes).map((h) => UNIT[h].name).join(" + ")}` : ""}. Going ${best.style} from the ${best.side}.` });
  head.push({ at: 0.5, agent: "ledger", text: `Prediction recorded: ${best.stars}★ ${best.pct}%.` });
  return { steps: [...head, ...best.steps], army: best.army, side: best.side, style: best.style, predicted: { stars: best.stars, pct: best.pct } };
}

export { MAX_HALL, hpAt };
