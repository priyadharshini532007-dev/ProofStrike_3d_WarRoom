// Sequencer: duplicates dropped, gaps held and refetched, order restored (REQ-EVT-005).
import { describe, expect, it } from "vitest";
import { Sequencer } from "./bus";
import type { Envelope } from "./types";

const e = (seq: number, run = "R-20261204-0001") => ({ seq, run_id: run } as Envelope);

describe("Sequencer", () => {
  it("delivers in order, drops duplicates, holds early events and asks for the gap", () => {
    const out: number[] = [];
    const asks: [string, number][] = [];
    const s = new Sequencer((x) => out.push(x.seq), (r, a) => asks.push([r, a]));
    s.push(e(1));
    s.push(e(1));
    s.push(e(4));
    expect(out).toEqual([1]);
    expect(asks).toEqual([["R-20261204-0001", 1]]);
    s.push(e(2));
    s.push(e(3));
    expect(out).toEqual([1, 2, 3, 4]);
  });

  it("keeps runs apart", () => {
    const out: string[] = [];
    const s = new Sequencer((x) => out.push(`${x.run_id}:${x.seq}`), () => {});
    s.push(e(1, "R-20261204-0001"));
    s.push(e(1, "R-20261204-0002"));
    expect(out).toEqual(["R-20261204-0001:1", "R-20261204-0002:1"]);
  });
});
