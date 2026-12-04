/*
 * frontend/src/game/catalog.ts - every building, troop, hero, spell and siege machine in the Proofstrike strategy
 * game. Original names and numbers: the systems follow the base-building / attack genre (ground and air, splash,
 * hidden traps, spells, heroes, siege, builders, research, loot), none of the names, art or exact stats of any game.
 * Pure data: used by src/game/sim.ts (rules, battle, AI), GameScene.tsx (3D) and GameHud.tsx.
 */

export const GRID = 50;                 // tiles per side
export const BUILD_MIN = 2;             // buildable area is [BUILD_MIN, BUILD_MAX) on both axes (46 tiles)
export const BUILD_MAX = 48;            // the outer 2-tile ring is the troop deployment zone
export const MAX_HALL = 5;
export const BATTLE_SECS = 180;

export type Category = "core" | "defense" | "wall" | "resource" | "storage" | "army" | "trap" | "builder";
export type Res = "gold" | "mana" | "dusk";
export type Targets = "ground" | "air" | "both";

export interface BuildingDef {
  kind: string;
  name: string;
  size: number;
  cat: Category;
  cost: { res: Res; amount: number };
  hp: number;                     // level 1; each level adds 30 %
  maxLevel: number;
  hall: number;                   // Command Hall level that unlocks it
  limit: number[];                // how many a base may have at hall level 1..5
  targets?: Targets;              // defences
  range?: number;                 // tiles, from the footprint edge
  minRange?: number;
  dps?: number;                   // level 1 damage per second; each level adds 25 %
  rate?: number;                  // seconds between shots (damage per shot = dps * rate)
  splash?: number;                // tiles
  hidden?: boolean;               // invisible to attackers until a troop comes within `reveal` tiles
  reveal?: number;
  produces?: { res: Res; perSec: number };
  capacity?: Partial<Record<Res, number>>;   // level 1; doubles per level
  housing?: number;               // camps: army space at level 1; +10 per level
  buildSecs: number;              // level 1 build time; upgrade to level n takes buildSecs * n
  asset: string;                  // PS_ASSET_<asset> prototype in proofstrike_battlefield.glb ("" = procedural)
  color: string;
  blurb: string;
}

const L = (...n: number[]) => n;

