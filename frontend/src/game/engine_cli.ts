/*
 * frontend/src/game/engine_cli.ts - the Proofstrike game engine (sim.ts + catalog.ts) as a JSON command line, so the
 * backend runs EXACTLY the same rules and battle engine as the browser game (no second implementation to drift).
 * Bundled to sim/engine.mjs by scripts/build_engine.mjs; called by sim/engine.py (one JSON request on stdin, one JSON
 * answer on stdout). Every answer says what it is: results come from the Proofstrike game model (original stats),
 * not from the real game's numbers.
 *
 * Ops: starter, plan_base, limits, cover, candidates, simulate, apply, check_place, explain_place, from_facts.
 */
import { BUILD_MAX, BUILD_MIN, BUILDINGS, DEF, GRID, MAX_HALL } from "./catalog";
import {
  type Army, type Base, type PlanStep, type Side, armyHousing, armyLimits, armySpellSpace, canPlace, composeArmy, destruction,
  hallLevel, move, place, planBase, remove, schedule, sideCover, simulatePlan, stars, starterBase, upgrade,
} from "./sim";

export const MODEL_NOTE = "Proofstrike game model (original rules and stats); an approximation, not the real game's numbers.";
const SIDES: Side[] = ["north", "east", "south", "west"];
type Limits = ReturnType<typeof armyLimits>;

/** Reference attacker used to judge a base: the strongest army a base of the same hall level can field. */
function referenceLimits(hall: number): Limits {
  return armyLimits(planBase({ hall: Math.max(1, Math.min(MAX_HALL, hall)) }).base);
}

export function candidates(defender: Base, limits: Limits, research: Record<string, number> = {}) {
  const out = [];
  for (const style of ["ground", "air"] as const) {
    const army = composeArmy(limits, style);
    if (armyHousing(army) === 0) continue;
    for (const side of SIDES) {
      const steps = schedule(defender, army, side);
      const bt = simulatePlan(defender, army, steps, research);
      out.push({ style, side, army, steps, stars: stars(bt), pct: destruction(bt), housing: armyHousing(army), spell_space: armySpellSpace(army),
        time_s: Math.round(bt.time * 10) / 10 });
    }
  }
  return out.sort((a, b) => b.stars - a.stars || b.pct - a.pct);
}

/** Strategy generation inputs WITHOUT simulating (backend stage 5): every style x side with its army, schedule and the
 * defence cover it faces. The backend's estimator predicts from these; stage 8 then simulates the chosen one. */
export function candidateFeatures(defender: Base, limits: Limits) {
  const g = sideCover(defender, "ground"), a = sideCover(defender, "air");
  const defences = defender.buildings.filter((b) => DEF[b.kind].cat === "defense").length;
  const hallPresent = defender.buildings.some((b) => b.kind === "hall");
  const out = [];
  for (const style of ["ground", "air"] as const) {
    const army = composeArmy(limits, style);
    if (armyHousing(army) === 0) continue;
    const cover = style === "ground" ? g : a;
    const mean = Object.values(cover).reduce((s, v) => s + v, 0) / 4;
    for (const side of SIDES)
      out.push({ style, side, army, steps: schedule(defender, army, side), housing: armyHousing(army), spell_space: armySpellSpace(army),
        side_cover: cover[side], mean_cover: Math.round(mean * 10) / 10, defences, hall_present: hallPresent });
  }
  return out;
}

/** How hard the base is to attack: the best of the 8 reference attacks (lower = stronger base). */
function attackScore(base: Base) {
  const c = candidates(base, referenceLimits(hallLevel(base)));
  const best = c[0];
  return { best: best ? { style: best.style, side: best.side, stars: best.stars, pct: best.pct } : null,
    spread: c.map((x) => ({ style: x.style, side: x.side, stars: x.stars, pct: x.pct })) };
}

function minCover(base: Base) {
  const g = sideCover(base, "ground"), a = sideCover(base, "air");
  return { ground: g, air: a, weakest_ground: Math.min(...Object.values(g)), weakest_air: Math.min(...Object.values(a)) };
}

