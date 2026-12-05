/*
 * frontend/src/api.ts - calls to app/main.py (proxied by Vite under /api). Errors are thrown with the server's message.
 */
import type { AgentKey, Timeline } from "./events/types";
import type { LedgerLine } from "./events/types";

/** An error answer from the API: the server's message, plus the HTTP status (401 = not signed in). */
export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}

async function j<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = `${r.status}`;
    try {
      const b = await r.json();
      msg = typeof b.detail === "string" ? b.detail : JSON.stringify(b.detail ?? b);
    } catch { /* not JSON */ }
    throw new ApiError(msg, r.status);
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
  signed_in?: boolean;               // false: descriptions only, no run counted (sign in to see the agent's work)
  identity: { name: string; role: string; mission: string; category: string; responsibility: string };
  capabilities: Record<"perceives" | "processes" | "algorithms" | "decisions" | "tools" | "produces", string[]>;
  communication: { receives_from: string[]; sends_to: string[]; conflicts: string[]; collective_role: string };
  intelligence: { status: string; current: string[]; last_active: string | null; history: { run_id: string; seq: number; ts: string; type: string; text: string }[] };
  performance: Metric[];
  workspace?: {
    tools: { run_id: string; seq: number; ts: string; tool: string; ok: boolean; ms: number; summary: string; error?: string }[];
    tool_stats: { tool: string; calls: number; median_ms: number; max_ms: number }[];
    messages: { run_id: string; seq: number; ts: string; from: string; to: string; kind: string; text: string }[];
    stages: { run_id: string; seq: number; ts: string; stage: number; name: string; status: string; detail: string }[];
  };
}

export interface Profile { id: string; name: string; player_tag?: string | null; created_at: string; has_passphrase?: boolean }
export interface SignIn { name?: string; player_tag?: string; profile_id?: string; passphrase?: string }
export interface WorldSummary { id: string; name: string; role: "player" | "opponent"; source: string; updated_at: string; buildings: number; hall: number | null }
export interface Cover { ground: Record<string, number>; air: Record<string, number>; weakest_ground: number; weakest_air: number }
export interface WorldBuilding { id: string; kind: string; x: number; y: number; rot: number; level: number; readyAt: number }
export interface WorldState extends WorldSummary { now: number; base: { buildings: WorldBuilding[]; gold: number; mana: number; dusk: number }; cover: Cover; limits: { housing: number; spellSpace: number }; note: string }
export interface AttackRef { style: string; side: string; stars: number; pct: number }
export interface PlaceExplanation {
  verdict: "good" | "neutral" | "bad" | "invalid"; confidence: number | null; confidence_basis?: string; reason?: string; delta_pct?: number; delta_stars?: number;
  opinions: Partial<Record<AgentKey, string>>;
  explanation: { valid: boolean; reason?: string; kind?: string; name?: string; cost?: { res: string; amount: number; have: number; affordable: boolean }; before?: { cover: Cover; attack: { best: AttackRef | null } }; after?: { cover: Cover; attack: { best: AttackRef | null } };
    alternatives?: { x: number; y: number; cover: Cover | null; attack: AttackRef | null }[]; note?: string };
}
export interface AttackResult {
  ok: boolean; reason?: string; pick?: { style: string; side: string; predicted_pct: number; side_cover: number; housing: number; spell_space: number };
  candidates?: { rank: number; style: string; side: string; predicted_pct: number; side_cover: number }[];
  debate: { from: string; to: string; kind: string; text: string }[]; verification?: { result: string; reason: string };
  simulation?: { stars: number; pct: number; time_s: number; log: { t: number; who: string; text: string }[]; note: string };
  outcome?: { predicted_pct: number; actual_pct: number; abs_error: number; model_after: { n: number; mae: number | null } };
  steps?: { troop?: string; spell?: string; px?: number; py?: number; at: number }[]; decision_hash: string; ledger_hash?: string;
}
export interface RunExplain {
  run_id: string; verdict: string; recommendation: { style: string; side: string; predicted_pct: number; simulated: { stars: number; pct: number } | null } | null;
  alternatives: { rank: number; style: string; side: string; predicted_pct: number }[]; opinions: Record<string, string>;
  debate: { from: string; to: string; kind: string; text: string }[]; outcomes: { source: string; predicted_pct: number; actual_pct: number; abs_error: number }[];
  calibration: { outcomes: number; within_10_points: number; confidence: number | null; basis: string }; note: string;
}
export interface KbCoverage { built: boolean; sourced: number; unknown: number; chapters: { id: string; title: string; topics: { topic: string; subject: string | null; rules: string[]; status: string }[] }[] }
export interface KbLookup { subject: string; aspect: string; rule: string | null; status: string; value: unknown; unit: string | null; rule_id: string | null; min?: number;
  sources: { url: string; read: string | null; says: string }[]; manual_refs: { id: string; title: string }[]; model: { name: string; range: number | null; targets: string | null; size: number; note: string } | null; reason?: string; note?: string }

export interface UpgradeIn { requires?: string[]; due_h?: number | null; name: string; kind: "building" | "hero" | "lab"; hours: number; priority: number; cost?: { res: "gold" | "elixir" | "dark"; amount: number } | null }
export interface WarWindow { label: string; start_h: number; end_h: number }
export interface VillageReq { caps?: Partial<Record<"gold" | "elixir" | "dark", number>>; builders: number[]; lab_h: number; resources: Partial<Record<"gold" | "elixir" | "dark", number>>; wars: WarWindow[]; upgrades: UpgradeIn[]; clan_tag?: string | null }
export interface PlanRow { id: string; name: string; kind: string; worker: string; start_h: number; end_h: number; hours: number; priority: number;
  cost: UpgradeIn["cost"]; why: string[]; affordable: boolean | null; short?: { res: string; amount: number } }
