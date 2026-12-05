"""
app/strategy_api.py - outcomes, the strategy estimator and decision explanations for analysis runs
(REQ-MP-018 stages 9-10, REQ-MP-019).

GET  /api/strategy/model                  the estimator's weights, outcome count, mean error and recent outcomes
POST /api/runs/{id}/outcome {stars, pct}  report the REAL result of the recommended attack (signed-in profile);
                                          it is compared with the prediction, the estimator learns from it, and an
                                          outcome.recorded event is written to the run (ledger first)
GET  /api/runs/{id}/explain               why the run recommended what it did: candidates, each agent's opinion,
                                          the debate, verification, simulation, verdict and a calibrated confidence
GET  /api/runs/{id}/callouts              live raid callouts (REQ-X3-001): a precomputed script from the VERIFIED plan
                                          only - accepted claims as warnings first, then the timed steps with each
                                          unit's real-game role and the player's own levels. Not real-time coaching.
Confidence = the share of all recorded outcomes whose prediction was within 10 points of the actual result
(empirical calibration of the estimator); null until 5 outcomes exist.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from agents import roles as ROLE
from agents import strategy as ST
from agents import timing as TIM
from app.ownership import owners, require_owner, visible

NAMES = {"scout": "ARCHER", "trapper": "MINER", "tactician": "GRAND WARDEN", "timing": "CLOCKTOWER",
         "critic": "HEADHUNTER", "reviewer": "GUARDIAN", "ledger": "SCRIBE"}


class ReplanReq(BaseModel):
    """Move the attack timeline: every step from `after_s` on moves by `delay_s` seconds."""
    after_s: float = Field(..., ge=0, le=600)
    delay_s: float = Field(..., ge=-60, le=60)


class OutcomeReq(BaseModel):
    """The real result of an attack the player made themself, which the estimator learns from."""
    stars: int = Field(..., ge=0, le=3)
    pct: float = Field(..., ge=0, le=100)
    note: str = Field("", max_length=300)


def calibration(est: ST.Estimator) -> dict:
    """How far the estimator's predictions were from reported results: count, within 10 points, mean error."""
    rows = est.db.execute("SELECT abs_error FROM outcomes").fetchall()
    n = len(rows)
    within = sum(1 for (e,) in rows if e <= 10)
    return {"outcomes": n, "within_10_points": within,
            "confidence": round(within / n, 2) if n >= 5 else None,
            "basis": "share of recorded outcomes predicted within 10 points" if n >= 5 else "fewer than 5 outcomes recorded"}


def strategy_lines(ledger, run_id: str) -> list[dict]:
    """The strategy lines a run wrote to the ledger (trap zones, candidates, timeline, decision), in order."""
    return [json.loads(r[0]) for r in ledger.db.execute(
        "SELECT body FROM ledger WHERE run_id=? AND kind='strategy' ORDER BY seq", (run_id,))]


def check_run(ledger, run_id: str, prof: dict) -> None:
    """404 for an unknown run, 403 for another profile's run."""
    if ledger.run(run_id) is None:
        raise HTTPException(404, "unknown run")
    require_owner(ledger, run_id, prof)


def explain_run(ledger, est, run_id: str) -> dict:
    """Every agent's view of one run, the debate, the recommendation and its alternatives, from the run's events."""
    evs = ledger.events(run_id)
    by = lambda t: [e["payload"] for e in evs if e["type"] == t]          # noqa: E731
    cands = (by("strategy.candidates") or [{}])[-1]
    decision = (by("strategy.decision") or [None])[-1]
    sim = (by("simulation.result") or [None])[-1]
    outcomes = by("outcome.recorded")
    verdicts = {}
    for v in by("gate.verdict"):
        verdicts[v["claim_id"]] = v["result"]
    msgs = by("agent.message")
    stages = by("pipeline.stage")
    tracks = (by("scout.tracks") or [None])[-1]
    det = (by("scout.detection_done") or [{}])[-1]
    traps = (by("trap.zones") or [None])[-1]
    clock = (by("timing.plan") or [None])[-1]
    critique = (by("strategy.critique") or [None])[-1]
    opinions = {
        "trapper": (f"{len(traps['zones'])} inferred trap zone(s), none observed." if traps else "No trap estimate."),
        "timing": (f"{len(clock['events'])} timed deployments over {clock['duration_s']} s." if clock else "No timeline."),
        "scout": f"{len(det.get('facts', []))} buildings detected"
                 + (f"; video tracks {tracks['summary']}" if tracks else "") + ".",
        "tactician": (f"{len(cands.get('candidates', []))} attack candidates; proposed "
                      + next((m["text"] for m in msgs if m["kind"] == "proposal"), "none")) if cands else "No candidates.",
        "critic": next((m["text"] for m in reversed(msgs) if m["from"] == "critic" and m["kind"] in ("challenge", "approval")),
                       "No debate on the attack.") + f" {sum(1 for e in evs if e['type'] == 'critic.objection')} objections on claims.",
        "reviewer": (f"Attack {decision['result']}: {decision['reason']}." if decision else "No attack verified.")
                    + f" Claims: {sum(1 for r in verdicts.values() if r == 'accepted')} accepted, "
                      f"{sum(1 for r in verdicts.values() if r == 'struck')} struck, "
                      f"{sum(1 for r in verdicts.values() if r == 'disputed')} disputed.",
        "ledger": (f"Simulated {sim['stars']} stars {sim['pct']}% against predicted {decision['predicted_pct']}%; "
                   f"{len(outcomes)} outcome record(s).") if sim and decision else "Nothing simulated.",
    }
    verdict = ("recommended" if decision and decision["result"] == "approved" and sim else "no recommendation")
    return {"run_id": run_id, "verdict": verdict, "trap_zones": traps, "timeline": clock, "critique": critique,
            "recommendation": {**{k: decision[k] for k in ("style", "side", "predicted_pct")}, "simulated": sim} if decision else None,
            "alternatives": cands.get("candidates", [])[:8], "opinions": opinions,
            "opinion_names": NAMES, "debate": [m for m in msgs if m["kind"] in ("proposal", "challenge", "revision", "approval", "rejection")],
            "stages": stages, "outcomes": outcomes, "calibration": calibration(est),
            "note": "Attack numbers come from the Proofstrike game model (original stats), not the real game."}



