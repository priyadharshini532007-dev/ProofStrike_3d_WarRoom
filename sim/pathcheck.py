"""
sim/pathcheck.py - deterministic A* route for the lead hero vs defence range circles (M6: REQ-CRIT-002/003).
LABEL EVERYWHERE: "approximate path check - Proofstrike's own model, not the game's troop AI".

In:   fact view (B- facts with detection tile/size), Rules Pack (ranges, R-050 path model), start tile, target fact id.
Out:  trace(...) -> Trace(path [(x, y)...], cost, exposure {defence_id: tiles}, exposure_tiles, approximate=True).
Used by: agents/critic.py, eval/ablation.py.

Model (R-050): 8-way moves (diagonal cost sqrt 2), building footprints are blocked, wall tiles can be crossed at
wall_break_cost, goal = any free tile touching the target's footprint. Ties are broken by (f, g, x, y) so the same
input always gives the same trace.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field

from core.templates import buildings, defence_ring
from vision import grid as G

LABEL = "approximate path check - Proofstrike's own model, not the game's troop AI"
MOVES = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]


@dataclass
class Trace:
    """A traced path: tiles, cost and how many tiles of each defence's range it crosses."""
    path: list[tuple[int, int]]
    cost: float
    exposure: dict[str, int] = field(default_factory=dict)
    exposure_tiles: int = 0
    approximate: bool = True
    label: str = LABEL


def occupancy(facts: dict) -> tuple[set, set, dict]:
    """Blocked tiles, wall tiles and which building owns each tile."""
    blocked, walls, owner = set(), set(), {}
    for f in buildings(facts):
        d = f["detection"]
        x, y = d["tile"]
        for dx in range(d["size"]):
            for dy in range(d["size"]):
                t = (x + dx, y + dy)
                owner[t] = f["id"]
                (walls if d["cls"] == "wall" else blocked).add(t)
    return blocked, walls, owner


def goal_tiles(f: dict, blocked: set) -> set:
    """The free tiles next to a building, where troops can reach it."""
    d = f["detection"]
    x, y = d["tile"]
    n = d["size"]
    out = set()
    for gx in range(x - 1, x + n + 1):
        for gy in range(y - 1, y + n + 1):
            if 0 <= gx < G.TILES and 0 <= gy < G.TILES and (gx, gy) not in blocked:
                out.add((gx, gy))
    return out


def astar(start, goals: set, blocked: set, walls: set, wall_cost: float, diagonal=True):
    """A* from a start tile to the nearest goal; walls cost extra instead of blocking when breakable."""
    if not goals:
        return None, math.inf
    gx = sorted(goals)

    def h(t):
        return min(max(abs(t[0] - g[0]), abs(t[1] - g[1])) + (math.sqrt(2) - 1) * min(abs(t[0] - g[0]), abs(t[1] - g[1]))
                   for g in gx)

    start = tuple(start)
    openq = [(h(start), 0.0, start)]
    came, best = {}, {start: 0.0}
    moves = MOVES if diagonal else MOVES[:4]
    while openq:
        f, g, cur = heapq.heappop(openq)
        if cur in goals:
            path = [cur]
            while cur in came:
                cur = came[cur]
                path.append(cur)
            return path[::-1], round(g, 4)
        if g > best.get(cur, math.inf):
            continue
        for dx, dy in moves:
            nx, ny = cur[0] + dx, cur[1] + dy
            nt = (nx, ny)
            if not (0 <= nx < G.TILES and 0 <= ny < G.TILES) or nt in blocked:
                continue
            if dx and dy and ((cur[0] + dx, cur[1]) in blocked or (cur[0], cur[1] + dy) in blocked):
                continue                                     # no corner cutting through buildings
            step = math.sqrt(2) if dx and dy else 1.0
            if nt in walls:
                step += wall_cost
            ng = g + step
            if ng < best.get(nt, math.inf) - 1e-9:
                best[nt] = ng
                came[nt] = cur
                heapq.heappush(openq, (ng + h(nt), ng, nt))
    return None, math.inf


def exposure_of(path, facts: dict, rules) -> dict[str, int]:
    """How many path tiles lie inside each accepted defence's range."""
    out = {}
    for f in buildings(facts):
        if f["status"] not in ("accepted", "confirmed", "confirm"):
            continue
        c, r, mn, _, _ = defence_ring(f, rules)
        if r is None:
            continue
        n = sum(1 for t in path if G.in_range(t, c, r, mn))
        if n:
            out[f["id"]] = n
    return dict(sorted(out.items()))


def trace(facts: dict, rules, start, target_id: str) -> Trace:
    """Trace the lead troop's path to a target building and its exposure to defences."""
    model, _, _ = rules.lookup("path_model", "lead_hero")
    model = model or {"walls_block": True, "diagonal": True, "wall_break_cost": 6}
    blocked, walls, _ = occupancy(facts)
    target = facts[target_id]
    if not (target.get("detection") or {}).get("tile"):
        return Trace([], math.inf)        # the target has no tile on the grid (typed or account fact): nothing to trace
    path, cost = astar(start, goal_tiles(target, blocked), blocked, walls, float(model["wall_break_cost"]),
                       model.get("diagonal", True))
    if path is None:
        return Trace([], math.inf)
    exp = exposure_of(path, facts, rules)
    rings = [defence_ring(facts[d], rules) for d in exp]
    tiles = sum(1 for t in path if any(G.in_range(t, c, r, mn) for c, r, mn, _, _ in rings))
    return Trace(path, cost, exp, tiles)
