"""
agents/loop.py - the fixed-order state machine: Scout -> Tactician -> Critic -> (one revision) -> Reviewer -> Ledger
(M7: REQ-LOOP-001/002/003, REQ-TAC-004), run as the master prompt's 10-stage decision pipeline (REQ-MP-018):
  1 perception (Scout, + video tracks)   2 state reconstruction (facts -> game-model base)   3 knowledge retrieval (KB)
  4 agent analysis (tasks; Tactician claims)   5 strategy generation (8 candidates, estimator)   6 agent debate
  (Critic objections + one revision; HEADHUNTER challenges the proposed attack)   7 decision verification (Reviewer
  verdicts; GUARDIAN checks the attack fits)   8 simulation (game engine)   9 outcome evaluation (predicted vs
  simulated)   10 improvement (estimator update stored). Every stage is a pipeline.stage event; agents talk with
  agent.message events and every tool they call is an agent.tool event, all written to the ledger first.

In:   RunInputs (screenshot bytes, detector output + model name, enemy Town Hall level, account facts, optional taps),
      an EventBus (app/events.py), the Rules Pack, an LLM (or None = no model available).
Out:  every lifecycle event in contracts/events.schema.json order, ending in run.finished; returns RunOutcome.
Used by: app/main.py (POST /api/runs), tools/record_run.py, eval/*.

Rules:
- Order never changes. Each agent's claims pass the claim gate (Reviewer) before anything reaches the screen as
  accepted.
- Hand-offs are pydantic-validated. The Tactician gets one retry with the error message; if it fails again the step
  is reported "failed_safely" (agent.progress) and skipped - the run continues with what it has.
- Objections WITH evidence (rule_check / path_trace) send the plan back to the Tactician once; opinions never do.
- Any unexpected exception: run.error (agent + message) is recorded and emitted, the run stops, nothing already in
  the ledger is changed, and run.finished follows with receipt_hash null.
"""
from __future__ import annotations

import time
import traceback
from dataclasses import dataclass, field
from datetime import UTC, datetime

from agents import critic as CRIT
from agents import reviewer as REV
from agents import roles as ROLE
from agents import scout as SC
from agents import strategy as ST
from agents import tactician as TAC
from agents import timing as TIM
from agents import trapper as TRAP
from agents.llm import LLM
from core.canonical import hash_record, sha256_hex
from core.gate import Gate
from core.ids import RunIds
from core.receipt import make_receipt
from core.schemas import Fact
from rules.load_rules import RulesPack, record_rules
from sim import engine as ENGINE

STAGE_NAMES = {1: "perception", 2: "state_reconstruction", 3: "knowledge_retrieval", 4: "agent_analysis",
               5: "strategy_generation", 6: "agent_debate", 7: "decision_verification", 8: "simulation",
               9: "outcome_evaluation", 10: "improvement"}
STAGE_AGENT = {1: "scout", 2: "scout", 3: "scout", 4: "tactician", 5: "tactician", 6: "critic", 7: "reviewer",
               8: "critic", 9: "ledger", 10: "ledger"}


class Trace:
    """Emits the pipeline's stage, message and tool events (each written to the ledger first)."""

    def __init__(self, bus, run_id):
        self.bus, self.run_id = bus, run_id

    def stage(self, n: int, status: str, detail: str, data: dict | None = None):
        p = {"stage": n, "name": STAGE_NAMES[n], "status": status, "detail": detail[:600], "agent": STAGE_AGENT[n]}
        if data is not None:
            p["data"] = data
        self.bus.emit(self.run_id, "pipeline.stage", STAGE_AGENT[n], p, record=("stage", p, None))

    def msg(self, frm: str, to: str, kind: str, text: str, refs: list | None = None):
        p = {"from": frm, "to": to, "kind": kind, "text": text[:600], "refs": refs or []}
        self.bus.emit(self.run_id, "agent.message", frm if frm in AGENT_KEYS else "system", p, record=("message", p, None))

    def tool(self, agent: str, name: str, fn, summary=lambda r: "ok"):
        t = time.monotonic()
        try:
            r = fn()
        except Exception as exc:
            ms = int((time.monotonic() - t) * 1000)
            p = {"agent": agent, "tool": name, "ok": False, "ms": ms, "summary": f"{exc.__class__.__name__}: {exc}"[:300]}
            self.bus.emit(self.run_id, "agent.tool", agent, p, record=("tool", p, None))
            raise
        ms = int((time.monotonic() - t) * 1000)
        p = {"agent": agent, "tool": name, "ok": True, "ms": ms, "summary": str(summary(r))[:300]}
        self.bus.emit(self.run_id, "agent.tool", agent, p, record=("tool", p, None))
        return r


