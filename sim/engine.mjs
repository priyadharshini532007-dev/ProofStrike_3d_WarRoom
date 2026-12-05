const L = (...n) => n;
const BUILDINGS = [
	{
		kind: "hall",
		name: "Command Hall",
		size: 4,
		cat: "core",
		cost: {
			res: "gold",
			amount: 0
		},
		hp: 2400,
		maxLevel: 5,
		hall: 1,
		limit: L(1, 1, 1, 1, 1),
		capacity: {
			gold: 4e3,
			mana: 4e3,
			dusk: 100
		},
		buildSecs: 6,
		asset: "town_hall",
		color: "#FFC94D",
		blurb: "Heart of the base. Its level unlocks everything else; destroying it earns a star."
	},
	{
		kind: "cannon",
		name: "Cannon",
		size: 3,
		cat: "defense",
		cost: {
			res: "gold",
			amount: 250
		},
		hp: 520,
		maxLevel: 5,
		hall: 1,
		limit: L(2, 2, 3, 4, 5),
		targets: "ground",
		range: 9,
		dps: 28,
		rate: .8,
		buildSecs: 3,
		asset: "cannon",
		color: "#4FD1FF",
		blurb: "Heavy shots at ground troops only."
	},
	{
		kind: "bow",
		name: "Bow Tower",
		size: 3,
		cat: "defense",
		cost: {
			res: "gold",
			amount: 300
		},
		hp: 460,
		maxLevel: 5,
		hall: 1,
		limit: L(1, 2, 3, 4, 5),
		targets: "both",
		range: 10,
		dps: 20,
		rate: .5,
		buildSecs: 3,
		asset: "archer_tower",
		color: "#9B6BFF",
		blurb: "Fast shots at ground and air, long reach."
	},
	{
		kind: "mortar",
		name: "Mortar",
		size: 3,
		cat: "defense",
		cost: {
			res: "gold",
			amount: 600
		},
		hp: 460,
		maxLevel: 5,
		hall: 2,
		limit: L(0, 1, 1, 2, 3),
		targets: "ground",
		range: 11,
		minRange: 4,
		dps: 10,
		rate: 4,
		splash: 1.5,
		buildSecs: 4,
		asset: "generic_defense",
		color: "#FF8A3D",
		blurb: "Slow splash shells on ground crowds. Blind spot within 4 tiles."
	},
	{
		kind: "lance",
		name: "Sky Lance",
		size: 3,
		cat: "defense",
		cost: {
			res: "gold",
			amount: 900
		},
		hp: 700,
		maxLevel: 5,
		hall: 2,
		limit: L(0, 1, 2, 3, 4),
		targets: "air",
		range: 10,
		dps: 90,
		rate: 1,
		buildSecs: 4,
		asset: "air_defense",
		color: "#3EE6B0",
		blurb: "Air only: huge damage to flying troops."
	},
	{
		kind: "spire",
		name: "Arcane Spire",
		size: 3,
		cat: "defense",
		cost: {
			res: "gold",
			amount: 1200
		},
		hp: 640,
		maxLevel: 5,
		hall: 3,
		limit: L(0, 0, 1, 2, 3),
		targets: "both",
		range: 7,
		dps: 20,
		rate: 1.3,
		splash: 1,
		buildSecs: 5,
		asset: "generic_defense",
		color: "#C9A7FF",
		blurb: "Splash bolts that shred groups of small troops."
	},
	{
		kind: "coil",
		name: "Storm Coil",
		size: 2,
		cat: "defense",
		cost: {
			res: "gold",
			amount: 1e3
		},
		hp: 560,
		maxLevel: 5,
		hall: 3,
		limit: L(0, 0, 2, 3, 4),
		targets: "both",
		range: 7,
		dps: 44,
		rate: .6,
		hidden: true,
		reveal: 6,
		buildSecs: 5,
		asset: "generic_defense",
		color: "#7CE0FF",
		blurb: "Hidden in the ground until a troop comes close, then zaps ground and air."
	},
	{
		kind: "ballista",
		name: "Ballista",
		size: 3,
		cat: "defense",
		cost: {
			res: "gold",
			amount: 3e3
		},
		hp: 1400,
		maxLevel: 5,
		hall: 4,
		limit: L(0, 0, 0, 1, 2),
		targets: "both",
		range: 13,
		dps: 40,
		rate: .25,
		buildSecs: 6,
		asset: "generic_defense",
		color: "#E8B23A",
		blurb: "Rapid bolts at very long range."
	},
	{
		kind: "pylon",
		name: "Arc Pylon",
		size: 2,
		cat: "defense",
		cost: {
			res: "dusk",
			amount: 400
		},
		hp: 1300,
		maxLevel: 5,
		hall: 4,
		limit: L(0, 0, 0, 1, 2),
		targets: "both",
		range: 9,
		dps: 30,
		rate: .2,
		buildSecs: 6,
		asset: "inferno_tower",
		color: "#FF5C7A",
		blurb: "Beam that ramps up the longer it holds one target: melts tanks and heroes."
	},
	{
		kind: "artillery",
		name: "Storm Artillery",
		size: 4,
		cat: "defense",
		cost: {
			res: "gold",
			amount: 8e3
		},
		hp: 3200,
		maxLevel: 3,
		hall: 5,
		limit: L(0, 0, 0, 0, 1),
		targets: "both",
		range: 16,
		minRange: 7,
		dps: 60,
		rate: 5,
		splash: 2,
		buildSecs: 8,
		asset: "generic_defense",
		color: "#FF4D5E",
		blurb: "Wakes once the attacker commits a large army, then shells everything at huge range."
	},
	{
		kind: "wall",
		name: "Wall",
		size: 1,
		cat: "wall",
		cost: {
			res: "gold",
			amount: 50
		},
		hp: 600,
		maxLevel: 5,
		hall: 1,
		limit: L(25, 50, 100, 175, 300),
		buildSecs: 0,
		asset: "wall",
		color: "#8FA3BF",
		blurb: "Blocks ground troops: they walk around or break through. Air troops fly over."
	},
	{
		kind: "trap",
		name: "Spike Trap",
		size: 1,
		cat: "trap",
		cost: {
			res: "gold",
			amount: 100
		},
		hp: 1,
		maxLevel: 3,
		hall: 1,
		limit: L(2, 4, 6, 6, 8),
		dps: 150,
		buildSecs: 0,
		asset: "",
		color: "#FF4D5E",
		blurb: "Hidden. Hits the first ground troop that steps on it."
	},
	{
		kind: "skymine",
		name: "Sky Mine",
		size: 1,
		cat: "trap",
		cost: {
			res: "gold",
			amount: 300
		},
		hp: 1,
		maxLevel: 3,
		hall: 2,
		limit: L(0, 2, 3, 4, 5),
		dps: 600,
		buildSecs: 0,
		asset: "",
		color: "#FF5CC8",
		blurb: "Hidden. Blasts the first flying troop that passes over it."
	},
	{
		kind: "barrel",
		name: "Blast Barrel",
		size: 1,
		cat: "trap",
		cost: {
			res: "gold",
			amount: 600
		},
		hp: 1,
		maxLevel: 3,
		hall: 3,
		limit: L(0, 0, 1, 2, 3),
		dps: 240,
		splash: 2,
		buildSecs: 0,
		asset: "",
		color: "#FF8A3D",
		blurb: "Hidden. Big splash on a group of ground troops."
	},
	{
		kind: "mine",
		name: "Gold Mine",
		size: 3,
		cat: "resource",
		cost: {
			res: "mana",
			amount: 150
		},
		hp: 400,
		maxLevel: 5,
		hall: 1,
		limit: L(2, 3, 4, 5, 6),
		produces: {
			res: "gold",
			perSec: 4
		},
		capacity: { gold: 400 },
		buildSecs: 3,
		asset: "generic_building",
		color: "#FFD25A",
		blurb: "Produces gold."
	},
	{
		kind: "well",
		name: "Mana Well",
		size: 3,
		cat: "resource",
		cost: {
			res: "gold",
			amount: 150
		},
		hp: 400,
		maxLevel: 5,
		hall: 1,
		limit: L(2, 3, 4, 5, 6),
		produces: {
			res: "mana",
			perSec: 4
		},
		capacity: { mana: 400 },
		buildSecs: 3,
		asset: "generic_building",
		color: "#B48CFF",
		blurb: "Produces mana."
	},
	{
		kind: "drill",
		name: "Dusk Drill",
		size: 3,
		cat: "resource",
		cost: {
			res: "mana",
			amount: 2e3
		},
		hp: 600,
		maxLevel: 5,
		hall: 3,
		limit: L(0, 0, 1, 2, 3),
		produces: {
			res: "dusk",
			perSec: .4
		},
		capacity: { dusk: 60 },
		buildSecs: 5,
		asset: "generic_building",
		color: "#5B4A8F",
		blurb: "Produces dusk, the rare resource for heroes and the Arc Pylon."
	},
	{
		kind: "vault",
		name: "Gold Vault",
		size: 3,
		cat: "storage",
		cost: {
			res: "mana",
			amount: 300
		},
		hp: 900,
		maxLevel: 5,
		hall: 1,
		limit: L(1, 2, 2, 3, 4),
		capacity: { gold: 3e3 },
		buildSecs: 3,
		asset: "generic_building",
		color: "#E8B23A",
		blurb: "Stores gold. Attackers steal from it."
	},
	{
		kind: "tank",
		name: "Mana Tank",
		size: 3,
		cat: "storage",
		cost: {
			res: "gold",
			amount: 300
		},
		hp: 900,
		maxLevel: 5,
		hall: 1,
		limit: L(1, 2, 2, 3, 4),
		capacity: { mana: 3e3 },
		buildSecs: 3,
		asset: "generic_building",
		color: "#8F5BFF",
		blurb: "Stores mana. Attackers steal from it."
	},
	{
		kind: "duskvault",
		name: "Dusk Vault",
		size: 3,
		cat: "storage",
		cost: {
			res: "mana",
			amount: 3e3
		},
		hp: 1600,
		maxLevel: 5,
		hall: 3,
		limit: L(0, 0, 1, 1, 1),
		capacity: { dusk: 400 },
		buildSecs: 5,
		asset: "generic_building",
		color: "#3B2F66",
		blurb: "Stores dusk."
	},
	{
		kind: "hut",
		name: "Builder Hut",
		size: 2,
		cat: "builder",
		cost: {
			res: "gold",
			amount: 1e3
		},
		hp: 300,
		maxLevel: 1,
		hall: 1,
		limit: L(2, 3, 3, 4, 5),
		buildSecs: 0,
		asset: "generic_building",
		color: "#C9CED8",
		blurb: "Each hut is one builder: one construction or upgrade at a time."
	},
	{
		kind: "barracks",
		name: "Barracks",
		size: 3,
		cat: "army",
		cost: {
			res: "mana",
			amount: 200
		},
		hp: 500,
		maxLevel: 4,
		hall: 1,
		limit: L(1, 1, 2, 2, 2),
		buildSecs: 3,
		asset: "generic_building",
		color: "#3EE6B0",
		blurb: "Its level unlocks troops: 1 Brute, Ranger · 2 Breaker, Raider · 3 Titan, Glider · 4 Wyrm, Mender."
	},
	{
		kind: "camp",
		name: "Troop Camp",
		size: 4,
		cat: "army",
		cost: {
			res: "mana",
			amount: 250
		},
		hp: 400,
		maxLevel: 5,
		hall: 1,
		limit: L(1, 2, 2, 3, 4),
		housing: 20,
		buildSecs: 3,
		asset: "generic_building",
		color: "#2FB38A",
		blurb: "Houses your trained army (+10 space per level)."
	},
	{
		kind: "forge",
		name: "Spell Forge",
		size: 3,
		cat: "army",
		cost: {
			res: "mana",
			amount: 1500
		},
		hp: 500,
		maxLevel: 3,
		hall: 2,
		limit: L(0, 1, 1, 1, 1),
		buildSecs: 4,
		asset: "generic_building",
		color: "#FF5CC8",
		blurb: "Brews spells. Level 1 Bolt, Mend · 2 Surge, Leap · 3 Frost. Holds 3/5/7 spell space."
	},
	{
		kind: "lab",
		name: "Research Lab",
		size: 3,
		cat: "army",
		cost: {
			res: "mana",
			amount: 1200
		},
		hp: 500,
		maxLevel: 3,
		hall: 2,
		limit: L(0, 1, 1, 1, 1),
		buildSecs: 4,
		asset: "generic_building",
		color: "#7CE0FF",
		blurb: "Researches stronger troops and spells (up to its level)."
	},
	{
		kind: "keep",
		name: "Ally Keep",
		size: 3,
		cat: "army",
		cost: {
			res: "gold",
			amount: 2e3
		},
		hp: 1500,
		maxLevel: 3,
		hall: 2,
		limit: L(0, 1, 1, 1, 1),
		buildSecs: 4,
		asset: "generic_building",
		color: "#B49A6A",
		blurb: "Sturdy keep. When attackers come within 6 tiles, its guards come out to fight."
	},
	{
		kind: "altar",
		name: "Warlord Altar",
		size: 3,
		cat: "army",
		cost: {
			res: "dusk",
			amount: 100
		},
		hp: 400,
		maxLevel: 5,
		hall: 3,
		limit: L(0, 0, 1, 1, 1),
		buildSecs: 5,
		asset: "generic_building",
		color: "#FF6B6B",
		blurb: "Home of the Warlord hero. Upgrading it levels the hero up."
	},
	{
		kind: "altar2",
		name: "Huntress Altar",
		size: 3,
		cat: "army",
		cost: {
			res: "dusk",
			amount: 200
		},
		hp: 400,
		maxLevel: 5,
		hall: 4,
		limit: L(0, 0, 0, 1, 1),
		buildSecs: 5,
		asset: "generic_building",
		color: "#7CE07C",
		blurb: "Home of the Huntress hero. Upgrading it levels the hero up."
	},
	{
		kind: "yard",
		name: "Siege Yard",
		size: 3,
		cat: "army",
		cost: {
			res: "mana",
			amount: 4e3
		},
		hp: 900,
		maxLevel: 1,
		hall: 4,
		limit: L(0, 0, 0, 1, 1),
		buildSecs: 6,
		asset: "generic_building",
		color: "#A0785A",
		blurb: "Builds the Siege Ram: it drives straight for the Command Hall, carrying Brutes."
	}
];
const DEF = Object.fromEntries(BUILDINGS.map((b) => [b.kind, b]));
const hpAt = (d, level) => Math.round(d.hp * (1 + .3 * (level - 1)));
const dpsAt = (d, level) => (d.dps ?? 0) * (1 + .25 * (level - 1));
const capAt = (d, res, level) => (d.capacity?.[res] ?? 0) * 2 ** (level - 1);
const housingAt = (d, level) => d.housing ? d.housing + 10 * (level - 1) : 0;
const limitAt = (d, hall) => d.limit[Math.max(1, Math.min(5, hall)) - 1];
/** Cost of upgrading to `level + 1` (the hall's own table is steeper). */
const upgradeCostOf = (d, level) => d.kind === "hall" ? [
	0,
	1e3,
	4e3,
	12e3,
	3e4
][level] ?? 1e400 : Math.round(Math.max(d.cost.amount, 100) * 1.6 ** level);
const TROOPS = [
	{
		kind: "brute",
		name: "Brute",
		hp: 260,
		dps: 26,
		rate: 1,
		speed: 2,
		range: .8,
		housing: 1,
		air: false,
		prefers: "any",
		barracks: 1,
		cost: {
			res: "mana",
			amount: 25
		},
		color: "#E8A33D",
		scale: .42,
		blurb: "Sturdy melee fighter: hits the nearest building."
	},
	{
		kind: "ranger",
		name: "Ranger",
		hp: 110,
		dps: 21,
		rate: 1,
		speed: 2.4,
		range: 3.5,
		housing: 1,
		air: false,
		prefers: "any",
		barracks: 1,
		cost: {
			res: "mana",
			amount: 50
		},
		color: "#7CE07C",
		scale: .36,
		blurb: "Shoots from range, even over walls."
	},
	{
		kind: "breaker",
		name: "Breaker",
		hp: 50,
		dps: 22,
		rate: 1,
		speed: 3,
		range: .8,
		housing: 2,
		air: false,
		prefers: "wall",
		wallMult: 40,
		splash: 1.5,
		suicide: true,
		barracks: 2,
		cost: {
			res: "mana",
			amount: 100
		},
		color: "#FF6B6B",
		scale: .34,
		blurb: "Runs at the nearest wall and blows a hole in it (one use)."
	},
	{
		kind: "raider",
		name: "Raider",
		hp: 140,
		dps: 22,
		rate: 1,
		speed: 3.4,
		range: .8,
		housing: 1,
		air: false,
		prefers: "resource",
		resMult: 2,
		barracks: 2,
		cost: {
			res: "mana",
			amount: 40
		},
		color: "#5ECF6A",
		scale: .34,
		blurb: "Fast; goes for resource buildings and loots double."
	},
	{
		kind: "titan",
		name: "Titan",
		hp: 1700,
		dps: 40,
		rate: 2,
		speed: 1.1,
		range: 1,
		housing: 5,
		air: false,
		prefers: "defense",
		barracks: 3,
		cost: {
			res: "mana",
			amount: 250
		},
		color: "#6FA8FF",
		scale: .7,
		blurb: "Slow tank that only hunts defences."
	},
	{
		kind: "glider",
		name: "Glider",
		hp: 560,
		dps: 100,
		rate: 2,
		speed: 1.3,
		range: .5,
		housing: 5,
		air: true,
		prefers: "defense",
		splash: 1.2,
		barracks: 3,
		cost: {
			res: "mana",
			amount: 300
		},
		color: "#FFB86B",
		scale: .6,
		blurb: "Flying bomber that drifts onto defences. Weak to the Sky Lance."
	},
	{
		kind: "wyrm",
		name: "Wyrm",
		hp: 2700,
		dps: 150,
		rate: 1.5,
		speed: 1.6,
		range: 2.5,
		housing: 20,
		air: true,
		prefers: "any",
		splash: 1,
		barracks: 4,
		cost: {
			res: "mana",
			amount: 1600
		},
		color: "#B85CFF",
		scale: .95,
		blurb: "Huge flyer breathing splash fire on whatever is nearest."
	},
	{
		kind: "mender",
		name: "Mender",
		hp: 700,
		dps: 0,
		rate: 1,
		speed: 1.8,
		range: 0,
		housing: 14,
		air: true,
		prefers: "any",
		heal: 55,
		barracks: 4,
		cost: {
			res: "mana",
			amount: 1200
		},
		color: "#FFF3A8",
		scale: .6,
		blurb: "Flies behind your ground army, healing everyone near it."
	}
];
const HEROES = [{
	kind: "warlord",
	name: "Warlord",
	hp: 1500,
	dps: 95,
	rate: 1.2,
	speed: 1.6,
	range: 1,
	housing: 0,
	air: false,
	prefers: "any",
	barracks: 0,
	cost: {
		res: "dusk",
		amount: 0
	},
	color: "#FFD25A",
	scale: .85,
	blurb: "Melee hero. Ability Rally: heals, enrages and calls four Brutes."
}, {
	kind: "huntress",
	name: "Huntress",
	hp: 800,
	dps: 120,
	rate: .8,
	speed: 1.8,
	range: 5,
	housing: 0,
	air: false,
	prefers: "any",
	barracks: 0,
	cost: {
		res: "dusk",
		amount: 0
	},
	color: "#7CE07C",
	scale: .75,
	blurb: "Ranged hero. Ability Veil: turns invisible, heals and doubles damage."
}];
const SIEGES = [{
	kind: "ram",
	name: "Siege Ram",
	hp: 3e3,
	dps: 120,
	rate: 1,
	speed: 1.2,
	range: 1,
	housing: 0,
	air: false,
	prefers: "hall",
	wallMult: 20,
	barracks: 0,
	cost: {
		res: "mana",
		amount: 1e3
	},
	color: "#A0785A",
	scale: .9,
	blurb: "Drives straight for the Command Hall, smashing walls; releases 6 Brutes when it breaks."
}];
const HERO_ALTAR = {
	warlord: "altar",
	huntress: "altar2"
};
const UNIT = Object.fromEntries([
	...TROOPS,
	...HEROES,
	...SIEGES
].map((t) => [t.kind, t]));
const TROOP = Object.fromEntries(TROOPS.map((t) => [t.kind, t]));
/** research level multiplier (Research Lab): +20 % hp and damage per level */
const researchMult = (level) => 1 + .2 * (level - 1);
const SPELLS = [
	{
		kind: "bolt",
		name: "Bolt",
		housing: 1,
		forge: 1,
		radius: 2,
		secs: .6,
		cost: {
			res: "mana",
			amount: 150
		},
		color: "#9FD8FF",
		blurb: "Three lightning strikes on buildings (480 damage)."
	},
	{
		kind: "mend",
		name: "Mend",
		housing: 2,
		forge: 1,
		radius: 4,
		secs: 10,
		cost: {
			res: "mana",
			amount: 250
		},
		color: "#FFE066",
		blurb: "Heals your troops inside the ring (45 hp/s)."
	},
	{
		kind: "surge",
		name: "Surge",
		housing: 2,
		forge: 2,
		radius: 4,
		secs: 10,
		cost: {
			res: "mana",
			amount: 300
		},
		color: "#C77DFF",
		blurb: "Troops inside hit 80 % harder and move 50 % faster."
	},
	{
		kind: "leap",
		name: "Leap",
		housing: 2,
		forge: 2,
		radius: 3.5,
		secs: 15,
		cost: {
			res: "mana",
			amount: 250
		},
		color: "#5CF0A0",
		blurb: "Ground troops jump straight over walls inside the ring."
	},
	{
		kind: "frost",
		name: "Frost",
		housing: 1,
		forge: 3,
		radius: 3,
		secs: 4,
		cost: {
			res: "mana",
			amount: 350
		},
		color: "#8AF2FF",
		blurb: "Freezes defences and traps inside for 4 seconds."
	}
];
const SPELL = Object.fromEntries(SPELLS.map((s) => [s.kind, s]));
const forgeSpace = (level) => level <= 0 ? 0 : [
	3,
	5,
	7
][level - 1];
// src/game/base.ts
const isReady = (b, now) => now >= b.readyAt;
const hallLevel = (base) => base.buildings.find((b) => b.kind === "hall")?.level ?? 1;
function emptyBase(owner) {
	return {
		owner,
		buildings: [],
		gold: 3e3,
		mana: 3e3,
		dusk: 0,
		nextId: 1
	};
}
/** New player: a Command Hall in the middle, two Builder Huts, and resources to build around them. */
function starterBase() {
	const b = emptyBase("player");
	b.buildings.push({
		id: "P1",
		kind: "hall",
		x: 23,
		y: 23,
		rot: 0,
		level: 1,
		readyAt: 0,
		buildStart: 0
	}, {
		id: "P2",
		kind: "hut",
		x: 20,
		y: 24,
		rot: 0,
		level: 1,
		readyAt: 0,
		buildStart: 0
	}, {
		id: "P3",
		kind: "hut",
		x: 28,
		y: 24,
		rot: 0,
		level: 1,
		readyAt: 0,
		buildStart: 0
	});
	b.nextId = 4;
	return b;
}
function count(base, kind) {
	return base.buildings.filter((b) => b.kind === kind).length;
}
/** Can a `kind` building go with its min corner at (x, y)? `ignoreId` lets a building be moved onto its own tiles. */
function canPlace(base, kind, x, y, ignoreId) {
	const d = DEF[kind];
	if (!d) return {
		ok: false,
		reason: "unknown building"
	};
	if (x < 2 || y < 2 || x + d.size > 48 || y + d.size > 48) return {
		ok: false,
		reason: "outside the base area (the outer ring is for deploying troops)"
	};
	for (const o of base.buildings) {
		if (o.id === ignoreId) continue;
		const s = DEF[o.kind].size;
		if (x < o.x + s && o.x < x + d.size && y < o.y + s && o.y < y + d.size) return {
			ok: false,
			reason: `overlaps ${DEF[o.kind].name}`
		};
	}
	return { ok: true };
}
/** Builders: one per Builder Hut. A builder is busy while a building it started is still under construction. */
function builders(base, now) {
	const total = Math.max(1, count(base, "hut"));
	const busy = base.buildings.filter((b) => b.readyAt > now && DEF[b.kind].buildSecs > 0).length;
	return {
		total,
		busy,
		free: Math.max(0, total - busy)
	};
}
function place(base, kind, x, y, rot, now, opts = {}) {
	const d = DEF[kind];
	if (!d) return {
		ok: false,
		reason: "unknown building"
	};
	const hall = hallLevel(base);
	if (!opts.noLimit) {
		if (kind !== "hall" && d.hall > hall) return {
			ok: false,
			reason: `needs Command Hall level ${d.hall}`
		};
		const lim = limitAt(d, hall);
		if (count(base, kind) >= lim) return {
			ok: false,
			reason: lim ? `limit reached: ${lim} ${d.name} at Hall ${hall}` : `needs a higher Command Hall`
		};
	}
	const chk = canPlace(base, kind, x, y);
	if (!chk.ok) return chk;
	if (!opts.free && base[d.cost.res] < d.cost.amount) return {
		ok: false,
		reason: `not enough ${d.cost.res} (${d.cost.amount} needed)`
	};
	if (!opts.free && d.buildSecs > 0 && builders(base, now).free === 0) return {
		ok: false,
		reason: "all builders are busy"
	};
	const id = `${base.owner === "player" ? "P" : "R"}${base.nextId}`;
	const level = opts.level ?? 1;
	const secs = opts.free ? 0 : d.buildSecs;
	const b = {
		id,
		kind,
		x,
		y,
		rot: rot & 3,
		level,
		buildStart: now,
		readyAt: now + secs
	};
	return {
		ok: true,
		id,
		base: {
			...base,
			nextId: base.nextId + 1,
			buildings: [...base.buildings, b],
			[d.cost.res]: base[d.cost.res] - (opts.free ? 0 : d.cost.amount)
		}
	};
}
function move(base, id, x, y, rot) {
	const b = base.buildings.find((o) => o.id === id);
	if (!b) return {
		ok: false,
		reason: "no such building"
	};
	const chk = canPlace(base, b.kind, x, y, id);
	if (!chk.ok) return chk;
	return {
		ok: true,
		base: {
			...base,
			buildings: base.buildings.map((o) => o.id === id ? {
				...o,
				x,
				y,
				rot: rot & 3
			} : o)
		}
	};
}
const upgradeRes = (b) => b.kind === "hall" || DEF[b.kind].cat === "wall" ? "gold" : DEF[b.kind].cost.res;
const upgradeCost = (b) => upgradeCostOf(DEF[b.kind], b.level);
function upgrade(base, id, now) {
	const b = base.buildings.find((o) => o.id === id);
	if (!b) return {
		ok: false,
		reason: "no such building"
	};
	const d = DEF[b.kind];
	if (b.level >= d.maxLevel) return {
		ok: false,
		reason: "already at max level"
	};
	if (!isReady(b, now)) return {
		ok: false,
		reason: "still under construction"
	};
	if (b.kind !== "hall" && b.level >= hallLevel(base)) return {
		ok: false,
		reason: `upgrade the Command Hall first (level ${b.level + 1} needs Hall ${b.level + 1})`
	};
	if (d.buildSecs > 0 && builders(base, now).free === 0) return {
		ok: false,
		reason: "all builders are busy"
	};
	const res = upgradeRes(b);
	const cost = upgradeCost(b);
	if (base[res] < cost) return {
		ok: false,
		reason: `not enough ${res} (${cost} needed)`
	};
	return {
		ok: true,
		base: {
			...base,
			[res]: base[res] - cost,
			buildings: base.buildings.map((o) => o.id === id ? {
				...o,
				level: o.level + 1,
				buildStart: now,
				readyAt: now + d.buildSecs * (o.level + 1)
			} : o)
		}
	};
}
function remove(base, id) {
	const b = base.buildings.find((o) => o.id === id);
	if (!b) return {
		ok: false,
		reason: "no such building"
	};
	if (b.kind === "hall") return {
		ok: false,
		reason: "the Command Hall cannot be removed"
	};
	if (b.kind === "hut" && count(base, "hut") <= 1) return {
		ok: false,
		reason: "you need at least one Builder Hut"
	};
	return {
		ok: true,
		base: {
			...base,
			buildings: base.buildings.filter((o) => o.id !== id)
		}
	};
}
const emptyArmy = () => ({
	troops: {},
	spells: {},
	heroes: {},
	siege: {}
});
const armyHousing = (a) => Object.entries(a.troops).reduce((s, [k, n]) => s + TROOP[k].housing * n, 0);
const armySpellSpace = (a) => Object.entries(a.spells).reduce((s, [k, n]) => s + SPELL[k].housing * n, 0);
/** What the base can field: army space (camps), unlocked troops (best barracks), spell space and spells (forge),
* heroes (ready altars) and siege machines (yard). */
function armyLimits(base, now = 1e400) {
	let housing = 0, barracks = 0, forge = 0, yard = false;
	const heroes = {};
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
		siege: yard ? SIEGES.map((s) => s.kind) : []
	};
}
// src/game/battle.ts
const T = (x, y) => y * 50 + x;
const counts = (t) => t.kind !== "wall" && t.cat !== "trap";
const centre = (t) => [t.x + t.size / 2, t.y + t.size / 2];
function distToRect(px, py, t) {
	const dx = Math.max(t.x - px, 0, px - (t.x + t.size));
	const dy = Math.max(t.y - py, 0, py - (t.y + t.size));
	return Math.hypot(dx, dy);
}
/** Start a battle on `defender` with `army`. `loot` is what the defender can lose in total (spread over its
* resource buildings by capacity); each building's share goes to the attacker when it is destroyed. */
function startBattle(defender, army, attacker, o = {}) {
	const now = o.now ?? 1e400;
	const live = defender.buildings.filter((b) => isReady(b, now) || b.level > 1);
	const weight = {
		gold: 0,
		mana: 0,
		dusk: 0
	};
	for (const b of live) for (const r of [
		"gold",
		"mana",
		"dusk"
	]) weight[r] += capAt(DEF[b.kind], r, b.level);
	const targets = live.map((b) => {
		const d = DEF[b.kind];
		const loot = {
			gold: 0,
			mana: 0,
			dusk: 0
		};
		for (const r of [
			"gold",
			"mana",
			"dusk"
		]) if (weight[r] > 0) loot[r] = (o.loot?.[r] ?? 0) * capAt(d, r, b.level) / weight[r];
		return {
			id: b.id,
			kind: b.kind,
			cat: d.cat,
			x: b.x,
			y: b.y,
			size: d.size,
			hp: hpAt(d, b.level),
			maxHp: hpAt(d, b.level),
			level: b.level,
			dead: false,
			revealed: d.cat !== "trap" && !d.hidden,
			cooldown: 0,
			frozenUntil: 0,
			lockId: -1,
			lockTime: 0,
			loot
		};
	});
	const a = {
		troops: { ...army.troops },
		spells: { ...army.spells },
		heroes: { ...army.heroes },
		siege: { ...army.siege }
	};
	const bt = {
		attacker,
		time: 0,
		targets,
		units: [],
		shots: [],
		spells: [],
		nextUnit: 1,
		army: a,
		research: o.research ?? {},
		deployedHousing: 0,
		totalHousing: Math.max(1, armyHousing(a)),
		over: false,
		log: [],
		loot: {
			gold: 0,
			mana: 0,
			dusk: 0
		},
		wallAt: (/* @__PURE__ */ new Int32Array(2500)).fill(-1),
		blockAt: (/* @__PURE__ */ new Int32Array(2500)).fill(-1),
		wallVersion: 0,
		keepOpened: false,
		traps: targets.filter((t) => t.cat === "trap"),
		defences: targets.filter((t) => t.cat === "defense"),
		pathCache: /* @__PURE__ */ new Map(),
		autoAbility: o.autoAbility ?? attacker === "rival"
	};
	targets.forEach((t, i) => {
		if (t.kind === "wall") bt.wallAt[T(t.x, t.y)] = i;
		else if (t.cat !== "trap") for (let y = t.y; y < t.y + t.size; y++) for (let x = t.x; x < t.x + t.size; x++) bt.blockAt[T(x, y)] = i;
	});
	return bt;
}
const inDeployZone = (x, y) => x >= 0 && y >= 0 && x < 50 && y < 50 && (x < 2 || y < 2 || x >= 48 || y >= 48);
function spawn(bt, kind, x, y, side, level = 1) {
	const d = UNIT[kind];
	const mult = d.barracks > 0 ? researchMult(bt.research[kind] ?? 1) : 1 + .12 * (level - 1);
	const u = {
		id: bt.nextUnit++,
		kind,
		side,
		x,
		y,
		hp: d.hp * mult,
		maxHp: d.hp * mult,
		mult,
		air: d.air,
		target: null,
		foe: null,
		wall: null,
		cooldown: .3,
		dead: false,
		path: [],
		pathI: 0,
		pathStamp: -1,
		repathAt: 0,
		hero: d.barracks === 0 && d.kind !== "ram",
		abilityUsed: false,
		buffUntil: 0,
		buffMult: 1,
		invisibleUntil: 0,
		carried: kind === "ram" ? 6 : 0
	};
	bt.units.push(u);
	return u;
}
/** Deploy a troop, hero or siege machine from the waiting army (outer ring only). */
function deploy(bt, kind, x, y) {
	if (bt.over) return {
		ok: false,
		reason: "battle is over"
	};
	if (!inDeployZone(Math.floor(x), Math.floor(y))) return {
		ok: false,
		reason: "deploy in the outer ring only"
	};
	const d = UNIT[kind];
	if (!d) return {
		ok: false,
		reason: "unknown unit"
	};
	if (d.barracks > 0) {
		if (!(bt.army.troops[kind] > 0)) return {
			ok: false,
			reason: `no ${d.name} left`
		};
		bt.army.troops[kind]--;
		bt.deployedHousing += d.housing;
		spawn(bt, kind, x, y, "atk");
	} else if (HEROES.some((h) => h.kind === kind)) {
		if (!bt.army.heroes[kind]) return {
			ok: false,
			reason: `${d.name} is not available`
		};
		const lvl = bt.army.heroes[kind];
		delete bt.army.heroes[kind];
		spawn(bt, kind, x, y, "atk", lvl);
	} else {
		if (!(bt.army.siege[kind] > 0)) return {
			ok: false,
			reason: `no ${d.name} left`
		};
		bt.army.siege[kind]--;
		spawn(bt, kind, x, y, "atk");
	}
	return { ok: true };
}
/** Cast a spell from the waiting army anywhere on the map. */
function castSpell(bt, kind, x, y) {
	if (bt.over) return {
		ok: false,
		reason: "battle is over"
	};
	const s = SPELL[kind];
	if (!s || !(bt.army.spells[kind] > 0)) return {
		ok: false,
		reason: `no ${s?.name ?? kind} spell left`
	};
	bt.army.spells[kind]--;
	bt.spells.push({
		kind,
		x,
		y,
		r: s.radius,
		start: bt.time,
		until: bt.time + s.secs
	});
	const mult = researchMult(bt.research[kind] ?? 1);
	if (kind === "bolt") {
		for (const t of bt.targets) if (!t.dead && counts(t) && distToRect(x, y, t) <= s.radius) damage(bt, t, 480 * mult, "spell");
	} else if (kind === "frost") {
		for (const t of bt.targets) if (!t.dead && (t.cat === "defense" || t.cat === "trap") && distToRect(x, y, t) <= s.radius) t.frozenUntil = bt.time + s.secs * mult;
	} else if (kind === "leap") {
		bt.wallVersion++;
		bt.pathCache.clear();
		for (const u of bt.units) if (!u.air) u.pathStamp = -1;
	}
	bt.log.push({
		t: bt.time,
		who: "attack",
		text: `${s.name} spell cast`
	});
	return { ok: true };
}
/** Hero ability: Warlord Rally (heal, rage, four Brutes) / Huntress Veil (invisible, heal, double damage). */
function useAbility(bt, kind) {
	const h = bt.units.find((u) => u.kind === kind && u.side === "atk" && !u.dead);
	if (!h) return {
		ok: false,
		reason: "hero is not on the field"
	};
	if (h.abilityUsed) return {
		ok: false,
		reason: "ability already used"
	};
	h.abilityUsed = true;
	if (kind === "warlord") {
		h.hp = Math.min(h.maxHp, h.hp + h.maxHp * .5);
		h.buffUntil = bt.time + 8;
		h.buffMult = 1.6;
		for (let i = 0; i < 4; i++) spawn(bt, "brute", h.x + Math.cos(i * 1.6) * .8, h.y + Math.sin(i * 1.6) * .8, "atk");
		bt.log.push({
			t: bt.time,
			who: "attack",
			text: "Warlord used Rally: healed, enraged, four Brutes joined"
		});
	} else {
		h.hp = Math.min(h.maxHp, h.hp + h.maxHp * .3);
		h.invisibleUntil = bt.time + 4;
		h.buffUntil = bt.time + 4;
		h.buffMult = 2;
		bt.log.push({
			t: bt.time,
			who: "attack",
			text: "Huntress used Veil: invisible for 4 s, double damage"
		});
	}
	return { ok: true };
}
function destruction(bt) {
	const all = bt.targets.filter(counts);
	if (!all.length) return 0;
	return Math.round(100 * all.filter((t) => t.dead).length / all.length);
}
function stars(bt) {
	const pct = destruction(bt);
	const hall = bt.targets.find((t) => t.kind === "hall");
	return (pct >= 50 ? 1 : 0) + (hall?.dead ? 1 : 0) + (pct >= 100 ? 1 : 0);
}
function damage(bt, t, amount, who) {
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
	for (const r of [
		"gold",
		"mana",
		"dusk"
	]) bt.loot[r] += t.loot[r];
	if (t.cat !== "trap") bt.log.push({
		t: bt.time,
		who,
		text: `${DEF[t.kind].name} destroyed (${destruction(bt)}%)`
	});
}
const leapAt = (bt, x, y) => bt.spells.some((s) => s.kind === "leap" && bt.time < s.until && Math.hypot(x + .5 - s.x, y + .5 - s.y) <= s.r);
/**
* A* over the tile grid for a ground unit. Buildings are solid; a wall tile costs roughly the seconds it takes this
* unit to break it, converted to tiles of walking (so troops prefer an opening, and break through when the detour is
* longer). Inside a Leap ring walls cost nothing. The goal is any tile from which the target is in range.
*/
function findPath(bt, u, t, range) {
	const d = UNIT[u.kind];
	const sx = Math.min(49, Math.max(0, Math.floor(u.x))), sy = Math.min(49, Math.max(0, Math.floor(u.y)));
	const wallCost = (i) => {
		const w = bt.targets[bt.wallAt[i]];
		const per = Math.max(1, d.dps * u.mult * (d.wallMult ?? 1));
		return Math.min(80, w.hp / per * d.speed);
	};
	const N = 2500;
	const g = new Float32Array(N).fill(1e400);
	const from = new Int32Array(N).fill(-1);
	const heap = [];
	const push = (f, i) => {
		heap.push([f, i]);
		let k = heap.length - 1;
		while (k > 0) {
			const p = k - 1 >> 1;
			if (heap[p][0] <= heap[k][0]) break;
			[heap[p], heap[k]] = [heap[k], heap[p]];
			k = p;
		}
	};
	const pop = () => {
		const top = heap[0], last = heap.pop();
		if (heap.length) {
			heap[0] = last;
			let k = 0;
			for (;;) {
				const l = 2 * k + 1, r = l + 1;
				let m = k;
				if (l < heap.length && heap[l][0] < heap[m][0]) m = l;
				if (r < heap.length && heap[r][0] < heap[m][0]) m = r;
				if (m === k) break;
				[heap[m], heap[k]] = [heap[k], heap[m]];
				k = m;
			}
		}
		return top;
	};
	const h = (x, y) => Math.max(0, distToRect(x + .5, y + .5, t) - range);
	const s = T(sx, sy);
	g[s] = 0;
	push(h(sx, sy), s);
	let goal = -1, iter = 0;
	while (heap.length && iter++ < 6e3) {
		const [, i] = pop();
		const x = i % 50, y = i / 50 | 0;
		if (distToRect(x + .5, y + .5, t) <= range) {
			goal = i;
			break;
		}
		for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
			if (!dx && !dy) continue;
			const nx = x + dx, ny = y + dy;
			if (nx < 0 || ny < 0 || nx >= 50 || ny >= 50) continue;
			const j = T(nx, ny);
			if (bt.blockAt[j] >= 0) continue;
			if (dx && dy && (bt.blockAt[T(x + dx, y)] >= 0 || bt.blockAt[T(x, y + dy)] >= 0)) continue;
			let c = dx && dy ? 1.414 : 1;
			if (bt.wallAt[j] >= 0 && !leapAt(bt, nx, ny)) c += wallCost(j);
			const ng = g[i] + c;
			if (ng < g[j]) {
				g[j] = ng;
				from[j] = i;
				push(ng + h(nx, ny), j);
			}
		}
	}
	if (goal < 0) return [];
	const path = [];
	for (let i = goal; i !== s && i >= 0; i = from[i]) path.push(i);
	return path.reverse();
}
function pickTarget(bt, u) {
	const d = UNIT[u.kind];
	const live = bt.targets.filter((t) => !t.dead && t.revealed && t.cat !== "trap");
	const buildings = live.filter((t) => t.kind !== "wall");
	let pool = [];
	if (d.prefers === "hall") pool = buildings.filter((t) => t.kind === "hall");
	else if (d.prefers === "defense") pool = buildings.filter((t) => t.cat === "defense");
	else if (d.prefers === "resource") pool = buildings.filter((t) => t.cat === "resource" || t.cat === "storage");
	else if (d.prefers === "wall") pool = live.filter((t) => t.kind === "wall");
	if (!pool.length) pool = buildings;
	let best = null, bd = 1e400;
	for (const t of pool) {
		const dd = distToRect(u.x, u.y, t);
		if (dd < bd) {
			bd = dd;
			best = t;
		}
	}
	return best;
}
function nearestFoe(bt, u, side, within, groundOnly) {
	let best = null, bd = within;
	for (const o of bt.units) {
		if (o.dead || o.side !== side || groundOnly && o.air || o.invisibleUntil > bt.time) continue;
		const dd = Math.hypot(o.x - u.x, o.y - u.y);
		if (dd < bd) {
			bd = dd;
			best = o;
		}
	}
	return best;
}
const SHOT_DUR = {
	mortar: .9,
	artillery: 1.2,
	trap: .4,
	barrel: .5,
	skymine: .4
};
function strike(bt, u, tgt, dmg) {
	const d = UNIT[u.kind];
	if (d.splash) {
		const [cx, cy] = centre(tgt);
		for (const t of bt.targets) {
			if (t.dead || t.cat === "trap") continue;
			if (t.kind === "wall" && !d.wallMult) continue;
			if (distToRect(cx, cy, t) <= d.splash) damage(bt, t, dmg * (t.kind === "wall" ? d.wallMult ?? 1 : 1), "attack");
		}
	} else damage(bt, tgt, dmg * ((tgt.kind === "wall" ? d.wallMult ?? 1 : 1) * (tgt.cat === "resource" || tgt.cat === "storage" ? d.resMult ?? 1 : 1)), "attack");
}
/** Advance the battle by dt seconds (call with small steps, e.g. 1/30 s; predictions use 0.1 s). */
function stepBattle(bt, dt) {
	if (bt.over) return;
	bt.time += dt;
	bt.shots = bt.shots.filter((s) => (s.t -= dt) > 0);
	const now = bt.time;
	for (const s of bt.spells) if (s.kind === "leap" && s.until <= now && s.until > now - dt) {
		bt.wallVersion++;
		bt.pathCache.clear();
	}
	bt.spells = bt.spells.filter((s) => s.until > now - .5);
	for (const u of bt.units) {
		if (u.dead || u.side !== "atk") continue;
		for (const s of bt.spells) {
			if (now > s.until || Math.hypot(u.x - s.x, u.y - s.y) > s.r) continue;
			if (s.kind === "mend") u.hp = Math.min(u.maxHp, u.hp + 45 * researchMult(bt.research.mend ?? 1) * dt);
			if (s.kind === "surge") {
				u.buffUntil = Math.max(u.buffUntil, now + .2);
				u.buffMult = Math.max(u.buffMult, 1.8);
			}
		}
	}
	const keep = bt.targets.find((t) => t.kind === "keep" && !t.dead);
	if (keep && !bt.keepOpened) {
		const [kx, ky] = centre(keep);
		if (bt.units.some((u) => !u.dead && u.side === "atk" && Math.hypot(u.x - kx, u.y - ky) < 6)) {
			bt.keepOpened = true;
			const n = 1 + keep.level;
			for (let i = 0; i < n; i++) spawn(bt, i % 2 ? "ranger" : "brute", kx + Math.cos(i) * 1.5, ky + Math.sin(i) * 1.5, "def");
			bt.log.push({
				t: now,
				who: "defense",
				text: `Ally Keep released ${n} guards`
			});
		}
	}
	for (const u of bt.units) {
		if (u.dead) continue;
		const d = UNIT[u.kind];
		const buff = u.buffUntil > now ? u.buffMult : 1;
		const speed = d.speed * (buff > 1 && u.buffMult >= 1.8 ? 1.5 : 1);
		u.cooldown -= dt;
		if (bt.autoAbility && u.hero && !u.abilityUsed && u.hp < u.maxHp * .5) useAbility(bt, u.kind);
		if (u.side === "def") {
			const foe = nearestFoe(bt, u, "atk", 14, d.range < 1.5);
			if (!foe) continue;
			const dist = Math.hypot(foe.x - u.x, foe.y - u.y);
			if (dist <= Math.max(d.range, .8)) {
				if (u.cooldown <= 0) {
					u.cooldown = d.rate;
					foe.hp -= d.dps * d.rate;
					if (d.range > 1.5) bt.shots.push({
						from: [u.x, u.y],
						to: [foe.x, foe.y],
						t: .25,
						dur: .25,
						kind: "guard"
					});
				}
			} else {
				u.x += (foe.x - u.x) / dist * d.speed * dt;
				u.y += (foe.y - u.y) / dist * d.speed * dt;
			}
			continue;
		}
		if (d.heal) {
			let best = null, bd = 1e400;
			for (const o of bt.units) {
				if (o.dead || o.side !== "atk" || o.air || o === u) continue;
				const dd = Math.hypot(o.x - u.x, o.y - u.y) - (o.hp < o.maxHp ? 4 : 0);
				if (dd < bd) {
					bd = dd;
					best = o;
				}
			}
			for (const o of bt.units) if (!o.dead && o.side === "atk" && !o.air && Math.hypot(o.x - u.x, o.y - u.y) <= 2.5) o.hp = Math.min(o.maxHp, o.hp + d.heal * u.mult * dt);
			if (best) {
				const dist = Math.hypot(best.x - u.x, best.y - u.y);
				if (dist > 1.5) {
					u.x += (best.x - u.x) / dist * speed * dt;
					u.y += (best.y - u.y) / dist * speed * dt;
				}
			}
			continue;
		}
		if (!u.air && d.prefers !== "hall" && d.prefers !== "wall") {
			const g = u.foe !== null ? bt.units.find((o) => o.id === u.foe && !o.dead) ?? null : nearestFoe(bt, u, "def", Math.max(2.5, d.range + .5), false);
			if (g && Math.hypot(g.x - u.x, g.y - u.y) <= Math.max(2.5, d.range + .5)) {
				u.foe = g.id;
				const dist = Math.hypot(g.x - u.x, g.y - u.y);
				if (dist <= Math.max(d.range, .9)) {
					if (u.cooldown <= 0) {
						u.cooldown = d.rate;
						g.hp -= d.dps * d.rate * u.mult * buff;
					}
				} else {
					u.x += (g.x - u.x) / dist * speed * dt;
					u.y += (g.y - u.y) / dist * speed * dt;
				}
				continue;
			}
			u.foe = null;
		}
		let tgt = u.target ? bt.targets.find((t) => t.id === u.target && !t.dead) ?? null : null;
		if (!tgt) {
			tgt = pickTarget(bt, u);
			u.target = tgt?.id ?? null;
			u.path = [];
			u.pathStamp = -1;
			u.wall = null;
		}
		if (!tgt) continue;
		const wallT = u.wall ? bt.targets.find((t) => t.id === u.wall && !t.dead) ?? null : null;
		if (u.wall && !wallT) {
			u.wall = null;
			u.pathStamp = -1;
			u.path = [];
		}
		const hitting = wallT ?? tgt;
		const reach = hitting === wallT ? Math.max(d.range, .8) : d.range;
		if (distToRect(u.x, u.y, hitting) <= reach + (hitting === tgt && !u.air ? .2 : 0)) {
			if (u.cooldown <= 0) {
				u.cooldown = d.rate;
				const dmg = d.dps * d.rate * u.mult * buff;
				if (d.suicide) {
					for (const t of bt.targets) if (!t.dead && t.kind === "wall" && distToRect(u.x, u.y, t) <= (d.splash ?? 1.5)) damage(bt, t, dmg * (d.wallMult ?? 1), "attack");
					u.dead = true;
					u.hp = 0;
					bt.shots.push({
						from: [u.x, u.y],
						to: [u.x, u.y],
						t: .4,
						dur: .4,
						kind: "blast"
					});
				} else strike(bt, u, hitting, dmg);
				if (d.range > 1.5) bt.shots.push({
					from: [u.x, u.y],
					to: centre(hitting),
					t: .3,
					dur: .3,
					kind: u.air ? "air" : "troop"
				});
			}
			continue;
		}
		if (u.air) {
			const [cx, cy] = centre(tgt);
			const dx = cx - u.x, dy = cy - u.y, len = Math.hypot(dx, dy) || 1;
			u.x += dx / len * speed * dt;
			u.y += dy / len * speed * dt;
		} else {
			if (u.pathStamp < 0 || u.pathI >= u.path.length && now >= u.repathAt) {
				const key = `${Math.floor(u.x)},${Math.floor(u.y)},${tgt.id},${u.kind},${u.mult}`;
				if (bt.pathCache.size > 400) bt.pathCache.clear();
				let p = bt.pathCache.get(key);
				if (!p) {
					p = findPath(bt, u, tgt, d.range);
					bt.pathCache.set(key, p);
				}
				u.path = p;
				u.pathI = 0;
				u.pathStamp = bt.wallVersion;
				u.repathAt = now + .6;
			}
			if (u.pathI < u.path.length) {
				const i = u.path[u.pathI];
				const nx = i % 50 + .5, ny = (i / 50 | 0) + .5;
				const wi = bt.wallAt[i];
				if (wi >= 0 && !leapAt(bt, i % 50, i / 50 | 0) && distToRect(u.x, u.y, bt.targets[wi]) <= 1.2) {
					u.wall = bt.targets[wi].id;
					continue;
				}
				const dx = nx - u.x, dy = ny - u.y, len = Math.hypot(dx, dy);
				if (len < .12) u.pathI++;
				else {
					const st = Math.min(len, speed * dt);
					u.x += dx / len * st;
					u.y += dy / len * st;
				}
			} else {
				const [cx, cy] = centre(tgt);
				const dx = cx - u.x, dy = cy - u.y, len = Math.hypot(dx, dy) || 1;
				const nx = u.x + dx / len * speed * dt, ny = u.y + dy / len * speed * dt;
				const wi = bt.wallAt[T(Math.floor(nx), Math.floor(ny))];
				if (wi >= 0) u.wall = bt.targets[wi].id;
				else {
					u.x = nx;
					u.y = ny;
				}
			}
		}
		for (const t of bt.traps) {
			if (t.dead || t.frozenUntil > now) continue;
			if (t.kind === "skymine" !== u.air) continue;
			if (Math.hypot(u.x - (t.x + .5), u.y - (t.y + .5)) > .9) continue;
			const td = DEF[t.kind];
			const dmg = dpsAt(td, t.level);
			t.revealed = true;
			t.dead = true;
			if (td.splash) {
				for (const o of bt.units) if (!o.dead && o.side === "atk" && !o.air && Math.hypot(o.x - u.x, o.y - u.y) <= td.splash) o.hp -= dmg;
			} else u.hp -= dmg;
			bt.shots.push({
				from: [t.x + .5, t.y + .5],
				to: [u.x, u.y],
				t: SHOT_DUR[t.kind] ?? .4,
				dur: SHOT_DUR[t.kind] ?? .4,
				kind: t.kind
			});
			bt.log.push({
				t: now,
				who: "defense",
				text: `${td.name} sprang on a ${d.name}`
			});
		}
	}
	const artilleryAwake = bt.deployedHousing >= Math.min(30, bt.totalHousing * .5);
	for (const t of bt.defences) {
		const d = DEF[t.kind];
		if (t.dead) continue;
		const [cx, cy] = centre(t);
		if (!t.revealed) {
			if (bt.units.some((u) => !u.dead && u.side === "atk" && Math.hypot(u.x - cx, u.y - cy) <= (d.reveal ?? 6))) {
				t.revealed = true;
				bt.log.push({
					t: now,
					who: "defense",
					text: `${d.name} revealed itself`
				});
			} else continue;
		}
		if (t.frozenUntil > now) continue;
		if (t.kind === "artillery" && !artilleryAwake) continue;
		t.cooldown -= dt;
		if (t.cooldown > 0) continue;
		let best = null, bd = 1e400;
		for (const u of bt.units) {
			if (u.dead || u.side !== "atk" || u.invisibleUntil > now) continue;
			if (d.targets === "ground" && u.air || d.targets === "air" && !u.air) continue;
			const dd = Math.hypot(u.x - cx, u.y - cy);
			if (dd <= d.range + t.size / 2 && dd >= (d.minRange ?? 0) && dd < bd) {
				bd = dd;
				best = u;
			}
		}
		if (!best) {
			t.lockId = -1;
			t.lockTime = 0;
			continue;
		}
		const rate = d.rate ?? 1;
		t.cooldown = rate;
		let mult = 1;
		if (t.kind === "pylon") {
			if (t.lockId === best.id) t.lockTime += rate;
			else {
				t.lockId = best.id;
				t.lockTime = 0;
			}
			mult = t.lockTime > 3.5 ? 6 : t.lockTime > 1.5 ? 3 : 1;
		}
		const dmg = dpsAt(d, t.level) * rate * mult;
		if (d.splash) for (const u of bt.units) {
			if (u.dead || u.side !== "atk") continue;
			if (d.targets === "ground" && u.air || d.targets === "air" && !u.air) continue;
			if (Math.hypot(u.x - best.x, u.y - best.y) <= d.splash) u.hp -= dmg;
		}
		else best.hp -= dmg;
		const dur = SHOT_DUR[t.kind] ?? .25;
		bt.shots.push({
			from: [cx, cy],
			to: [best.x, best.y],
			t: dur,
			dur,
			kind: t.kind
		});
	}
	for (const u of bt.units) {
		if (u.dead || u.hp > 0) continue;
		u.dead = true;
		u.hp = 0;
		if (u.carried) {
			for (let i = 0; i < u.carried; i++) spawn(bt, "brute", u.x + Math.cos(i) * .7, u.y + Math.sin(i) * .7, "atk");
			bt.log.push({
				t: now,
				who: "attack",
				text: `Siege Ram broke open: ${u.carried} Brutes jump out`
			});
			u.carried = 0;
		}
	}
	if (bt.targets.find((t) => t.kind === "hall")?.dead) {
		for (const u of bt.units) if (!u.dead && u.carried) u.hp = Math.min(u.hp, 1e-4);
	}
	const anyAlive = bt.units.some((u) => !u.dead && u.side === "atk");
	const waiting = Object.values(bt.army.troops).some((n) => n > 0) || Object.keys(bt.army.heroes).length > 0 || Object.values(bt.army.siege).some((n) => n > 0);
	if (now >= 180 || destruction(bt) >= 100 || !anyAlive && !waiting && bt.units.some((u) => u.side === "atk")) {
		bt.over = true;
		bt.log.push({
			t: now,
			who: "system",
			text: `Battle over: ${destruction(bt)}% destroyed, ${stars(bt)} star(s)`
		});
	}
}
// src/game/planner.ts
const C = 25;
const SIDES$1 = [
	"north",
	"east",
	"south",
	"west"
];
const sidePoint = (s, i) => s === "north" ? [2 + i, 2] : s === "east" ? [48, 2 + i] : s === "south" ? [2 + i, 48] : [2, 2 + i];
/** Damage per second that the base's defences put on each side's approach, for ground or air attackers. */
function sideCover(base, kind = "ground") {
	const out = {};
	const span = 46;
	for (const s of SIDES$1) {
		let total = 0;
		for (let i = 2; i < span; i += 4) {
			let [px, py] = sidePoint(s, i);
			px += (C - px) * .35;
			py += (C - py) * .35;
			for (const b of base.buildings) {
				const d = DEF[b.kind];
				if (d.cat !== "defense" || d.targets !== "both" && d.targets !== kind) continue;
				const [cx, cy] = [b.x + d.size / 2, b.y + d.size / 2];
				if (Math.hypot(px - cx, py - cy) <= d.range + d.size / 2) total += Math.round(dpsAt(d, b.level));
			}
		}
		out[s] = total;
	}
	return out;
}
function nearestFree(base, kind, tx, ty, maxDist = 1e400) {
	let best = null, bd = 1e400;
	for (let y = 2; y < 48; y++) for (let x = 2; x < 48; x++) {
		const d = Math.hypot(x - tx, y - ty);
		if (d >= bd || d > maxDist) continue;
		if (!canPlace(base, kind, x, y).ok) continue;
		bd = d;
		best = [x, y];
	}
	return best;
}
/**
* The rival's builder. Returns every step (agent + reason, and for build steps the building, tile and level) and
* the finished base. Deterministic for the same options. The store applies the steps one by one so the player
* watches the base go up.
*/
function planBase(o = {}) {
	const hall = o.hall ?? 4;
	const style = o.style ?? "balanced";
	let base = emptyBase("rival");
	base.gold = base.mana = 1e9;
	base.dusk = 1e7;
	const steps = [];
	const lvl = (k) => k === "hall" ? hall : Math.min(DEF[k].maxLevel, hall);
	const left = (k) => limitAt(DEF[k], hall) - count(base, k);
	const put = (kind, tx, ty, agent, why) => {
		if (kind !== "hall" && (DEF[kind].hall > hall || left(kind) <= 0)) return false;
		const spot = nearestFree(base, kind, tx, ty);
		if (!spot) return false;
		const r = place(base, kind, spot[0], spot[1], 0, 0, {
			free: true,
			noLimit: true,
			level: lvl(kind)
		});
		if (!r.ok) return false;
		base = r.base;
		steps.push({
			agent,
			text: why.replace("@", `(${spot[0]},${spot[1]})`),
			kind,
			x: spot[0],
			y: spot[1],
			level: lvl(kind)
		});
		return true;
	};
	steps.push({
		agent: "scout",
		text: `Analysing space: 46×46 buildable tiles, deployment ring on all four sides. Plan: Hall ${hall}, ${style} layout.`
	});
	put("hall", 23, 23, "tactician", "Command Hall in the exact centre @: the farthest point from every deployment edge.");
	put("keep", 24, 28, "tactician", "Ally Keep next to the hall @: its guards come out right where attackers converge.");
	put("vault", 19, 24, "tactician", "Gold Vault beside the hall @: storage soaks up attacker time near the core.");
	put("tank", 28, 24, "tactician", "Mana Tank on the other side @, so no single side holds all the loot.");
	put("duskvault", 24, 19, "tactician", "Dusk Vault deep inside @: the rarest loot gets the most protection.");
	put("artillery", 23, 32, "tactician", "Storm Artillery near the core @: its 16-tile reach covers every side.");
	put("pylon", 28, 28, "tactician", "Arc Pylon by the hall @: its ramping beam melts heroes and tanks that reach the core.");
	put("pylon", 20, 20, "tactician", "Second Arc Pylon on the opposite corner @.");
	put("mortar", 24, 16, "tactician", "Mortar inside @: splash on ground crowds; the hall covers its blind spot.");
	put("ballista", 31, 30, "tactician", "Ballista @: 13-tile reach on ground and air.");
	const lances = [
		[17, 17],
		[31, 17],
		[17, 31],
		[31, 31]
	];
	const nLance = style === "anti-ground" ? 1 : style === "anti-air" ? 4 : 2;
	lances.slice(0, nLance).forEach(([x, y], i) => put("lance", x, y, "tactician", `Sky Lance ${i + 1} @: air cover, spread apart so flyers cannot stack on them.`));
	const ring = {
		north: [24, 12],
		east: [36, 24],
		south: [24, 36],
		west: [12, 24]
	};
	const kinds = style === "anti-air" ? [
		"bow",
		"spire",
		"coil",
		"bow",
		"cannon",
		"coil",
		"spire",
		"bow"
	] : [
		"cannon",
		"bow",
		"spire",
		"cannon",
		"coil",
		"bow",
		"mortar",
		"cannon",
		"coil",
		"bow"
	];
	let k = 0;
	for (let n = 0; n < 12 && k < kinds.length * 2; n++) {
		const which = style === "anti-air" || n % 3 === 2 ? "air" : "ground";
		const cover = sideCover(base, which);
		const weakest = Object.entries(cover).sort((a, b) => a[1] - b[1])[0];
		steps.push({
			agent: "critic",
			text: `Coverage check (${which}): ${Object.entries(cover).map(([s, v]) => `${s} ${v}`).join(", ")} dps. Weakest: ${weakest[0]}.`
		});
		let placed = false;
		for (let tries = 0; tries < kinds.length && !placed; tries++, k++) {
			const kind = kinds[k % kinds.length];
			const [tx, ty] = ring[weakest[0]];
			const j = n % 3 * 4 - 4;
			placed = put(kind, tx + (weakest[0] === "north" || weakest[0] === "south" ? j : 0), ty + (weakest[0] === "east" || weakest[0] === "west" ? j : 0), "tactician", `${DEF[kind].name} on the ${weakest[0]} side @ to close the ${which} gap.`);
		}
		if (!placed) break;
	}
	let minX = 50, minY = 50, maxX = 0, maxY = 0;
	for (const b of base.buildings) {
		const s = DEF[b.kind].size;
		minX = Math.min(minX, b.x);
		minY = Math.min(minY, b.y);
		maxX = Math.max(maxX, b.x + s);
		maxY = Math.max(maxY, b.y + s);
	}
	minX = Math.max(2, minX - 1);
	minY = Math.max(2, minY - 1);
	maxX = Math.min(47, maxX);
	maxY = Math.min(47, maxY);
	const wallsLeft = () => limitAt(DEF.wall, hall) - count(base, "wall");
	const wall = (x, y) => {
		if (wallsLeft() <= 0) return;
		const r = place(base, "wall", x, y, 0, 0, {
			free: true,
			noLimit: true,
			level: lvl("wall")
		});
		if (r.ok) {
			base = r.base;
			steps.push({
				agent: "tactician",
				text: "",
				kind: "wall",
				x,
				y,
				level: lvl("wall")
			});
		}
	};
	const rect = (x0, y0, x1, y1) => {
		for (let x = x0; x <= x1; x++) {
			wall(x, y0);
			wall(x, y1);
		}
		for (let y = y0 + 1; y < y1; y++) {
			wall(x0, y);
			wall(x1, y);
		}
	};
	steps.push({
		agent: "tactician",
		text: `Core walls round the hall, then the outer ring (${minX},${minY})–(${maxX},${maxY}) with spokes: attackers must break several compartments.`
	});
	rect(21, 21, 30, 33);
	rect(minX, minY, maxX, maxY);
	for (const [x0, y0, x1, y1] of [
		[
			C,
			minY,
			C,
			20
		],
		[
			C,
			34,
			C,
			maxY
		],
		[
			minX,
			C,
			20,
			C
		],
		[
			31,
			C,
			maxX,
			C
		]
	]) for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) wall(x, y);
	const gw = Object.entries(sideCover(base, "ground")).sort((a, b) => a[1] - b[1])[0][0];
	const aw = Object.entries(sideCover(base, "air")).sort((a, b) => a[1] - b[1])[0][0];
	const outside = {
		north: [C, minY - 2],
		east: [maxX + 2, C],
		south: [C, maxY + 2],
		west: [minX - 2, C]
	};
	const inside = {
		north: [C, minY + 3],
		east: [maxX - 3, C],
		south: [C, maxY - 3],
		west: [minX + 3, C]
	};
	for (let i = 0; i < 4; i++) put("trap", outside[gw][0] + i * 2 - 3, outside[gw][1], "critic", `Spike Trap @ on the ${gw} approach: weakest ground side gets hidden damage.`);
	for (let i = 0; i < 2; i++) put("barrel", inside[gw][0] + i * 3 - 1, inside[gw][1], "critic", `Blast Barrel @ just inside the ${gw} wall, where troops bunch up breaking it.`);
	for (let i = 0; i < 3; i++) put("skymine", inside[aw][0] + i * 3 - 3, inside[aw][1] + 1, "critic", `Sky Mine @ on the ${aw} air lane.`);
	for (const [kind, x, y] of [
		[
			"mine",
			4,
			4
		],
		[
			"well",
			43,
			43
		],
		[
			"mine",
			43,
			4
		],
		[
			"well",
			4,
			43
		],
		[
			"drill",
			22,
			3
		],
		[
			"mine",
			3,
			22
		],
		[
			"well",
			44,
			22
		],
		[
			"drill",
			22,
			44
		],
		[
			"camp",
			8,
			3
		],
		[
			"camp",
			38,
			3
		],
		[
			"camp",
			3,
			38
		],
		[
			"barracks",
			38,
			44
		],
		[
			"forge",
			12,
			44
		],
		[
			"lab",
			44,
			12
		],
		[
			"altar",
			3,
			12
		],
		[
			"altar2",
			44,
			32
		],
		[
			"yard",
			32,
			44
		],
		[
			"hut",
			16,
			3
		],
		[
			"hut",
			30,
			3
		],
		[
			"hut",
			3,
			30
		],
		[
			"hut",
			44,
			16
		]
	]) put(kind, x, y, "tactician", `${DEF[kind].name} outside the walls @: cheap to lose, buys time while attackers stop to break it.`);
	const g = sideCover(base, "ground"), a = sideCover(base, "air");
	steps.push({
		agent: "reviewer",
		text: `Final cover: ground ${Object.entries(g).map(([s, v]) => `${s} ${v}`).join(", ")}; air ${Object.entries(a).map(([s, v]) => `${s} ${v}`).join(", ")} dps; ${base.buildings.length} structures, all within Hall ${hall} limits.`
	});
	steps.push({
		agent: "ledger",
		text: "Base sealed."
	});
	base.gold = 6e3 * hall;
	base.mana = 6e3 * hall;
	base.dusk = hall >= 3 ? 300 * hall : 0;
	return {
		steps,
		base
	};
}
/** An army that fills `housing` with what `limits` unlocks, ground- or air-focused (the army optimiser). */
function composeArmy(limits, style) {
	const army = emptyArmy();
	let left = limits.housing;
	const add = (k, n) => {
		if (!limits.troops.includes(k)) return;
		const h = TROOP[k].housing;
		const m = Math.min(n, Math.floor(left / h));
		if (m > 0) {
			army.troops[k] = (army.troops[k] ?? 0) + m;
			left -= m * h;
		}
	};
	if (style === "air") {
		add("mender", 1);
		add("wyrm", Math.ceil(limits.housing / 50));
		add("glider", 6);
		add("ranger", 999);
	} else {
		add("titan", Math.max(2, Math.floor(limits.housing / 30)));
		add("mender", 1);
		add("breaker", 4);
		add("ranger", Math.floor(left / 3));
		add("brute", 999);
	}
	let space = limits.spellSpace;
	const spell = (k) => {
		if (limits.spells.includes(k) && SPELL[k].housing <= space) {
			army.spells[k] = (army.spells[k] ?? 0) + 1;
			space -= SPELL[k].housing;
		}
	};
	for (const k of style === "air" ? [
		"frost",
		"surge",
		"bolt",
		"mend",
		"bolt"
	] : [
		"leap",
		"surge",
		"mend",
		"frost",
		"bolt"
	]) spell(k);
	army.heroes = { ...limits.heroes };
	for (const s of limits.siege) if (style === "ground") army.siege[s] = 1;
	return army;
}
function schedule(defender, army, side) {
	const steps = [];
	const edge = (i) => {
		const o = 19 + i % 7 * 2;
		return side === "north" ? [o, .8] : side === "south" ? [o, 49.2] : side === "west" ? [.8, o] : [49.2, o];
	};
	const inward = (dist) => side === "north" ? [C, 2 + dist] : side === "south" ? [C, 48 - dist] : side === "west" ? [2 + dist, C] : [48 - dist, C];
	let t = .5, i = 0;
	for (const k of [
		"titan",
		"glider",
		"wyrm",
		"breaker",
		"brute",
		"ranger",
		"raider",
		"mender"
	]) {
		const n = army.troops[k] ?? 0;
		for (let j = 0; j < n; j++) {
			const [px, py] = edge(i++);
			steps.push({
				at: t,
				agent: j === 0 ? "tactician" : "ledger",
				text: j === 0 ? `${n} × ${TROOP[k].name} from the ${side}` : "",
				troop: k,
				px,
				py
			});
			t += k === "brute" || k === "ranger" ? .15 : .4;
		}
		if (n) t += k === "titan" || k === "glider" || k === "wyrm" ? 2.5 : .6;
	}
	for (const s of Object.keys(army.siege)) {
		const [px, py] = edge(3);
		steps.push({
			at: 2,
			agent: "tactician",
			text: "Siege Ram straight at the Command Hall",
			troop: s,
			px,
			py
		});
	}
	for (const h of Object.keys(army.heroes)) {
		const [px, py] = edge(i++);
		steps.push({
			at: t,
			agent: "tactician",
			text: `${UNIT[h].name} follows the main army`,
			troop: h,
			px,
			py
		});
		t += .5;
	}
	const strongest = defender.buildings.filter((b) => DEF[b.kind].cat === "defense").sort((a, b) => dpsAt(DEF[b.kind], b.level) - dpsAt(DEF[a.kind], a.level)).map((b) => [b.x + DEF[b.kind].size / 2, b.y + DEF[b.kind].size / 2]).sort((a, b) => Math.hypot(a[0] - inward(0)[0], a[1] - inward(0)[1]) - Math.hypot(b[0] - inward(0)[0], b[1] - inward(0)[1]))[0] ?? [C, C];
	const spellAt = {
		leap: [...inward(5), 6],
		frost: [...strongest, 14],
		mend: [...inward(8), 16],
		surge: [
			C,
			C,
			24
		],
		bolt: [...strongest, 10]
	};
	for (const [k, n] of Object.entries(army.spells)) for (let j = 0; j < n; j++) {
		const [x, y, at] = spellAt[k];
		steps.push({
			at: at + j * 6,
			agent: "tactician",
			text: `${SPELL[k].name} at (${Math.round(x)},${Math.round(y)})`,
			spell: k,
			px: x,
			py: y
		});
	}
	return steps.sort((a, b) => a.at - b.at);
}
/** Run a plan to the end with the battle engine (dt 0.1 s). Used for the Critic's predictions. */
function simulatePlan(defender, army, steps, research = {}) {
	const bt = startBattle(defender, army, "rival", {
		research,
		autoAbility: true
	});
	let k = 0;
	for (let n = 0; n < 1805 && !bt.over; n++) {
		while (k < steps.length && steps[k].at <= bt.time) applyStep(bt, steps[k++]);
		stepBattle(bt, .1);
	}
	return bt;
}
function applyStep(bt, s) {
	if (s.troop) deploy(bt, s.troop, s.px, s.py);
	if (s.spell) castSpell(bt, s.spell, s.px, s.py);
	if (s.ability) useAbility(bt, s.ability);
}
// src/game/engine_cli.ts
const MODEL_NOTE = "Proofstrike game model (original rules and stats); an approximation, not the real game's numbers.";
const SIDES = [
	"north",
	"east",
	"south",
	"west"
];
/** Reference attacker used to judge a base: the strongest army a base of the same hall level can field. */
function referenceLimits(hall) {
	return armyLimits(planBase({ hall: Math.max(1, Math.min(5, hall)) }).base);
}
function candidates(defender, limits, research = {}) {
	const out = [];
	for (const style of ["ground", "air"]) {
		const army = composeArmy(limits, style);
		if (armyHousing(army) === 0) continue;
		for (const side of SIDES) {
			const steps = schedule(defender, army, side);
			const bt = simulatePlan(defender, army, steps, research);
			out.push({
				style,
				side,
				army,
				steps,
				stars: stars(bt),
				pct: destruction(bt),
				housing: armyHousing(army),
				spell_space: armySpellSpace(army),
				time_s: Math.round(bt.time * 10) / 10
			});
		}
	}
	return out.sort((a, b) => b.stars - a.stars || b.pct - a.pct);
}
/** Strategy generation inputs WITHOUT simulating (backend stage 5): every style x side with its army, schedule and the
* defence cover it faces. The backend's estimator predicts from these; stage 8 then simulates the chosen one. */
function candidateFeatures(defender, limits) {
	const g = sideCover(defender, "ground"), a = sideCover(defender, "air");
	const defences = defender.buildings.filter((b) => DEF[b.kind].cat === "defense").length;
	const hallPresent = defender.buildings.some((b) => b.kind === "hall");
	const out = [];
	for (const style of ["ground", "air"]) {
		const army = composeArmy(limits, style);
		if (armyHousing(army) === 0) continue;
		const cover = style === "ground" ? g : a;
		const mean = Object.values(cover).reduce((s, v) => s + v, 0) / 4;
		for (const side of SIDES) out.push({
			style,
			side,
			army,
			steps: schedule(defender, army, side),
			housing: armyHousing(army),
			spell_space: armySpellSpace(army),
			side_cover: cover[side],
			mean_cover: Math.round(mean * 10) / 10,
			defences,
			hall_present: hallPresent
		});
	}
	return out;
}
/** How hard the base is to attack: the best of the 8 reference attacks (lower = stronger base). */
function attackScore(base) {
	const c = candidates(base, referenceLimits(hallLevel(base)));
	const best = c[0];
	return {
		best: best ? {
			style: best.style,
			side: best.side,
			stars: best.stars,
			pct: best.pct
		} : null,
		spread: c.map((x) => ({
			style: x.style,
			side: x.side,
			stars: x.stars,
			pct: x.pct
		}))
	};
}
function minCover(base) {
	const g = sideCover(base, "ground"), a = sideCover(base, "air");
	return {
		ground: g,
		air: a,
		weakest_ground: Math.min(...Object.values(g)),
		weakest_air: Math.min(...Object.values(a))
	};
}
/** Detected real-game classes -> the game kind with the same 3D asset (catalog.ts `asset`). */
function kindForClass(cls) {
	const own = { town_hall: "hall" };
	if (own[cls]) return own[cls];
	return BUILDINGS.find((b) => b.asset === cls && b.kind !== "hall")?.kind ?? null;
}
function fromFacts(facts, th) {
	const hall = Math.max(1, Math.min(5, th - 12));
	const base = {
		owner: "rival",
		buildings: [],
		gold: 0,
		mana: 0,
		dusk: 0,
		nextId: 1
	};
	const off = Math.floor(3);
	const mapped = [];
	const skipped = [];
	for (const f of facts) {
		const kind = kindForClass(f.cls);
		if (!kind) {
			skipped.push({
				fact: f.id,
				cls: f.cls,
				reason: "no game building for this class"
			});
			continue;
		}
		if (!f.tile) {
			skipped.push({
				fact: f.id,
				cls: f.cls,
				reason: "not placed on the grid"
			});
			continue;
		}
		const x = f.tile[0] + off, y = f.tile[1] + off;
		if (!canPlace(base, kind, x, y).ok) {
			skipped.push({
				fact: f.id,
				cls: f.cls,
				reason: "overlaps another building or the edge"
			});
			continue;
		}
		const d = DEF[kind];
		base.buildings.push({
			id: `R${base.nextId++}`,
			kind,
			x,
			y,
			rot: 0,
			level: Math.min(d.maxLevel, hall),
			readyAt: 0,
			buildStart: 0
		});
		mapped.push({
			fact: f.id,
			kind
		});
	}
	if (!base.buildings.some((b) => b.kind === "hall")) skipped.push({
		fact: "-",
		cls: "town_hall",
		reason: "no Town Hall placed; stars from the hall cannot be earned"
	});
	return {
		base,
		hall,
		mapped,
		skipped,
		note: `${MODEL_NOTE} Classes mapped by shared 3D asset; levels set to the mapped hall level.`
	};
}
/** Is this placement valid, is it good, what would be better? Every number comes from simulations below. */
function explainPlace(base, kind, x, y, now, alternatives = 3) {
	const d = DEF[kind];
	if (!d) return {
		valid: false,
		reason: "unknown building"
	};
	const valid = place(base, kind, x, y, 0, now, { free: true });
	if (!valid.ok) return {
		valid: false,
		reason: valid.reason
	};
	const before = {
		cover: minCover(base),
		attack: attackScore(base)
	};
	const afterBase = valid.base;
	const after = {
		cover: minCover(afterBase),
		attack: attackScore(afterBase)
	};
	const opts = [];
	for (let ty = 2; ty < 48; ty += 2) for (let tx = 2; tx < 48; tx += 2) {
		if (tx === x && ty === y || !canPlace(base, kind, tx, ty).ok) continue;
		const r = place(base, kind, tx, ty, 0, now, { free: true });
		if (!r.ok) continue;
		const c = minCover(r.base);
		opts.push({
			x: tx,
			y: ty,
			score: d.targets === "air" ? c.weakest_air : d.targets === "ground" ? c.weakest_ground : c.weakest_ground + c.weakest_air
		});
	}
	opts.sort((a, b) => b.score - a.score);
	const alts = opts.slice(0, alternatives).map((o) => {
		const r = place(base, kind, o.x, o.y, 0, now, { free: true });
		return {
			x: o.x,
			y: o.y,
			cover: r.ok ? minCover(r.base) : null,
			attack: r.ok ? attackScore(r.base).best : null
		};
	});
	const cost = {
		...d.cost,
		have: Math.floor(base[d.cost.res] ?? 0)
	};
	return {
		valid: true,
		kind,
		name: d.name,
		x,
		y,
		cost: {
			...cost,
			affordable: cost.have >= cost.amount
		},
		before,
		after,
		alternatives: alts,
		note: MODEL_NOTE
	};
}
function handle(req) {
	switch (req.op) {
		case "starter": return { base: starterBase() };
		case "plan_base": return {
			...planBase({
				hall: req.hall,
				style: req.style
			}),
			note: MODEL_NOTE
		};
		case "limits": return { limits: armyLimits(req.base, req.now ?? 1e400) };
		case "cover": return minCover(req.base);
		case "candidates": {
			const limits = req.limits ?? (req.attacker ? armyLimits(req.attacker) : referenceLimits(hallLevel(req.defender)));
			return {
				limits,
				candidates: candidates(req.defender, limits, req.research ?? {}),
				note: MODEL_NOTE
			};
		}
		case "candidate_features": {
			const limits = req.limits ?? referenceLimits(req.hall ?? hallLevel(req.defender));
			return {
				limits,
				candidates: candidateFeatures(req.defender, limits),
				note: MODEL_NOTE
			};
		}
		case "simulate": {
			const bt = simulatePlan(req.defender, req.army, req.steps, req.research ?? {});
			return {
				stars: stars(bt),
				pct: destruction(bt),
				time_s: Math.round(bt.time * 10) / 10,
				log: bt.log.slice(-12),
				note: MODEL_NOTE
			};
		}
		case "apply": {
			const a = req.action, now = req.now ?? 0;
			return a.type === "place" ? place(req.base, a.kind, a.x, a.y, a.rot ?? 0, now) : a.type === "move" ? move(req.base, a.id, a.x, a.y, a.rot ?? 0) : a.type === "upgrade" ? upgrade(req.base, a.id, now) : a.type === "remove" ? remove(req.base, a.id) : {
				ok: false,
				reason: `unknown action ${a.type}`
			};
		}
		case "check_place": return canPlace(req.base, req.kind, req.x, req.y);
		case "explain_place": return explainPlace(req.base, req.kind, req.x, req.y, req.now ?? 0, req.alternatives ?? 3);
		case "from_facts": return fromFacts(req.facts, req.th ?? 13);
		case "catalog": return {
			buildings: BUILDINGS.map((b) => ({
				kind: b.kind,
				name: b.name,
				size: b.size,
				cat: b.cat,
				targets: b.targets ?? null,
				range: b.range ?? null,
				asset: b.asset
			})),
			grid: 50,
			build: [2, 48]
		};
		default: throw new Error(`unknown op ${req.op}`);
	}
}
const answer = (raw) => {
	try {
		return JSON.stringify({
			ok: true,
			result: handle(JSON.parse(raw))
		});
	} catch (e) {
		return JSON.stringify({
			ok: false,
			error: String(e.message ?? e)
		});
	}
};
/** Wire the engine to a process's stdin/stdout: one request per run, or one per line with --serve. */
function serveStdio(proc) {
	let raw = "";
	const serve = proc.argv.includes("--serve");
	proc.stdin.setEncoding("utf8");
	proc.stdin.on("data", (c) => {
		raw += c;
		if (!serve) return;
		let nl;
		while ((nl = raw.indexOf("\n")) >= 0) {
			const line = raw.slice(0, nl);
			raw = raw.slice(nl + 1);
			if (line.trim()) proc.stdout.write(answer(line) + "\n");
		}
	});
	proc.stdin.on("end", () => {
		if (!serve) proc.stdout.write(answer(raw));
	});
}
if (typeof process !== "undefined" && process.argv?.[1]?.endsWith("engine.mjs")) serveStdio(process);
export { MODEL_NOTE, answer, candidateFeatures, candidates, explainPlace, fromFacts, handle, kindForClass, serveStdio };
