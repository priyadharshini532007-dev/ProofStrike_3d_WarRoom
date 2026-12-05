"""
agents/economy.py - the Upgrade & Economy agent (REQ-X2-002, REQ-X2-003) and GUARDIAN's check of its schedule.

In:   the player's village state, all player-confirmed or from the official API:
      builders (hours until each is free), the Laboratory (hours until free), resources on hand, war windows when the
      heroes must be home (typed, or the current war's battle day from the official API), and the upgrades the player
      wants (name, kind building / hero / lab, duration in hours as shown in the game, priority, optional cost,
      optional prerequisites among the queued upgrades, optional "needed by" hour), and optional storage caps.
Out:  a schedule (who does what, when), the hard checks GUARDIAN re-ran on it, what a naive "priority order, ignore
      war" plan would have done instead, and the plan's numbers (idle builder hours, finish time, shortfalls).

Hard rules (never broken; an item is moved, not dropped):
  1. one upgrade per builder at a time; one Laboratory research at a time
  2. nothing starts before its builder / the Laboratory is free
  3. a hero is never under upgrade during a war window (it is moved to start after the window)
  4. an upgrade starts only after the upgrades it requires have finished
Infeasible upgrades (unknown or circular prerequisite, or a cost above the storage cap) are listed with the reason and
left out; nothing is silently dropped. A "needed by" hour that cannot be met is reported as late.
Soft rules (relaxed in this fixed order when they conflict, and each relaxation is explained):
  a. higher priority first   b. shorter first within a priority   c. earliest possible start
Costs: checked against the resources on hand only. There is no income model, so a shortfall is reported, not guessed.
Durations, costs and levels come from the player or the official API, never from the model: nothing is invented.
Scheduling: a deterministic list scheduler with gap filling gives a first plan; OR-Tools CP-SAT (agents/build_solver.py)
replaces it whenever it finds a better one (fewest missed deadlines, then earliest finish of higher priorities, then
overall finish). Without OR-Tools, up to EXACT_LIMIT upgrades are searched in every valid order instead. Either way
GUARDIAN re-checks the hard rules, and the naive baseline shows what the plan avoids.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import permutations

from agents import build_solver as SOLVER

KINDS = ("building", "hero", "lab")
RES = ("gold", "elixir", "dark")


@dataclass
class Item:
    """One upgrade to schedule: duration, priority, kind (building, hero or lab), prerequisites and optional deadline."""
    id: str
    name: str
    kind: str
    hours: float
    priority: int = 3
    cost: dict | None = None          # {"res": "gold" | "elixir" | "dark", "amount": n}
    requires: tuple[str, ...] = ()    # names of other queued upgrades that must finish first
    due_h: float | None = None        # the player needs it finished by this hour


@dataclass
class Village:
    """What the planner starts from: when each builder and the Laboratory are free, resources, caps and war windows."""
    builders: list[float]             # hours until each builder is free (0 = free now)
    lab: float = 0.0                  # hours until the Laboratory is free
    resources: dict = field(default_factory=dict)
    wars: list[dict] = field(default_factory=list)   # [{"label", "start_h", "end_h"}] heroes must be home
    items: list[Item] = field(default_factory=list)
    caps: dict = field(default_factory=dict)          # storage capacity per resource, when the player gives it


def _overlaps(a0: float, a1: float, b0: float, b1: float) -> bool:
    return a0 < b1 and b0 < a1


def _war_clash(start: float, hours: float, wars: list[dict]) -> dict | None:
    return next((w for w in wars if _overlaps(start, start + hours, w["start_h"], w["end_h"])), None)


def order(items: list[Item]) -> list[Item]:
    """Soft rules a + b: priority (5 = most important) first, then shorter first, then input order."""
    return sorted(items, key=lambda i: (-i.priority, i.hours))


def _earliest(free: float, jobs: list[tuple[float, float]], hours: float, wars: list[dict]) -> float:
    """Earliest start >= free where [start, start + hours) fits between this worker's jobs and, when wars are given,
    clears every war window. Candidates are the moments something ends; the last job's end always fits."""
    cands = sorted({free, *(e for _, e in jobs), *(w["end_h"] for w in wars)})
    for c in cands:
        if c < free:
            continue
        if any(_overlaps(c, c + hours, s, e) for s, e in jobs):
            continue
        if wars and _war_clash(c, hours, wars):
            continue
        return c
    raise AssertionError("unreachable: the end of the last job always fits")  # pragma: no cover


