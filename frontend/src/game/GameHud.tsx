/*
 * frontend/src/game/GameHud.tsx - everything drawn over the 3D island on #/game: mode selection, the opponent
 * picker (the two maps from the user's screenshots, or the rival AI), resources / builders / trophies, the build
 * shop, the selected building's panel, the army / spells / research panel, the agent log, and the battle HUD
 * (troops, heroes, siege, spells, abilities, timer, damage, stars, loot, result). Reads and writes src/game/store.ts.
 */
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import { AGENT_COLOR } from "../three/colors";
import { BATTLE_SECS, BUILDINGS, DEF, HEROES, SIEGES, SPELL, SPELLS, TROOP, TROOPS, UNIT, capAt, dpsAt, housingAt, hpAt, limitAt, prodAt, type Category } from "./catalog";
import { LAYOUTS } from "./layouts";
import { armyHousing, armyLimits, armySpellSpace, builders, capacity, count, destruction, hallLevel, isReady, stars, upgradeCost, upgradeRes } from "./sim";
import { labLevel, researchCost, useGame } from "./store";
import { pressable } from "../ui/a11y";

const AGENT_NAME: Record<string, string> = {
  scout: "ARCHER", trapper: "MINER", tactician: "GRAND WARDEN", timing: "CLOCKTOWER", critic: "HEADHUNTER", reviewer: "GUARDIAN", ledger: "SCRIBE",
  system: "Battle", defense: "Defence", attack: "Attack",
};
const SHOP_TABS: { cat: Category[]; label: string }[] = [
  { cat: ["defense"], label: "Defence" },
  { cat: ["wall", "trap"], label: "Walls & traps" },
  { cat: ["resource", "storage", "builder"], label: "Economy" },
  { cat: ["army"], label: "Army" },
];
const fmt = (n: number) => Math.floor(n).toLocaleString("en-US");
const OPPONENTS = [
  ...LAYOUTS.map((l, i) => ({ id: l.id, name: l.name, tag: `Your screenshot ${i + 1}`, d: `Same wall lines and building positions as ${l.source}; Proofstrike buildings chosen by role. Command Hall ${l.hall}.` })),
  { id: "ai", name: "Rival AI base", tag: "Built live", d: "The agents design a fresh base in front of you: ARCHER reads the space, GRAND WARDEN places, HEADHUNTER checks every side." },
];

export default function GameHud({ onExit }: { onExit: () => void }) {
  const [menu, setMenu] = useState(true);
  const viewing = useGame((s) => s.viewing);
  const battle = useGame((s) => !!s.battle);
  const planning = useGame((s) => s.planning);
  const placing = useGame((s) => s.placing);
  const toast = useGame((s) => s.toast);
  const armyOpen = useGame((s) => s.armyOpen);

  // keyboard: R rotates the ghost, Esc cancels, Delete removes the selected building
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === "INPUT") return;
      const s = useGame.getState();
      if (e.key === "r" || e.key === "R") s.rotate();
      else if (e.key === "Escape") { s.cancel(); s.setArmyOpen(false); }
      else if (e.key === "Delete" && s.selected) s.removeSel();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => useGame.getState().say(null), 2600);
    return () => clearTimeout(t);
  }, [toast]);

  return (
    <div className="ghud">
      <TopBar onExit={onExit} onMenu={() => setMenu(true)} />
      {!battle && !planning && viewing === "player" && <Shop />}
      {!battle && !planning && viewing === "player" && <Selected />}
      {!battle && !planning && viewing === "rival" && <OpponentPanel />}
      {battle && <BattleHud />}
      {planning && <div className="ghud-hint">HEADHUNTER is simulating candidate attacks on your base with the battle engine…</div>}
      <AgentLog />
      <LastResult />
      {placing && (
        <div className="ghud-hint">
          Placing <b>{DEF[placing.kind].name}</b>: click a tile (green = free, red = blocked) · <kbd>R</kbd> rotate · <kbd>Esc</kbd> cancel
        </div>
      )}
      <AnimatePresence>{armyOpen && !battle && <ArmyPanel />}</AnimatePresence>
      <AnimatePresence>
        {toast && (
          <motion.div className="ghud-toast" initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
            {toast}
          </motion.div>
        )}
      </AnimatePresence>
      <AnimatePresence>{menu && <ModeMenu onClose={() => setMenu(false)} onExit={onExit} />}</AnimatePresence>
      <footer className="ghud-foot">
        Proofstrike strategy game: original buildings, troops and rules. This material is unofficial and is not endorsed by Supercell.
      </footer>
    </div>
  );
}

