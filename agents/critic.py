"""
agents/critic.py - the Critic: objects ONLY with evidence (M6: REQ-CRIT-001/002).

In:   the Tactician's claims, the fact view, the Rules Pack, a Gate (for rule checks).
Out:  list of objection payloads (contracts critic_objection): kind "rule_check" (the code recompute disagrees,
      reason = recomputed vs claimed) or "path_trace" (sim/pathcheck.py's approximate A* route from the same entry to
      the same target enters a defence range the claim says it avoids, or the claimed route walks through buildings).
      Each objection is emitted as critic.objection with a ledger "objection" line.
Used by: agents/loop.py (objections with evidence send the plan back to the Tactician once).
"""
from __future__ import annotations

from core.gate import Gate
from core.schemas import Claim
from sim import pathcheck as P


def objections_for(claim: Claim, gate: Gate, facts: dict, rules) -> list[dict]:
    out = []
    if claim.template in ("opinion", "hidden_risk"):
        return out                                   # nothing checkable to object to with evidence
    chk = gate.check(claim)
    if chk.code_check == "disagree":
        out.append({"claim_id": claim.id, "kind": "rule_check", "approximate": False,
                    "reason": f"claimed {chk.template_expr}; recomputed {chk.recomputed or 'n/a'}: {chk.reason}"})
    if claim.template == "path_crosses" and claim.path_tiles:
        blocked, _, owner = P.occupancy(facts)
        through = [tuple(t) for t in claim.path_tiles if tuple(t) in blocked]
        if through:
            out.append({"claim_id": claim.id, "kind": "path_trace", "approximate": True,
                        "reason": f"claimed route walks through buildings at {through[:3]} ({P.LABEL})",
                        "trace_tiles": [list(t) for t in through[:20]],
                        "defenses": sorted({owner[t] for t in through if owner[t].startswith('B-')})[:10],
                        "exposure_tiles": 0})
        target = claim.args.get("target")
        if target and target in facts:
            tr = P.trace(facts, rules, tuple(claim.path_tiles[0]), target)
            d = claim.args.get("defense")
            if tr.path and d in tr.exposure and claim.args.get("crosses") is False:
                out.append({"claim_id": claim.id, "kind": "path_trace", "approximate": True,
                            "reason": f"the lead hero's likely route to {target} spends {tr.exposure[d]} tiles in "
                                      f"{d}'s range ({P.LABEL})",
                            "trace_tiles": [list(t) for t in tr.path], "defenses": sorted(tr.exposure),
                            "exposure_tiles": tr.exposure_tiles})
    return out


def run_critic(bus, run_id: str, claims: list[Claim], gate: Gate, facts: dict, rules) -> list[dict]:
    bus.emit(run_id, "agent.started", "critic", {"agent": "critic"})
    found = []
    for i, c in enumerate(claims):
        for obj in objections_for(c, gate, facts, rules):
            bus.emit(run_id, "critic.objection", "critic", obj, record=("objection", obj, c.id))
            found.append(obj)
        bus.emit(run_id, "agent.progress", "critic", {"agent": "critic", "stage": "checking",
                                                      "fraction": round((i + 1) / max(1, len(claims)), 3)})
    bus.emit(run_id, "agent.done", "critic", {"agent": "critic", "outputs": len(found)},
             record=("run", {"agent_done": "critic", "objections": len(found)}, None))
    return found
