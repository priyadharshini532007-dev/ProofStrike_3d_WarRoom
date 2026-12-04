"""tests_py/test_grid.py - REQ-SCOUT-002/005/009: tile mapping, auto fit + two-tap fallback, range circles."""
import math

import pytest

from rules import load_rules
from vision import grid as G

SIZES = {"town_hall": 4, "cannon": 3, "air_defense": 3, "inferno_tower": 2, "archer_tower": 3}


def synth(fit: G.GridFit, items, height=20.0):
    """Make pixel boxes for buildings at known tiles, as a detector would see them (box includes height)."""
    dets = []
    for cls, (x, y) in items:
        n = SIZES[cls]
        top = fit.tile_to_px(x, y)
        right = fit.tile_to_px(x + n, y)
        left = fit.tile_to_px(x, y + n)
        bottom = fit.tile_to_px(x + n, y + n)
        dets.append({"cls": cls, "conf": 0.9, "true": (x, y),
                     "box_px": (left[0], top[1] - height, right[0], bottom[1])})
    return dets


TRUE = G.GridFit(origin=(800.0, 120.0), u=(16.0, 12.0), v=(-16.0, 12.0), score=1, method="two_tap")
ITEMS = [("town_hall", (20, 20)), ("cannon", (10, 12)), ("air_defense", (30, 14)), ("inferno_tower", (18, 30)),
         ("archer_tower", (25, 8)), ("cannon", (33, 30))]


def test_tile_mapping_roundtrip():
    for x, y in [(0, 0), (43, 0), (0, 43), (21.5, 21.5)]:
        px = TRUE.tile_to_px(x, y)
        assert TRUE.px_to_tile(*px) == pytest.approx((x, y))


def test_place_with_known_fit():
    for d in synth(TRUE, ITEMS):
        assert G.place(d["box_px"], SIZES[d["cls"]], TRUE) == d["true"]


def test_fit_and_fallback():
    dets = synth(TRUE, ITEMS)
    fit = G.auto_fit(dets, SIZES)
    assert fit.method == "auto_ransac" and fit.score >= G.FIT_MIN
    assert fit.u[0] == pytest.approx(16.0, rel=0.02)
    # relative positions are recovered exactly (absolute offset is unknowable from buildings alone)
    placed = [G.place(d["box_px"], SIZES[d["cls"]], fit) for d in dets]
    dx = placed[0][0] - 20
    dy = placed[0][1] - 20
    assert all((p[0] - dx, p[1] - dy) == d["true"] for p, d in zip(placed, dets))
    # too few boxes -> no auto fit -> two-tap fallback
    assert G.auto_fit(dets[:2], SIZES) is None
    tap = G.two_tap(TRUE.tile_to_px(0, 0), TRUE.tile_to_px(44, 0))
    assert tap.method == "two_tap" and tap.u == pytest.approx(TRUE.u)
    assert [G.place(d["box_px"], SIZES[d["cls"]], tap) for d in dets] == [d["true"] for d in dets]
    with pytest.raises(ValueError):
        G.two_tap((100, 100), (50, 50))


def test_noisy_boxes_lower_score():
    dets = synth(TRUE, ITEMS)
    for d in dets[:3]:
        x0, y0, x1, y1 = d["box_px"]
        d["box_px"] = (x0, y0, x1 + 40, y1)            # badly sized boxes
    fit = G.auto_fit(dets, SIZES)
    assert fit.score < 1.0


def test_ranges():
    rules = load_rules.load()
    facts = [{"fact_id": "B-001", "cls": "cannon"}, {"fact_id": "B-002", "cls": "generic_defense"},
             {"fact_id": "B-003", "cls": "generic_building"}]
    rings = G.range_rings(facts, rules)
    assert rings[0] == {"fact_id": "B-001", "radius_tiles": 9.0, "rule_id": "R-010"}
    assert rings[1]["min_radius_tiles"] == 4.0 and len(rings) == 2
    c = G.centre((10, 10), 3)
    tiles = G.tiles_in_range(c, 9)
    assert (11, 11) in tiles and (30, 30) not in tiles
    assert all(math.dist((x + .5, y + .5), c) <= 9 for x, y in tiles)
    blind = G.tiles_in_range(c, 11, 4)
    assert (11, 11) not in blind
