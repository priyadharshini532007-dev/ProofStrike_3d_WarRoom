"""
agents/attack_flow.py - the attack half of the pipeline in agents/loop.py, one function per step, so each can be read
and tested on its own: GRAND WARDEN's claims (tactician), CLOCKTOWER's timeline (clock), HEADHUNTER's challenge with
one bounded revision (challenge), GUARDIAN's check of the attack (guard, decide), the game-engine simulation (simulate)
and SCRIBE's outcome and estimator update (learn), and the final ledger record and receipt (finish).

In:   the EventBus, the run's Trace (agents/run_trace.py), candidates from agents/strategy.py, facts, trap zones.
Out:  events (each written to the ledger first) and the plain values agents/loop.py carries to the next stage.
"""
from __future__ import annotations

from agents import critic as CRIT
from agents import roles as ROLE
from agents import scout as SC
from agents import strategy as ST
from agents import tactician as TAC
from agents import timing as TIM
from core.receipt import make_receipt
from sim import engine as ENGINE


def clock(bus, run_id, tr, pick, facts, cands, revision):
    """CLOCKTOWER: build, record and announce the timeline of one candidate."""
    bus.emit(run_id, "agent.started", "timing", {"agent": "timing"})
    plan = tr.tool("timing", "agents/timing.py timeline", lambda: TIM.timeline(pick),
                   lambda r: f"{len(r['events'])} timed deployments in {len(r['phases'])} phases")
    payload = {"revision": revision, **plan, "blueprint": ST.blueprint(pick, facts, cands)}
    bus.emit(run_id, "timing.plan", "timing", payload, record=("strategy", {"timing": payload}, None))
    bus.emit(run_id, "agent.done", "timing", {"agent": "timing", "outputs": len(plan["events"])},
             record=("run", {"agent_done": "timing", "events": len(plan["events"])}, None))
    return plan


def challenge(bus, run_id, tr, pick, cands, zones, facts, timeline, revision):
    """HEADHUNTER on the attack, with one bounded revision: only a candidate with strictly fewer high risks replaces
    the pick. Returns (pick, timeline, risks, revision)."""
    first = (cands[0]["style"], cands[0]["side"])
    pick = ST.funnel(pick)
    if (pick["style"], pick["side"]) != first:
        revision += 1
        timeline = clock(bus, run_id, tr, pick, facts, cands, revision)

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
        timeline = clock(bus, run_id, tr, pick, facts, cands, revision)
        say(pick, risks, "keep")
    return pick, timeline, risks, revision


def guard(pick, limits, timeline, risks=()):
    """GUARDIAN on the attack: it must fit the army space, its timeline must hold together, and it must rest on
    something observed (an attack on a base with nothing placed is never approved)."""
    d = ST.verify(pick, limits)
    problems = TIM.check(timeline) + [r["reason"] for r in risks if r["kind"] == "unsupported"]
    return {**d, "result": "rejected", "reason": "; ".join(problems)} if problems else d


def tactician(bus, run_id, facts, llm, ids, objections=None, previous=None):
    """GRAND WARDEN's typed claims from the language model, with one retry on a malformed answer; without a model
    the step is reported as skipped, never invented."""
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


def decide(bus, run_id, tr, pick, limits, timeline, risks, cands, zones, fact_rows, plan_rev, account_facts):
    """GUARDIAN: approve the attack, or the first candidate that passes; record the decision with its plan.
    Returns (pick, decision, timeline, risks, plan_rev)."""
    decision = guard(pick, limits, timeline, risks)
    if decision["result"] == "rejected":
        for alt in cands:
            alt = ST.funnel(alt)
            t2 = TIM.timeline(alt)
            d2 = guard(alt, limits, t2, CRIT.critique_strategy(alt, zones, fact_rows, t2))
            if d2["result"] == "approved":
                pick, decision, plan_rev = alt, d2, plan_rev + 1
                timeline = clock(bus, run_id, tr, pick, fact_rows, cands, plan_rev)
                risks = CRIT.critique_strategy(pick, zones, fact_rows, timeline)
                break
    dp = {"style": pick["style"], "side": pick["side"], "predicted_pct": pick["predicted_pct"],
          "result": decision["result"], "reason": decision["reason"], "checks": decision["checks"]}
    feat = {k: pick[k] for k in ("style", "side", "side_cover", "mean_cover", "defences", "housing", "spell_space")}
    # the verified plan itself (army + timed steps) and the player's own unit levels, for the callout script
    plan = {"army": pick.get("army", {}),
            "steps": [{k: s[k] for k in ("at", "text", "troop", "spell", "ability") if s.get(k) not in (None, "")}
                      for s in pick.get("steps", []) if s.get("text")],
            "owned": ROLE.owned_levels([f.model_dump(mode="json") for f in account_facts]),
            "timeline": timeline, "trap_zones": zones, "risks": risks}
    bus.emit(run_id, "strategy.decision", "reviewer", dp,
             record=("strategy", {"decision": dp, "pick": feat, "plan": plan}, None))
    tr.msg("reviewer", "critic", "approval" if decision["result"] == "approved" else "rejection",
           f"Attack {pick['style']} from the {pick['side']}: {decision['reason']}")
    return pick, decision, timeline, risks, plan_rev


def simulate(bus, run_id, tr, base, pick, decision):
    """Stage 8: the approved attack in the game engine. Returns the result, or None."""
    sim = None
    if pick and decision and decision["result"] == "approved":
        try:
            sim = tr.tool("critic", "sim/engine.py simulate (battle engine)", lambda: ST.simulate(base, pick),
                          lambda r: f"{r['stars']} stars {r['pct']}%")
            sp = {"style": pick["style"], "side": pick["side"], "stars": sim["stars"], "pct": sim["pct"],
                  "time_s": sim["time_s"], "note": sim["note"]}
            bus.emit(run_id, "simulation.result", "critic", sp, record=("simulation", sp, None))
            tr.stage(8, "done", f"simulated: {sim['stars']} stars, {sim['pct']}% in {sim['time_s']} s (game model)")
        except ENGINE.EngineError as exc:
            tr.stage(8, "failed", f"game engine error: {exc}")
    else:
        tr.stage(8, "skipped", "no approved attack to simulate")
    return sim


def learn(bus, run_id, tr, est, pick, sim, out):
    """Stages 9 and 10: predicted against simulated, and the estimator update."""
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


def finish(bus, run_id, tr, ledger, rules, facts, verdicts, decision, objections, zones, risks, timeline, image_hash):
    """SCRIBE: the final record, the receipt and a verification of the whole chain. Returns the receipt hash."""
    bus.emit(run_id, "agent.started", "ledger", {"agent": "ledger"})
    counts = {r: sum(1 for v in verdicts.values() if v.result == r) for r in ("accepted", "struck", "disputed")}
    final = {"attack": decision["result"] if decision else "no candidate", "claims": counts,
             "objections": len(objections), "trap_zones": len(zones), "risks": len(risks),
             "timeline_events": len(timeline["events"]) if timeline else 0}
    tr.msg("ledger", "all", "observation",
           f"Final record: attack {final['attack']}; claims {counts['accepted']} verified, {counts['struck']} rejected, "
           f"{counts['disputed']} held; {final['trap_zones']} inferred trap zones.")
    bus.record(run_id, "run", {"final_decision": final}, run_id)
    receipt, _ = make_receipt(ledger, run_id, list(facts), [v.id for v in verdicts.values()], rules.hash,
                                 image_hash, append=False)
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
    return receipt.receipt_hash
