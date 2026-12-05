"""
agents/reviewer.py - the Chief Reviewer: verifier votes + code gate + whole-plan check + friendly wording
(M7: REQ-REV-001..007).

In:   all claims of the run (Scout threat claims + Tactician claims, including revisions), the fact view, Gate, LLM.
Out:  events in order per claim: verifier.vote (ledger "vote", only when a vote exists), gate.verdict (ledger "verdict");
      then gate.verdict for any whole-plan downgrades, claim_flip ledger lines for every flip, plan.reviewed (ledger
      "plan", includes the wording). Returns (verdicts by claim id, wording, plan_hash).
Used by: agents/loop.py.

Wording (REQ-REV-006): the LLM only rewrites the decided verdict into one sentence. The decision is never read back
from the wording; a sentence that names a different decision is thrown away and a plain template sentence is used.
"""
from __future__ import annotations

from pathlib import Path

from agents import verifier as VER
from agents.llm import LLM, LLMUnavailable, parse_json
from core.gate import Gate, confidence_of, plan_hash, status_of
from core.schemas import Claim, Verdict

PROMPT = (Path(__file__).resolve().parent / "prompts" / "reviewer.txt").read_text(encoding="utf-8")
WORDS = {"accepted": ("accepted", "verified", "confirmed"), "struck": ("struck", "rejected", "wrong", "false"),
         "disputed": ("disputed", "held", "unverified", "not verified")}


def template_wording(v: Verdict) -> str:
    """The fixed wording for a verdict, used when no model wording is available or allowed."""
    head = {"accepted": "Checked and accepted", "struck": "Struck", "disputed": "Held as disputed"}[v.result]
    return f"{head}: {v.reason}"


def safe_wording(v: Verdict, proposed: str | None) -> str:
    """Accept a model's wording only if it does not contradict the verdict; otherwise use the fixed wording."""
    if not proposed:
        return template_wording(v)
    low = proposed.lower()
    for result, words in WORDS.items():
        if result != v.result and any(w in low for w in words if w not in WORDS[v.result]):
            return template_wording(v)               # the wording names another decision: rejected
    return proposed.strip()[:280]


def word(v: Verdict, llm: LLM | None) -> str:
    """The wording shown for a verdict: the model's if it is safe, else the fixed template."""
    if llm is None:
        return template_wording(v)
    try:
        ans = llm.complete("reviewer_wording", PROMPT, f"Decision: {v.result}\nReason: {v.reason}\n"
                                                       f"Claim check: {v.template_expr} -> {v.recomputed}")
        return safe_wording(v, parse_json(ans.text).get("wording"))
    except (LLMUnavailable, ValueError, AttributeError):
        return template_wording(v)


def _verdict_payload(v: Verdict, facts: dict) -> dict:
    p = {"claim_id": v.claim, "result": v.result, "status": status_of(v), "confidence": confidence_of(v, facts), "template_expr": v.template_expr, "recomputed": v.recomputed,
         "code_check": v.code_check, "reason": v.reason, "checked_facts": v.checked_facts}
    if v.verifier_vote:
        p["verifier_vote"] = v.verifier_vote
    return p


def run_reviewer(bus, run_id: str, claims: list[Claim], facts: dict, gate: Gate, llm: LLM | None,
                 tactician_provider: str | None, use_verifier: bool = True, wording_llm: bool = True):
    """GUARDIAN: judge every claim through the gate (with the independent vote when available) and record each verdict."""
    bus.emit(run_id, "agent.started", "reviewer", {"agent": "reviewer"})
    gate.on_flip = lambda flip: bus.record(run_id, "claim_flip", flip, flip["claim"])
    verdicts: dict[str, Verdict] = {}
    notes = []
    for i, c in enumerate(claims):
        vote = provider = None
        if use_verifier and llm is not None and c.template not in ("opinion",):
            vote, provider, model = VER.vote(c, facts, llm, tactician_provider)
            if vote is not None:
                bus.emit(run_id, "verifier.vote", "reviewer",
                         {"claim_id": c.id, "vote": vote, "provider": provider, "model": model},
                         record=("vote", {"claim": c.id, "vote": vote, "provider": provider, "model": model}, c.id))
            else:
                notes.append(model)
        v = gate.judge(c, vote, provider)
        verdicts[c.id] = v
        bus.emit(run_id, "gate.verdict", "reviewer", _verdict_payload(v, facts), record=("verdict", v, v.id))
        bus.emit(run_id, "agent.progress", "reviewer", {"agent": "reviewer", "stage": "verdicts",
                                                        "fraction": round((i + 1) / max(1, len(claims)), 3)})
    issues = gate.check_plan(claims, verdicts)
    for v in gate.apply_plan_issues(issues, verdicts):
        bus.emit(run_id, "gate.verdict", "reviewer", _verdict_payload(v, facts), record=("verdict", v, v.id))
    wording = {cid: word(v, llm if wording_llm else None) for cid, v in verdicts.items()}
    counts = {r: sum(1 for v in verdicts.values() if v.result == r) for r in ("accepted", "struck", "disputed")}
    ph = plan_hash(verdicts)
    bus.emit(run_id, "plan.reviewed", "reviewer", dict(counts, plan_hash=ph),
             record=("plan", {"verdicts": {c: v.id for c, v in verdicts.items()}, "counts": counts, "plan_hash": ph,
                              "issues": issues, "wording": wording, "verifier_notes": sorted(set(notes))}, ph))
    bus.emit(run_id, "agent.done", "reviewer", {"agent": "reviewer", "outputs": len(verdicts)},
             record=("run", {"agent_done": "reviewer", "verdicts": len(verdicts)}, None))
    return verdicts, wording, ph
