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

Auto fit (tile lattice): a detector box is centred on its footprint, so the horizontal distance between any two box
centres is a whole number of tile half-widths a; box bottoms likewise sit on the lattice once each class's sprite
"lift" above its footprint is removed. We search a around the scale the box widths suggest and keep the one where
both agree best. score = how tightly the positions fall on that lattice (0..1). Below FIT_MIN, or with fewer than
MIN_BOXES boxes, the Scout asks the player for two taps. Per-class widths and lifts are measured from the training
labels by tools/calibrate_grid.py (vision/grid_calibration.json), never typed in. The grid's absolute position cannot
be read from buildings alone, so the auto fit centres the occupied area; the player's two taps fix it exactly.
"""
from __future__ import annotations

import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

TILES = 44
ISO_RATIO = 0.75          # vertical/horizontal half-diagonal ratio of the game's isometric tiles (fit refines it)
FIT_MIN = 0.6
MIN_BOXES = 12            # fewer than this and random positions pass FIT_MIN over 1 % of the time (eval/results/grid_fit.json)
SEARCH = 0.10             # tile scales tried, either side of the one the box widths suggest
STEPS = 1601
DEFAULT_WIDTH = 0.67      # box width / footprint width for a class the calibration does not know
CALIBRATION = Path(__file__).with_name("grid_calibration.json")


@lru_cache(maxsize=1)
def calibration() -> dict[str, tuple[float, float]]:
    """class -> (box width as a share of the footprint width, lift of the box bottom above it in tile half-heights)."""
    data = json.loads(CALIBRATION.read_text(encoding="utf-8"))
    return {cls: (c["width"], c["lift"]) for cls, c in data["classes"].items()}


@dataclass(frozen=True)
class GridFit:
    """A fitted grid: origin and tile axes in pixels, the fit score and method, and per-class lifts."""
    origin: tuple[float, float]
    u: tuple[float, float]
    v: tuple[float, float]
    score: float
    method: str            # auto_lattice | two_tap
    lifts: tuple[tuple[str, float], ...] = ()     # auto fit only: per class, see calibration()

    def tile_to_px(self, x: float, y: float) -> tuple[float, float]:
        """Pixel position of a tile coordinate."""
        return (self.origin[0] + x * self.u[0] + y * self.v[0], self.origin[1] + x * self.u[1] + y * self.v[1])

    def px_to_tile(self, px: float, py: float) -> tuple[float, float]:
        """Tile coordinate of a pixel position."""
        m = np.array([[self.u[0], self.v[0]], [self.u[1], self.v[1]]])
        x, y = np.linalg.solve(m, np.array([px - self.origin[0], py - self.origin[1]]))
        return float(x), float(y)


def footprint_anchor(box, n: int, fit_u, fit_v, lift: float = 0.0) -> tuple[float, float]:
    """Pixel of the footprint's TOP corner: box bottom-centre, minus the sprite's lift and the diamond height."""
    x0, y0, x1, y1 = box
    return (x0 + x1) / 2, y1 - lift * fit_u[1] - n * (fit_u[1] + fit_v[1])


def place(box, n: int, fit: GridFit, cls: str | None = None) -> tuple[int, int]:
    """The tile of a building from its box, snapped to the lattice for automatic fits."""
    ax, ay = footprint_anchor(box, n, fit.u, fit.v, dict(fit.lifts).get(cls, 0.0))
    x, y = fit.px_to_tile(ax, ay)
    if fit.method == "auto_lattice":
        x, y = _snap(x, y)
    return (int(min(max(round(x), 0), TILES - n)), int(min(max(round(y), 0), TILES - n)))


def _snap(x: float, y: float) -> tuple[int, int]:
    """Nearest whole tile, trusting the horizontal position (x - y), which boxes give far better than the vertical."""
    d = round(x - y)
    s = d + 2 * round((x + y - d) / 2)
    return (s + d) // 2, (s - d) // 2


def two_tap(top_corner: tuple[float, float], right_corner: tuple[float, float]) -> GridFit:
    """Fallback: the player taps the grid's top corner and right corner. Symmetry gives v."""
    ux = (right_corner[0] - top_corner[0]) / TILES
    uy = (right_corner[1] - top_corner[1]) / TILES
    if ux <= 0 or uy <= 0:
        raise ValueError("taps must be the top corner, then the right corner")
    return GridFit(origin=top_corner, u=(ux, uy), v=(-ux, uy), score=1.0, method="two_tap")