def callout_script(ledger, run_id: str) -> dict:
    """The verified plan as timed callouts: warnings the gate accepted, inferred trap zones, then each step."""
    evs = ledger.events(run_id)
    decision = next((e["payload"] for e in reversed(evs) if e["type"] == "strategy.decision"), None)
    plan = next((b["plan"] for b in reversed(strategy_lines(ledger, run_id)) if "plan" in b), None)
    if not decision or decision["result"] != "approved" or not plan:
        raise HTTPException(409, "this run has no verified attack plan to call out")
    verdicts = {e["payload"]["claim_id"]: e["payload"]["result"] for e in evs if e["type"] == "gate.verdict"}
    warn_templates = ("hidden_risk", "entry_exposure", "path_crosses")
    warnings = [{"at": 0, "kind": "warning", "text": e["payload"]["text"], "claim_id": e["payload"]["claim_id"]}
                for e in evs if e["type"] == "tactician.claim" and e["payload"].get("template") in warn_templates
                and verdicts.get(e["payload"]["claim_id"]) == "accepted"]
    warnings += [{"at": 0, "kind": "warning",
                  "text": f"Possible trap near tile {z['tile'][0]},{z['tile'][1]} (inferred, not seen)."}
                 for z in plan.get("trap_zones", []) if z["level"] == "high"][:3]
    owned = plan.get("owned") or {}
    steps = []
    for s in plan["steps"]:
        unit = s.get("troop") or s.get("spell") or s.get("ability")
        r = ROLE.describe(unit, owned) if unit else None
        steps.append({"at": round(s["at"], 1), "kind": "step", "text": s["text"], "unit": unit,
                      **({"role": r["role"], "real_units": r["real_units"], "yours": r["yours"]} if r else {})})
    return {"run_id": run_id, "side": decision["side"], "style": decision["style"],
            "army": ROLE.army_roles(plan["army"], owned), "callouts": warnings + steps,
            "label": "Precomputed from the verified plan: not real-time coaching. Read-only: nothing is sent to the game.",
            "role_note": ROLE.ROLE_NOTE}



def make_router(ledger, bus, require_profile) -> APIRouter:
    """The strategy routes: explain, callouts, timeline replanning and outcome reports, owner checked on each."""
    router = APIRouter()
    est = ST.Estimator(ledger.db)

    @router.get("/strategy/model")
    def model(prof: dict = Depends(require_profile)):
        owned = owners(ledger)
        recent = [o for o in est.recent(30) if visible(owned, o.get("run_id"), prof["id"])]
        return {**est.state(), "calibration": calibration(est), "recent": recent,
                "features": ["bias", "is_air", "side_cover/100", "mean_cover/100", "defences/10", "housing/100"]}

    @router.post("/runs/{run_id}/outcome")
    def report(run_id: str, req: OutcomeReq, prof: dict = Depends(require_profile)):
        check_run(ledger, run_id, prof)
        pick = next((b["pick"] for b in strategy_lines(ledger, run_id) if "pick" in b), None)
        if not pick:
            raise HTTPException(409, "this run made no attack recommendation to compare with")
        o = est.learn(pick, req.pct, req.stars, run_id=run_id, source="reported")
        op = {"source": "reported", "predicted_pct": o["predicted_pct"], "actual_pct": req.pct, "actual_stars": req.stars,
              "abs_error": o["abs_error"], "model": {"before": o["model_before"], "after": o["model_after"],
                                                     "prediction_now": o["prediction_now"]},
              "note": (f"reported by profile {prof['id']}" + (f": {req.note}" if req.note else ""))[:400]}
        env = bus.emit(run_id, "outcome.recorded", "ledger", op, record=("outcome", op, None))
        return {"outcome": op, "seq": env["seq"], "ledger_hash": env["ledger_hash"]}

    @router.get("/runs/{run_id}/explain")
    def explain(run_id: str, prof: dict = Depends(require_profile)):
        check_run(ledger, run_id, prof)
        return explain_run(ledger, est, run_id)

    @router.get("/runs/{run_id}/callouts")
    def callouts(run_id: str, prof: dict = Depends(require_profile)):
        check_run(ledger, run_id, prof)
        return callout_script(ledger, run_id)

    @router.post("/runs/{run_id}/replan")
    def replan(run_id: str, req: ReplanReq, prof: dict = Depends(require_profile)):
        """CLOCKTOWER again: the battle ran late or early, so move everything from `after_s` on by `delay_s`."""
        check_run(ledger, run_id, prof)
        plan = next((b["plan"] for b in reversed(strategy_lines(ledger, run_id)) if "plan" in b), None)
        if not plan or not plan.get("timeline"):
            raise HTTPException(409, "this run has no timeline to replan")
        out = TIM.replan(plan["timeline"], req.after_s, req.delay_s)
        problems = TIM.check(out)
        if problems:
            raise HTTPException(422, "; ".join(problems))
        line = ledger.append("strategy", {"replan": {"after_s": req.after_s, "delay_s": req.delay_s, "profile": prof["id"],
                                                     "timeline": out}}, run_id=run_id)
        return {"run_id": run_id, "timeline": out, "ledger_seq": line["seq"], "ledger_hash": line["hash"]}

    return router
