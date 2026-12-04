"""
agents/economy.py - the Upgrade & Economy agent (REQ-X2-002, REQ-X2-003) and SENTINEL's check of its schedule.

In:   the player's village state, all player-confirmed or from the official API:
      builders (hours until each is free), the Laboratory (hours until free), resources on hand, war windows when the
      heroes must be home (typed, or the current war's battle day from the official API), and the upgrades the player
      wants (name, kind building / hero / lab, duration in hours as shown in the game, priority, optional cost).
Out:  a schedule (who does what, when), the hard checks SENTINEL re-ran on it, what a naive "priority order, ignore
      war" plan would have done instead, and the plan's numbers (idle builder hours, finish time, shortfalls).

Hard rules (never broken; an item is moved, not dropped):
  1. one upgrade per builder at a time; one Laboratory research at a time
  2. nothing starts before its builder / the Laboratory is free
  3. a hero is never under upgrade during a war window (it is moved to start after the window)
Soft rules (relaxed in this fixed order when they conflict, and each relaxation is explained):
  a. higher priority first   b. shorter first within a priority   c. earliest possible start
Costs: checked against the resources on hand only. There is no income model, so a shortfall is reported, not guessed.
Durations, costs and levels come from the player or the official API, never from the model: nothing is invented.
Scheduling is a deterministic greedy list scheduler with gap filling (no solver dependency); the naive baseline shows
what it avoids.
"""
from __future__ import annotations

from dataclasses import dataclass, field

KINDS = ("building", "hero", "lab")
RES = ("gold", "elixir", "dark")


@dataclass
class Item:
    id: str
    name: str
    kind: str
    hours: float
    priority: int = 3
    cost: dict | None = None          # {"res": "gold" | "elixir" | "dark", "amount": n}


@dataclass
class Village:
    builders: list[float]             # hours until each builder is free (0 = free now)
    lab: float = 0.0                  # hours until the Laboratory is free
    resources: dict = field(default_factory=dict)
    wars: list[dict] = field(default_factory=list)   # [{"label", "start_h", "end_h"}] heroes must be home
    items: list[Item] = field(default_factory=list)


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


def schedule(v: Village, *, respect_wars: bool = True) -> list[dict]:
    """Greedy list scheduling with gap filling. Each item, in priority order, goes to the builder (or the Laboratory)
    where it can start earliest, in any gap, without breaking a hard rule; a hero that would be down during a war
    window is moved to the first moment after it."""
    pools = {f"builder {b + 1}": (free, []) for b, free in enumerate(v.builders)}
    pools["lab"] = (v.lab, [])
    out = []
    for it in order(v.items):
        names = ["lab"] if it.kind == "lab" else [n for n in pools if n != "lab"]
        wars = v.wars if respect_wars and it.kind == "hero" else []
        start, worker = min((_earliest(pools[n][0], pools[n][1], it.hours, wars), n) for n in names)
        why = []
        if wars:
            plain = min(_earliest(pools[n][0], pools[n][1], it.hours, []) for n in names)
            if start > plain:
                clash = _war_clash(plain, it.hours, v.wars)
                why.append(f"moved from {plain:g} h to {start:g} h so the hero is home for {clash['label']}")
        pools[worker][1].append((start, start + it.hours))
        out.append({"id": it.id, "name": it.name, "kind": it.kind, "worker": worker, "start_h": round(start, 2),
                    "end_h": round(start + it.hours, 2), "hours": it.hours, "priority": it.priority,
                    "cost": it.cost, "why": why})
    return sorted(out, key=lambda r: (r["start_h"], r["worker"]))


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
    """SENTINEL's independent re-check of the hard rules on the finished schedule (it does not trust the scheduler)."""
    checks = []

    def check(name: str, ok: bool, detail: str):
        checks.append({"rule": name, "ok": ok, "detail": detail})

    ids = [r["id"] for r in plan]
    want = [i.id for i in v.items]
    check("every upgrade scheduled once", sorted(ids) == sorted(want),
          "all requested upgrades appear exactly once" if sorted(ids) == sorted(want) else f"scheduled {ids}, requested {want}")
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
    """The agent: propose (schedule), check (SENTINEL), compare with the naive plan, report numbers."""
    for it in v.items:
        if it.kind not in KINDS or it.hours <= 0:
            raise ValueError(f"{it.name}: kind must be one of {KINDS} and hours > 0")
        if it.cost and it.cost.get("res") not in RES:
            raise ValueError(f"{it.name}: cost resource must be one of {RES}")
    if not v.builders:
        raise ValueError("at least one builder is needed")
    plan = afford(schedule(v), v.resources)
    naive = schedule(v, respect_wars=False)
    check = verify(v, plan)
    m, nm = metrics(v, plan), metrics(v, naive)
    moved = [r for r in plan if r["why"]]
    notes = alerts(v)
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
    return {"plan": plan, "alerts": notes, "verification": check, "metrics": m,
            "baseline": {"name": "naive: priority order, ignores war windows", "metrics": nm,
                         "hero_war_conflicts": nm["hero_war_conflicts"]},
            "messages": messages,
            "note": "Durations, costs and timers are the player's or the official API's; no income model, so costs are "
                    "checked against resources on hand only."}