export interface PlanMetrics { finish_h: number; idle_builder_hours: number; lab_idle_hours: number; hero_war_conflicts: number; items: number; unaffordable_now: number }
export interface VillagePlan {
  infeasible?: { id: string; name: string; reason: string }[]; feasible?: boolean; method?: string;
  plan: PlanRow[]; alerts: string[]; verification: { result: "approved" | "rejected"; checks: { rule: string; ok: boolean; detail: string }[] };
  metrics: PlanMetrics; baseline: { name: string; metrics: PlanMetrics; hero_war_conflicts: number };
  messages: { from: string; to: string; kind: string; text: string }[]; note: string; wars: WarWindow[]; war_source: string | null;
  planned_at: string; ledger_seq: number; ledger_hash: string;
}
export interface Callout { at: number; kind: "warning" | "step"; text: string; claim_id?: string; unit?: string; role?: string; real_units?: string[]; yours?: Record<string, number> }
export interface CalloutScript {
  run_id: string; side: string; style: string; label: string; role_note: string; callouts: Callout[];
  army: { unit: string; role: string; real_units: string[]; yours: Record<string, number>; group: string; count: number }[];
}
export interface AccountFact { kind: string; subject: string; value: unknown; source: string }

const post = (url: string, body?: unknown) =>
  fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  // ---- local profiles and signed sessions (app/profiles.py). A passphrase for this app only; never a game login.
  session: () => fetch("/api/session").then((r) => (r.status === 401 ? null : j<{ profile: Profile }>(r).then((b) => b.profile))),
  profiles: () => fetch("/api/profiles").then((r) => j<{ profiles: Profile[] }>(r)).then((b) => b.profiles),
  signIn: (body: SignIn) => post("/api/session", body).then((r) => j<{ profile: Profile }>(r)).then((b) => b.profile),
  signOut: () => fetch("/api/session", { method: "DELETE" }).then((r) => j<unknown>(r)),
  // ---- server-side worlds (game engine on the backend)
  worlds: () => fetch("/api/worlds").then((r) => j<{ worlds: WorldSummary[] }>(r)).then((b) => b.worlds),
  createWorld: (body: { name: string; role: "player" | "opponent"; source: "starter" | "plan" | "run"; hall?: number; style?: string; run_id?: string; th?: number }) =>
    post("/api/worlds", body).then((r) => j<{ world: WorldSummary; note: string | null }>(r)),
  world: (id: string) => fetch(`/api/worlds/${id}`).then((r) => j<WorldState>(r)),
  explainPlace: (id: string, kind: string, x: number, y: number) => post(`/api/worlds/${id}/explain`, { kind, x, y }).then((r) => j<PlaceExplanation>(r)),
  act: (id: string, action: { type: string; kind?: string; x?: number; y?: number; id?: string; rot?: number }) =>
    post(`/api/worlds/${id}/actions`, action).then((r) => j<{ ok: boolean; reason?: string; rationale: PlaceExplanation | null; decision_hash: string | null; ledger_hash: string }>(r)),
  attack: (attacker: string, defender: string) => post(`/api/worlds/${attacker}/attack/${defender}`).then((r) => j<AttackResult>(r)),
  // ---- strategy, outcomes and explanations of analysis runs
  explainRun: (runId: string) => fetch(`/api/runs/${runId}/explain`).then((r) => j<RunExplain>(r)),
  reportOutcome: (runId: string, stars: number, pct: number, note: string) => post(`/api/runs/${runId}/outcome`, { stars, pct, note }).then((r) => j<unknown>(r)),
  strategyModel: () => fetch("/api/strategy/model").then((r) => j<{ weights: number[]; n: number; mae: number | null; features: string[]; calibration: RunExplain["calibration"]; recent: { ts: string; source: string; style: string; side: string; predicted_pct: number; actual_pct: number; abs_error: number }[] }>(r)),
  // ---- knowledge base (manual index + sourced Rules Pack)
  kb: () => fetch("/api/kb").then((r) => j<{ source: { file: string; sha256: string; built_at: string; paragraphs: number }; rules_version: string; coverage: KbCoverage }>(r)),
  kbLookup: (subject: string, aspect: string, th?: number) =>
    fetch(`/api/kb/lookup?${new URLSearchParams({ subject, aspect, ...(th ? { th: String(th) } : {}) })}`).then((r) => j<KbLookup>(r)),

  /** One agent's profile: description of its code + live stats computed from recorded runs (app/agent_stats.py). */
  agent: (key: string) =>
    fetch("/api/agents").then((r) => j<{ runs: number; generated_at: string; signed_in?: boolean; agents: Record<string, Omit<AgentProfileData, "runs" | "generated_at">> }>(r))
      .then((all) => ({ ...all.agents[key], runs: all.runs, generated_at: all.generated_at, signed_in: all.signed_in }) as AgentProfileData),
  // ---- village time: the Upgrade & Economy agent (agents/economy.py) and live raid callouts
  replan: (runId: string, after_s: number, delay_s: number) => post(`/api/runs/${runId}/replan`, { after_s, delay_s }).then((r) => j<{ timeline: Timeline; ledger_seq: number; ledger_hash: string }>(r)),
  villagePlan: (body: VillageReq) => post("/api/village/plan", body).then((r) => j<VillagePlan>(r)),
  callouts: (runId: string) => fetch(`/api/runs/${runId}/callouts`).then((r) => j<CalloutScript>(r)),
  account: (tag: string) => post("/api/account", { tag }).then((r) => j<{ mode: string; facts: AccountFact[] }>(r)),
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
