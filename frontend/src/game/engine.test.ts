// The browser engine reproduces contracts/engine_vectors.json, the same vectors tests_py/test_engine.py checks through
// the bundled backend copy (sim/engine.mjs): one engine, two callers.
import { describe, expect, it } from "vitest";
import V from "../../../contracts/engine_vectors.json";
import { candidates } from "./engine_cli";
import { armyLimits, canPlace, planBase, starterBase } from "./sim";

describe("engine vectors", () => {
  it("placement checks", () => {
    const st = starterBase();
    for (const v of V.check_place) expect(canPlace(st, v.kind, v.x, v.y).ok).toBe(v.ok);
  });
  it("planned base and simulated attack candidates", () => {
    const pb = planBase({ hall: 2 }).base;
    expect(pb.buildings.length).toBe(V.plan_base_hall2.buildings);
    const c = candidates(pb, armyLimits(planBase({ hall: 2 }).base));
    expect(c.map((x) => [x.style, x.side, x.stars, x.pct])).toEqual(V.plan_base_hall2.all);
  }, 60000);
});