/** Detected real-game classes -> the game kind with the same 3D asset (catalog.ts `asset`). */
export function kindForClass(cls: string): string | null {
  const own: Record<string, string> = { town_hall: "hall" };
  if (own[cls]) return own[cls];
  return BUILDINGS.find((b) => b.asset === cls && b.kind !== "hall")?.kind ?? null;
}

export function fromFacts(facts: { id: string; cls: string; tile: [number, number] | null; conf?: number }[], th: number) {
  const hall = Math.max(1, Math.min(MAX_HALL, th - 12));          // TH 13 -> 1 ... TH 17 -> 5 (labelled mapping)
  const base: Base = { owner: "rival", buildings: [], gold: 0, mana: 0, dusk: 0, nextId: 1 };
  const off = Math.floor((GRID - 44) / 2);                         // the 44-tile real grid, centred in the 50-tile game grid
  const mapped: { fact: string; kind: string }[] = [];
  const skipped: { fact: string; cls: string; reason: string }[] = [];
  for (const f of facts) {
    const kind = kindForClass(f.cls);
    if (!kind) { skipped.push({ fact: f.id, cls: f.cls, reason: "no game building for this class" }); continue; }
    if (!f.tile) { skipped.push({ fact: f.id, cls: f.cls, reason: "not placed on the grid" }); continue; }
    const x = f.tile[0] + off, y = f.tile[1] + off;
    if (!canPlace(base, kind, x, y).ok) { skipped.push({ fact: f.id, cls: f.cls, reason: "overlaps another building or the edge" }); continue; }
    const d = DEF[kind];
    base.buildings.push({ id: `R${base.nextId++}`, kind, x, y, rot: 0, level: Math.min(d.maxLevel, hall), readyAt: 0, buildStart: 0 });
    mapped.push({ fact: f.id, kind });
  }
  if (!base.buildings.some((b) => b.kind === "hall"))
    skipped.push({ fact: "-", cls: "town_hall", reason: "no Town Hall placed; stars from the hall cannot be earned" });
  return { base, hall, mapped, skipped, note: `${MODEL_NOTE} Classes mapped by shared 3D asset; levels set to the mapped hall level.` };
}

/** Is this placement valid, is it good, what would be better? Every number comes from simulations below. */
export function explainPlace(base: Base, kind: string, x: number, y: number, now: number, alternatives = 3) {
  const d = DEF[kind];
  if (!d) return { valid: false, reason: "unknown building" };
  const valid = place(base, kind, x, y, 0, now, { free: true });
  if (!valid.ok) return { valid: false, reason: valid.reason };
  const before = { cover: minCover(base), attack: attackScore(base) };
  const afterBase = valid.base;
  const after = { cover: minCover(afterBase), attack: attackScore(afterBase) };
  // alternatives: every valid tile on a 2-tile lattice, ranked by the weakest-side cover it gives, best few simulated
  const opts: { x: number; y: number; score: number }[] = [];
  for (let ty = BUILD_MIN; ty < BUILD_MAX; ty += 2) for (let tx = BUILD_MIN; tx < BUILD_MAX; tx += 2) {
    if ((tx === x && ty === y) || !canPlace(base, kind, tx, ty).ok) continue;
    const r = place(base, kind, tx, ty, 0, now, { free: true });
    if (!r.ok) continue;
    const c = minCover(r.base);
    opts.push({ x: tx, y: ty, score: d.targets === "air" ? c.weakest_air : d.targets === "ground" ? c.weakest_ground : c.weakest_ground + c.weakest_air });
  }
  opts.sort((a, b) => b.score - a.score);
  const alts = opts.slice(0, alternatives).map((o) => {
    const r = place(base, kind, o.x, o.y, 0, now, { free: true });
    return { x: o.x, y: o.y, cover: r.ok ? minCover(r.base) : null, attack: r.ok ? attackScore(r.base).best : null };
  });
  const cost = { ...d.cost, have: Math.floor((base as unknown as Record<string, number>)[d.cost.res] ?? 0) };
  return { valid: true, kind, name: d.name, x, y, cost: { ...cost, affordable: cost.have >= cost.amount }, before, after, alternatives: alts, note: MODEL_NOTE };
}

