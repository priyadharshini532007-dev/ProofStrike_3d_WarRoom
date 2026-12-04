/*
 * frontend/src/api.ts - calls to app/main.py (proxied by Vite under /api). Errors are thrown with the server's message.
 */
import type { LedgerLine } from "./events/types";

async function j<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = `${r.status}`;
    try {
      const b = await r.json();
      msg = typeof b.detail === "string" ? b.detail : JSON.stringify(b.detail ?? b);
    } catch { /* not JSON */ }
    throw new Error(msg);
  }
  return (await r.json()) as T;
}

export interface Health { ok: boolean; rules: string; detector: string; ledger_lines: number; tactician_provider: string; verifier_provider: string; keys_present: Record<string, boolean> }
export interface RuleEntry { rule: string; subject: string; value: unknown; unit?: string; min?: number; status: string; note?: string; sources: { url: string; read: string | null; says: string; by?: string }[] }
export interface RulesInfo { version: string; hash: string; stale_banner: string | null; provisional: string[]; contested: string[]; entries: Record<string, RuleEntry> }
export interface Baseline { statements: string[]; provider: string; model: string; label: string; cached: boolean }

export const api = {
  health: () => fetch("/api/health").then((r) => j<Health>(r)),
  about: () => fetch("/api/about").then((r) => j<{ disclaimer: string; limits: string[]; proof_wording: string }>(r)),
  rules: () => fetch("/api/rules").then((r) => j<RulesInfo>(r)),
  startRun: (file: File, thLevel: number, taps: [number, number][] | null) => {
    const fd = new FormData();
    fd.append(file.type.startsWith("video/") ? "video" : "screenshot", file); // a video: the backend analyses its sharpest frame
    fd.append("th_level", String(thLevel));
    fd.append("account", "{}");
    if (taps && taps.length === 2) fd.append("taps", JSON.stringify(taps));
    return fetch("/api/runs", { method: "POST", body: fd }).then((r) => j<{ run_id: string; stream: string; source: { frame_index: number; time_s: number | null; frames_sampled: number } | null }>(r));
  },
  correct: (factId: string, body: { run_id: string; kind: string; cls?: string }) =>
    fetch(`/api/facts/${factId}/correct`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then((r) => j<unknown>(r)),
  verifyServer: (runId: string) =>
    fetch("/api/ledger/verify", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ run_id: runId }) }).then((r) => j<{ ok: boolean; checked: number }>(r)),
  ledgerLines: () => fetch("/api/ledger/lines").then((r) => j<{ lines: LedgerLine[] }>(r)),
  baseline: (runId: string) => fetch(`/api/runs/${runId}/baseline`, { method: "POST" }).then((r) => j<Baseline>(r)),
  approve: (runId: string, decision: "approved" | "rejected", note: string) =>
    fetch(`/api/runs/${runId}/approval`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ decision, note: note || undefined }) }).then((r) => j<unknown>(r)),
};