AGENT_KEYS = ("scout", "tactician", "critic", "reviewer", "ledger", "trapper", "timing")


@dataclass
class RunInputs:
    image_bytes: bytes
    detections: list[dict]
    detector_name: str
    th_level: int
    account_facts: list[Fact] = field(default_factory=list)
    taps: tuple | None = None
    mode: str = "live"
    source: dict | None = None        # e.g. vision/video.py provenance when the image is a frame from a video
    tracks: dict | None = None        # vision/track.py result when the input was a video


@dataclass
class RunOutcome:
    run_id: str
    status: str                          # finished | error
    receipt_hash: str | None = None
    verdicts: dict = field(default_factory=dict)
    wording: dict = field(default_factory=dict)
    claims: list = field(default_factory=list)
    objections: list = field(default_factory=list)
    error: str | None = None
    tactician: dict = field(default_factory=dict)
    strategy: dict = field(default_factory=dict)


def fact_view(ledger, ids: list[str]) -> dict:
    out = {}
    for i in ids:
        f = ledger.fact(i)
        if f:
            out[i] = f
    return out


def run_pipeline(bus, rules: RulesPack, inputs: RunInputs, llm: LLM | None, *, run_id: str | None = None,
                 use_verifier: bool = True, use_critic: bool = True, crosscheck=None,
                 require_vote: bool = True) -> RunOutcome:
    ledger = bus.ledger
    run_id = run_id or bus.new_run_id()
    t0 = time.monotonic()
    ids = RunIds(ledger)
    input_hash = hash_record({"image": sha256_hex(inputs.image_bytes), "detections": inputs.detections,
                              "detector": inputs.detector_name, "th": inputs.th_level,
                              "account": [f.model_dump(mode="json") for f in inputs.account_facts],
                              **({"source": inputs.source} if inputs.source else {})})
    ledger.upsert_run(run_id, mode=inputs.mode, input_hash=input_hash, rules_version=rules.version, status="running")
    out = RunOutcome(run_id, "running")
    agent = "system"
    try:
        bus.emit(run_id, "run.started", "system",
                 {"input_hash": input_hash, "rules_version": rules.version, "mode": inputs.mode},
                 record=("run", {"input_hash": input_hash, "rules_hash": rules.hash, "mode": inputs.mode,
                                 **({"source": inputs.source} if inputs.source else {})}, run_id))
        record_rules(ledger, rules, run_id)
        fids = []
        for f in inputs.account_facts:
            f = f.model_copy(update={"id": ids.next("F")})
            bus.record(run_id, "fact", f, f.id)
            fids.append(f.id)
        bus.emit(run_id, "facts.recorded", "system",
                 {"count": len(fids) + len(rules.facts), "kinds": sorted({"rule"} | ({"account"} if fids else set()))},
                 record=("run", {"facts_recorded": fids, "rules": sorted(rules.facts)}, None))

        tr = Trace(bus, run_id)

        # Stage 1 - perception: Scout (+ the video's multi-frame tracks)
        agent = "scout"
        scout = tr.tool("scout", "agents/scout.py: redaction check, grid fit, detections -> facts",
                        lambda: SC.run_scout(bus, run_id, inputs.image_bytes, inputs.detections, inputs.detector_name,
                                             rules, inputs.th_level, ids, taps=inputs.taps, crosscheck=crosscheck),
                        lambda r: f"{len(r.facts)} facts")
        if inputs.tracks:
            tp = {k: inputs.tracks[k] for k in ("method", "frames", "summary")}
            tp["tracks"] = [{k: t[k] for k in ("track_id", "cls", "status", "frames_seen", "frames_total", "mean_conf")}
                            for t in inputs.tracks["tracks"][:200]]
            bus.emit(run_id, "scout.tracks", "scout", tp, record=("tracks", inputs.tracks, None))
        by_status = {}
        for f in scout.facts:
            by_status[f.status] = by_status.get(f.status, 0) + 1
        tr.stage(1, "done", f"{len(scout.facts)} buildings: {by_status.get('accepted', 0)} visible, "
                 f"{by_status.get('confirm', 0)} uncertain (confirm), {by_status.get('unknown', 0)} unidentified"
                 + (f"; video tracks: {inputs.tracks['summary']}" if inputs.tracks else ""),
                 {"facts": by_status, **({"tracks": inputs.tracks["summary"]} if inputs.tracks else {})})
        facts = fact_view(ledger, fids + [f.id for f in scout.facts] + sorted(rules.facts))
        gate = Gate(facts, rules, ids, image_hash=scout.image_hash, require_vote=require_vote)

        # Stage 2 - state reconstruction: facts on the 44x44 grid -> the game model's base
        world = None
        b_facts = [ledger.fact(f.id) for f in scout.facts]
        if ENGINE.available():
            try:
                world = tr.tool("scout", "sim/engine.py from_facts (game model)",
                                lambda: ST.base_from_facts([f for f in b_facts if f], inputs.th_level),
                                lambda r: f"{len(r['mapped'])} mapped, {len(r['skipped'])} skipped")
                tr.stage(2, "done", f"World state: {len(world['mapped'])} buildings placed in the game model "
                         f"(hall level {world['hall']}), {len(world['skipped'])} not placed. {world['note']}",
                         {"hall": world["hall"], "mapped": len(world["mapped"]), "skipped": world["skipped"][:30]})
            except ENGINE.EngineError as exc:
                tr.stage(2, "failed", f"game engine error: {exc}")
        else:
            tr.stage(2, "skipped", "game engine not available (Node.js or sim/engine.mjs missing)")

        # Stage 3 - knowledge retrieval: the rules each detected class needs, from the knowledge base
        from kb.knowledge import KnowledgeBase
        kbase = KnowledgeBase(rules)
        classes = sorted({(ledger.fact(f.id) or {}).get("subject") for f in scout.facts} - {None})
        looked = tr.tool("scout", "kb/knowledge.py lookup (range, targets, max count)",
                         lambda: {c: [kbase.lookup(c, a, inputs.th_level) for a in ("range", "targets", "max count")]
                                  for c in classes},
                         lambda r: f"{len(r)} classes")
        used = sorted({x["rule_id"] for v in looked.values() for x in v if x["rule_id"] and x["status"] != "unknown"})
        unknown = sorted({f"{c}.{x['rule']}" for c, v in looked.items() for x in v if x["status"] == "unknown"})
        tr.stage(3, "done", f"{len(used)} sourced rules retrieved; {len(unknown)} unknown (not guessed)",
                 {"rules": used, "unknown": unknown[:40]})

        # MINER - inferred trap zones from the geometry of what ARCHER saw
        agent = "trapper"
        bus.emit(run_id, "agent.started", "trapper", {"agent": "trapper"})
        fact_rows = list(facts.values())
        traps = tr.tool("trapper", "agents/trapper.py geometry heuristic", lambda: TRAP.predict(fact_rows),
                        lambda r: f"{len(r['zones'])} inferred zones ({r['evidence_level']})")
        bus.emit(run_id, "trap.zones", "trapper", traps, record=("strategy", {"traps": traps}, None))
        tr.msg("trapper", "tactician", "observation",
               f"{len(traps['zones'])} inferred trap zone(s); none of them is observed. {traps['note']}")
        bus.emit(run_id, "agent.done", "trapper", {"agent": "trapper", "outputs": len(traps["zones"])},
                 record=("run", {"agent_done": "trapper", "zones": len(traps["zones"])}, None))

        # Stage 4 - agent analysis: tasks to the agents, the Tactician's typed claims
        tr.msg("system", "scout", "task", "Read the screenshot: detect, place on the grid, flag uncertainty.")
        tr.msg("scout", "tactician", "observation",
               f"{len(scout.facts)} facts ready ({by_status.get('accepted', 0)} accepted); "
               f"{len(classes)} building classes.", [f.id for f in scout.facts][:20])
        tr.msg("system", "tactician", "task", "Propose typed, cited claims and attack candidates.")
        agent = "tactician"
        claims, meta = _tactician(bus, run_id, facts, llm, ids)
        out.tactician = meta
        tr.stage(4, "done" if claims else ("skipped" if meta.get("failed_safely") else "done"),
                 f"{len(claims)} typed claims" + (f"; Tactician: {meta['failed_safely']}" if meta.get("failed_safely") else ""))

        # Stage 5 - strategy generation: 8 candidate attacks ranked by the learned estimator
        est = ST.Estimator(ledger.db)
        cands, limits, pick = [], None, None
        if world:
            try:
                cands, limits = tr.tool("tactician", "sim/engine.py candidate_features + estimator",
                                        lambda: ST.generate(world["base"], world["hall"], est),
                                        lambda r: f"{len(r[0])} candidates")
                bus.emit(run_id, "strategy.candidates", "tactician",
                         {"note": world["note"], "mapping": {"hall": world["hall"], "mapped": len(world["mapped"]),
                                                             "skipped": len(world["skipped"])},
                          "candidates": [{k: c[k] for k in ("rank", "style", "side", "predicted_pct", "side_cover",
                                                            "mean_cover", "defences", "housing", "spell_space")}
                                         for c in cands],
                          "model": est.state()},
                         record=("strategy", {"candidates": [{k: c[k] for k in ("rank", "style", "side", "predicted_pct")}
                                                             for c in cands], "model": est.state()}, None))
                tr.stage(5, "done", f"{len(cands)} candidates; best predicted: {cands[0]['style']} from the "
                         f"{cands[0]['side']} at {cands[0]['predicted_pct']}%" if cands else "no army can be fielded")
            except ENGINE.EngineError as exc:
                tr.stage(5, "failed", f"game engine error: {exc}")
        else:
            tr.stage(5, "skipped", "no world state (stage 2)")

        # CLOCKTOWER - the clock of the attack GRAND WARDEN would propose (with its funnel wave)
        timeline, plan_rev, risks = None, 0, []
        if cands:
            agent = "timing"
            plan_rev += 1
            timeline = _clock(bus, run_id, tr, ST.funnel(cands[0]), fact_rows, cands, plan_rev)

        # Stage 6 - agent debate: HEADHUNTER objections on claims and on the attack (one revision each)
        agent = "critic"
        objections = []
        if use_critic and claims:
            objections = CRIT.run_critic(bus, run_id, claims, gate, facts, rules)
            for o in objections:
                tr.msg("critic", "tactician", "challenge", f"{o['claim_id']}: {o['reason']}", [o["claim_id"]])
            evidence = [o for o in objections if o["kind"] in ("rule_check", "path_trace")]
            if evidence:
                agent = "tactician"
                revised, meta2 = _tactician(bus, run_id, facts, llm, ids, evidence, claims)
                if revised:
                    out.tactician["revision"] = meta2
                    claims = claims + revised
                    for c in revised:
                        tr.msg("tactician", "critic", "revision",
                               f"{c.id} revises {c.revision_of}" if c.revision_of else f"{c.id}: new claim in the revision", [c.id])
                    agent = "critic"
                    objections += CRIT.run_critic(bus, run_id, revised, gate, facts, rules)
        out.claims, out.objections = claims, objections
        if cands:
            pick, dmsgs = ST.debate(cands)
            for m in dmsgs:
                tr.msg(m["from"], m["to"], m["kind"], m["text"])
            pick, timeline, risks, plan_rev = _challenge(bus, run_id, tr, pick, cands, traps["zones"], fact_rows,
                                                         timeline, plan_rev)
        tr.stage(6, "done", f"{len(objections)} objections on claims; attack debate: "
                 + (f"{pick['style']} from the {pick['side']}" if pick else "no candidate"))

        # Stage 7 - decision verification (GUARDIAN): claim verdicts + the attack's fit and its timeline
        agent = "reviewer"
        verdicts, wording, _ = REV.run_reviewer(bus, run_id, scout.claims + claims, facts, gate, llm,
                                                meta.get("provider"), use_verifier=use_verifier)
        out.verdicts, out.wording = verdicts, wording
        for v in verdicts.values():
            tr.msg("reviewer", "tactician", "approval" if v.result == "accepted" else "rejection",
                   f"{v.claim} {v.result}: {v.reason}", [v.claim])
        decision = None
        if pick:
            decision = _guard(pick, limits, timeline, risks)
            if decision["result"] == "rejected":
                for alt in cands:
                    alt = ST.funnel(alt)
                    t2 = TIM.timeline(alt)
                    d2 = _guard(alt, limits, t2, CRIT.critique_strategy(alt, traps["zones"], fact_rows, t2))
                    if d2["result"] == "approved":
                        pick, decision, plan_rev = alt, d2, plan_rev + 1
                        timeline = _clock(bus, run_id, tr, pick, fact_rows, cands, plan_rev)
                        risks = CRIT.critique_strategy(pick, traps["zones"], fact_rows, timeline)
                        break
            dp = {"style": pick["style"], "side": pick["side"], "predicted_pct": pick["predicted_pct"],
                  "result": decision["result"], "reason": decision["reason"], "checks": decision["checks"]}
            feat = {k: pick[k] for k in ("style", "side", "side_cover", "mean_cover", "defences", "housing", "spell_space")}
            # the verified plan itself (army + timed steps) and the player's own unit levels, for the callout script
            plan = {"army": pick.get("army", {}),
                    "steps": [{k: s[k] for k in ("at", "text", "troop", "spell", "ability") if s.get(k) not in (None, "")}
                              for s in pick.get("steps", []) if s.get("text")],
                    "owned": ROLE.owned_levels([f.model_dump(mode="json") for f in inputs.account_facts]),
                    "timeline": timeline, "trap_zones": traps["zones"], "risks": risks}
            bus.emit(run_id, "strategy.decision", "reviewer", dp,
                     record=("strategy", {"decision": dp, "pick": feat, "plan": plan}, None))
            tr.msg("reviewer", "critic", "approval" if decision["result"] == "approved" else "rejection",
                   f"Attack {pick['style']} from the {pick['side']}: {decision['reason']}")
        tr.stage(7, "done", f"{len(verdicts)} claim verdicts; attack "
                 + (decision["result"] if decision else "not verified (no candidate)"))

        # Stage 8 - simulation: the approved attack in the game engine
        sim = None
        if pick and decision and decision["result"] == "approved":
            agent = "critic"
            try:
                sim = tr.tool("critic", "sim/engine.py simulate (battle engine)", lambda: ST.simulate(world["base"], pick),
                              lambda r: f"{r['stars']} stars {r['pct']}%")
                sp = {"style": pick["style"], "side": pick["side"], "stars": sim["stars"], "pct": sim["pct"],
                      "time_s": sim["time_s"], "note": sim["note"]}
                bus.emit(run_id, "simulation.result", "critic", sp, record=("simulation", sp, None))
                tr.stage(8, "done", f"simulated: {sim['stars']} stars, {sim['pct']}% in {sim['time_s']} s (game model)")
            except ENGINE.EngineError as exc:
                tr.stage(8, "failed", f"game engine error: {exc}")
        else:
            tr.stage(8, "skipped", "no approved attack to simulate")

        # Stages 9 + 10 - outcome evaluation and improvement
        agent = "ledger"
        if sim:
            o = est.learn(pick, sim["pct"], sim["stars"], run_id=run_id, source="simulation")
            op = {"source": "simulation", "predicted_pct": o["predicted_pct"], "actual_pct": o["actual_pct"],
                  "actual_stars": sim["stars"], "abs_error": o["abs_error"],
                  "model": {"before": o["model_before"], "after": o["model_after"], "prediction_now": o["prediction_now"]},
                  "note": "actual = the game-model simulation; real battle results can be reported via the API"}
            bus.emit(run_id, "outcome.recorded", "ledger", op, record=("outcome", op, None))
            out.strategy = {"pick": {k: pick[k] for k in ("style", "side", "predicted_pct")}, "simulation": sim, "outcome": op}
            tr.stage(9, "done", f"predicted {o['predicted_pct']}% vs simulated {o['actual_pct']}%: error {o['abs_error']} points")
            tr.stage(10, "done", f"estimator updated: {o['model_before']['n']} -> {o['model_after']['n']} outcomes, "
                     f"mean error {o['model_after']['mae']} points; this attack would now be predicted at {o['prediction_now']}%")
        else:
            tr.stage(9, "skipped", "nothing simulated")
            tr.stage(10, "skipped", "nothing to learn from")

        # 5. Proof Ledger
        agent = "ledger"
        bus.emit(run_id, "agent.started", "ledger", {"agent": "ledger"})
        counts = {r: sum(1 for v in verdicts.values() if v.result == r) for r in ("accepted", "struck", "disputed")}
        final = {"attack": decision["result"] if decision else "no candidate", "claims": counts,
                 "objections": len(objections), "trap_zones": len(traps["zones"]), "risks": len(risks),
                 "timeline_events": len(timeline["events"]) if timeline else 0}
        tr.msg("ledger", "all", "observation",
               f"Final record: attack {final['attack']}; claims {counts['accepted']} verified, {counts['struck']} rejected, "
               f"{counts['disputed']} held; {final['trap_zones']} inferred trap zones.")
        bus.record(run_id, "run", {"final_decision": final}, run_id)
        receipt, line = make_receipt(ledger, run_id, list(facts), [v.id for v in verdicts.values()], rules.hash,
                                     scout.image_hash, append=False)
        bus.emit(run_id, "receipt.ready", "ledger",
                 {"receipt_hash": receipt.receipt_hash, "fact_hashes": receipt.fact_hashes,
                  "verdict_hashes": receipt.verdict_hashes, "rules_hash": receipt.rules_hash},
                 record=("receipt", receipt, receipt.receipt_hash))
        chk = ledger.verify()
        vp = {"ok": chk["ok"], "checked": chk["checked"]}
        if chk.get("broken_at"):
            vp["broken_at"] = chk["broken_at"]
        bus.emit(run_id, "ledger.verify", "ledger", vp, record=("verify", dict(vp, head=chk["head"]), None))
        bus.emit(run_id, "agent.done", "ledger", {"agent": "ledger", "outputs": 1},
                 record=("run", {"agent_done": "ledger"}, None))
        out.receipt_hash, out.status = receipt.receipt_hash, "finished"
    except Exception as exc:  # noqa: BLE001 - every failure must reach the screen honestly
        msg = f"{exc.__class__.__name__}: {exc}"[:500]
        out.status, out.error = "error", msg
        try:
            bus.emit(run_id, "run.error", "system", {"agent": agent, "message": msg},
                     record=("run", {"error": msg, "agent": agent, "trace": traceback.format_exc()[-1500:]}, None))
        finally:
            ledger.upsert_run(run_id, status="error", error=msg)
    bus.emit(run_id, "run.finished", "system",
             {"duration_ms": int((time.monotonic() - t0) * 1000), "receipt_hash": out.receipt_hash},
             record=("run", {"finished": out.status, "receipt_hash": out.receipt_hash}, run_id),
             announce=False)                   # run.finished is always the last event of a run
    ledger.upsert_run(run_id, status=out.status, receipt_hash=out.receipt_hash,
                      finished_at=datetime.now(UTC).isoformat())
    return out