/* ------------------------------------------------------------------ mode select */

function ModeMenu({ onClose, onExit }: { onClose: () => void; onExit: () => void }) {
  const s = useGame.getState();
  const [pickOpp, setPickOpp] = useState(false);
  const modes = [
    { k: "build", t: "BUILD YOUR BASE", d: "Place defences, walls, traps, economy and army buildings. Move, rotate, upgrade; builders and Hall level set the limits.", go: () => { s.view("player"); onClose(); } },
    { k: "rival", t: "CHOOSE AN OPPONENT", d: "The two bases from your screenshots, mapped tile by tile, or a base the rival AI builds live.", go: () => setPickOpp(true) },
    { k: "attack", t: "ATTACK", d: "Train an army, then deploy troops, heroes, the Siege Ram and spells against the opponent.", go: () => { s.attackRival(); onClose(); } },
    { k: "defend", t: "DEFEND YOUR BASE", d: "The opponent's agents scout your base, simulate attacks, pick the best one and launch it at you.", go: () => { s.rivalAttacks(); onClose(); } },
  ];
  return (
    <motion.div className="gmenu" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <motion.div className="gmenu-box" initial={{ y: 24, scale: 0.96 }} animate={{ y: 0, scale: 1 }} transition={{ type: "spring", damping: 20 }}>
        <div className="gmenu-title">{pickOpp ? "CHOOSE YOUR OPPONENT" : "CHOOSE YOUR MODE"}</div>
        <div className="gmenu-grid">
          {pickOpp
            ? OPPONENTS.map((o) => (
              <button key={o.id} className="gmode rival" onClick={() => { s.chooseOpponent(o.id); onClose(); }}>
                <b>{o.name} <em className="gtag">{o.tag}</em></b>
                <span>{o.d}</span>
              </button>
            ))
            : modes.map((m) => (
              <button key={m.k} className={`gmode ${m.k}`} onClick={m.go}>
                <b>{m.t}</b>
                <span>{m.d}</span>
              </button>
            ))}
        </div>
        {pickOpp ? <button className="link" onClick={() => setPickOpp(false)}>← Modes</button> : <button className="link" onClick={onExit}>← Back to the war room</button>}
      </motion.div>
    </motion.div>
  );
}

/* ------------------------------------------------------------------ top bar */

function TopBar({ onExit, onMenu }: { onExit: () => void; onMenu: () => void }) {
  const player = useGame((s) => s.player);
  const now = useGame((s) => Math.floor(s.now));
  const army = useGame((s) => s.army);
  const trophies = useGame((s) => s.trophies);
  const viewing = useGame((s) => s.viewing);
  const battle = useGame((s) => !!s.battle);
  const opponent = useGame((s) => s.opponent);
  const s = useGame.getState();
  const lim = armyLimits(player);
  const bl = builders(player, now);
  return (
    <div className="gtop">
      <button className="gbtn ghost" onClick={onExit}>← War room</button>
      <div className="gbrand"><b>PROOFSTRIKE</b> <span>Hall {hallLevel(player)}</span></div>
      {!battle && (
        <div className="gtabs">
          <button className={viewing === "player" ? "on" : ""} onClick={() => s.view("player")}>Your base</button>
          <button className={viewing === "rival" ? "on" : ""} onClick={() => (s.rival ? s.view("rival") : onMenu())}>{opponent?.name ?? "Opponent"}</button>
          <button onClick={() => s.setArmyOpen(true)}>⚑ Army</button>
          <button onClick={() => s.attackRival()}>⚔ Attack</button>
          <button onClick={() => s.rivalAttacks()}>🛡 Defend</button>
          <button onClick={onMenu}>Modes</button>
        </div>
      )}
      {!battle && <div className="gres">
        <span className="res gold" title="Gold / storage">● {fmt(player.gold)}<small> / {fmt(capacity(player, "gold"))}</small></span>
        <span className="res mana" title="Mana / storage">● {fmt(player.mana)}<small> / {fmt(capacity(player, "mana"))}</small></span>
        {capacity(player, "dusk") > 0 && <span className="res dusk" title="Dusk / storage">● {fmt(player.dusk)}<small> / {fmt(capacity(player, "dusk"))}</small></span>}
        <span className="res army" title="Trained army / army space">⚑ {armyHousing(army)}/{lim.housing}</span>
        <span className="res bld" title="Free builders / Builder Huts">🔨 {bl.free}/{bl.total}</span>
        <span className="res tro" title="Trophies">🏆 {trophies}</span>
      </div>}
    </div>
  );
}

