// verifyChain.ts must give byte-identical JSON and hashes to core/canonical.py (contracts/ledger_vectors.json).
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { canonicalJson, sha256Hex, verifyChain } from "./verifyChain";

const root = join(__dirname, "../../..");
const vectors = JSON.parse(readFileSync(join(root, "contracts/ledger_vectors.json"), "utf8"));
const replay = JSON.parse(readFileSync(join(root, "fixtures/replay/R-20261204-0001.json"), "utf8"));

describe("canonical JSON + sha256", () => {
  for (const v of vectors.canonical) {
    it(`vector ${v.json.slice(0, 30)}`, async () => {
      expect(canonicalJson(v.value)).toBe(v.json);
      expect(await sha256Hex(v.json)).toBe(v.sha256);
    });
  }
});

describe("verifyChain", () => {
  it("accepts the shared chain vector", async () => {
    const r = await verifyChain(vectors.chain);
    expect(r).toMatchObject({ ok: true, checked: vectors.chain.length });
  });

  it("accepts the recorded replay's full ledger", async () => {
    const r = await verifyChain(replay.ledger);
    expect(r.ok).toBe(true);
    expect(r.checked).toBe(replay.ledger.length);
  });

  it("finds a changed body", async () => {
    const lines = structuredClone(replay.ledger);
    lines[5].body = { ...lines[5].body, tampered: true };
    const r = await verifyChain(lines);
    expect(r).toMatchObject({ ok: false, broken_at: lines[5].seq });
  });

  it("checks only the links of another profile's hidden lines, and only when allowed", async () => {
    const lines = structuredClone(replay.ledger);
    const { seq, prev_hash, hash } = lines[4];
    lines[4] = { seq, prev_hash, hash, redacted: true };
    expect(await verifyChain(lines, true)).toMatchObject({ ok: true, hidden: 1, checked: lines.length });
    expect(await verifyChain(lines)).toMatchObject({ ok: false, broken_at: seq });
    lines[4] = { ...lines[4], hash: "f".repeat(64) };
    expect((await verifyChain(lines, true)).ok).toBe(false);
  });

  it("finds a removed line", async () => {
    const lines = structuredClone(replay.ledger);
    lines.splice(3, 1);
    expect((await verifyChain(lines)).ok).toBe(false);
  });
});