def _clock(bus, run_id, tr, pick, facts, cands, revision):
    """CLOCKTOWER: build, record and announce the timeline of one candidate."""
    bus.emit(run_id, "agent.started", "timing", {"agent": "timing"})
    plan = tr.tool("timing", "agents/timing.py timeline", lambda: TIM.timeline(pick),
                   lambda r: f"{len(r['events'])} timed deployments in {len(r['phases'])} phases")
    payload = {"revision": revision, **plan, "blueprint": ST.blueprint(pick, facts, cands)}
    bus.emit(run_id, "timing.plan", "timing", payload, record=("strategy", {"timing": payload}, None))
    bus.emit(run_id, "agent.done", "timing", {"agent": "timing", "outputs": len(plan["events"])},
             record=("run", {"agent_done": "timing", "events": len(plan["events"])}, None))
    return plan


def _challenge(bus, run_id, tr, pick, cands, zones, facts, timeline, revision):
    """HEADHUNTER on the attack, with one bounded revision: only a candidate with strictly fewer high risks replaces
    the pick. Returns (pick, timeline, risks, revision)."""
    first = (cands[0]["style"], cands[0]["side"])
    pick = ST.funnel(pick)
    if (pick["style"], pick["side"]) != first:
        revision += 1
        timeline = _clock(bus, run_id, tr, pick, facts, cands, revision)

    def say(p, risks, action):
        bus.emit(run_id, "strategy.critique", "critic",
                 {"style": p["style"], "side": p["side"], "risks": risks, "action": action},
                 record=("strategy", {"critique": risks, "of": f"{p['style']}/{p['side']}", "action": action}, None))

    risks = CRIT.critique_strategy(pick, zones, facts, timeline)
    better = None
    if CRIT.high_risks(risks):
        for alt in map(ST.funnel, cands):
            found = CRIT.critique_strategy(alt, zones, facts, TIM.timeline(alt))
            if CRIT.high_risks(found) < CRIT.high_risks(risks):
                better = (alt, found)
                break
    say(pick, risks, "revised" if better else "keep")
    for k in risks:
        tr.msg("critic", "tactician", "challenge", f"{k['id']} {k['severity']}: {k['reason']}. {k['recommendation']}.")
    if better:
        pick, risks = better
        tr.msg("tactician", "critic", "revision", f"Revised to {pick['style']} from the {pick['side']}: fewer high risks.")
        revision += 1
        timeline = _clock(bus, run_id, tr, pick, facts, cands, revision)
        say(pick, risks, "keep")
    return pick, timeline, risks, revision