export const BUILDINGS: BuildingDef[] = [
  { kind: "hall", name: "Command Hall", size: 4, cat: "core", cost: { res: "gold", amount: 0 }, hp: 2400, maxLevel: 5, hall: 1, limit: L(1, 1, 1, 1, 1),
    capacity: { gold: 4000, mana: 4000, dusk: 100 }, buildSecs: 6, asset: "town_hall", color: "#FFC94D",
    blurb: "Heart of the base. Its level unlocks everything else; destroying it earns a star." },
  // defences
  { kind: "cannon", name: "Cannon", size: 3, cat: "defense", cost: { res: "gold", amount: 250 }, hp: 520, maxLevel: 5, hall: 1, limit: L(2, 2, 3, 4, 5),
    targets: "ground", range: 9, dps: 28, rate: 0.8, buildSecs: 3, asset: "cannon", color: "#4FD1FF", blurb: "Heavy shots at ground troops only." },
  { kind: "bow", name: "Bow Tower", size: 3, cat: "defense", cost: { res: "gold", amount: 300 }, hp: 460, maxLevel: 5, hall: 1, limit: L(1, 2, 3, 4, 5),
    targets: "both", range: 10, dps: 20, rate: 0.5, buildSecs: 3, asset: "archer_tower", color: "#9B6BFF", blurb: "Fast shots at ground and air, long reach." },
  { kind: "mortar", name: "Mortar", size: 3, cat: "defense", cost: { res: "gold", amount: 600 }, hp: 460, maxLevel: 5, hall: 2, limit: L(0, 1, 1, 2, 3),
    targets: "ground", range: 11, minRange: 4, dps: 10, rate: 4, splash: 1.5, buildSecs: 4, asset: "generic_defense", color: "#FF8A3D",
    blurb: "Slow splash shells on ground crowds. Blind spot within 4 tiles." },
  { kind: "lance", name: "Sky Lance", size: 3, cat: "defense", cost: { res: "gold", amount: 900 }, hp: 700, maxLevel: 5, hall: 2, limit: L(0, 1, 2, 3, 4),
    targets: "air", range: 10, dps: 90, rate: 1, buildSecs: 4, asset: "air_defense", color: "#3EE6B0", blurb: "Air only: huge damage to flying troops." },
  { kind: "spire", name: "Arcane Spire", size: 3, cat: "defense", cost: { res: "gold", amount: 1200 }, hp: 640, maxLevel: 5, hall: 3, limit: L(0, 0, 1, 2, 3),
    targets: "both", range: 7, dps: 20, rate: 1.3, splash: 1, buildSecs: 5, asset: "generic_defense", color: "#C9A7FF", blurb: "Splash bolts that shred groups of small troops." },
  { kind: "coil", name: "Storm Coil", size: 2, cat: "defense", cost: { res: "gold", amount: 1000 }, hp: 560, maxLevel: 5, hall: 3, limit: L(0, 0, 2, 3, 4),
    targets: "both", range: 7, dps: 44, rate: 0.6, hidden: true, reveal: 6, buildSecs: 5, asset: "generic_defense", color: "#7CE0FF",
    blurb: "Hidden in the ground until a troop comes close, then zaps ground and air." },
  { kind: "ballista", name: "Ballista", size: 3, cat: "defense", cost: { res: "gold", amount: 3000 }, hp: 1400, maxLevel: 5, hall: 4, limit: L(0, 0, 0, 1, 2),
    targets: "both", range: 13, dps: 40, rate: 0.25, buildSecs: 6, asset: "generic_defense", color: "#E8B23A", blurb: "Rapid bolts at very long range." },
  { kind: "pylon", name: "Arc Pylon", size: 2, cat: "defense", cost: { res: "dusk", amount: 400 }, hp: 1300, maxLevel: 5, hall: 4, limit: L(0, 0, 0, 1, 2),
    targets: "both", range: 9, dps: 30, rate: 0.2, buildSecs: 6, asset: "inferno_tower", color: "#FF5C7A",
    blurb: "Beam that ramps up the longer it holds one target: melts tanks and heroes." },
  { kind: "artillery", name: "Storm Artillery", size: 4, cat: "defense", cost: { res: "gold", amount: 8000 }, hp: 3200, maxLevel: 3, hall: 5, limit: L(0, 0, 0, 0, 1),
    targets: "both", range: 16, minRange: 7, dps: 60, rate: 5, splash: 2, buildSecs: 8, asset: "generic_defense", color: "#FF4D5E",
    blurb: "Wakes once the attacker commits a large army, then shells everything at huge range." },
  // walls and traps
  { kind: "wall", name: "Wall", size: 1, cat: "wall", cost: { res: "gold", amount: 50 }, hp: 600, maxLevel: 5, hall: 1, limit: L(25, 50, 100, 175, 300),
    buildSecs: 0, asset: "wall", color: "#8FA3BF", blurb: "Blocks ground troops: they walk around or break through. Air troops fly over." },
  { kind: "trap", name: "Spike Trap", size: 1, cat: "trap", cost: { res: "gold", amount: 100 }, hp: 1, maxLevel: 3, hall: 1, limit: L(2, 4, 6, 6, 8),
    dps: 150, buildSecs: 0, asset: "", color: "#FF4D5E", blurb: "Hidden. Hits the first ground troop that steps on it." },
  { kind: "skymine", name: "Sky Mine", size: 1, cat: "trap", cost: { res: "gold", amount: 300 }, hp: 1, maxLevel: 3, hall: 2, limit: L(0, 2, 3, 4, 5),
    dps: 600, buildSecs: 0, asset: "", color: "#FF5CC8", blurb: "Hidden. Blasts the first flying troop that passes over it." },
  { kind: "barrel", name: "Blast Barrel", size: 1, cat: "trap", cost: { res: "gold", amount: 600 }, hp: 1, maxLevel: 3, hall: 3, limit: L(0, 0, 1, 2, 3),
    dps: 240, splash: 2, buildSecs: 0, asset: "", color: "#FF8A3D", blurb: "Hidden. Big splash on a group of ground troops." },
  // economy
  { kind: "mine", name: "Gold Mine", size: 3, cat: "resource", cost: { res: "mana", amount: 150 }, hp: 400, maxLevel: 5, hall: 1, limit: L(2, 3, 4, 5, 6),
    produces: { res: "gold", perSec: 4 }, capacity: { gold: 400 }, buildSecs: 3, asset: "generic_building", color: "#FFD25A", blurb: "Produces gold." },
  { kind: "well", name: "Mana Well", size: 3, cat: "resource", cost: { res: "gold", amount: 150 }, hp: 400, maxLevel: 5, hall: 1, limit: L(2, 3, 4, 5, 6),
    produces: { res: "mana", perSec: 4 }, capacity: { mana: 400 }, buildSecs: 3, asset: "generic_building", color: "#B48CFF", blurb: "Produces mana." },
  { kind: "drill", name: "Dusk Drill", size: 3, cat: "resource", cost: { res: "mana", amount: 2000 }, hp: 600, maxLevel: 5, hall: 3, limit: L(0, 0, 1, 2, 3),
    produces: { res: "dusk", perSec: 0.4 }, capacity: { dusk: 60 }, buildSecs: 5, asset: "generic_building", color: "#5B4A8F", blurb: "Produces dusk, the rare resource for heroes and the Arc Pylon." },
  { kind: "vault", name: "Gold Vault", size: 3, cat: "storage", cost: { res: "mana", amount: 300 }, hp: 900, maxLevel: 5, hall: 1, limit: L(1, 2, 2, 3, 4),
    capacity: { gold: 3000 }, buildSecs: 3, asset: "generic_building", color: "#E8B23A", blurb: "Stores gold. Attackers steal from it." },
  { kind: "tank", name: "Mana Tank", size: 3, cat: "storage", cost: { res: "gold", amount: 300 }, hp: 900, maxLevel: 5, hall: 1, limit: L(1, 2, 2, 3, 4),
    capacity: { mana: 3000 }, buildSecs: 3, asset: "generic_building", color: "#8F5BFF", blurb: "Stores mana. Attackers steal from it." },
  { kind: "duskvault", name: "Dusk Vault", size: 3, cat: "storage", cost: { res: "mana", amount: 3000 }, hp: 1600, maxLevel: 5, hall: 3, limit: L(0, 0, 1, 1, 1),
    capacity: { dusk: 400 }, buildSecs: 5, asset: "generic_building", color: "#3B2F66", blurb: "Stores dusk." },
  { kind: "hut", name: "Builder Hut", size: 2, cat: "builder", cost: { res: "gold", amount: 1000 }, hp: 300, maxLevel: 1, hall: 1, limit: L(2, 3, 3, 4, 5),
    buildSecs: 0, asset: "generic_building", color: "#C9CED8", blurb: "Each hut is one builder: one construction or upgrade at a time." },
  // army
  { kind: "barracks", name: "Barracks", size: 3, cat: "army", cost: { res: "mana", amount: 200 }, hp: 500, maxLevel: 4, hall: 1, limit: L(1, 1, 2, 2, 2),
    buildSecs: 3, asset: "generic_building", color: "#3EE6B0", blurb: "Its level unlocks troops: 1 Brute, Ranger · 2 Breaker, Raider · 3 Titan, Glider · 4 Wyrm, Mender." },
  { kind: "camp", name: "Troop Camp", size: 4, cat: "army", cost: { res: "mana", amount: 250 }, hp: 400, maxLevel: 5, hall: 1, limit: L(1, 2, 2, 3, 4),
    housing: 20, buildSecs: 3, asset: "generic_building", color: "#2FB38A", blurb: "Houses your trained army (+10 space per level)." },
  { kind: "forge", name: "Spell Forge", size: 3, cat: "army", cost: { res: "mana", amount: 1500 }, hp: 500, maxLevel: 3, hall: 2, limit: L(0, 1, 1, 1, 1),
    buildSecs: 4, asset: "generic_building", color: "#FF5CC8", blurb: "Brews spells. Level 1 Bolt, Mend · 2 Surge, Leap · 3 Frost. Holds 3/5/7 spell space." },
  { kind: "lab", name: "Research Lab", size: 3, cat: "army", cost: { res: "mana", amount: 1200 }, hp: 500, maxLevel: 3, hall: 2, limit: L(0, 1, 1, 1, 1),
    buildSecs: 4, asset: "generic_building", color: "#7CE0FF", blurb: "Researches stronger troops and spells (up to its level)." },
  { kind: "keep", name: "Ally Keep", size: 3, cat: "army", cost: { res: "gold", amount: 2000 }, hp: 1500, maxLevel: 3, hall: 2, limit: L(0, 1, 1, 1, 1),
    buildSecs: 4, asset: "generic_building", color: "#B49A6A", blurb: "Sturdy keep. When attackers come within 6 tiles, its guards come out to fight." },
  { kind: "altar", name: "Warlord Altar", size: 3, cat: "army", cost: { res: "dusk", amount: 100 }, hp: 400, maxLevel: 5, hall: 3, limit: L(0, 0, 1, 1, 1),
    buildSecs: 5, asset: "generic_building", color: "#FF6B6B", blurb: "Home of the Warlord hero. Upgrading it levels the hero up." },
  { kind: "altar2", name: "Huntress Altar", size: 3, cat: "army", cost: { res: "dusk", amount: 200 }, hp: 400, maxLevel: 5, hall: 4, limit: L(0, 0, 0, 1, 1),
    buildSecs: 5, asset: "generic_building", color: "#7CE07C", blurb: "Home of the Huntress hero. Upgrading it levels the hero up." },
  { kind: "yard", name: "Siege Yard", size: 3, cat: "army", cost: { res: "mana", amount: 4000 }, hp: 900, maxLevel: 1, hall: 4, limit: L(0, 0, 0, 1, 1),
    buildSecs: 6, asset: "generic_building", color: "#A0785A", blurb: "Builds the Siege Ram: it drives straight for the Command Hall, carrying Brutes." },
];

