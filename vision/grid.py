"""
vision/grid.py - screenshot boxes -> 44x44 tiles, grid fit score, two-tap fallback, range circles (REQ-SCOUT-002/005/009).

In:   detections in pixels [{cls, conf, box_px: (x0, y0, x1, y1)}] from vision/detect.py, the Rules Pack for footprints
      and ranges, or two player taps (top corner and right corner of the grid) for the fallback.
Out:  GridFit(origin, u, v, score, method) with px_to_tile / tile_to_px; place(det, fit, size) -> top-left tile;
      range_rings(facts, rules) -> grid.ranges_ready rings; tiles_in_range(...) for the Critic.
Used by: agents/scout.py, sim/pathcheck.py, core/templates.py (entry_exposure, path_crosses).

Model of the screen: the village grid is an isometric diamond. Tile (x, y) corner -> pixel = origin + x*u + y*v, with
u = (a, r*a) going down-right and v = (-a, r*a) going down-left (tile y grows towards the bottom-left edge).
A building of n tiles has a diamond footprint 2*n*a pixels wide; its box bottom is the diamond's bottom corner.

Auto fit (RANSAC over footprints): each box gives a scale guess a = width / (2n). We pick the guess most other boxes
agree with (within 12%), then choose the origin that puts footprint corners closest to whole tiles. score =
inlier share x snap quality (0..1). Below FIT_MIN the Scout asks the player for two taps.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Optional

import numpy as np

TILES = 44
ISO_RATIO = 0.75          # vertical/horizontal half-diagonal ratio of the game's isometric tiles (fit refines it)
FIT_MIN = 0.6


@dataclass(frozen=True)
class GridFit:
    origin: tuple[float, float]
    u: tuple[float, float]
    v: tuple[float, float]
    score: float
    method: str            # auto_ransac | two_tap

    def tile_to_px(self, x: float, y: float) -> tuple[float, float]:
        return (self.origin[0] + x * self.u[0] + y * self.v[0], self.origin[1] + x * self.u[1] + y * self.v[1])

    def px_to_tile(self, px: float, py: float) -> tuple[float, float]:
        m = np.array([[self.u[0], self.v[0]], [self.u[1], self.v[1]]])
        x, y = np.linalg.solve(m, np.array([px - self.origin[0], py - self.origin[1]]))
        return float(x), float(y)


def footprint_anchor(box, n: int, fit_u, fit_v) -> tuple[float, float]:
    """Pixel of the footprint's TOP corner: box bottom-centre minus the diamond height."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    diamond_h = n * (fit_u[1] + fit_v[1])
    return cx, y1 - diamond_h


def place(box, n: int, fit: GridFit) -> tuple[int, int]:
    ax, ay = footprint_anchor(box, n, fit.u, fit.v)
    x, y = fit.px_to_tile(ax, ay)
    return (int(min(max(round(x), 0), TILES - n)), int(min(max(round(y), 0), TILES - n)))


def two_tap(top_corner: tuple[float, float], right_corner: tuple[float, float]) -> GridFit:
    """Fallback: the player taps the grid's top corner and right corner. Symmetry gives v."""
    ux = (right_corner[0] - top_corner[0]) / TILES
    uy = (right_corner[1] - top_corner[1]) / TILES
    if ux <= 0 or uy <= 0:
        raise ValueError("taps must be the top corner, then the right corner")
    return GridFit(origin=top_corner, u=(ux, uy), v=(-ux, uy), score=1.0, method="two_tap")


def auto_fit(dets: list[dict], sizes: dict[str, int], ratio: float = ISO_RATIO) -> Optional[GridFit]:
    usable = [d for d in dets if sizes.get(d["cls"]) and d.get("box_px")]
    if len(usable) < 3:
        return None
    guesses = np.array([(d["box_px"][2] - d["box_px"][0]) / (2 * sizes[d["cls"]]) for d in usable])
    best_a, best_in = None, None
    for a in guesses:                                      # exhaustive "RANSAC": every box proposes a scale
        inl = np.abs(guesses - a) <= 0.12 * a
        if best_in is None or inl.sum() > best_in.sum() or (inl.sum() == best_in.sum() and a < best_a):
            best_a, best_in = float(np.median(guesses[inl])), inl
    a = best_a
    u, v = (a, ratio * a), (-a, ratio * a)
    anchors = np.array([footprint_anchor(d["box_px"], sizes[d["cls"]], u, v)
                        for d, ok in zip(usable, best_in) if ok])
    m = np.array([[u[0], v[0]], [u[1], v[1]]])
    minv = np.linalg.inv(m)
    # Origin: try sub-tile offsets so anchors land on whole tiles; pick the best by snap error.
    best = None
    ref = anchors[0]
    for fx in np.linspace(0, 1, 10, endpoint=False):
        for fy in np.linspace(0, 1, 10, endpoint=False):
            # origin such that anchor 0 is at tile (fx, fy) + integer
            o = ref - m @ np.array([fx, fy])
            t = (minv @ (anchors - o).T).T
            err = np.abs(t - np.round(t)).mean()
            if best is None or err < best[0]:
                best = (err, o)
    err, o = best
    # Shift by whole tiles so the occupied area sits inside 0..43 and is centred.
    t = (minv @ (anchors - o).T).T
    lo, hi = t.min(axis=0), t.max(axis=0) + max(sizes.values())
    shift = np.round((TILES - (hi - lo)) / 2 - lo)
    o = o - m @ shift
    snap = max(0.0, 1.0 - 2 * err)                         # err 0 -> 1.0, err 0.5 (worst) -> 0
    score = float(round(best_in.mean() * snap, 4))
    return GridFit(origin=(float(o[0]), float(o[1])), u=u, v=v, score=score, method="auto_ransac")


# ---------------------------------------------------------------- range circles

def centre(tile: Iterable[int], size: int) -> tuple[float, float]:
    x, y = tile
    return x + size / 2, y + size / 2


def range_rings(facts: list[dict], rules) -> list[dict]:
    """One ring per defence fact whose class has a known range in the Rules Pack."""
    rings = []
    for f in facts:
        r, rid, status = rules.range_of(f["cls"])
        if r is None or status == "unknown":
            continue
        ring = {"fact_id": f["fact_id"], "radius_tiles": float(r), "rule_id": rid}
        mn, _, _ = rules.min_range_of(f["cls"])
        if mn:
            ring["min_radius_tiles"] = float(mn)
        rings.append(ring)
    return rings


def in_range(tile_xy, defence_centre, radius, min_radius=0.0) -> bool:
    """Tile centre within [min_radius, radius] of the defence centre (Euclidean tiles)."""
    d = math.dist((tile_xy[0] + 0.5, tile_xy[1] + 0.5), defence_centre)
    return min_radius <= d <= radius


def tiles_in_range(defence_centre, radius, min_radius=0.0) -> set[tuple[int, int]]:
    cx, cy = defence_centre
    out = set()
    for x in range(max(0, int(cx - radius) - 1), min(TILES, int(cx + radius) + 2)):
        for y in range(max(0, int(cy - radius) - 1), min(TILES, int(cy + radius) + 2)):
            if in_range((x, y), defence_centre, radius, min_radius):
                out.add((x, y))
    return out
