/*
 * frontend/src/game/layouts.ts - fixed opponent maps transcribed from the two base screenshots the user supplied.
 *
 * How they were made: each screenshot was un-skewed onto a tile grid (isometric -> top-down), then every wall line and
 * building footprint was read off by hand and checked by drawing the footprints back over the image. The MAP (wall
 * lines, compartments, where each building stands) follows the screenshot; the BUILDINGS are Proofstrike's own,
 * picked by role (air defence -> Sky Lance, splash tower -> Arcane Spire, hidden tesla -> Storm Coil, crossbow ->
 * Ballista, beam tower -> Arc Pylon, big artillery -> Storm Artillery, collectors -> Gold Mine / Mana Well, ...).
 * Positions are accurate to about one tile; the home-village shot has camera perspective, so it is less exact.
 * Coordinates are in the transcription frame; `offset` moves them into the 50x50 game grid.
 */

export interface Layout {
  id: string;
  name: string;
  source: string;
  hall: number;                                  // Command Hall level of this opponent
  level: number;                                 // level of its other buildings
  loot: { gold: number; mana: number; dusk: number };
  offset: [number, number];
  walls: [number, number, number, number][];     // inclusive segments x0,y0 -> x1,y1
  buildings: [string, number, number][];         // kind, min-corner x, y
}

export const LAYOUTS: Layout[] = [
  {
    id: "fortress",
    name: "Fortress Ring",
    source: "your screenshot 1 (late-game war base, ringed compartments)",
    hall: 5, level: 4,
    loot: { gold: 9000, mana: 9000, dusk: 600 },
    offset: [2, 2],
    walls: [[5,7,18,7],[18,7,18,13],[10,13,18,13],[10,13,10,32],[5,7,5,39],[5,39,18,39],[18,33,18,39],[12,33,18,33],[30,7,43,7],[30,7,30,13],[30,13,38,13],[38,13,38,33],[43,7,43,39],[30,39,43,39],[30,33,30,39],[30,33,38,33],[22,12,22,16],[26,7,26,16],[22,7,26,7],[22,29,22,39],[27,29,27,39],[22,39,27,39],[16,17,32,17],[16,28,32,28],[16,17,16,28],[32,17,32,28],[22,17,22,28],[26,17,26,28]],
    buildings: [["hall",17,20],["keep",23,22],["artillery",28,22],["coil",17,18],["ballista",19,17],["cannon",17,24],["pylon",20,25],["ballista",27,18],["cannon",30,18],["coil",27,26],["altar",23,16],["altar",23,19],["altar",23,26],["tank",22,7],["spire",23,12],["mortar",19,6],["skymine",19,10],["skymine",20,11],["pylon",6,8],["trap",8,11],["trap",9,11],["bow",10,8],["cannon",15,9],["bow",5,10],["ballista",6,13],["lance",11,14],["cannon",14,14],["ballista",18,14],["tank",11,17],["cannon",6,16],["spire",5,19],["pylon",13,22],["mortar",6,23],["skymine",8,22],["skymine",9,22],["vault",11,26],["pylon",7,27],["bow",5,29],["ballista",8,30],["lance",11,29],["vault",15,29],["ballista",18,29],["trap",8,33],["trap",9,34],["bow",11,32],["spire",6,35],["cannon",15,34],["trap",13,37],["hut",19,35],["mortar",19,37],["mortar",27,6],["trap",27,10],["cannon",31,9],["bow",34,8],["skymine",37,9],["pylon",40,9],["bow",37,11],["ballista",39,14],["vault",31,14],["lance",34,14],["pylon",28,15],["duskvault",34,18],["mortar",39,18],["spire",39,22],["tank",34,26],["cannon",39,27],["bow",37,30],["lance",34,29],["ballista",27,29],["cannon",31,29],["spire",23,29],["skymine",24,32],["skymine",25,32],["trap",31,27],["bow",33,32],["cannon",31,35],["trap",37,34],["pylon",41,36],["hut",35,37],["hut",28,35],["mortar",27,37],["tank",23,35],["hut",6,5],["well",11,4],["mine",16,4],["camp",22,2],["well",29,3],["vault",34,4],["well",38,3],["hut",43,4],["forge",2,6],["well",2,9],["barracks",1,12],["cannon",1,16],["mine",2,20],["barracks",1,23],["camp",0,28],["well",2,32],["well",2,37],["mine",6,40],["well",10,40],["lab",16,41],["camp",22,40],["hut",31,41],["mine",34,40],["mine",38,40],["barracks",44,8],["mine",44,11],["mine",44,14],["mine",44,17],["hut",44,20],["camp",43,22],["forge",44,27],["barracks",44,30],["yard",44,36]],
  },
  {
    id: "crossroads",
    name: "Crossroads Village",
    source: "your screenshot 2 (early home village, 3x3 wall grid)",
    hall: 2, level: 2,
    loot: { gold: 2500, mana: 2500, dusk: 0 },
    offset: [2, 4],
    walls: [[14,10,30,10],[14,10,14,18],[23,10,23,18],[23,18,30,18],[30,10,30,12],[30,12,38,12],[38,12,38,20],[30,19,34,19],[34,20,42,20],[34,20,34,27],[42,20,42,27],[21,27,42,27],[10,19,10,27],[10,19,18,19],[10,27,21,27],[18,18,23,18],[18,19,18,27],[14,27,14,35],[14,35,38,35],[38,27,38,35],[22,27,22,35],[30,27,30,35]],
    buildings: [["hall",19,20],["mortar",17,12],["spire",25,12],["cannon",32,14],["bow",12,21],["mortar",29,22],["vault",36,22],["cannon",17,30],["bow",24,29],["cannon",32,30],["mine",17,4],["lab",23,4],["tank",32,5],["well",29,0],["mine",40,6],["mine",40,13],["well",41,16],["hut",42,23],["well",39,31],["hut",37,37],["well",16,37],["tank",22,37],["well",28,37],["barracks",7,6],["mine",8,14],["keep",5,21],["barracks",6,27],["barracks",7,33]],
  },
];