/* ------------------------------------------------------------------ build shop */

function Shop() {
  const [tab, setTab] = useState(0);
  const player = useGame((s) => s.player);
  const placing = useGame((s) => s.placing);
  const s = useGame.getState();
  const hall = hallLevel(player);
  const items = BUILDINGS.filter((b) => SHOP_TABS[tab].cat.includes(b.cat) && b.kind !== "hall");
  return (
    <div className="gshop">
      <div className="gshop-tabs">
        {SHOP_TABS.map((t, i) => (
          <button key={t.label} className={i === tab ? "on" : ""} onClick={() => setTab(i)}>{t.label}</button>
        ))}
        <button className="danger" title="Start again with only the Command Hall" onClick={() => { if (confirm("Reset your base, army and research?")) s.resetBase(); }}>Reset</button>
      </div>
      <div className="gshop-items">
        {items.map((d) => {
          const n = count(player, d.kind);
          const lim = limitAt(d, hall);
          const locked = d.hall > hall;
          const poor = player[d.cost.res] < d.cost.amount;
          return (
            <button key={d.kind} className={`gcard${placing?.kind === d.kind && !placing.moveId ? " on" : ""}`} disabled={locked || n >= lim}
              title={d.blurb} onClick={() => s.startPlacing(d.kind)}>
              <i style={{ background: d.color }} />
              <b>{d.name}</b>
              {locked ? <span className="cost">🔒 Hall {d.hall}</span> : <span className={`cost ${d.cost.res}${poor ? " poor" : ""}`}>● {d.cost.amount}</span>}
              <small>{d.size}×{d.size} · {n}/{lim}</small>
            </button>
          );
        })}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ selected building */

function Selected() {
  const b = useGame((s) => (s.selected ? s.player.buildings.find((x) => x.id === s.selected) ?? null : null));
  const building = useGame((s) => (b ? !isReady(b, s.now) : false));
  const left = useGame((s) => (b ? Math.max(0, Math.ceil(b.readyAt - s.now)) : 0));
  const s = useGame.getState();
  if (!b) return null;
  const d = DEF[b.kind];
  const stats: [string, string][] = [["HP", fmt(hpAt(d, b.level))]];
  if (d.dps) stats.push([d.cat === "trap" ? "Damage" : "DPS", fmt(dpsAt(d, b.level))]);
  if (d.targets) stats.push(["Targets", d.targets === "both" ? "ground & air" : `${d.targets} only`]);
  if (d.range) stats.push(["Range", `${d.minRange ? `${d.minRange}–` : ""}${d.range} tiles`]);
  if (d.splash) stats.push(["Splash", `${d.splash} tiles`]);
  if (d.hidden) stats.push(["Hidden", `until a troop is within ${d.reveal} tiles`]);
  if (d.produces) stats.push(["Produces", `${prodAt(d, b.level).toFixed(1)} ${d.produces.res}/s`]);
  for (const r of ["gold", "mana", "dusk"] as const) if (capAt(d, r, b.level)) stats.push([`Stores ${r}`, fmt(capAt(d, r, b.level))]);
  if (d.housing) stats.push(["Army space", String(housingAt(d, b.level))]);
  const res = upgradeRes(b);
  return (
    <motion.div className="gsel" initial={{ x: 30, opacity: 0 }} animate={{ x: 0, opacity: 1 }} key={b.id}>
      <div className="gsel-head">
        <i style={{ background: d.color }} />
        <b>{d.name}</b>
        <span>Level {b.level}/{d.maxLevel}</span>
        <button className="x" onClick={() => s.select(null)}>×</button>
      </div>
      <p>{d.blurb}</p>
      {building && <div className="gsel-build">🔨 Under construction · {left}s</div>}
      <dl>{stats.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <div className="gsel-actions">
        <button className="gbtn" onClick={() => s.startMove(b.id)}>Move</button>
        <button className="gbtn primary" disabled={b.level >= d.maxLevel || building} onClick={() => s.upgradeSel()}>
          {b.level >= d.maxLevel ? "Max level" : <>Upgrade <span className={`cost ${res}`}>● {fmt(upgradeCost(b))}</span></>}
        </button>
        {b.kind !== "hall" && <button className="gbtn danger" onClick={() => s.removeSel()}>Remove</button>}
      </div>
    </motion.div>
  );
}

/* ------------------------------------------------------------------ army, spells, research */

function ArmyPanel() {
  const player = useGame((s) => s.player);
  const army = useGame((s) => s.army);
  const research = useGame((s) => s.research);
  const s = useGame.getState();
  const lim = armyLimits(player);
  const lab = labLevel(player);
  const row = (kind: string, name: string, color: string, housing: number, cost: number, unlocked: boolean, have: number, blurb: string, why: string) => {
    const lvl = research[kind] ?? 1;
    return (
      <div key={kind} className={`garmy-row${unlocked ? "" : " locked"}`} title={blurb}>
        <i style={{ background: color }} />
        <b>{name}</b>
        <small>{housing} space · ● {cost}</small>
        {unlocked ? (
          <span className="garmy-ctl">
            <button onClick={() => s.train(kind, -1)} disabled={!have}>−</button>
            <em>{have}</em>
            <button onClick={() => s.train(kind, 1)}>+</button>
          </span>
        ) : <span className="garmy-lock">🔒 {why}</span>}
        <button className="gbtn small" disabled={!lab || lvl > lab} onClick={() => s.doResearch(kind)} title="Research Lab: +20% HP and damage per level">
          Lv {lvl}{lab && lvl <= lab ? ` → ${lvl + 1} ● ${fmt(researchCost(lvl))}` : ""}
        </button>
      </div>
    );
  };
  return (
    <motion.div className="gmenu" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => s.setArmyOpen(false)}>
      <motion.div className="gmenu-box garmy" initial={{ y: 24 }} animate={{ y: 0 }} onClick={(e) => e.stopPropagation()}>
        <div className="gmenu-title">ARMY · SPELLS · RESEARCH</div>
        <div className="garmy-cols">
          <div>
            <h4>Troops <span>{armyHousing(army)}/{lim.housing} space (Troop Camps)</span></h4>
            {TROOPS.map((t) => row(t.kind, t.name, t.color, t.housing, t.cost.amount, lim.troops.includes(t.kind), army.troops[t.kind] ?? 0, t.blurb, `Barracks ${t.barracks}`))}
          </div>
          <div>
            <h4>Spells <span>{armySpellSpace(army)}/{lim.spellSpace} space (Spell Forge)</span></h4>
            {SPELLS.map((sp) => row(sp.kind, sp.name, sp.color, sp.housing, sp.cost.amount, lim.spells.includes(sp.kind), army.spells[sp.kind] ?? 0, sp.blurb, `Forge ${sp.forge}`))}
            <h4>Heroes <span>always ready, level = altar level</span></h4>
            {HEROES.map((h) => (
              <div key={h.kind} className={`garmy-row${lim.heroes[h.kind] ? "" : " locked"}`} title={h.blurb}>
                <i style={{ background: h.color }} /><b>{h.name}</b>
                <small>{lim.heroes[h.kind] ? `Level ${lim.heroes[h.kind]}` : `build the ${DEF[h.kind === "warlord" ? "altar" : "altar2"].name}`}</small>
              </div>
            ))}
            <h4>Siege</h4>
            {SIEGES.map((h) => (
              <div key={h.kind} className={`garmy-row${lim.siege.includes(h.kind) ? "" : " locked"}`} title={h.blurb}>
                <i style={{ background: h.color }} /><b>{h.name}</b><small>{lim.siege.includes(h.kind) ? "1 per battle" : "build the Siege Yard"}</small>
              </div>
            ))}
            <p className="garmy-note">Research Lab level {lab || "none"}: each troop and spell can be researched up to lab level + 1.</p>
          </div>
        </div>
        <div className="gsel-actions">
          <button className="gbtn" onClick={() => s.setArmyOpen(false)}>Close</button>
          <button className="gbtn primary" onClick={() => s.attackRival()}>⚔ Attack with this army</button>
        </div>
      </motion.div>
    </motion.div>
  );
}

/* ------------------------------------------------------------------ opponent */

function OpponentPanel() {
  const building = useGame((s) => s.rivalQueue.length > 0);
  const n = useGame((s) => s.rival?.buildings.filter((b) => b.kind !== "wall").length ?? 0);
  const w = useGame((s) => s.rival?.buildings.filter((b) => b.kind === "wall").length ?? 0);
  const opp = useGame((s) => s.opponent);
  const s = useGame.getState();
  return (
    <div className="grival">
      <b>{opp?.name ?? "Opponent"}</b>
      <span>{opp?.source}</span>
      <span>{building ? `The agents are building… ${n} buildings, ${w} walls so far` : `Command Hall ${opp?.hall} · ${n} buildings · ${w} wall tiles`}</span>
      {opp && <span>Loot: ● {fmt(opp.loot.gold)} gold · ● {fmt(opp.loot.mana)} mana{opp.loot.dusk ? ` · ● ${fmt(opp.loot.dusk)} dusk` : ""}</span>}
      <div className="gopp-pick">
        {OPPONENTS.map((o) => (
          <button key={o.id} className={opp?.id === o.id ? "on" : ""} disabled={building} onClick={() => s.chooseOpponent(o.id)} title={o.d}>
            {o.name}<small>{o.tag}</small>
          </button>
        ))}
      </div>
      <div className="gsel-actions">
        <button className="gbtn" onClick={() => s.setArmyOpen(true)}>⚑ Army</button>
        <button className="gbtn primary" disabled={building} onClick={() => s.attackRival()}>⚔ Attack this base</button>
        <button className="gbtn" disabled={building} onClick={() => s.rivalAttacks()}>🛡 Let it attack you</button>
      </div>
    </div>
  );
}

function AgentLog() {
  const log = useGame((s) => s.aiLog);
  const viewing = useGame((s) => s.viewing);
  const battle = useGame((s) => !!s.battle);
  const planning = useGame((s) => s.planning);
  const [open, setOpen] = useState(true);
  if (!log.length || (!battle && !planning && viewing === "player")) return null;
  return (
    <div className={`glog${open ? "" : " shut"}`}>
      <button className="glog-head" onClick={() => setOpen(!open)} aria-expanded={open}>GAME PLANNER LOG <span aria-hidden="true">{open ? "–" : "+"}</span></button>
      {open && <div className="glog-note">Computed in your browser by the game's own planner and battle engine, written in the agents' roles. Not the backend agents, not in the Proof Ledger.</div>}
      {open && (
        <div className="glog-lines">
          {log.slice(-40).map((l, i) => (
            <motion.div key={`${log.length - 40 + i}`} className="glog-line" initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }}>
              <b style={{ color: AGENT_COLOR[l.agent] ?? "#8FA3BF" }}>{AGENT_NAME[l.agent] ?? l.agent}</b> {l.text}
            </motion.div>
          ))}
        </div>
      )}
    </div>
  );
}

