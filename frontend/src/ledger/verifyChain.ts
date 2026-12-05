/*
 * frontend/src/ledger/verifyChain.ts - in-browser recompute of a run's hash chain (REQ-LED-004, REQ-WEB-014).
 *
 * In:   ledger lines {seq, ts, run_id, kind, ref, body, prev_hash, hash} (from a replay file or GET /api/ledger lines).
 * Out:  verifyChain(lines, allowHidden) -> {ok, checked, broken_at, reason, head}; canonicalJson(v); sha256Hex(text).
 * Same canonical form as core/canonical.py: keys sorted, no spaces, numbers as JSON.stringify writes them, strings as
 * JSON.stringify escapes them. Checked against contracts/ledger_vectors.json in verifyChain.test.ts.
 * What it proves: the record was not changed after it was written. Not that the facts or advice are right.
 */
import type { LedgerLine } from "../events/types";

export const GENESIS_HASH = "0".repeat(64);

export function canonicalJson(v: unknown): string {
  if (v === null || v === undefined) return "null";
  if (typeof v === "boolean") return v ? "true" : "false";
  if (typeof v === "number") {
    if (!Number.isFinite(v)) throw new Error("NaN and infinity cannot be hashed canonically");
    return JSON.stringify(v);
  }
  if (typeof v === "string") return JSON.stringify(v);
  if (Array.isArray(v)) return "[" + v.map(canonicalJson).join(",") + "]";
  if (typeof v === "object") {
    const o = v as Record<string, unknown>;
    return "{" + Object.keys(o).sort().map((k) => JSON.stringify(k) + ":" + canonicalJson(o[k])).join(",") + "}";
  }
  throw new Error(`cannot hash ${typeof v}`);
}

export async function sha256Hex(text: string): Promise<string> {
  const buf = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}

export async function lineHash(l: LedgerLine): Promise<string> {
  const { seq, ts, run_id, kind, ref, body, prev_hash } = l;
  return sha256Hex(canonicalJson({ seq, ts, run_id, kind, ref, body, prev_hash }));
}

export interface ChainResult { ok: boolean; checked: number; broken_at: number | null; reason: string | null; head: string | null; hidden?: number }

/** `allowHidden`: accept lines whose content the backend withheld (another profile's); only their links are checked and
 * they are counted in `hidden`. Off for files, so a recording cannot skip the content check by calling a line hidden. */
export async function verifyChain(lines: LedgerLine[], allowHidden = false): Promise<ChainResult> {
  let prev = GENESIS_HASH;
  let checked = 0;
  let hidden = 0;
  for (const l of lines) {
    if (l.seq !== checked + 1) return { ok: false, checked, broken_at: l.seq, reason: `expected seq ${checked + 1}, found ${l.seq}`, head: prev };
    if (l.prev_hash !== prev) return { ok: false, checked, broken_at: l.seq, reason: "prev_hash does not match the line before", head: prev };
    const skip = allowHidden && l.redacted === true;
    if (skip) hidden += 1;
    if (!skip && (await lineHash(l)) !== l.hash) return { ok: false, checked, broken_at: l.seq, reason: "line content no longer matches its hash", head: prev };
    prev = l.hash;
    checked += 1;
  }
  return { ok: true, checked, broken_at: null, reason: null, head: lines.length ? prev : null, ...(hidden ? { hidden } : {}) };
}
