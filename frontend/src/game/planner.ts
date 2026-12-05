/*
 * frontend/src/game/planner.ts - the rival AI and layouts: layoutBase (transcribed maps), sideCover, planBase (builder)
 * and the attack planner (composeArmy, schedule, simulatePlan, planAttack).
 * Part of the game engine split out of sim.ts (which re-exports everything, so imports of ./sim keep working).
 */
import {
  BATTLE_SECS, BUILD_MAX, BUILD_MIN, DEF, GRID, MAX_HALL, SPELL, TROOP, UNIT, dpsAt, hpAt, limitAt,
} from "./catalog";
import type { Layout } from "./layouts";
import { Base, emptyBase, count, canPlace, place, Army, emptyArmy, armyHousing, armySpellSpace, armyLimits } from "./base";
import { Battle, startBattle, deploy, castSpell, useAbility, destruction, stars, stepBattle } from "./battle";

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
