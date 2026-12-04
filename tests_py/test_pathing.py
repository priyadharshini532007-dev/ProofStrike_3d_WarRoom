"""tests_py/test_pathing.py - REQ-CRIT-002/003: A* vs range circles, approximate label, determinism."""
from rules import load_rules
from sim import pathcheck as P
from tests_py.fixtures import base_facts, fact_by

R = load_rules.load()


def test_trace_reaches_target_avoids_buildings_and_reports_exposure():
    f = base_facts()
    th = fact_by(f, "town_hall")
    tr = P.trace(f, R, (0, 22), th["id"])
    blocked, _, _ = P.occupancy(f)
    assert tr.path and tr.path[0] == (0, 22) and not (set(tr.path) & blocked)
    assert tr.path[-1] in P.goal_tiles(th, blocked)
    assert tr.approximate and "approximate" in tr.label
    assert tr.exposure and tr.exposure_tiles > 0


def test_deterministic():
    f = base_facts()
    th = fact_by(f, "town_hall")
    a = [P.trace(f, R, (0, 22), th["id"]) for _ in range(3)]
    assert all(x.path == a[0].path and x.exposure == a[0].exposure for x in a)


def test_walls_cost_more():
    blocked, walls = set(), {(5, y) for y in range(44)}
    path, cost = P.astar((0, 0), {(10, 0)}, blocked, walls, 6.0)
    assert cost >= 10 + 6


def test_target_without_a_tile_gives_no_path_instead_of_crashing():
    """Regression (live run R-20261204-0011): a claim targeting a fact with no grid tile crashed the critic."""
    f = base_facts()
    f["T-typed"] = {"id": "T-typed", "status": "accepted", "detection": None}
    f["B-notile"] = {"id": "B-notile", "status": "accepted", "detection": {"tile": None, "size": 3, "cls": "cannon"}}
    for t in ("T-typed", "B-notile"):
        tr = P.trace(f, R, (0, 22), t)
        assert tr.path == [] and tr.cost == float("inf")