export function handle(req: any): any {
  switch (req.op) {
    case "starter": return { base: starterBase() };
    case "plan_base": return { ...planBase({ hall: req.hall, style: req.style }), note: MODEL_NOTE };
    case "limits": return { limits: armyLimits(req.base, req.now ?? Infinity) };
    case "cover": return minCover(req.base);
    case "candidates": {
      const limits: Limits = req.limits ?? (req.attacker ? armyLimits(req.attacker) : referenceLimits(hallLevel(req.defender)));
      return { limits, candidates: candidates(req.defender, limits, req.research ?? {}), note: MODEL_NOTE };
    }
    case "candidate_features": {
      const limits: Limits = req.limits ?? referenceLimits(req.hall ?? hallLevel(req.defender));
      return { limits, candidates: candidateFeatures(req.defender, limits), note: MODEL_NOTE };
    }
    case "simulate": {
      const bt = simulatePlan(req.defender, req.army as Army, req.steps as PlanStep[], req.research ?? {});
      return { stars: stars(bt), pct: destruction(bt), time_s: Math.round(bt.time * 10) / 10, log: bt.log.slice(-12), note: MODEL_NOTE };
    }
    case "apply": {
      const a = req.action, now = req.now ?? 0;
      const r = a.type === "place" ? place(req.base, a.kind, a.x, a.y, a.rot ?? 0, now)
        : a.type === "move" ? move(req.base, a.id, a.x, a.y, a.rot ?? 0)
        : a.type === "upgrade" ? upgrade(req.base, a.id, now)
        : a.type === "remove" ? remove(req.base, a.id)
        : { ok: false as const, reason: `unknown action ${a.type}` };
      return r;
    }
    case "check_place": return canPlace(req.base, req.kind, req.x, req.y);
    case "explain_place": return explainPlace(req.base, req.kind, req.x, req.y, req.now ?? 0, req.alternatives ?? 3);
    case "from_facts": return fromFacts(req.facts, req.th ?? 13);
    case "catalog": return { buildings: BUILDINGS.map((b) => ({ kind: b.kind, name: b.name, size: b.size, cat: b.cat, targets: b.targets ?? null, range: b.range ?? null, asset: b.asset })), grid: GRID, build: [BUILD_MIN, BUILD_MAX] };
    default: throw new Error(`unknown op ${req.op}`);
  }
}

// CLI: node sim/engine.mjs  <  {"op": ...}            one request, one answer, exit
//      node sim/engine.mjs --serve                    long-lived: one JSON request per line in, one JSON answer per line out
declare const process: any;
export const answer = (raw: string) => {
  try { return JSON.stringify({ ok: true, result: handle(JSON.parse(raw)) }); }
  catch (e) { return JSON.stringify({ ok: false, error: String((e as Error).message ?? e) }); }
};
/** Wire the engine to a process's stdin/stdout: one request per run, or one per line with --serve. */
export function serveStdio(proc: { argv: string[]; stdin: { setEncoding(e: string): void; on(ev: string, f: (c?: any) => void): void }; stdout: { write(s: string): void } }) {
  let raw = "";
  const serve = proc.argv.includes("--serve");
  proc.stdin.setEncoding("utf8");
  proc.stdin.on("data", (c: string) => {
    raw += c;
    if (!serve) return;
    let nl: number;
    while ((nl = raw.indexOf("\n")) >= 0) {
      const line = raw.slice(0, nl);
      raw = raw.slice(nl + 1);
      if (line.trim()) proc.stdout.write(answer(line) + "\n");
    }
  });
  proc.stdin.on("end", () => { if (!serve) proc.stdout.write(answer(raw)); });
}
if (typeof process !== "undefined" && process.argv?.[1]?.endsWith("engine.mjs")) serveStdio(process);
