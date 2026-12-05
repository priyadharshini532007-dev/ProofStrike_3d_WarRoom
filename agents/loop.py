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
The attack steps (GUARDIAN's decision, simulation, learning, the final record) are in agents/attack_flow.py and the
run's data types and Trace in agents/run_trace.py; this module keeps the order of the stages.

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
from datetime import UTC, datetime

from agents import attack_flow as FLOW
from agents import critic as CRIT
from agents import reviewer as REV
from agents import scout as SC
from agents import strategy as ST
from agents import trapper as TRAP
from agents.llm import LLM
from agents.run_trace import RunInputs, RunOutcome, Trace, fact_view
from core.canonical import hash_record, sha256_hex
from core.gate import Gate
from core.ids import RunIds
from rules.load_rules import RulesPack, record_rules
from sim import engine as ENGINE


def run_pipeline(bus, rules: RulesPack, inputs: RunInputs, llm: LLM | None, *, run_id: str | None = None,
                 use_verifier: bool = True, use_critic: bool = True, crosscheck=None,
                 require_vote: bool = True) -> RunOutcome:
    """Run the ten-stage pipeline for one upload, writing every step to the ledger before it is broadcast. Any error
    ends the run with run.error and run.finished; nothing already in the ledger is changed."""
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
        fids = _record_inputs(bus, run_id, rules, inputs, ids, input_hash)

        tr = Trace(bus, run_id)

        # Stage 1 - perception: Scout (+ the video's multi-frame tracks)
        agent = "scout"
        scout, by_status = _perceive(bus, run_id, tr, inputs, rules, ids, crosscheck)
        facts = fact_view(ledger, fids + [f.id for f in scout.facts] + sorted(rules.facts))
        gate = Gate(facts, rules, ids, image_hash=scout.image_hash, require_vote=require_vote)

        # Stage 2 - state reconstruction: facts on the 44x44 grid -> the game model's base
        world = _world(tr, ledger, scout, inputs.th_level)

        # Stage 3 - knowledge retrieval: the rules each detected class needs, from the knowledge base
        classes = _knowledge(tr, ledger, rules, scout, inputs.th_level)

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
        claims, meta = FLOW.tactician(bus, run_id, facts, llm, ids)
        out.tactician = meta
        tr.stage(4, "done" if claims else ("skipped" if meta.get("failed_safely") else "done"),
                 f"{len(claims)} typed claims" + (f"; Tactician: {meta['failed_safely']}" if meta.get("failed_safely") else ""))

        # Stage 5 - strategy generation: 8 candidate attacks ranked by the learned estimator
        est = ST.Estimator(ledger.db)
        cands, limits = _candidates(bus, run_id, tr, world, est)
        pick = None

        # CLOCKTOWER - the clock of the attack GRAND WARDEN would propose (with its funnel wave)
        timeline, plan_rev, risks = None, 0, []
        if cands:
            agent = "timing"
            plan_rev += 1
            timeline = FLOW.clock(bus, run_id, tr, ST.funnel(cands[0]), fact_rows, cands, plan_rev)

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
                revised, meta2 = FLOW.tactician(bus, run_id, facts, llm, ids, evidence, claims)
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
            pick, timeline, risks, plan_rev = FLOW.challenge(bus, run_id, tr, pick, cands, traps["zones"], fact_rows,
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
            pick, decision, timeline, risks, plan_rev = FLOW.decide(bus, run_id, tr, pick, limits, timeline, risks, cands,
                                                                    traps["zones"], fact_rows, plan_rev,
                                                                    inputs.account_facts)
        tr.stage(7, "done", f"{len(verdicts)} claim verdicts; attack "
                 + (decision["result"] if decision else "not verified (no candidate)"))

        # Stage 8 - simulation: the approved attack in the game engine
        agent = "critic"
        sim = FLOW.simulate(bus, run_id, tr, world["base"] if world else None, pick, decision)

        # Stages 9 + 10 - outcome evaluation and improvement
        agent = "ledger"
        FLOW.learn(bus, run_id, tr, est, pick, sim, out)

        # 5. Proof Ledger
        out.receipt_hash = FLOW.finish(bus, run_id, tr, ledger, rules, facts, verdicts, decision, objections,
                                       traps["zones"], risks, timeline, scout.image_hash)
        out.status = "finished"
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


def _record_inputs(bus, run_id: str, rules: RulesPack, inputs: RunInputs, ids: RunIds, input_hash: str) -> list[str]:
    """run.started, the Rules Pack and the account facts in the ledger; returns the account fact ids."""
    ledger = bus.ledger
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
    return fids


def _perceive(bus, run_id: str, tr: Trace, inputs: RunInputs, rules: RulesPack, ids: RunIds, crosscheck):
    """Stage 1 - perception: ARCHER's facts and the video's multi-frame tracks."""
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
    return scout, by_status


def _world(tr: Trace, ledger, scout, th_level: int) -> dict | None:
    """Stage 2 - state reconstruction: facts on the 44x44 grid -> the game model's base (None without the engine)."""
    world = None
    b_facts = [ledger.fact(f.id) for f in scout.facts]
    if ENGINE.available():
        try:
            world = tr.tool("scout", "sim/engine.py from_facts (game model)",
                            lambda: ST.base_from_facts([f for f in b_facts if f], th_level),
                            lambda r: f"{len(r['mapped'])} mapped, {len(r['skipped'])} skipped")
            tr.stage(2, "done", f"World state: {len(world['mapped'])} buildings placed in the game model "
                     f"(hall level {world['hall']}), {len(world['skipped'])} not placed. {world['note']}",
                     {"hall": world["hall"], "mapped": len(world["mapped"]), "skipped": world["skipped"][:30]})
        except ENGINE.EngineError as exc:
            tr.stage(2, "failed", f"game engine error: {exc}")
    else:
        tr.stage(2, "skipped", "game engine not available (Node.js or sim/engine.mjs missing)")
    return world


def _knowledge(tr: Trace, ledger, rules: RulesPack, scout, th_level: int) -> list[str]:
    """Stage 3 - knowledge retrieval: the rules each detected class needs; unknown rules stay unknown."""
    from kb.knowledge import KnowledgeBase
    kbase = KnowledgeBase(rules)
    classes = sorted({(ledger.fact(f.id) or {}).get("subject") for f in scout.facts} - {None})
    looked = tr.tool("scout", "kb/knowledge.py lookup (range, targets, max count)",
                     lambda: {c: [kbase.lookup(c, a, th_level) for a in ("range", "targets", "max count")]
                              for c in classes},
                     lambda r: f"{len(r)} classes")
    used = sorted({x["rule_id"] for v in looked.values() for x in v if x["rule_id"] and x["status"] != "unknown"})
    unknown = sorted({f"{c}.{x['rule']}" for c, v in looked.items() for x in v if x["status"] == "unknown"})
    tr.stage(3, "done", f"{len(used)} sourced rules retrieved; {len(unknown)} unknown (not guessed)",
             {"rules": used, "unknown": unknown[:40]})
    return classes


def _candidates(bus, run_id: str, tr: Trace, world: dict | None, est) -> tuple[list, dict | None]:
    """Stage 5 - strategy generation: 8 candidate attacks ranked by the learned estimator."""
    cands, limits = [], None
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
    return cands, limits
