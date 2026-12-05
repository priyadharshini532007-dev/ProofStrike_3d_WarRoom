"""
app/agent_stats.py - agent profiles for the War Room (master prompt section 3.3; REQ-MP-003).

In:   the Proof Ledger database (events, claims, verdicts tables) and eval/results/detector.json.
Out:  GET /api/agents -> {generated_at, runs, agents: {key: profile}}; GET /api/agents/{key} -> one profile.
      A profile = identity + capabilities + communication (fixed descriptions of the code in this repository)
      + live intelligence + performance (computed here from recorded events, never typed in).
Display names (ARCHER, GRAND WARDEN, HEADHUNTER, GUARDIAN, SCRIBE) were chosen by the project owner on 2026-12-05;
the keys (scout, tactician, critic, reviewer, ledger) and the agents' code are unchanged.
Used by: frontend/src/ui/AgentProfile.tsx (opened by clicking an agent station on the cover page).

Rules kept here:
- Every number is computed from recorded data at request time. A metric with no data is returned with value null
  and a `basis` saying why, so the UI shows "not measured yet" instead of a made-up figure.
- Only live runs count (mode "live"); dev fixtures and replays are not agent work.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from app.ownership import owners, visible
from core.ledger import Ledger, now_iso

ROOT = Path(__file__).resolve().parent.parent
DETECTOR_EVAL = ROOT / "eval" / "results" / "detector.json"
AGENT_KEYS = ("scout", "tactician", "critic", "reviewer", "ledger", "trapper", "timing")

# What each agent is and does, describing the code that runs it. Changing an agent's code means changing this.
STATIC: dict[str, dict[str, Any]] = {
    "scout": {
        "identity": {
            "name": "ARCHER", "role": "Visual intelligence and reconnaissance",
            "mission": "Turn a screenshot or video into a map of the base that every other agent can trust.",
            "category": "Perception (computer vision)",
            "responsibility": "Detect buildings, place them on the 44x44 tile grid, flag what it is unsure of.",
        },
        "capabilities": {
            "perceives": ["base screenshots (PNG/JPG)", "gameplay video: the sharpest sampled frame"],
            "processes": ["redacted image", "YOLO detections (class, box, confidence)", "grid fit (auto or two corner taps)"],
            "algorithms": ["redaction of names / chat (vision/redact.py)", "YOLO11n fine-tuned detector (vision/detect.py)",
                           "isometric grid fit (vision/grid.py)", "frame sharpness ranking (vision/video.py)"],
            "decisions": ["accept / ask to confirm / hide each detection by confidence threshold", "which video frame to analyse"],
            "tools": ["vision/detect.py", "vision/grid.py", "vision/video.py", "vision/redact.py", "rules/rules_pack.yaml (footprints, ranges)"],
            "produces": ["facts B-xxx (building, tile, confidence, status)", "defence range rings", "count warnings"],
        },
        "communication": {
            "receives_from": ["you: screenshot or video, Town Hall level, optional corner taps"],
            "sends_to": ["GRAND WARDEN and HEADHUNTER: facts", "Proof Ledger: every fact"],
            "conflicts": ["count above the Town Hall's maximum -> count warning", "low confidence -> asks you to confirm"],
            "collective_role": "Its facts are the only evidence the other agents may cite.",
        },
    },
    "tactician": {
        "identity": {
            "name": "GRAND WARDEN", "role": "Strategic intelligence and planning",
            "mission": "Propose an attack plan that can be checked line by line.",
            "category": "Planning (LLM, constrained to typed claims)",
            "responsibility": "Write the plan only as typed claims that cite fact ids.",
        },
        "capabilities": {
            "perceives": ["recorded facts", "Rules Pack entries"],
            "processes": ["fact list with ids", "Critic objections (for one revision)"],
            "algorithms": ["LLM call routed by agents/llm.py", "schema validation against 7 claim templates (core/templates.py)"],
            "decisions": ["which claims to make", "whether to revise a claim after an objection"],
            "tools": ["agents/llm.py", "core/templates.py"],
            "produces": ["claims C-xxx with template, arguments and cited facts"],
        },
        "communication": {
            "receives_from": ["ARCHER: facts", "HEADHUNTER: objections"],
            "sends_to": ["HEADHUNTER and GUARDIAN: claims", "Proof Ledger: every claim"],
            "conflicts": ["answers that break the schema are dropped, not repaired"],
            "collective_role": "Proposer: nothing it says is shown until GUARDIAN has checked it.",
        },
    },
    "critic": {
        "identity": {
            "name": "HEADHUNTER", "role": "Adversarial review and path simulation",
            "mission": "Find the claims that are wrong before you see them.",
            "category": "Verification (rules + simulation)",
            "responsibility": "Object to claims, always with a rule check or a path trace as evidence.",
        },
        "capabilities": {
            "perceives": ["claims and the facts they cite", "defence range rings"],
            "processes": ["claim arguments", "tile occupancy and walls"],
            "algorithms": ["plain-code recompute of claim templates", "A* lead-hero path vs defence ranges (sim/pathcheck.py, labelled approximate)"],
            "decisions": ["object or not, and with which evidence"],
            "tools": ["core/templates.py", "sim/pathcheck.py"],
            "produces": ["objections (rule_check / path_trace) with reason and trace tiles"],
        },
        "communication": {
            "receives_from": ["GRAND WARDEN: claims", "ARCHER: facts"],
            "sends_to": ["GRAND WARDEN: objections (one revision)", "GUARDIAN: objections", "Proof Ledger"],
            "conflicts": ["claim value differs from recompute", "planned path crosses defence range"],
            "collective_role": "Challenger: may object only with evidence.",
        },
    },
    "reviewer": {
        "identity": {
            "name": "GUARDIAN", "role": "Verification, risk and decision",
            "mission": "Decide which claims you may see.",
            "category": "Verification (code gate + independent model)",
            "responsibility": "Recompute every claim, ask a second model from another provider, give each claim a verdict.",
        },
        "capabilities": {
            "perceives": ["claims, objections, facts"],
            "processes": ["recomputed values", "second-model votes"],
            "algorithms": ["code gate (core/gate.py)", "second verifier model (agents/verifier.py)", "whole-plan check (agents/reviewer.py)"],
            "decisions": ["accepted / struck / disputed per claim", "plan hash"],
            "tools": ["core/gate.py", "agents/verifier.py", "agents/reviewer.py"],
            "produces": ["verdicts V-xxx with reason", "plan review summary"],
        },
        "communication": {
            "receives_from": ["GRAND WARDEN: claims", "HEADHUNTER: objections", "second verifier model: votes"],
            "sends_to": ["you: the reviewed plan", "Proof Ledger: verdicts"],
            "conflicts": ["code and second model disagree -> disputed", "unconfirmed facts -> disputed"],
            "collective_role": "Final gate: a claim is accepted only if the code and the second model both agree.",
        },
    },
    "ledger": {
        "identity": {
            "name": "SCRIBE", "role": "Proof Ledger keeper: record and audit",
            "mission": "Make every fact, claim and verdict checkable later.",
            "category": "Integrity (hash chain)",
            "responsibility": "Append every record to a SHA-256 hash chain before it is shown; issue receipts; verify.",
        },
        "capabilities": {
            "perceives": ["every record the other agents produce"],
            "processes": ["canonical JSON of each record"],
            "algorithms": ["SHA-256 hash chain (core/ledger.py)", "receipt hash (core/receipt.py)", "chain verification"],
            "decisions": ["none: it records, it does not judge"],
            "tools": ["core/ledger.py", "core/receipt.py", "core/canonical.py"],
            "produces": ["ledger lines", "receipts", "verification results"],
        },
        "communication": {
            "receives_from": ["all agents: records"],
            "sends_to": ["the screen: a ledger.appended event for every write", "anyone: verification"],
            "conflicts": ["a changed line breaks the chain at that line"],
            "collective_role": "Ledger first, then screen: nothing reaches you that was not recorded.",
        },
    },
    "trapper": {
        "identity": {
            "name": "MINER", "role": "Hidden-threat estimation",
            "mission": "Point at where traps could be, without ever claiming to have seen one.",
            "category": "Inference (stated geometry heuristic)",
            "responsibility": "Score empty pockets of the base as inferred trap zones, with the evidence for each.",
        },
        "capabilities": {
            "perceives": ["placed base facts (building, tile)"],
            "processes": ["tile occupancy", "distance to the Town Hall and to defences"],
            "algorithms": ["enclosure / core / defence heuristic (agents/trapper.py)"],
            "decisions": ["which pockets to report, and as high / medium / low"],
            "tools": ["agents/trapper.py"],
            "produces": ["inferred trap zones with score, evidence fact ids and reasons"],
        },
        "communication": {
            "receives_from": ["ARCHER: facts"],
            "sends_to": ["GRAND WARDEN and HEADHUNTER: inferred zones", "Proof Ledger"],
            "conflicts": ["too few buildings -> says the evidence is insufficient and reports no zones"],
            "collective_role": "Warns of what cannot be seen; its zones are never facts.",
        },
    },
    "timing": {
        "identity": {
            "name": "CLOCKTOWER", "role": "Timing and deployment order",
            "mission": "Turn an attack into an order and a clock that can be followed.",
            "category": "Sequencing (deterministic)",
            "responsibility": "Build phases, timed deployments and their dependencies; replan when the battle runs late.",
        },
        "capabilities": {
            "perceives": ["the chosen attack's timed step list"],
            "processes": ["phases (opening, main, heroes, spells)", "dependencies between deployments"],
            "algorithms": ["timeline, check and replan (agents/timing.py)"],
            "decisions": ["phase of each step", "what each step depends on"],
            "tools": ["agents/timing.py"],
            "produces": ["timeline", "replanned timeline after a delay"],
        },
        "communication": {
            "receives_from": ["GRAND WARDEN: the attack"],
            "sends_to": ["HEADHUNTER and GUARDIAN: the timeline", "Proof Ledger"],
            "conflicts": ["a step before the step it depends on -> GUARDIAN rejects the attack"],
            "collective_role": "Gives the plan its order; times come from the game model only.",
        },
    },
}


def _ts(s: str) -> datetime | None:
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def _metric(label: str, value: Any, basis: str) -> dict:
    return {"label": label, "value": value, "basis": basis}


def _summary(env: dict) -> str:
    p, t = env.get("payload") or {}, env["type"]
    if t == "scout.detection_done":
        return f"{len(p.get('facts', []))} detections placed on the grid"
    if t == "tactician.claim":
        return p.get("text") or f"{p.get('template')} claim {p.get('claim_id')}"
    if t == "critic.objection":
        return f"objected to {p.get('claim_id')}: {p.get('reason', '')}"
    if t == "gate.verdict":
        return f"{p.get('claim_id')} {p.get('result')}: {p.get('reason', '')}"
    if t == "plan.reviewed":
        return f"plan reviewed: {p.get('accepted')} accepted, {p.get('struck')} struck, {p.get('disputed')} disputed"
    if t == "receipt.ready":
        return "receipt issued"
    if t == "ledger.verify":
        return f"chain verified: {'ok' if p.get('ok') else 'BROKEN'} ({p.get('checked')} lines)"
    if t == "agent.done":
        return f"finished ({p.get('outputs', '?')} outputs)"
    if t == "agent.started":
        return "started"
    return t


@dataclass
class Record:
    """What the agents did in the runs one profile may read: events, latest verdict per claim, who made each claim."""
    ledger: Ledger
    runs: dict[str, dict]
    events: list[dict]
    verdict: dict[str, str]
    claim_agent: dict[str, str]

    @classmethod
    def load(cls, ledger: Ledger, profile_id: str | None, signed_in: bool = True) -> Record:
        """Read the ledger once for the agent profiles: only runs the signed-in profile may read, none when signed out."""
        owned = owners(ledger) if profile_id else {}                # a profile sees only the runs it may read
        runs = {r["run_id"]: r for r in ledger.runs()
                if signed_in and r.get("mode") in (None, "live") and (not profile_id or visible(owned, r["run_id"], profile_id))}
        events = [e for rid in runs for e in ledger.events(rid)]
        verdict = {r["claim_id"]: r["result"] for r in ledger.db.execute("SELECT run_id, claim_id, result FROM verdicts ORDER BY seq")
                   if r["run_id"] in runs}
        claim_agent = {r["id"]: r["agent"] for r in ledger.db.execute("SELECT id, run_id, agent FROM claims") if r["run_id"] in runs}
        return cls(ledger, runs, events, verdict, claim_agent)


def _activity(evs: list[dict]) -> tuple[list[float], dict, set, int]:
    """An agent can run more than once per run (a revision, a second pass): pair each start with the next finish in
    the same run. Returns (latencies in ms, runs still open, runs started, tasks done)."""
    lat: list[float] = []
    open_at: dict[str, datetime | None] = {}
    started: set[str] = set()
    done = 0
    for e in evs:
        if e["type"] == "agent.started":
            open_at[e["run_id"]] = _ts(e["ts"])
            started.add(e["run_id"])
        elif e["type"] == "agent.done":
            done += 1
            t0, t1 = open_at.pop(e["run_id"], None), _ts(e["ts"])
            if t0 and t1:
                lat.append((t1 - t0).total_seconds() * 1000)
    return lat, open_at, started, done


def _scout(rec: Record, evs: list[dict], detector_eval: Path, current: list[str]) -> list[dict]:
    dets = [f for e in evs if e["type"] == "scout.detection_done" for f in (e["payload"] or {}).get("facts", [])]
    confs = [f["conf"] for f in dets if isinstance(f.get("conf"), (int, float))]
    status_n = {s: sum(1 for f in dets if f.get("status") == s) for s in ("accepted", "confirm", "unknown")}
    perf = [
        _metric("Detections recorded", len(dets), "facts in scout.detection_done events"),
        _metric("Mean detection confidence", round(statistics.mean(confs), 3) if confs else None,
                "detector confidence of recorded detections" if confs else "no detections recorded yet"),
        _metric("Accepted / to confirm / unknown", f"{status_n['accepted']} / {status_n['confirm']} / {status_n['unknown']}",
                "status thresholds in agents/scout.py"),
    ]
    try:
        ev = json.loads(detector_eval.read_text(encoding="utf-8"))
        recall = (ev.get("per_scenery") or {}).get("unknown", {}).get("recall")
        perf.append(_metric("Detection recall (held-out set)", round(recall, 3) if recall is not None else None,
                            f"eval/detector_eval.py on {ev.get('images')} held-out images, IoU {ev.get('iou')}; {ev.get('note', '')}"))
    except (OSError, ValueError):
        perf.append(_metric("Detection recall (held-out set)", None, "eval/results/detector.json not found: run eval/detector_eval.py"))
    last = next((e for e in reversed(evs) if e["type"] == "scout.detection_done"), None)
    if last:
        cw = (last["payload"] or {}).get("count_warnings", [])
        current.append(f"Last run {last['run_id']}: {len((last['payload'] or {}).get('facts', []))} detections, {len(cw)} count warnings")
    return perf


def _tactician(rec: Record, evs: list[dict], *_) -> list[dict]:
    mine = [c for c, a in rec.claim_agent.items() if a == "tactician"]
    res = [rec.verdict.get(c) for c in mine if c in rec.verdict]
    acc = sum(1 for r in res if r == "accepted")
    return [
        _metric("Claims made", len(mine), "claims table, agent = tactician"),
        _metric("Claims accepted by GUARDIAN", f"{acc} of {len(res)}" if res else None,
                "latest verdict per claim" if res else "no reviewed claims yet"),
        _metric("Decision quality (accepted share)", round(acc / len(res), 3) if res else None,
                "accepted / reviewed claims" if res else "no reviewed claims yet"),
    ]


def _critic(rec: Record, evs: list[dict], *_) -> list[dict]:
    objs = [e["payload"] for e in evs if e["type"] == "critic.objection"]
    kinds = Counter(o.get("kind") for o in objs)
    judged = [o["claim_id"] for o in objs if o.get("claim_id") in rec.verdict]
    upheld = sum(1 for c in judged if rec.verdict[c] in ("struck", "disputed"))
    return [
        _metric("Objections raised", len(objs), "critic.objection events"),
        _metric("By evidence type", ", ".join(f"{k} {v}" for k, v in kinds.items()) or None, "objection kind"),
        _metric("Objections GUARDIAN upheld", round(upheld / len(judged), 3) if judged else None,
                "objected claims that ended struck or disputed" if judged else "no judged objections yet"),
    ]


def _reviewer(rec: Record, *_) -> list[dict]:
    res = list(rec.verdict.values())
    return [
        _metric("Verdicts", len(res), "latest verdict per claim"),
        _metric("Accepted / struck / disputed", f"{res.count('accepted')} / {res.count('struck')} / {res.count('disputed')}",
                "verdicts table"),
        _metric("Second-model votes", sum(1 for e in rec.events if e["type"] == "verifier.vote"),
                "verifier.vote events (0 while no verifier key is configured)"),
    ]


def _trapper(rec: Record, evs: list[dict], *_) -> list[dict]:
    zones = [z for e in evs if e["type"] == "trap.zones" for z in (e["payload"] or {}).get("zones", [])]
    return [_metric("Inferred zones reported", len(zones), "trap.zones events (inferred, never observed)")]


def _timing(rec: Record, evs: list[dict], *_) -> list[dict]:
    plans = [e["payload"] for e in evs if e["type"] == "timing.plan"]
    return [_metric("Timelines built", len(plans), "timing.plan events"),
            _metric("Revised timelines", sum(1 for p in plans if p.get("revision", 1) > 1), "timing.plan revision > 1")]


def _ledger(rec: Record, *_) -> list[dict]:
    v = rec.ledger.verify()
    return [
        _metric("Ledger lines", rec.ledger.seq, "store/ledger.jsonl"),
        _metric("Chain verified now", "ok" if v.get("ok") else f"broken at line {v.get('broken_at')}",
                f"verify_chain over {v.get('checked')} lines at request time"),
        _metric("Receipts issued", rec.ledger.db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], "receipts table"),
    ]


SPECIFIC = {"scout": _scout, "tactician": _tactician, "critic": _critic, "reviewer": _reviewer, "trapper": _trapper,
            "timing": _timing, "ledger": _ledger}


def _workspace(key: str, evs: list[dict], events: list[dict]) -> tuple[dict, list[dict]]:
    """This agent's own tool calls, the messages it sent and received, the stages it ran; and the tool metrics."""
    def row(e: dict, payload: dict) -> dict:
        return {"run_id": e["run_id"], "seq": e["seq"], "ts": e["ts"], **payload}

    tools = [row(e, e.get("payload") or {}) for e in evs if e["type"] == "agent.tool"]
    per_tool: dict[str, list[int]] = {}
    for t in tools:
        per_tool.setdefault(t.get("tool", "?"), []).append(int(t.get("ms") or 0))
    msgs = [row(e, e.get("payload") or {}) for e in events if e["type"] == "agent.message"
            and (key in ((e.get("payload") or {}).get("from"), (e.get("payload") or {}).get("to"))
                 or (e.get("payload") or {}).get("to") == "all")]          # sent by it, addressed to it, or to all
    stages = [row(e, {k: v for k, v in (e.get("payload") or {}).items() if k != "data"})
              for e in evs if e["type"] == "pipeline.stage"]
    tool_ms = [t for v in per_tool.values() for t in v]
    perf = [
        _metric("Tool calls", len(tools), "agent.tool events in live runs"),
        _metric("Median tool call (ms)", round(statistics.median(tool_ms)) if tool_ms else None,
                "agent.tool ms per call" if tool_ms else "no tool call recorded yet"),
        _metric("Failed tool calls", sum(1 for t in tools if not t.get("ok")), "agent.tool events with ok = false"),
    ]
    workspace = {"tools": tools[-15:],
                 "tool_stats": [{"tool": k, "calls": len(v), "median_ms": round(statistics.median(v)), "max_ms": max(v)}
                                for k, v in sorted(per_tool.items())],
                 "messages": msgs[-15:], "stages": stages[-10:]}
    return workspace, perf


