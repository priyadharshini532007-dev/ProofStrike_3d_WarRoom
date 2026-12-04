"""
agents/loop.py - the fixed-order state machine: Scout -> Tactician -> Critic -> (one revision) -> Reviewer -> Ledger
(M7: REQ-LOOP-001/002/003, REQ-TAC-004).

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
from datetime import datetime, timezone
from typing import Optional

from agents import critic as CRIT
from agents import reviewer as REV
from agents import scout as SC
from agents import tactician as TAC
from agents.llm import LLM
from core.canonical import hash_record, sha256_hex
from core.gate import Gate
from core.ids import RunIds
from core.receipt import make_receipt
from core.schemas import Fact
from rules.load_rules import RulesPack, record_rules


@dataclass
class RunInputs:
    image_bytes: bytes
    detections: list[dict]
    detector_name: str
    th_level: int
    account_facts: list[Fact] = field(default_factory=list)
    taps: Optional[tuple] = None
    mode: str = "live"
    source: Optional[dict] = None        # e.g. vision/video.py provenance when the image is a frame from a video


@dataclass
class RunOutcome:
    run_id: str
    status: str                          # finished | error
    receipt_hash: Optional[str] = None
    verdicts: dict = field(default_factory=dict)
    wording: dict = field(default_factory=dict)
    claims: list = field(default_factory=list)
    objections: list = field(default_factory=list)
    error: Optional[str] = None
    tactician: dict = field(default_factory=dict)


def fact_view(ledger, ids: list[str]) -> dict:
    out = {}
    for i in ids:
        f = ledger.fact(i)
        if f:
            out[i] = f
    return out


def run_pipeline(bus, rules: RulesPack, inputs: RunInputs, llm: Optional[LLM], *, run_id: Optional[str] = None,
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

        # 1. Scout
        agent = "scout"
        scout = SC.run_scout(bus, run_id, inputs.image_bytes, inputs.detections, inputs.detector_name, rules,
                             inputs.th_level, ids, taps=inputs.taps, crosscheck=crosscheck)
        facts = fact_view(ledger, fids + [f.id for f in scout.facts] + sorted(rules.facts))
        gate = Gate(facts, rules, ids, image_hash=scout.image_hash, require_vote=require_vote)

        # 2. Tactician
        agent = "tactician"
        claims, meta = _tactician(bus, run_id, facts, llm, ids)
        out.tactician = meta

        # 3. Critic (+ one revision on evidence)
        agent = "critic"
        objections = []
        if use_critic and claims:
            objections = CRIT.run_critic(bus, run_id, claims, gate, facts, rules)
            evidence = [o for o in objections if o["kind"] in ("rule_check", "path_trace")]
            if evidence:
                agent = "tactician"
                revised, meta2 = _tactician(bus, run_id, facts, llm, ids, evidence, claims)
                if revised:
                    out.tactician["revision"] = meta2
                    claims = claims + revised
                    agent = "critic"
                    objections += CRIT.run_critic(bus, run_id, revised, gate, facts, rules)
        out.claims, out.objections = claims, objections

        # 4. Chief Reviewer
        agent = "reviewer"
        verdicts, wording, _ = REV.run_reviewer(bus, run_id, scout.claims + claims, facts, gate, llm,
                                                meta.get("provider"), use_verifier=use_verifier)
        out.verdicts, out.wording = verdicts, wording

        # 5. Proof Ledger
        agent = "ledger"
        bus.emit(run_id, "agent.started", "ledger", {"agent": "ledger"})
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
                      finished_at=datetime.now(timezone.utc).isoformat())
    return out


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
