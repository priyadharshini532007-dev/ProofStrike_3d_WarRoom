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

export interface RunRow { run_id: string; started_at: string | null; finished_at: string | null; mode: string | null; status: string; receipt_hash: string | null; error: string | null }
export interface Metric { label: string; value: string | number | null; basis: string }
export interface AgentProfileData {
  key: string; runs: number; generated_at: string;
  identity: { name: string; role: string; mission: string; category: string; responsibility: string };
  capabilities: Record<"perceives" | "processes" | "algorithms" | "decisions" | "tools" | "produces", string[]>;
  communication: { receives_from: string[]; sends_to: string[]; conflicts: string[]; collective_role: string };
  intelligence: { status: string; current: string[]; last_active: string | null; history: { run_id: string; seq: number; ts: string; type: string; text: string }[] };
  performance: Metric[];
}

export const api = {
  /** One agent's profile: description of its code + live stats computed from recorded runs (app/agent_stats.py). */
  agent: (key: string) =>
    fetch("/api/agents").then((r) => j<{ runs: number; generated_at: string; agents: Record<string, Omit<AgentProfileData, "runs" | "generated_at">> }>(r))
      .then((all) => ({ ...all.agents[key], runs: all.runs, generated_at: all.generated_at }) as AgentProfileData),
  health: () => fetch("/api/health").then((r) => j<Health>(r)),
  about: () => fetch("/api/about").then((r) => j<{ disclaimer: string; limits: string[]; proof_wording: string }>(r)),
  rules: () => fetch("/api/rules").then((r) => j<RulesInfo>(r)),
  /** Upload one screenshot or video (multipart). XHR so the caller sees real upload progress (0-100). */
  startRun: (file: File, thLevel: number, taps: [number, number][] | null, onProgress?: (pct: number) => void) => {
    const fd = new FormData();
    fd.append(file.type.startsWith("video/") ? "video" : "screenshot", file); // a video: the backend analyses its sharpest frame
    fd.append("th_level", String(thLevel));
    fd.append("account", "{}");
    if (taps && taps.length === 2) fd.append("taps", JSON.stringify(taps));
    type Started = { run_id: string; stream: string; source: { frame_index: number; time_s: number | null; frames_sampled: number } | null };
    return new Promise<Started>((resolve, reject) => {
      const x = new XMLHttpRequest();
      x.open("POST", "/api/runs");
      x.upload.onprogress = (e) => { if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100)); };
      x.onerror = () => reject(new Error("network error: the backend is not reachable"));
      x.onload = () => {
        let body: any = null;
        try { body = JSON.parse(x.responseText); } catch { /* not JSON */ }
        if (x.status >= 200 && x.status < 300 && body) resolve(body as Started);
        else reject(new Error(typeof body?.detail === "string" ? body.detail : body?.detail ? JSON.stringify(body.detail) : `${x.status}`));
      };
      x.send(fd);
    });
  },
  /** Every recorded run, newest first (app/events.py GET /api/runs). */
  runs: () => fetch("/api/runs").then((r) => j<{ runs: RunRow[] }>(r)).then((b) => b.runs),
  /** Poll a run until the backend reports it finished or failed. */
  waitRun: async (runId: string, everyMs = 1000, maxMs = 10 * 60 * 1000): Promise<RunRow> => {
    const t0 = Date.now();
    for (;;) {
      const s = await fetch(`/api/runs/${runId}`).then((r) => j<{ run: RunRow }>(r));
      if (s.run.status === "finished" || s.run.status === "error") return s.run;
      if (Date.now() - t0 > maxMs) throw new Error(`run ${runId} did not finish within ${maxMs / 60000} minutes`);
      await new Promise((r) => setTimeout(r, everyMs));
    }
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
