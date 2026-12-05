"""
agents/timing.py - CLOCKTOWER, the timing agent: the order and the clock of an attack.

In:   one attack candidate (agents/strategy.py: army + timed steps from the game engine).
Out:  timeline(pick) -> {phases, events, duration_s, note}: each deployment with its phase, time and what it depends on;
      replan(plan, after_s, delay_s) -> the same plan with everything from `after_s` on moved, order preserved;
      check(plan) -> problems (GUARDIAN rejects a timeline whose order or dependencies do not hold).
Used by: agents/loop.py (event timing.plan), app/strategy_api.py (replan).

Times come from the game-model step list; nothing is estimated beyond it.
"""
from __future__ import annotations

PHASES = (("opening", "funnel, tanks and wall openers"), ("main", "main troops"), ("heroes", "heroes and siege"),
          ("spells", "spells and abilities"))
OPENERS = ("titan", "breaker")
NOTE = "Times are from the Proofstrike game model. They are a planned order, not a promise about the real battle."


def _phase(step: dict) -> str:
    if step.get("spell") or step.get("ability"):
        return "spells"
    unit = step.get("troop")
    if unit in OPENERS or step.get("phase") == "opening":         # funnel troops open the attack
        return "opening"
    if unit in ("warlord", "huntress", "ram"):
        return "heroes"
    return "main"


def timeline(pick: dict) -> dict:
    """CLOCKTOWER's timeline for a plan: timed deployment events with dependencies, grouped into phases."""
    events = []
    for s in sorted((s for s in pick.get("steps", []) if s.get("text")), key=lambda s: s.get("at", 0)):
        events.append({"id": f"T-{len(events) + 1:02d}", "at": round(float(s.get("at", 0)), 2), "phase": _phase(s),
                       "text": s["text"], "unit": s.get("troop") or s.get("spell") or s.get("ability"), "depends_on": []})
    first: dict[str, str] = {}
    for e in events:
        first.setdefault(e["phase"], e["id"])
    deploy = next((e["id"] for e in events if e["phase"] != "spells"), None)
    for e in events:
        if e["phase"] == "spells" and deploy:
            e["depends_on"] = [deploy]                              # a spell needs troops on the field
        elif e["phase"] == "main" and "opening" in first and first["opening"] < e["id"]:
            e["depends_on"] = [first["opening"]]                    # the main push follows the opening
    phases = []
    for key, label in PHASES:
        mine = [e for e in events if e["phase"] == key]
        if mine:
            phases.append({"phase": key, "label": label, "start_s": mine[0]["at"], "end_s": mine[-1]["at"],
                           "events": [e["id"] for e in mine]})
    phases.sort(key=lambda p: p["start_s"])
    return {"phases": phases, "events": events, "duration_s": events[-1]["at"] if events else 0.0, "note": NOTE}


def check(plan: dict) -> list[str]:
    """Every problem with a timeline: no deployments, out of order, before the battle starts, a dependency that does
    not exist or comes later."""
    problems = []
    at = {e["id"]: e["at"] for e in plan["events"]}
    times = [e["at"] for e in plan["events"]]
    if not times:
        problems.append("the timeline has no deployments")
    if times != sorted(times):
        problems.append("the timeline is out of order")
    if any(t < 0 for t in times):
        problems.append("a deployment is before the start of the battle")
    for e in plan["events"]:
        for d in e["depends_on"]:
            if d not in at:
                problems.append(f"{e['id']} depends on {d}, which does not exist")
            elif at[d] > e["at"]:
                problems.append(f"{e['id']} comes before {d}, which it depends on")
    return problems


def replan(plan: dict, after_s: float, delay_s: float) -> dict:
    """The battle ran late (or early): move every event from `after_s` on by `delay_s`, never before `after_s`."""
    events = [{**e, "at": round(max(after_s, e["at"] + delay_s), 2) if e["at"] >= after_s else e["at"]}
              for e in plan["events"]]
    at = {e["id"]: e["at"] for e in events}
    phases = [{**p, "start_s": min(at[i] for i in p["events"]), "end_s": max(at[i] for i in p["events"])}
              for p in plan["phases"]]
    return {**plan, "events": events, "phases": phases, "duration_s": max(at.values(), default=0.0)}
