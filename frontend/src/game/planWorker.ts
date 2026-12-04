/*
 * frontend/src/game/planWorker.ts - runs the rival AI's attack planning (planAttack in sim.ts) off the main thread.
 * The Critic simulates every candidate army to the end of the battle, which takes a few seconds against a big base;
 * here it does not freeze the 3D view. Input: { defender, limits, research }; output: the AttackPlan.
 */
import { planAttack } from "./sim";

self.onmessage = (e: MessageEvent) => {
  const { defender, limits, research } = e.data;
  self.postMessage(planAttack(defender, limits, research));
};
