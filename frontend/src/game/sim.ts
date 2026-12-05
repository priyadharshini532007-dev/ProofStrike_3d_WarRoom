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
export * from "./base";
export * from "./battle";
export * from "./planner";