EXACT_LIMIT = 6          # 6! = 720 orders: tried in full; longer queues use the priority order


def feasibility(v: Village) -> tuple[list[Item], list[dict]]:
    """Split the queue into what can be scheduled and what cannot, with the reason."""
    names = {i.name for i in v.items}
    bad: dict[str, str] = {}
    for it in v.items:
        unknown = [r for r in it.requires if r not in names]
        cap = v.caps.get(it.cost["res"]) if it.cost else None
        if unknown:
            bad[it.id] = f"requires {', '.join(unknown)}, which is not in the queue"
        elif cap is not None and it.cost["amount"] > cap:
            bad[it.id] = f"costs {it.cost['amount']:g} {it.cost['res']}, more than the storage cap of {cap:g}"
    done: set[str] = set()
    ok: list[Item] = []
    rest = [i for i in v.items if i.id not in bad]
    while rest:
        ready = [i for i in rest if all(r in done for r in i.requires)]
        if not ready:
            break
        ok += ready
        done |= {i.name for i in ready}
        rest = [i for i in rest if i not in ready]
    for it in rest:
        bad[it.id] = f"requires {', '.join(r for r in it.requires if r not in done)}, which cannot be scheduled (blocked or circular)"
    return ok, [{"id": i.id, "name": i.name, "reason": bad[i.id]} for i in v.items if i.id in bad]


def _place(v: Village, sequence: list[Item], respect_wars: bool) -> list[dict]:
    """Place the items in this order: each on the builder (or the Laboratory) where it can start earliest, in any gap,
    after its prerequisites, without breaking a hard rule."""
    pools = {f"builder {b + 1}": (free, []) for b, free in enumerate(v.builders)}
    pools["lab"] = (v.lab, [])
    ends: dict[str, float] = {}
    out = []
    for it in sequence:
        names = ["lab"] if it.kind == "lab" else [n for n in pools if n != "lab"]
        wars = v.wars if respect_wars and it.kind == "hero" else []
        floor = max((ends[r] for r in it.requires if r in ends), default=0.0)
        start, worker = min((_earliest(max(pools[n][0], floor), pools[n][1], it.hours, wars), n) for n in names)
        why = []
        if wars:
            plain = min(_earliest(max(pools[n][0], floor), pools[n][1], it.hours, []) for n in names)
            if start > plain:
                clash = _war_clash(plain, it.hours, v.wars)
                why.append(f"moved from {plain:g} h to {start:g} h so the hero is home for {clash['label']}")
        if it.requires:
            why.append(f"after {', '.join(it.requires)}, which it requires")
        why.append(f"priority {it.priority}")
        pools[worker][1].append((start, start + it.hours))
        ends[it.name] = start + it.hours
        out.append({"id": it.id, "name": it.name, "kind": it.kind, "worker": worker, "start_h": round(start, 2),
                    "end_h": round(start + it.hours, 2), "hours": it.hours, "priority": it.priority,
                    "cost": it.cost, "requires": list(it.requires), "due_h": it.due_h, "why": why})
    return sorted(out, key=lambda r: (r["start_h"], r["worker"]))


def _in_order(items) -> bool:
    queued, seen = {i.name for i in items}, set()
    for it in items:
        if any(r in queued and r not in seen for r in it.requires):
            return False
        seen.add(it.name)
    return True


def _priority_order(items: list[Item]) -> list[Item]:
    """Priority order that never puts an item before what it requires."""
    left, out = order(items), []
    names = {i.name for i in items}
    while left:
        done = {i.name for i in out}
        nxt = next((i for i in left if all(r in done or r not in names for r in i.requires)), left[0])
        out.append(nxt)
        left.remove(nxt)
    return out


