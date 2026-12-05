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
         ("archer_tower", (25, 8)), ("cannon", (33, 30)), ("cannon", (6, 24)), ("air_defense", (14, 20)),
         ("inferno_tower", (27, 22)), ("archer_tower", (12, 34)), ("cannon", (22, 36)), ("air_defense", (36, 20)),
         ("archer_tower", (19, 6)), ("inferno_tower", (31, 37))]
IDEAL = {cls: (1.0, 0.0) for cls in SIZES}          # synthetic boxes span the whole footprint and touch its bottom


def test_tile_mapping_roundtrip():
    for x, y in [(0, 0), (43, 0), (0, 43), (21.5, 21.5)]:
        px = TRUE.tile_to_px(x, y)
        assert TRUE.px_to_tile(*px) == pytest.approx((x, y))


def test_place_with_known_fit():
    for d in synth(TRUE, ITEMS):
        assert G.place(d["box_px"], SIZES[d["cls"]], TRUE) == d["true"]


def test_fit_and_fallback():
    dets = synth(TRUE, ITEMS)
    fit = G.auto_fit(dets, SIZES, calib=IDEAL)
    assert fit.method == "auto_lattice" and fit.score >= G.FIT_MIN
    assert fit.u[0] == pytest.approx(16.0, rel=0.02)
    # relative positions are recovered exactly (absolute offset is unknowable from buildings alone)
    placed = [G.place(d["box_px"], SIZES[d["cls"]], fit, d["cls"]) for d in dets]
    dx = placed[0][0] - 20
    dy = placed[0][1] - 20
    assert all((p[0] - dx, p[1] - dy) == d["true"] for p, d in zip(placed, dets))
    # too few boxes -> no auto fit -> two-tap fallback
    assert G.auto_fit(dets[:G.MIN_BOXES - 1], SIZES, calib=IDEAL) is None
    assert G.auto_fit(dets, SIZES, calib={}) is None          # nothing known about these sprites: ask for taps
    tap = G.two_tap(TRUE.tile_to_px(0, 0), TRUE.tile_to_px(44, 0))
    assert tap.method == "two_tap" and tap.u == pytest.approx(TRUE.u)
    assert [G.place(d["box_px"], SIZES[d["cls"]], tap) for d in dets] == [d["true"] for d in dets]
    with pytest.raises(ValueError):
        G.two_tap((100, 100), (50, 50))


def test_noisy_boxes_lower_score():
    dets = synth(TRUE, ITEMS)
    clean = G.auto_fit(dets, SIZES, calib=IDEAL).score
    for i, d in enumerate(dets):
        x0, y0, x1, y1 = d["box_px"]
        shift = (i % 5 - 2) * 3.0                                      # jittered boxes
        d["box_px"] = (x0 + shift, y0, x1 + shift, y1 + shift)
    assert G.auto_fit(dets, SIZES, calib=IDEAL).score < clean


def test_sprites_narrower_than_their_footprint_and_lifted_above_it():
    calib = {"town_hall": (0.69, -0.32), "cannon": (0.73, 0.0), "air_defense": (0.56, -0.67),
             "inferno_tower": (0.67, 0.19), "archer_tower": (0.6, -0.5)}
    dets = synth(TRUE, ITEMS)
    for d in dets:
        x0, y0, x1, y1 = d["box_px"]
        share, lift = calib[d["cls"]]
        half, foot = (x1 - x0) / 2, y1 + lift * TRUE.u[1]
        d["box_px"] = ((x0 + x1) / 2 - half * share, y0, (x0 + x1) / 2 + half * share, foot)
    fit = G.auto_fit(dets, SIZES, calib=calib)
    assert fit.score > 0.99 and fit.u[0] == pytest.approx(16.0, rel=0.002)
    placed = [G.place(d["box_px"], SIZES[d["cls"]], fit, d["cls"]) for d in dets]
    offsets = {(p[0] - d["true"][0], p[1] - d["true"][1]) for p, d in zip(placed, dets)}
    assert len(offsets) == 1


def test_a_base_wider_than_the_grid_is_not_accepted():
    dets = synth(TRUE, ITEMS)
    x0, y0, x1, y1 = dets[0]["box_px"]
    dets[0]["box_px"] = (x0 + 16 * 80, y0, x1 + 16 * 80, y1)           # a false positive far outside the village
    assert G.auto_fit(dets, SIZES, calib=IDEAL).score == 0.0


def test_calibration_file_covers_every_detector_class():
    calib = G.calibration()
    assert len(calib) == 13 and all(0.3 < width < 1.0 and -2.0 < lift < 1.0 for width, lift in calib.values())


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