def _profile(key: str, rec: Record, evs: list[dict], detector_eval: Path) -> dict:
    lat, open_at, started, done = _activity(evs)
    errors = [e for e in rec.events if e["type"] == "run.error" and (e.get("payload") or {}).get("agent") == key]
    latest = max(rec.runs.values(), key=lambda r: r.get("started_at") or "", default=None)
    working = latest and latest["run_id"] in open_at and latest.get("status") == "running"
    recent = [{"run_id": e["run_id"], "seq": e["seq"], "ts": e["ts"], "type": e["type"], "text": _summary(e)}
              for e in evs if e["type"] not in ("agent.progress", "ledger.appended")][-10:]
    current: list[str] = []
    perf = [
        _metric("Runs taken part in", len(started), "live runs with an agent.started event"),
        _metric("Tasks completed", done, "agent.done events in live runs"),
        _metric("Median processing time (ms)", round(statistics.median(lat)) if lat else None,
                "agent.started -> agent.done per run" if lat else "no completed task recorded yet"),
        _metric("Errors", len(errors), "run.error events naming this agent"),
        *SPECIFIC[key](rec, evs, detector_eval, current),
    ]
    workspace, tool_perf = _workspace(key, evs, rec.events)
    if latest:
        current.insert(0, f"Latest run {latest['run_id']}: {latest.get('status')}")
    return {"key": key, **STATIC[key],
            "intelligence": {"status": "working" if working else "idle", "current": current, "history": recent,
                             "last_active": evs[-1]["ts"] if evs else None},
            "performance": perf + tool_perf,
            "workspace": workspace}