export const DEF: Record<string, BuildingDef> = Object.fromEntries(BUILDINGS.map((b) => [b.kind, b]));

export const hpAt = (d: BuildingDef, level: number) => Math.round(d.hp * (1 + 0.3 * (level - 1)));
export const dpsAt = (d: BuildingDef, level: number) => (d.dps ?? 0) * (1 + 0.25 * (level - 1));
export const capAt = (d: BuildingDef, res: Res, level: number) => (d.capacity?.[res] ?? 0) * 2 ** (level - 1);
export const prodAt = (d: BuildingDef, level: number) => (d.produces?.perSec ?? 0) * 1.5 ** (level - 1);
export const housingAt = (d: BuildingDef, level: number) => (d.housing ? d.housing + 10 * (level - 1) : 0);
export const limitAt = (d: BuildingDef, hall: number) => d.limit[Math.max(1, Math.min(MAX_HALL, hall)) - 1];
/** Cost of upgrading to `level + 1` (the hall's own table is steeper). */
export const upgradeCostOf = (d: BuildingDef, level: number) =>
  d.kind === "hall" ? [0, 1000, 4000, 12000, 30000][level] ?? Infinity : Math.round(Math.max(d.cost.amount, 100) * 1.6 ** level);

/* ------------------------------------------------------------------ troops, heroes, siege */

