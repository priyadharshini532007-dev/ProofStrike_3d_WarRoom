/*
 * frontend/src/game/store.ts - game state (Zustand). Holds the player's base, army, research and trophies, the chosen
 * opponent (one of the two maps from the user's screenshots, or the rival AI's own base), the mode, what is being
 * placed or selected, the running battle and the AI's queued steps. `tick(dt)` is called every frame by the 3D scene:
 * it advances the economy, applies the rival builder's next step, and runs the battle and the AI attacker's plan.
 * The player's progress is saved in localStorage.
 */
import { create } from "zustand";
import { DEF, SPELL, TROOP, UNIT, capAt, type Res } from "./catalog";
import { LAYOUTS } from "./layouts";
import {
  applyStep, armyHousing, armyLimits, armySpellSpace, castSpell, deploy, destruction, emptyArmy, layoutBase, move, place, planAttack,
  planBase, produce, remove, starterBase, startBattle, stars, stepBattle, upgrade, useAbility,
  type AiStep, type Army, type AttackPlan, type Base, type Battle,
} from "./sim";

const SAVE_KEY = "proofstrike-game-v2";

interface Save { player: Base; army: Army; research: Record<string, number>; trophies: number }

function load(): Save {
  try {
    const raw = localStorage.getItem(SAVE_KEY);
    if (raw) {
      const s = JSON.parse(raw) as Save;
      // construction timers are relative to a session clock: finish anything that was in progress
      s.player.buildings = s.player.buildings.map((x) => ({ ...x, readyAt: 0, buildStart: 0 }));
      s.player.dusk ??= 0;
      return { player: s.player, army: { ...emptyArmy(), ...s.army }, research: s.research ?? {}, trophies: s.trophies ?? 0 };
    }
    // older save from the 40x40 grid: keep every building whose kind still exists, recentred on the 50x50 grid
    const old = localStorage.getItem("proofstrike-game-base-v1");
    if (old) {
      const o = JSON.parse(old) as Base;
      const fresh = starterBase();
      let base: Base = { ...fresh, gold: o.gold ?? 3000, mana: o.mana ?? 3000, buildings: [] };
      const seen = new Set<string>();
      for (const b of o.buildings ?? []) {
        if (!DEF[b.kind] || (seen.has("hall") && b.kind === "hall")) continue;
        const r = place(base, b.kind, b.x + 5, b.y + 5, b.rot ?? 0, 0, { free: true, noLimit: true, level: Math.min(b.level ?? 1, DEF[b.kind].maxLevel) });
        if (r.ok) { base = r.base; seen.add(b.kind); }
      }
      for (const b of fresh.buildings) if (!seen.has(b.kind)) { const r = place(base, b.kind, b.x, b.y, 0, 0, { free: true, noLimit: true }); if (r.ok) base = r.base; }
      if (base.buildings.some((b) => b.kind === "hall"))
        return { player: { ...base, owner: "player" }, army: { ...emptyArmy(), troops: { brute: 6, ranger: 4 } }, research: {}, trophies: 0 };
    }
  } catch { /* corrupt save: start fresh */ }
  return { player: starterBase(), army: { ...emptyArmy(), troops: { brute: 6, ranger: 4 } }, research: {}, trophies: 0 };
}

export type Mode = "select" | "build" | "attack";
export interface LogLine { t: number; agent: string; text: string }
export interface Opponent { id: string; name: string; source: string; hall: number; loot: Record<Res, number> }
export interface BattleResult { attacker: "player" | "rival"; stars: number; pct: number; loot: Record<Res, number>; trophies: number; predicted?: { stars: number; pct: number } }

interface GameState {
  mode: Mode;
  viewing: "player" | "rival";
  now: number;
  player: Base;
  army: Army;
  research: Record<string, number>;
  trophies: number;
  rival: Base | null;
  opponent: Opponent | null;
  rivalQueue: AiStep[];
  rivalTimer: number;
  aiLog: LogLine[];
  placing: { kind: string; rot: number; moveId?: string } | null;
  hover: [number, number] | null;
  selected: string | null;
  battle: Battle | null;
  attackQueue: AttackPlan["steps"];
  prediction: { stars: number; pct: number } | null;
  result: BattleResult | null;
  pick: string;              // troop / hero / siege / spell kind to drop on the next click
  armyOpen: boolean;
  planning: boolean;
  version: number;           // bumped when the battle changes shape (deploys, deaths) so React re-renders
  toast: string | null;