def profiles(ledger: Ledger, detector_eval: Path = DETECTOR_EVAL, profile_id: str | None = None,
             signed_in: bool = True) -> dict:
    """signed_in=False: what each agent is and does, with no run counted (nobody's runs are shown)."""
    rec = Record.load(ledger, profile_id, signed_in)
    by_agent: dict[str, list[dict]] = {k: [] for k in AGENT_KEYS}
    for e in rec.events:
        if e.get("agent") in by_agent:
            by_agent[e["agent"]].append(e)
    agents = {key: _profile(key, rec, by_agent[key], detector_eval) for key in AGENT_KEYS}
    return {"generated_at": now_iso(), "runs": len(rec.runs), "signed_in": signed_in, "agents": agents}


def make_router(ledger: Ledger, require_profile) -> APIRouter:
    """Anyone may read what the agents are; only a signed-in profile sees their work, and only on its own runs."""
    router = APIRouter()

    def maybe_profile(request: Request) -> dict | None:
        try:
            return require_profile(request)
        except HTTPException:
            return None

    def view(prof: dict | None) -> dict:
        return profiles(ledger, profile_id=prof["id"]) if prof else profiles(ledger, signed_in=False)

    @router.get("/agents")
    def all_agents(prof: dict | None = Depends(maybe_profile)):
        return view(prof)

    @router.get("/agents/{key}")
    def one_agent(key: str, prof: dict | None = Depends(maybe_profile)):
        if key not in AGENT_KEYS:
            raise HTTPException(404, "unknown agent")
        out = view(prof)
        return {**out["agents"][key], "signed_in": out["signed_in"]}

    return router