export interface TroopDef {
  kind: string;
  name: string;
  hp: number;
  dps: number;
  rate: number;         // seconds between hits
  speed: number;        // tiles / second
  range: number;        // tiles
  housing: number;
  air: boolean;
  prefers: "any" | "defense" | "wall" | "resource" | "hall";
  wallMult?: number;    // damage multiplier against walls
  resMult?: number;     // damage multiplier against resource buildings
  splash?: number;      // tiles (hits all buildings in it)
  heal?: number;        // hp / second to nearby ground troops (Mender)
  suicide?: boolean;    // Breaker: one blast, then gone
  barracks: number;     // barracks level that unlocks it (0 = hero / siege)
  cost: { res: Res; amount: number };
  color: string;
  scale: number;
  blurb: string;
}

export const TROOPS: TroopDef[] = [
  { kind: "brute", name: "Brute", hp: 260, dps: 26, rate: 1, speed: 2.0, range: 0.8, housing: 1, air: false, prefers: "any", barracks: 1,
    cost: { res: "mana", amount: 25 }, color: "#E8A33D", scale: 0.42, blurb: "Sturdy melee fighter: hits the nearest building." },
  { kind: "ranger", name: "Ranger", hp: 110, dps: 21, rate: 1, speed: 2.4, range: 3.5, housing: 1, air: false, prefers: "any", barracks: 1,
    cost: { res: "mana", amount: 50 }, color: "#7CE07C", scale: 0.36, blurb: "Shoots from range, even over walls." },
  { kind: "breaker", name: "Breaker", hp: 50, dps: 22, rate: 1, speed: 3.0, range: 0.8, housing: 2, air: false, prefers: "wall", wallMult: 40, splash: 1.5, suicide: true,
    barracks: 2, cost: { res: "mana", amount: 100 }, color: "#FF6B6B", scale: 0.34, blurb: "Runs at the nearest wall and blows a hole in it (one use)." },
  { kind: "raider", name: "Raider", hp: 140, dps: 22, rate: 1, speed: 3.4, range: 0.8, housing: 1, air: false, prefers: "resource", resMult: 2, barracks: 2,
    cost: { res: "mana", amount: 40 }, color: "#5ECF6A", scale: 0.34, blurb: "Fast; goes for resource buildings and loots double." },
  { kind: "titan", name: "Titan", hp: 1700, dps: 40, rate: 2, speed: 1.1, range: 1, housing: 5, air: false, prefers: "defense", barracks: 3,
    cost: { res: "mana", amount: 250 }, color: "#6FA8FF", scale: 0.7, blurb: "Slow tank that only hunts defences." },
  { kind: "glider", name: "Glider", hp: 560, dps: 100, rate: 2, speed: 1.3, range: 0.5, housing: 5, air: true, prefers: "defense", splash: 1.2, barracks: 3,
    cost: { res: "mana", amount: 300 }, color: "#FFB86B", scale: 0.6, blurb: "Flying bomber that drifts onto defences. Weak to the Sky Lance." },
  { kind: "wyrm", name: "Wyrm", hp: 2700, dps: 150, rate: 1.5, speed: 1.6, range: 2.5, housing: 20, air: true, prefers: "any", splash: 1, barracks: 4,
    cost: { res: "mana", amount: 1600 }, color: "#B85CFF", scale: 0.95, blurb: "Huge flyer breathing splash fire on whatever is nearest." },
  { kind: "mender", name: "Mender", hp: 700, dps: 0, rate: 1, speed: 1.8, range: 0, housing: 14, air: true, prefers: "any", heal: 55, barracks: 4,
    cost: { res: "mana", amount: 1200 }, color: "#FFF3A8", scale: 0.6, blurb: "Flies behind your ground army, healing everyone near it." },
];
export const HEROES: TroopDef[] = [
  { kind: "warlord", name: "Warlord", hp: 1500, dps: 95, rate: 1.2, speed: 1.6, range: 1, housing: 0, air: false, prefers: "any", barracks: 0,
    cost: { res: "dusk", amount: 0 }, color: "#FFD25A", scale: 0.85, blurb: "Melee hero. Ability Rally: heals, enrages and calls four Brutes." },
  { kind: "huntress", name: "Huntress", hp: 800, dps: 120, rate: 0.8, speed: 1.8, range: 5, housing: 0, air: false, prefers: "any", barracks: 0,
    cost: { res: "dusk", amount: 0 }, color: "#7CE07C", scale: 0.75, blurb: "Ranged hero. Ability Veil: turns invisible, heals and doubles damage." },
];
export const SIEGES: TroopDef[] = [
  { kind: "ram", name: "Siege Ram", hp: 3000, dps: 120, rate: 1, speed: 1.2, range: 1, housing: 0, air: false, prefers: "hall", wallMult: 20, barracks: 0,
    cost: { res: "mana", amount: 1000 }, color: "#A0785A", scale: 0.9, blurb: "Drives straight for the Command Hall, smashing walls; releases 6 Brutes when it breaks." },
];
export const HERO_ALTAR: Record<string, string> = { warlord: "altar", huntress: "altar2" };