  setMode: (m: Mode) => void;
  view: (v: "player" | "rival") => void;
  startPlacing: (kind: string) => void;
  startMove: (id: string) => void;
  rotate: () => void;
  cancel: () => void;
  setHover: (t: [number, number] | null) => void;
  confirmPlace: (x: number, y: number) => void;
  select: (id: string | null) => void;
  upgradeSel: () => void;
  removeSel: () => void;
  chooseOpponent: (id: string) => void;
  attackRival: () => void;
  rivalAttacks: () => void;
  setPick: (k: string) => void;
  deployAt: (x: number, y: number) => void;
  ability: (hero: string) => void;
  endBattle: () => void;
  train: (kind: string, n: number) => void;
  doResearch: (kind: string) => void;
  setArmyOpen: (o: boolean) => void;
  resetBase: () => void;
  say: (m: string | null) => void;
  tick: (dt: number) => void;
}

const saved = load();
let planTicket = 0;
const log = (agent: string, text: string, t = 0): LogLine => ({ t, agent, text });

/** Research: levels 1..lab level + 1, paid in mana (dusk for nothing yet), instant. */
export const researchCost = (level: number) => 400 * level * level;
export const labLevel = (b: Base) => Math.max(0, ...b.buildings.filter((x) => x.kind === "lab").map((x) => x.level));