def _score(plan: list[dict]) -> tuple:
    """Lower is better: missed deadlines, then total finish time of priority 5, 4, ... 1, then the last finish."""
    late = sum(1 for r in plan if r["due_h"] is not None and r["end_h"] > r["due_h"])
    by_priority = tuple(round(sum(r["end_h"] for r in plan if r["priority"] == p), 2) for p in (5, 4, 3, 2, 1))
    return (late, *by_priority, max((r["end_h"] for r in plan), default=0.0))


def _rows(v: Village, items: list[Item], placed: dict[str, tuple[str, float]]) -> list[dict]:
    """The solver's {id: (worker, start)} as schedule rows, with the same explanations as the list scheduler."""
    ends = {i.name: placed[i.id][1] + i.hours for i in items}
    out = []
    for it in items:
        worker, start = placed[it.id]
        why = []
        if it.kind == "hero" and v.wars:
            floor = max((ends[r] for r in it.requires), default=0.0)
            plain = min(_earliest(max(free, floor), [(placed[o.id][1], ends[o.name]) for o in items
                                                     if o.id != it.id and placed[o.id][0] == f"builder {b + 1}"],
                                  it.hours, []) for b, free in enumerate(v.builders))
            clash = _war_clash(plain, it.hours, v.wars)
            if clash and start > plain:
                why.append(f"moved from {plain:g} h to {start:g} h so the hero is home for {clash['label']}")
        if it.requires:
            why.append(f"after {', '.join(it.requires)}, which it requires")
        why.append(f"priority {it.priority}")
        out.append({"id": it.id, "name": it.name, "kind": it.kind, "worker": worker, "start_h": round(start, 2),
                    "end_h": round(start + it.hours, 2), "hours": it.hours, "priority": it.priority,
                    "cost": it.cost, "requires": list(it.requires), "due_h": it.due_h, "why": why})
    return sorted(out, key=lambda r: (r["start_h"], r["worker"]))


def best_schedule(v: Village) -> tuple[list[dict], str]:
    """The feasible part of the queue, scheduled around the wars, and how the schedule was found."""
    items, _ = feasibility(v)
    best = _place(v, _priority_order(items), True)
    method = "priority order with gap filling"
    if len(items) < 2:
        return best, method
    workers = {**{f"builder {b + 1}": free for b, free in enumerate(v.builders)}, "lab": v.lab}
    solved = SOLVER.solve(workers, items, v.wars)
    if solved:
        placed, proven = solved
        plan = _rows(v, items, placed)
        if _score(plan) < _score(best):                 # a tie keeps the first plan
            best = plan
        method = "OR-Tools CP-SAT, " + ("best schedule proven" if proven else "best found within its time limit")
    elif len(items) <= EXACT_LIMIT:
        for seq in permutations(_priority_order(items)):
            if _in_order(seq):
                plan = _place(v, list(seq), True)
                if _score(plan) < _score(best):
                    best = plan
        method = "every valid order tried"
    return best, method


def schedule(v: Village, *, respect_wars: bool = True) -> list[dict]:
    """The schedule; with respect_wars=False the naive baseline: priority order that ignores the war windows."""
    if respect_wars:
        return best_schedule(v)[0]
    return _place(v, _priority_order(feasibility(v)[0]), False)


def afford(plan: list[dict], resources: dict) -> list[dict]:
    """Walk the plan in start order and spend from what is on hand (no income model). Marks each row affordable or not."""
    left = {r: float(resources.get(r, 0) or 0) for r in RES}
    for row in plan:
        c = row.get("cost")
        if not c:
            row["affordable"] = None
            continue
        if left[c["res"]] >= c["amount"]:
            left[c["res"]] -= c["amount"]
            row["affordable"] = True
        else:
            row["affordable"] = False
            row["short"] = {"res": c["res"], "amount": round(c["amount"] - left[c["res"]])}
    return plan