export const UNIT: Record<string, TroopDef> = Object.fromEntries([...TROOPS, ...HEROES, ...SIEGES].map((t) => [t.kind, t]));
export const TROOP: Record<string, TroopDef> = Object.fromEntries(TROOPS.map((t) => [t.kind, t]));

/** research level multiplier (Research Lab): +20 % hp and damage per level */
export const researchMult = (level: number) => 1 + 0.2 * (level - 1);

/* ------------------------------------------------------------------ spells */

export interface SpellDef {
  kind: string; name: string; housing: number; forge: number; radius: number; secs: number;
  cost: { res: Res; amount: number }; color: string; blurb: string;
}
export const SPELLS: SpellDef[] = [
  { kind: "bolt", name: "Bolt", housing: 1, forge: 1, radius: 2, secs: 0.6, cost: { res: "mana", amount: 150 }, color: "#9FD8FF", blurb: "Three lightning strikes on buildings (480 damage)." },
  { kind: "mend", name: "Mend", housing: 2, forge: 1, radius: 4, secs: 10, cost: { res: "mana", amount: 250 }, color: "#FFE066", blurb: "Heals your troops inside the ring (45 hp/s)." },
  { kind: "surge", name: "Surge", housing: 2, forge: 2, radius: 4, secs: 10, cost: { res: "mana", amount: 300 }, color: "#C77DFF", blurb: "Troops inside hit 80 % harder and move 50 % faster." },
  { kind: "leap", name: "Leap", housing: 2, forge: 2, radius: 3.5, secs: 15, cost: { res: "mana", amount: 250 }, color: "#5CF0A0", blurb: "Ground troops jump straight over walls inside the ring." },
  { kind: "frost", name: "Frost", housing: 1, forge: 3, radius: 3, secs: 4, cost: { res: "mana", amount: 350 }, color: "#8AF2FF", blurb: "Freezes defences and traps inside for 4 seconds." },
];
export const SPELL: Record<string, SpellDef> = Object.fromEntries(SPELLS.map((s) => [s.kind, s]));
export const forgeSpace = (level: number) => (level <= 0 ? 0 : [3, 5, 7][level - 1]);