def auto_fit(dets: list[dict], sizes: dict[str, int], ratio: float = ISO_RATIO, calib: dict | None = None) -> GridFit | None:
    """Find the 44 x 44 grid from the detection boxes alone (phase coherence of box centres); None below MIN_BOXES."""
    usable = [d for d in dets if sizes.get(d["cls"]) and d.get("box_px")]
    if len(usable) < MIN_BOXES:
        return None
    calib = calibration() if calib is None else calib
    box = np.array([d["box_px"] for d in usable], dtype=float)
    n = np.array([sizes[d["cls"]] for d in usable])
    width = np.array([calib.get(d["cls"], (DEFAULT_WIDTH, 0.0))[0] for d in usable])
    known = np.array([d["cls"] in calib for d in usable])
    lift = np.array([calib.get(d["cls"], (DEFAULT_WIDTH, 0.0))[1] for d in usable])
    cx, bottom = (box[:, 0] + box[:, 2]) / 2, box[:, 3]
    guess = float(np.median((box[:, 2] - box[:, 0]) / (2 * n * width)))
    if guess <= 0 or known.sum() < MIN_BOXES:
        return None
    scales = np.linspace(guess * (1 - SEARCH), guess * (1 + SEARCH), STEPS)[:, None]

    # horizontal: cx / a is a whole number of half-widths apart; the shared fraction is the lattice phase
    across = np.exp(2j * np.pi * cx / scales)
    phase = np.angle(across.mean(axis=1))[:, None] / (2 * np.pi)
    d = np.round(cx / scales - phase)
    # vertical: x + y has the same parity as x - y, so what is left over repeats every 2 half-heights
    down = np.exp(1j * np.pi * (bottom / (ratio * scales) - lift - d))[:, known]
    scores = np.sqrt(np.abs(across.mean(axis=1)) * np.abs(down.mean(axis=1)))
    i = int(scores.argmax())

    a = float(scales[i, 0])
    u, v = (a, ratio * a), (-a, ratio * a)
    origin = np.array([phase[i, 0] * a, np.angle(down[i].mean()) / np.pi * ratio * a])
    m = np.array([[u[0], v[0]], [u[1], v[1]]])
    anchors = np.array([footprint_anchor(b, k, u, v, z) for b, k, z in zip(box, n, lift)])
    tiles = np.array([_snap(*t) for t in np.linalg.solve(m, (anchors - origin).T).T])
    # shift by whole tiles so the occupied area sits inside the grid and is centred
    lo, hi = tiles.min(axis=0), (tiles + n[:, None]).max(axis=0)
    shift = np.round((TILES - (hi - lo)) / 2 - lo)
    origin = origin - m @ shift
    fits = bool((hi - lo <= TILES).all())                  # a base wider than the grid means the scale is wrong
    return GridFit(origin=(float(origin[0]), float(origin[1])), u=u, v=v, score=round(float(scores[i]), 4) if fits else 0.0,
                   method="auto_lattice", lifts=tuple(sorted((c, z) for c, (_, z) in calib.items())))


# ---------------------------------------------------------------- range circles

def centre(tile: Iterable[int], size: int) -> tuple[float, float]:
    """The centre of a building's footprint in tile units."""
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
    """Tiles within a defence's range ring (between min_radius and radius)."""
    cx, cy = defence_centre
    out = set()
    for x in range(max(0, int(cx - radius) - 1), min(TILES, int(cx + radius) + 2)):
        for y in range(max(0, int(cy - radius) - 1), min(TILES, int(cy + radius) + 2)):
            if in_range((x, y), defence_centre, radius, min_radius):
                out.add((x, y))
    return out