export const useGame = create<GameState>((set, get) => ({
  mode: "select",
  viewing: "player",
  now: 0,
  player: saved.player,
  army: saved.army,
  research: saved.research,
  trophies: saved.trophies,
  rival: null,
  opponent: null,
  rivalQueue: [],
  rivalTimer: 0,
  aiLog: [],
  placing: null,
  hover: null,
  selected: null,
  battle: null,
  attackQueue: [],
  prediction: null,
  result: null,
  pick: "brute",
  armyOpen: false,
  planning: false,
  version: 0,
  toast: null,

  setMode: (mode) => set({ mode, placing: null, selected: null }),
  view: (viewing) => set({ viewing, placing: null, selected: null }),
  startPlacing: (kind) => set({ placing: { kind, rot: 0 }, selected: null, viewing: "player" }),
  startMove: (id) => {
    const b = get().player.buildings.find((x) => x.id === id);
    if (b) set({ placing: { kind: b.kind, rot: b.rot, moveId: id }, selected: null });
  },
  rotate: () => { const p = get().placing; if (p) set({ placing: { ...p, rot: (p.rot + 1) & 3 } }); },
  cancel: () => set({ placing: null, selected: null }),
  setHover: (hover) => set({ hover }),
  confirmPlace: (x, y) => {
    const { placing, player, now } = get();
    if (!placing) return;
    const r = placing.moveId ? move(player, placing.moveId, x, y, placing.rot) : place(player, placing.kind, x, y, placing.rot, now);
    if (!r.ok) return set({ toast: r.reason });
    // keep placing walls / traps in a row; other buildings drop out of placement mode
    const again = !placing.moveId && (placing.kind === "wall" || DEF[placing.kind].cat === "trap");
    set({ player: r.base, placing: again ? placing : null, selected: again ? null : (r.id ?? placing.moveId ?? null), toast: null });
  },
  select: (selected) => set({ selected, placing: null }),
  upgradeSel: () => {
    const { selected, player, now } = get();
    if (!selected) return;
    const r = upgrade(player, selected, now);
    set(r.ok ? { player: r.base, toast: null } : { toast: r.reason });
  },
  removeSel: () => {
    const { selected, player } = get();
    if (!selected) return;
    const r = remove(player, selected);
    set(r.ok ? { player: r.base, selected: null, toast: null } : { toast: r.reason });
  },

  /** "fortress" / "crossroads": the maps from the user's screenshots; "ai": the rival AI builds its own base live. */
  chooseOpponent: (id) => {
    const now = get().now;
    const lay = LAYOUTS.find((l) => l.id === id);
    if (lay) {
      const { base, moved } = layoutBase(lay);
      const n = base.buildings.filter((b) => b.kind !== "wall").length, w = base.buildings.length - n;
      return set({
        rival: base, rivalQueue: [], viewing: "rival", mode: "select", selected: null, placing: null,
        opponent: { id, name: lay.name, source: lay.source, hall: lay.hall, loot: lay.loot },
        aiLog: [
          log("scout", `Loaded "${lay.name}" from ${lay.source}: Command Hall ${lay.hall}, ${n} buildings, ${w} wall tiles.`, now),
          log("tactician", "Same map as the screenshot: every wall line and building position follows it; the buildings are Proofstrike's own, chosen by role.", now),
          log("reviewer", moved ? `${moved} building(s) nudged by a tile to fit the 46×46 base area.` : "Every building fits where the screenshot put it.", now),
          log("ledger", `Loot on offer: ${lay.loot.gold} gold, ${lay.loot.mana} mana${lay.loot.dusk ? `, ${lay.loot.dusk} dusk` : ""}.`, now),
        ],
      });
    }
    const { steps, base } = planBase({ hall: 4 });
    set({
      rival: { ...base, buildings: [] }, rivalQueue: steps, rivalTimer: 0, aiLog: [], viewing: "rival", selected: null, placing: null, mode: "select",
      opponent: { id: "ai", name: "Rival AI base", source: "built live by the war room agents", hall: 4, loot: { gold: 8000, mana: 8000, dusk: 400 } },
    });
  },

  attackRival: () => {
    const s = get();
    if (!s.rival || s.rivalQueue.length) {
      if (!s.rival) get().chooseOpponent("crossroads");
      else { // finish the AI's build instantly
        let rival = s.rival;
        for (const st of s.rivalQueue) if (st.kind) { const r = place(rival, st.kind, st.x!, st.y!, 0, 0, { free: true, noLimit: true, level: st.level }); if (r.ok) rival = r.base; }
        set({ rival, rivalQueue: [] });
      }
    }
    const { rival, opponent, army, research } = get();
    if (armyHousing(army) === 0 && !Object.keys(armyLimits(get().player).heroes).length) return set({ toast: "Your army is empty: train troops first (Army button)." });
    const heroes = armyLimits(get().player).heroes;
    const bt = startBattle(rival!, { ...army, heroes }, "player", { loot: opponent?.loot, research });
    const first = Object.keys(army.troops).find((k) => army.troops[k] > 0) ?? Object.keys(heroes)[0] ?? "brute";
    set({
      battle: bt, viewing: "rival", mode: "attack", attackQueue: [], pick: first, selected: null, placing: null, result: null, prediction: null,
      armyOpen: false, version: get().version + 1,
      aiLog: [log("system", `Your attack on ${opponent?.name ?? "the rival"}: deploy in the outer ring (green), spells anywhere. 3 minutes on the clock.`, get().now)],
    });
  },

  /** The opponent attacks the player's base with the army its own buildings allow, planned by the war room agents. */
  rivalAttacks: () => {
    const s = get();
    if (!s.rival) get().chooseOpponent("ai");
    set({ planning: true, battle: null, attackQueue: [], viewing: "player", mode: "attack", selected: null, placing: null, result: null, armyOpen: false,
      aiLog: [log("critic", "Simulating candidate attacks on your base…", get().now)] });
    const { player, rival } = get();
    const attackerBase = get().rivalQueue.length ? planBase({ hall: 4 }).base : rival!;
    const lim = armyLimits(attackerBase);
    const ticket = ++planTicket;
    const launch = (plan: AttackPlan) => {
      if (ticket !== planTicket || !get().planning) return; // cancelled or superseded
      const { player: p, opponent, now } = get();
      const loot = { gold: Math.floor(p.gold * 0.2), mana: Math.floor(p.mana * 0.2), dusk: Math.floor(p.dusk * 0.05) };
      const bt = startBattle(p, plan.army, "rival", { loot, autoAbility: true, now });
      set({ battle: bt, attackQueue: plan.steps, prediction: plan.predicted, planning: false, aiLog: [log("system", `${opponent?.name ?? "The rival"} attacks your base.`, now)], version: get().version + 1 });
    };
    // the Critic's simulations run in a worker so the island keeps rendering; same engine on the main thread as a fallback
    try {
      const w = new Worker(new URL("./planWorker.ts", import.meta.url), { type: "module" });
      w.onmessage = (e) => { w.terminate(); launch(e.data as AttackPlan); };
      w.onerror = () => { w.terminate(); launch(planAttack(player, lim)); };
      w.postMessage({ defender: player, limits: lim, research: {} });
    } catch {
      setTimeout(() => launch(planAttack(player, lim)), 60);
    }
  },

  setPick: (pick) => set({ pick }),
  deployAt: (x, y) => {
    const { battle, pick } = get();
    if (!battle || battle.attacker !== "player") return;
    const r = SPELL[pick] ? castSpell(battle, pick, x, y) : deploy(battle, pick, x, y);
    set(r.ok ? { version: get().version + 1, toast: null } : { toast: r.reason ?? null });
  },
  ability: (hero) => {
    const bt = get().battle;
    if (!bt) return;
    const r = useAbility(bt, hero);
    set(r.ok ? { version: get().version + 1 } : { toast: r.reason ?? null });
  },

  endBattle: () => {
    const { battle: bt, player, army, trophies, prediction, now } = get();
    if (!bt) return set({ mode: "select", planning: false });
    const st = stars(bt), pct = destruction(bt);
    let p = player, a = army, tr = trophies;
    const loot = { gold: Math.floor(bt.loot.gold), mana: Math.floor(bt.loot.mana), dusk: Math.floor(bt.loot.dusk) };
    let dt = 0;
    if (bt.attacker === "player") {
      // used troops and spells are gone; what was not deployed returns home
      a = { troops: { ...bt.army.troops }, spells: { ...bt.army.spells }, heroes: {}, siege: {} };
      const cap = (r: Res) => Math.min(player[r] + loot[r], Math.max(player[r], player.buildings.reduce((c, b) => c + capAt(DEF[b.kind], r, b.level), r === "dusk" ? 0 : 1000)));
      p = { ...player, gold: cap("gold"), mana: cap("mana"), dusk: cap("dusk") };
      dt = st ? 8 * st + 4 : -6;
    } else {
      p = { ...player, gold: Math.max(0, player.gold - loot.gold), mana: Math.max(0, player.mana - loot.mana), dusk: Math.max(0, player.dusk - loot.dusk) };
      dt = st ? -6 * st : 10;
    }
    tr = Math.max(0, trophies + dt);
    const extra: LogLine[] = [];
    if (bt.attacker === "rival" && prediction)
      extra.push(log("ledger", `Prediction vs result: predicted ${prediction.stars}★ ${prediction.pct}%, actual ${st}★ ${pct}% (${pct - prediction.pct >= 0 ? "+" : ""}${pct - prediction.pct} pts).`, now));
    set({
      battle: null, attackQueue: [], viewing: "player", mode: "select", player: p, army: a, trophies: tr, version: get().version + 1,
      result: { attacker: bt.attacker, stars: st, pct, loot, trophies: dt, predicted: prediction ?? undefined }, prediction: null,
      aiLog: [...get().aiLog, ...extra].slice(-120),
    });
  },

  train: (kind, n) => {
    const { army, player } = get();
    const lim = armyLimits(player);
    const isSpell = !!SPELL[kind];
    const d = isSpell ? SPELL[kind] : TROOP[kind];
    if (!d) return;
    const book = isSpell ? army.spells : army.troops;
    if (n < 0) {
      if (!(book[kind] > 0)) return;
      const next = { ...book, [kind]: book[kind] - 1 };
      return set({ army: isSpell ? { ...army, spells: next } : { ...army, troops: next }, player: { ...player, mana: player.mana + Math.floor(d.cost.amount / 2) } });
    }
    if (!(isSpell ? lim.spells : lim.troops).includes(kind)) return set({ toast: isSpell ? "Upgrade the Spell Forge to brew this" : "Upgrade the Barracks to train this" });
    const used = isSpell ? armySpellSpace(army) : armyHousing(army), space = isSpell ? lim.spellSpace : lim.housing;
    if (used + d.housing > space) return set({ toast: isSpell ? "Spell space is full" : "Army camps are full (build or upgrade Troop Camps)" });
    if (player[d.cost.res] < d.cost.amount) return set({ toast: `Not enough ${d.cost.res} (${d.cost.amount})` });
    const next = { ...book, [kind]: (book[kind] ?? 0) + 1 };
    set({ army: isSpell ? { ...army, spells: next } : { ...army, troops: next }, player: { ...player, [d.cost.res]: player[d.cost.res] - d.cost.amount }, toast: null });
  },
  doResearch: (kind) => {
    const { research, player } = get();
    const lab = labLevel(player);
    const lvl = research[kind] ?? 1;
    if (!lab) return set({ toast: "Build a Research Lab first" });
    if (lvl >= lab + 1) return set({ toast: `Upgrade the Research Lab to research ${UNIT[kind]?.name ?? SPELL[kind]?.name} further` });
    const cost = researchCost(lvl);
    if (player.mana < cost) return set({ toast: `Not enough mana (${cost})` });
    set({ research: { ...research, [kind]: lvl + 1 }, player: { ...player, mana: player.mana - cost }, toast: null });
  },
  setArmyOpen: (armyOpen) => set({ armyOpen }),
  resetBase: () => set({ player: starterBase(), army: { ...emptyArmy(), troops: { brute: 6, ranger: 4 } }, research: {}, trophies: 0, selected: null, placing: null }),
  say: (toast) => set({ toast }),

  tick: (dt) => {
    const s = get();
    const now = s.now + dt;
    const patch: Partial<GameState> = { now, player: produce(s.player, dt, now) };
    // rival builder: one step at a time (walls faster)
    if (s.rivalQueue.length && s.rival) {
      let timer = s.rivalTimer - dt;
      let rival = s.rival, queue = s.rivalQueue, lg = s.aiLog;
      while (timer <= 0 && queue.length) {
        const step = queue[0];
        queue = queue.slice(1);
        if (step.kind) {
          const r = place(rival, step.kind, step.x!, step.y!, 0, now, { free: true, noLimit: true, level: step.level });
          if (r.ok) rival = r.base;
        }
        if (step.text) lg = [...lg, { t: now, agent: step.agent, text: step.text }];
        timer += step.kind === "wall" ? 0.04 : step.kind ? 0.45 : 0.8;
      }
      Object.assign(patch, { rival, rivalQueue: queue, rivalTimer: timer, aiLog: lg });
    }
    // battle
    const bt = s.battle;
    if (bt && !bt.over) {
      let queue = s.attackQueue, lg = patch.aiLog ?? s.aiLog, changed = false;
      while (queue.length && queue[0].at <= bt.time) {
        const st = queue[0];
        queue = queue.slice(1);
        if (st.troop || st.spell || st.ability) { applyStep(bt, st); changed = true; }
        if (st.text) lg = [...lg, { t: now, agent: st.agent, text: st.text }];
      }
      const count = () => bt.units.length + bt.units.filter((u) => u.dead).length + bt.targets.filter((t) => t.dead || t.revealed).length;
      const before = count();
      const logLen = bt.log.length;
      for (let k = 0; k < 2; k++) stepBattle(bt, dt / 2);
      if (bt.log.length > logLen)
        lg = [...lg, ...bt.log.slice(logLen).map((l) => ({ t: now, agent: l.who === "system" ? "system" : bt.attacker === "rival" && l.who === "attack" ? "tactician" : l.who, text: l.text }))];
      Object.assign(patch, { attackQueue: queue, aiLog: lg.slice(-120), version: changed || count() !== before || bt.over ? s.version + 1 : s.version });
    }
    set(patch);
  },
}));

// save progress when the buildings / army / research change, and resources at most every 3 seconds
let last: unknown[] = [], lastSave = 0;
useGame.subscribe((s) => {
  const t = Date.now();
  const keys = [s.player.buildings, s.army, s.research, s.trophies];
  if (keys.every((k, i) => k === last[i]) && t - lastSave < 3000) return;
  last = keys;
  lastSave = t;
  try {
    const p = s.player;
    localStorage.setItem(SAVE_KEY, JSON.stringify({ player: { ...p, gold: Math.floor(p.gold), mana: Math.floor(p.mana), dusk: Math.floor(p.dusk) }, army: s.army, research: s.research, trophies: s.trophies }));
  } catch { /* storage full or blocked */ }
});

export const nameOf = (kind: string) => DEF[kind]?.name ?? UNIT[kind]?.name ?? SPELL[kind]?.name ?? kind;

// dev only: lets the browser console (and automated checks) drive the game clock, e.g. window.__game.getState().tick(1/30)
if (import.meta.env.DEV) (window as unknown as { __game: typeof useGame }).__game = useGame;