def metrics(v: Village, plan: list[dict]) -> dict:
    """Plan quality numbers: finish time, builder and Laboratory idle hours, hero-war conflicts, item count and
    upgrades not affordable now."""
    end = max([r["end_h"] for r in plan] + [0.0])
    idle = 0.0
    for b, free in enumerate(v.builders):
        jobs = sorted((r for r in plan if r["worker"] == f"builder {b + 1}"), key=lambda r: r["start_h"])
        t = free
        for r in jobs:
            idle += max(0.0, r["start_h"] - t)
            t = r["end_h"]
        idle += max(0.0, end - t)
    lab_jobs = sorted((r for r in plan if r["worker"] == "lab"), key=lambda r: r["start_h"])
    lab_idle, t = 0.0, v.lab
    for r in lab_jobs:
        lab_idle += max(0.0, r["start_h"] - t)
        t = r["end_h"]
    hero_conflicts = sum(1 for r in plan if r["kind"] == "hero" and _war_clash(r["start_h"], r["hours"], v.wars))
    return {"finish_h": round(end, 2), "idle_builder_hours": round(idle, 2), "lab_idle_hours": round(lab_idle, 2),
            "hero_war_conflicts": hero_conflicts, "items": len(plan),
            "unaffordable_now": sum(1 for r in plan if r.get("affordable") is False)}


def verify(v: Village, plan: list[dict]) -> dict:
    """GUARDIAN's independent re-check of the hard rules on the finished schedule (it does not trust the scheduler)."""
    checks = []

    def check(name: str, ok: bool, detail: str):
        checks.append({"rule": name, "ok": ok, "detail": detail})

    ids = [r["id"] for r in plan]
    want = [i.id for i in feasibility(v)[0]]
    check("every upgrade scheduled once", sorted(ids) == sorted(want),
          "every upgrade that can be scheduled appears exactly once" if sorted(ids) == sorted(want) else f"scheduled {ids}, requested {want}")
    by_id = {i.id: i for i in v.items}
    durations_ok = all(abs(r["end_h"] - r["start_h"] - by_id[r["id"]].hours) < 0.011 for r in plan if r["id"] in by_id)
    check("durations unchanged", durations_ok, "each upgrade keeps the duration the player gave")
    workers = {r["worker"] for r in plan}
    clash = []
    for w in workers:
        rows = sorted((r for r in plan if r["worker"] == w), key=lambda r: r["start_h"])
        free = v.lab if w == "lab" else v.builders[int(w.split()[1]) - 1]
        if rows and rows[0]["start_h"] < free - 1e-9:
            clash.append(f"{w} starts {rows[0]['name']} before it is free")
        clash += [f"{w}: {a['name']} overlaps {b['name']}" for a, b in zip(rows, rows[1:]) if b["start_h"] < a["end_h"] - 1e-9]
    check("one job per builder / Laboratory at a time", not clash, "; ".join(clash) or "no builder or Laboratory is double-booked")
    kinds_ok = all((r["worker"] == "lab") == (r["kind"] == "lab") for r in plan)
    check("research only in the Laboratory", kinds_ok, "Laboratory runs research; builders run buildings and heroes")
    down = [f"{r['name']} is down during {w['label']}" for r in plan if r["kind"] == "hero"
            for w in v.wars if _overlaps(r["start_h"], r["end_h"], w["start_h"], w["end_h"])]
    check("heroes home for every war window", not down, "; ".join(down) or
          (f"no hero upgrade overlaps {len(v.wars)} war window(s)" if v.wars else "no war window given"))
    ends = {r["name"]: r["end_h"] for r in plan}
    early = [f"{r['name']} starts before {n} has finished" for r in plan for n in by_id[r["id"]].requires
             if r["id"] in by_id and ends.get(n, float("inf")) > r["start_h"] + 1e-9]
    check("prerequisites finished first", not early, "; ".join(early) or "every upgrade waits for what it requires")
    ok = all(c["ok"] for c in checks)
    return {"result": "approved" if ok else "rejected", "checks": checks}


