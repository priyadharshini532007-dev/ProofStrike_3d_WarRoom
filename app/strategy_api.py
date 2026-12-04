"""
app/strategy_api.py - outcomes, the strategy estimator and decision explanations for analysis runs
(REQ-MP-018 stages 9-10, REQ-MP-019).

GET  /api/strategy/model                  the estimator's weights, outcome count, mean error and recent outcomes
POST /api/runs/{id}/outcome {stars, pct}  report the REAL result of the recommended attack (signed-in profile);
                                          it is compared with the prediction, the estimator learns from it, and an
                                          outcome.recorded event is written to the run (ledger first)
GET  /api/runs/{id}/explain               why the run recommended what it did: candidates, each agent's opinion,
                                          the debate, verification, simulation, verdict and a calibrated confidence
Confidence = the share of all recorded outcomes whose prediction was within 10 points of the actual result
(empirical calibration of the estimator); null until 5 outcomes exist.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from agents import strategy as ST

NAMES = {"scout": "ARCHER", "tactician": "GRAND WARDEN", "critic": "GUARDIAN", "reviewer": "SENTINEL", "ledger": "MINER"}


class OutcomeReq(BaseModel):
    stars: int = Field(..., ge=0, le=3)
    pct: float = Field(..., ge=0, le=100)
    note: str = Field("", max_length=300)


def calibration(est: ST.Estimator) -> dict:
    rows = est.db.execute("SELECT abs_error FROM outcomes").fetchall()
    n = len(rows)
    within = sum(1 for (e,) in rows if e <= 10)
    return {"outcomes": n, "within_10_points": within,
            "confidence": round(within / n, 2) if n >= 5 else None,
            "basis": "share of recorded outcomes predicted within 10 points" if n >= 5 else "fewer than 5 outcomes recorded"}


def make_router(ledger, bus, require_profile) -> APIRouter:
    router = APIRouter()
    est = ST.Estimator(ledger.db)

    def strategy_lines(run_id):
        return [json.loads(r[0]) for r in ledger.db.execute(
            "SELECT body FROM ledger WHERE run_id=? AND kind='strategy' ORDER BY seq", (run_id,))]

    @router.get("/strategy/model")
    def model():
        return {**est.state(), "calibration": calibration(est), "recent": est.recent(30),
                "features": ["bias", "is_air", "side_cover/100", "mean_cover/100", "defences/10", "housing/100"]}

    @router.post("/runs/{run_id}/outcome")
    def report(run_id: str, req: OutcomeReq, prof: dict = Depends(require_profile)):
        if ledger.run(run_id) is None:
            raise HTTPException(404, "unknown run")
        pick = next((b["pick"] for b in strategy_lines(run_id) if "pick" in b), None)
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
    def explain(run_id: str):
        if ledger.run(run_id) is None:
            raise HTTPException(404, "unknown run")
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
        opinions = {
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
        return {"run_id": run_id, "verdict": verdict,
                "recommendation": {**{k: decision[k] for k in ("style", "side", "predicted_pct")}, "simulated": sim} if decision else None,
                "alternatives": cands.get("candidates", [])[:8], "opinions": opinions,
                "opinion_names": NAMES, "debate": [m for m in msgs if m["kind"] in ("proposal", "challenge", "revision", "approval", "rejection")],
                "stages": stages, "outcomes": outcomes, "calibration": calibration(est),
                "note": "Attack numbers come from the Proofstrike game model (original stats), not the real game."}

    return router