def _guard(pick, limits, timeline, risks=()):
    """GUARDIAN on the attack: it must fit the army space, its timeline must hold together, and it must rest on
    something observed (an attack on a base with nothing placed is never approved)."""
    d = ST.verify(pick, limits)
    problems = TIM.check(timeline) + [r["reason"] for r in risks if r["kind"] == "unsupported"]
    return {**d, "result": "rejected", "reason": "; ".join(problems)} if problems else d


def _tactician(bus, run_id, facts, llm, ids, objections=None, previous=None):
    bus.emit(run_id, "agent.started", "tactician", {"agent": "tactician"})
    if llm is None:
        bus.emit(run_id, "agent.progress", "tactician", {"agent": "tactician", "stage": "failed_safely"})
        bus.emit(run_id, "agent.done", "tactician", {"agent": "tactician", "outputs": 0},
                 record=("run", {"agent_done": "tactician", "failed_safely": "no language model configured"}, None))
        return [], {"failed_safely": "no language model configured"}
    try:
        claims, meta = TAC.propose(facts, llm, ids, objections, previous)
    except TAC.TacticianFailed as exc:
        bus.emit(run_id, "agent.progress", "tactician", {"agent": "tactician", "stage": "failed_safely"})
        bus.emit(run_id, "agent.done", "tactician", {"agent": "tactician", "outputs": 0},
                 record=("run", {"agent_done": "tactician", "failed_safely": str(exc)[:400]}, None))
        return [], {"failed_safely": str(exc)[:400]}
    for c in claims:
        bus.emit(run_id, "tactician.claim", "tactician", SC._claim_payload(c), record=("claim", c, c.id))
    bus.emit(run_id, "agent.done", "tactician", {"agent": "tactician", "outputs": len(claims)},
             record=("run", {"agent_done": "tactician", "claims": len(claims), "model": meta}, None))
    return claims, meta