function LastResult() {
  const r = useGame((s) => s.result);
  const battle = useGame((s) => !!s.battle);
  const [hidden, setHidden] = useState<unknown>(null);
  if (!r || battle || hidden === r) return null;
  const you = r.attacker === "player";
  return (
    <div className="glast" {...pressable(() => setHidden(r), "Dismiss the last battle result")} role="status">
      <b>{you ? "Attack" : "Defence"}: {r.stars}★ {r.pct}%</b>
      <span>{you ? `+${fmt(r.loot.gold)} gold, +${fmt(r.loot.mana)} mana${r.loot.dusk ? `, +${fmt(r.loot.dusk)} dusk` : ""}` : `lost ${fmt(r.loot.gold)} gold, ${fmt(r.loot.mana)} mana`} · trophies {r.trophies >= 0 ? "+" : ""}{r.trophies}</span>
      {r.predicted && <span>Ledger: predicted {r.predicted.stars}★ {r.predicted.pct}%</span>}
      <small>click or press Enter to dismiss</small>
    </div>
  );
}

/* ------------------------------------------------------------------ battle */

function BattleHud() {
  useGame((s) => s.version);
  const attacker = useGame((s) => s.battle?.attacker ?? "player");
  const time = useGame((s) => Math.floor(s.battle?.time ?? 0));
  const pct = useGame((s) => (s.battle ? destruction(s.battle) : 0));
  const st = useGame((s) => (s.battle ? stars(s.battle) : 0));
  const over = useGame((s) => !!s.battle?.over);
  const gold = useGame((s) => Math.floor(s.battle?.loot.gold ?? 0));
  const mana = useGame((s) => Math.floor(s.battle?.loot.mana ?? 0));
  const pick = useGame((s) => s.pick);
  const prediction = useGame((s) => s.prediction);
  const opp = useGame((s) => s.opponent);
  const bt = useGame.getState().battle;
  const s = useGame.getState();
  if (!bt) return null;
  const remain = Math.max(0, BATTLE_SECS - time);
  const you = attacker === "player";
  const deployed = bt.units.some((u) => u.side === "atk");
  const chips: { kind: string; name: string; color: string; n: number | string; sub: string; spell?: boolean }[] = [
    ...Object.entries(bt.army.troops).filter(([, n]) => n > 0).map(([k, n]) => ({ kind: k, name: TROOP[k].name, color: TROOP[k].color, n, sub: `${TROOP[k].housing} space` })),
    ...Object.keys(bt.army.heroes).map((k) => ({ kind: k, name: UNIT[k].name, color: UNIT[k].color, n: `L${bt.army.heroes[k]}`, sub: "hero" })),
    ...Object.entries(bt.army.siege).filter(([, n]) => n > 0).map(([k, n]) => ({ kind: k, name: UNIT[k].name, color: UNIT[k].color, n, sub: "siege" })),
    ...Object.entries(bt.army.spells).filter(([, n]) => n > 0).map(([k, n]) => ({ kind: k, name: SPELL[k].name, color: SPELL[k].color, n, sub: "spell · anywhere", spell: true })),
  ];
  const heroesOut = bt.units.filter((u) => u.hero && u.side === "atk");
  return (
    <>
      <div className="gbattle-top">
        <div className="gb-who">{you ? `YOUR ATTACK on ${opp?.name ?? "the opponent"}` : `${(opp?.name ?? "RIVAL").toUpperCase()} ATTACKING your base`}</div>
        <div className="gb-time">{Math.floor(remain / 60)}:{String(remain % 60).padStart(2, "0")}</div>
        <div className="gb-pct">{pct}%</div>
        <div className="gb-stars">{[0, 1, 2].map((i) => <span key={i} className={i < st ? "on" : ""}>★</span>)}</div>
        <div className="gb-loot"><span className="res gold">● {fmt(gold)}</span> <span className="res mana">● {fmt(mana)}</span></div>
        {!you && prediction && <div className="gb-pred" title="Recorded by the Proof Ledger before the attack">predicted {prediction.stars}★ {prediction.pct}%</div>}
        {!over && <button className="gbtn danger" onClick={() => s.endBattle()}>{you ? "Surrender" : "Stop"}</button>}
      </div>
      {you && !over && (
        <div className="gtroops">
          <div className="gtroops-left">{!deployed ? "Pick a unit, then click or hold on the green ring. Spells go anywhere." : SPELL[pick] ? `Casting ${SPELL[pick].name}: click the map` : "Deploying from the green ring"}</div>
          {chips.map((c) => (
            <button key={c.kind} className={`gtroop${pick === c.kind ? " on" : ""}${c.spell ? " spell" : ""}`} onClick={() => s.setPick(c.kind)} title={UNIT[c.kind]?.blurb ?? SPELL[c.kind]?.blurb}>
              <i style={{ background: c.color }} />
              <b>{c.name} <em>×{c.n}</em></b>
              <small>{c.sub}</small>
            </button>
          ))}
          {heroesOut.map((h) => (
            <button key={`ab-${h.kind}`} className="gtroop ability" disabled={h.abilityUsed || h.dead} onClick={() => s.ability(h.kind)}>
              <i style={{ background: UNIT[h.kind].color }} />
              <b>{h.kind === "warlord" ? "Rally" : "Veil"}</b>
              <small>{h.dead ? "fallen" : h.abilityUsed ? "used" : `${UNIT[h.kind].name} ability`}</small>
            </button>
          ))}
        </div>
      )}
      <AnimatePresence>
        {over && (
          <motion.div className="gresult" initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }}>
            <div className="gr-title">{you ? (st > 0 ? "VICTORY" : "DEFEAT") : st > 0 ? "YOUR BASE FELL" : "DEFENCE HELD"}</div>
            <div className="gr-stars">{[0, 1, 2].map((i) => <span key={i} className={i < st ? "on" : ""}>★</span>)}</div>
            <div className="gr-pct">{pct}% destroyed · ● {fmt(gold)} gold · ● {fmt(mana)} mana {you ? "looted" : "lost"}</div>
            {!you && prediction && <div className="gr-pct">Ledger: predicted {prediction.stars}★ {prediction.pct}%, actual {st}★ {pct}%</div>}
            <div className="gsel-actions">
              <button className="gbtn primary" onClick={() => s.endBattle()}>Return home</button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
