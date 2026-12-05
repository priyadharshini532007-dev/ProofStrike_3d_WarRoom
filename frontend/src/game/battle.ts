/*
 * frontend/src/game/battle.ts - the battle engine: deployment, pathing round buildings and through walls, targeting,
 * splash, traps, spells, heroes and their abilities, destruction % and stars.
 * Part of the game engine split out of sim.ts (which re-exports everything, so imports of ./sim keep working).
 */
import {
  BATTLE_SECS, BUILD_MAX, BUILD_MIN, DEF, GRID, HEROES, SPELL, UNIT, capAt, dpsAt, hpAt, researchMult, type Res,
} from "./catalog";
import { Base, isReady, Army, armyHousing } from "./base";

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
