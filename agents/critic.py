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
    """HEADHUNTER's objections to one claim, each backed by a rule check or a traced path; opinions get none."""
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


def critique_strategy(pick: dict, zones: list[dict], facts: list[dict], timeline: dict) -> list[dict]:
    """HEADHUNTER's challenge to the attack itself. Each risk names its evidence and what would fix it."""
    risks = []

    def risk(kind, severity, reason, recommendation, evidence=()):
        risks.append({"id": f"K-{len(risks) + 1:02d}", "kind": kind, "severity": severity, "reason": reason,
                      "recommendation": recommendation, "evidence": list(evidence)})

    cover, mean = pick.get("side_cover", 0), pick.get("mean_cover", 0)
    if mean and cover > mean * 1.15:
        risk("weak_entry", "high", f"the {pick['side']} entry has {cover} dps of cover against a base mean of {mean}",
             "enter from a side with less cover")
    if not pick.get("funnel"):
        risk("funnel_failure", "medium", "no funnel wave: the flanks of the entry are not cleared before the main push",
             "keep spare clearing troops to open both flanks first")
    troops = {u: n for u, n in (pick.get("army", {}).get("troops") or {}).items() if n}
    total = sum(troops.values())
    if total >= 5:
        unit, n = max(troops.items(), key=lambda kv: kv[1])
        if n / total >= 0.8:
            risk("concentration", "medium", f"{n} of {total} troops are {unit}: one counter stops most of the army",
                 "mix in a second damage type or a tank")
    base = [f["detection"] for f in facts if (f.get("detection") or {}).get("tile")]
    if base and zones:
        axis = 1 if pick["side"] in ("north", "south") else 0
        mid = sum(d["tile"][axis] for d in base) / len(base)
        low = pick["side"] in ("north", "west")
        near = [z for z in zones if z["level"] != "low" and (z["tile"][axis] <= mid) == low]
        if near:
            risk("trap_overlap", "high" if any(z["level"] == "high" for z in near) else "medium",
                 f"{len(near)} inferred trap zone(s) lie on the {pick['side']} approach (inferred, not seen)",
                 "send a cheap unit through first, or enter from another side", [z["id"] for z in near])
    if not base:
        risk("unsupported", "high", "no buildings were placed: the plan rests on no observed base",
             "confirm or add buildings before trusting any side choice")
    if not timeline.get("events"):
        risk("unsupported", "high", "the plan has no timed deployments", "do not attack with this plan")
    return risks


def high_risks(risks: list[dict]) -> int:
    """How many risks are rated high."""
    return sum(1 for r in risks if r["severity"] == "high")


def run_critic(bus, run_id: str, claims: list[Claim], gate: Gate, facts: dict, rules) -> list[dict]:
    """Challenge every claim and record each objection in the ledger before it is shown."""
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
