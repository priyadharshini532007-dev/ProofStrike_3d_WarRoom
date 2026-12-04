// Every engine op the backend uses (sim/engine.py), the error path and the stdin/stdout loop.
import { describe, expect, it } from "vitest";
import { answer, fromFacts, handle, kindForClass, serveStdio } from "./engine_cli";
import { starterBase } from "./sim";

const planned = () => handle({ op: "plan_base", hall: 3, style: "balanced" }).base;

describe("engine ops", () => {
  it("answers every op", () => {
    const base = planned();
    expect(handle({ op: "starter" }).base.buildings.length).toBeGreaterThan(0);
    const limits = handle({ op: "limits", base }).limits;
    expect(limits.housing).toBeGreaterThan(0);
    expect(handle({ op: "cover", base }).weakest_ground).toBeGreaterThanOrEqual(0);
    const c1 = handle({ op: "candidates", defender: base });
    const c2 = handle({ op: "candidates", defender: base, attacker: base });
    const c3 = handle({ op: "candidates", defender: base, limits });
    expect(c1.candidates.length && c2.candidates.length && c3.candidates.length).toBeTruthy();
    const f = handle({ op: "candidate_features", defender: base });
    const f2 = handle({ op: "candidate_features", defender: base, limits, hall: 2 });
    expect(f.candidates[0].side_cover).toBeGreaterThanOrEqual(0);
    expect(f2.candidates.length).toBeGreaterThan(0);
    const pick = f.candidates[0];
    const sim = handle({ op: "simulate", defender: base, army: pick.army, steps: pick.steps });
    expect(sim.pct).toBeGreaterThanOrEqual(0);
    const s = starterBase();
    s.gold = 100000; s.mana = 100000;
    const placed = handle({ op: "apply", base: s, action: { type: "place", kind: "cannon", x: 10, y: 10 } });
    expect(placed.ok).toBe(true);
    const id = placed.base.buildings.at(-1).id;
    expect(handle({ op: "apply", base: placed.base, action: { type: "move", id, x: 14, y: 10 } }).ok).toBe(true);
    handle({ op: "apply", base: placed.base, action: { type: "upgrade", id } });
    expect(handle({ op: "apply", base: placed.base, action: { type: "remove", id } }).ok).toBe(true);
    expect(handle({ op: "apply", base: s, action: { type: "fly" } }).ok).toBe(false);
    expect(handle({ op: "check_place", base: s, kind: "cannon", x: 10, y: 10 }).ok).toBe(true);
    expect(handle({ op: "catalog" }).grid).toBe(50);
    expect(() => handle({ op: "nope" })).toThrow("unknown op");
  });

  it("explains placements, refuses invalid ones", () => {
    const s = starterBase();
    expect(handle({ op: "explain_place", base: s, kind: "nothing", x: 10, y: 10 }).valid).toBe(false);
    expect(handle({ op: "explain_place", base: s, kind: "cannon", x: 0, y: 0 }).valid).toBe(false);
    const sky = handle({ op: "explain_place", base: s, kind: "sky_lance", x: 10, y: 10, alternatives: 1 });
    const air = Object.values((globalThis as any).__DEF ?? {}).length; void air;
    expect(sky.valid || sky.reason).toBeTruthy();
    const e = handle({ op: "explain_place", base: s, kind: "cannon", x: 10, y: 10, now: 0 });
    expect(e.valid).toBe(true);
    expect(e.cost.amount).toBeGreaterThan(0);
  });

  it("rebuilds a world from detected facts and reports what it skipped", () => {
    expect(kindForClass("town_hall")).toBe("hall");
    expect(kindForClass("not_a_building")).toBeNull();
    const r = fromFacts([
      { id: "B-001", cls: "cannon", tile: [10, 10] },
      { id: "B-002", cls: "cannon", tile: [10, 10] },
      { id: "B-003", cls: "unknown_thing", tile: [1, 1] },
      { id: "B-004", cls: "cannon", tile: null },
    ], 13);
    expect(r.mapped.length).toBe(1);
    expect(r.skipped.map((x) => x.reason)).toEqual(expect.arrayContaining(["overlaps another building or the edge", "no game building for this class", "not placed on the grid"]));
    expect(r.skipped.some((x) => x.cls === "town_hall")).toBe(true);
    expect(handle({ op: "from_facts", facts: [{ id: "B-1", cls: "town_hall", tile: [20, 20] }] }).hall).toBe(1);
  });
});

describe("stdio loop", () => {
  const fake = (argv: string[]) => {
    const h: Record<string, (c?: any) => void> = {};
    const out: string[] = [];
    serveStdio({ argv, stdin: { setEncoding() {}, on: (ev, f) => { h[ev] = f; } }, stdout: { write: (s) => out.push(s) } });
    return { h, out };
  };
  it("one-shot: answers once at end of input", () => {
    const { h, out } = fake(["node", "engine.mjs"]);
    h.data!('{"op": "cat');
    h.data!('alog"}');
    h.end!();
    expect(JSON.parse(out[0]).ok).toBe(true);
  });
  it("serve: one answer per line, errors as ok=false", () => {
    const { h, out } = fake(["node", "engine.mjs", "--serve"]);
    h.data!('{"op": "catalog"}\n\n{"op": "nope"}\n{"op": "cat');
    h.data!('alog"}\n');
    h.end!();
    expect(out.map((o) => JSON.parse(o).ok)).toEqual([true, false, true]);
    expect(JSON.parse(answer("not json")).ok).toBe(false);
  });
});
