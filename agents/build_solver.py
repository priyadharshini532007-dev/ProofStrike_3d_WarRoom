"""
agents/build_solver.py - the Build Mode schedule stated as a constraint problem and solved with OR-Tools CP-SAT.

In:   workers {"builder 1": free hour, ..., "lab": free hour}, the schedulable upgrades (agents/economy.Item) and the
      war windows.
Out:  solve() -> ({item id: (worker, start hour)}, proven) or None when OR-Tools is not installed or found nothing in
      its limit. `proven` says every objective below was solved to proven optimality.
Rules: one job per worker, nothing before the worker is free, research only in the Laboratory, no hero under upgrade
      during a war window, prerequisites first. Objectives, each fixed before the next is solved: fewest missed
      deadlines; earliest total finish of priority 5, then 4 ... 1; earliest last finish.
Deterministic: one search thread, a fixed seed and a deterministic time limit, so the same input gives the same plan.
Used by: agents/economy.py (which re-checks the result and keeps its own deterministic search as the fallback).
"""
from __future__ import annotations

import math

SCALE = 100              # the model counts in hundredths of an hour
STAGE_LIMIT = 0.5        # CP-SAT deterministic time per objective
WALL_LIMIT_S = 5.0       # safety net per objective on a slow machine


def _up(hours: float) -> int:
    return math.ceil(hours * SCALE - 1e-6)


def _down(hours: float) -> int:
    return math.floor(hours * SCALE + 1e-6)


def solve(workers: dict[str, float], items: list, wars: list[dict]) -> tuple[dict, bool] | None:
    """Solve the Build Mode schedule with CP-SAT, one objective after another; None when OR-Tools is missing or
    finds no schedule in its time limit."""
    try:
        from ortools.sat.python import cp_model
    except ImportError:
        return None
    model = cp_model.CpModel()
    horizon = max([_up(f) for f in workers.values()] + [_up(w["end_h"]) for w in wars] + [0]) + sum(_up(i.hours) for i in items)
    start, end, on, lanes = {}, {}, {}, {name: [] for name in workers}
    for it in items:
        length = _up(it.hours)
        s = model.new_int_var(0, horizon, f"start_{it.id}")
        start[it.id], end[it.name] = s, s + length
        names = ["lab"] if it.kind == "lab" else [n for n in workers if n != "lab"]
        for n in names:
            chosen = model.new_bool_var(f"{it.id}_on_{n}")
            on[it.id, n] = chosen
            lanes[n].append(model.new_optional_fixed_size_interval_var(s, length, chosen, f"job_{it.id}_{n}"))
            model.add(s >= _up(workers[n])).only_enforce_if(chosen)
        model.add_exactly_one(on[it.id, n] for n in names)
        for k, war in enumerate(wars if it.kind == "hero" else []):
            before = model.new_bool_var(f"{it.id}_before_war_{k}")
            model.add(s + length <= _down(war["start_h"])).only_enforce_if(before)
            model.add(s >= _up(war["end_h"])).only_enforce_if(before.negated())
    for lane in lanes.values():
        model.add_no_overlap(lane)
    for it in items:
        for needed in it.requires:
            model.add(start[it.id] >= end[needed])

    return _stages(cp_model, model, _objectives(model, items, end, horizon), items, start, on)


def _objectives(model, items: list, end: dict, horizon: int) -> list:
    """Fewest missed deadlines; then the total finish of priority 5, 4 ... 1; then the last finish."""
    objectives = []
    late = []
    for it in items:
        if it.due_h is not None:
            missed = model.new_bool_var(f"late_{it.id}")
            model.add(end[it.name] <= _down(it.due_h)).only_enforce_if(missed.negated())
            late.append(missed)
    if late:
        objectives.append(sum(late))
    for priority in (5, 4, 3, 2, 1):
        tier = [end[i.name] for i in items if i.priority == priority]
        if tier:
            objectives.append(sum(tier))
    last = model.new_int_var(0, horizon, "last_finish")
    for it in items:
        model.add(last >= end[it.name])
    objectives.append(last)
    return objectives


def _stages(cp_model, model, objectives: list, items: list, start: dict, on: dict) -> tuple[dict, bool] | None:
    """Solve each objective in turn, fixing its optimum before the next; hints carry the last plan forward."""
    best: dict | None = None
    proven = True
    for objective in objectives:
        model.minimize(objective)
        solver = cp_model.CpSolver()
        solver.parameters.num_workers = 1
        solver.parameters.random_seed = 44
        solver.parameters.max_deterministic_time = STAGE_LIMIT
        solver.parameters.max_time_in_seconds = WALL_LIMIT_S
        status = solver.solve(model)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            proven = False
            break
        proven = proven and status == cp_model.OPTIMAL
        best = {i.id: (next(n for (j, n), x in on.items() if j == i.id and solver.value(x)), solver.value(start[i.id]) / SCALE)
                for i in items}
        model.add(objective <= round(solver.objective_value))
        model.clear_hints()
        for s in start.values():
            model.add_hint(s, solver.value(s))
        for x in on.values():
            model.add_hint(x, solver.value(x))
    return None if best is None else (best, proven)