SOON_H = 3.0   # "finishing soon": a builder or the Laboratory free within this many hours


def alerts(v: Village) -> list[str]:
    """What the player should know before the plan: idle or soon-free builders and Laboratory (from their timers)."""
    out = []
    idle = [b + 1 for b, f in enumerate(v.builders) if f <= 0]
    soon = [(b + 1, f) for b, f in enumerate(v.builders) if 0 < f <= SOON_H]
    if idle:
        out.append(f"{len(idle)} builder(s) idle now (builder {', '.join(map(str, idle))}).")
    if soon:
        out.append(f"{len(soon)} builder(s) finishing within {SOON_H:g} h: "
                   + ", ".join(f"builder {b} in {f:g} h" for b, f in soon) + ".")
    has_lab = any(i.kind == "lab" for i in v.items)
    if v.lab <= 0:
        out.append("Laboratory is idle now." + ("" if has_lab else " No research is queued: add one to use it."))
    elif v.lab <= SOON_H:
        out.append(f"Laboratory is free in {v.lab:g} h." + ("" if has_lab else " No research is queued for it."))
    heroes = [i for i in v.items if i.kind == "hero"]
    if heroes and v.wars:
        first = min(v.wars, key=lambda w: w["start_h"])
        out.append(f"{len(heroes)} hero upgrade(s) checked against {len(v.wars)} war window(s); the first starts in {first['start_h']:g} h.")
    return out


def plan_village(v: Village) -> dict:
    """The agent: propose (schedule), check (GUARDIAN), compare with the naive plan, report numbers."""
    for it in v.items:
        if it.kind not in KINDS or it.hours <= 0:
            raise ValueError(f"{it.name}: kind must be one of {KINDS} and hours > 0")
        if it.cost and it.cost.get("res") not in RES:
            raise ValueError(f"{it.name}: cost resource must be one of {RES}")
    if not v.builders:
        raise ValueError("at least one builder is needed")
    found, method = best_schedule(v)
    plan = afford(found, v.resources)
    naive = schedule(v, respect_wars=False)
    check = verify(v, plan)
    m, nm = metrics(v, plan), metrics(v, naive)
    moved = [r for r in plan if r["why"]]
    _, infeasible = feasibility(v)
    late = [{"id": r["id"], "name": r["name"], "due_h": r["due_h"], "end_h": r["end_h"]}
            for r in plan if r["due_h"] is not None and r["end_h"] > r["due_h"]]
    notes = alerts(v)
    notes += [f"Cannot be scheduled: {x['name']} ({x['reason']})." for x in infeasible]
    notes += [f"Late: {x['name']} finishes at {x['end_h']:g} h, needed by {x['due_h']:g} h." for x in late]
    messages = [
        *({"from": "economy", "to": "reviewer", "kind": "observation", "text": a} for a in notes),
        {"from": "economy", "to": "reviewer", "kind": "proposal",
         "text": f"{len(plan)} upgrades over {len(v.builders)} builder(s) and the Laboratory, done in {m['finish_h']:g} h; "
                 f"{m['idle_builder_hours']:g} idle builder hours."},
        *({"from": "economy", "to": "reviewer", "kind": "revision", "text": f"{r['name']}: {r['why'][0]}."} for r in moved),
        {"from": "reviewer", "to": "economy", "kind": "approval" if check["result"] == "approved" else "rejection",
         "text": f"Schedule {check['result']}: " + "; ".join(c["detail"] for c in check["checks"] if not c["ok"])
                 if check["result"] != "approved" else "Schedule approved: every hard rule holds."},
    ]
    return {"plan": plan, "infeasible": infeasible, "late": late, "feasible": not infeasible and not late,
            "method": method, "alerts": notes, "verification": check, "metrics": m,
            "baseline": {"name": "naive: priority order, ignores war windows", "metrics": nm,
                         "hero_war_conflicts": nm["hero_war_conflicts"]},
            "messages": messages,
            "note": "Durations, costs and timers are the player's or the official API's; no income model, so costs are "
                    "checked against resources on hand only."}
