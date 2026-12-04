"""
tools/solve_main_camera.py - search for the cinematic main camera (PRIORITY 4).

In:   station layout from blender/bp_common.py; island radius 8.9 m; 16:9 frame, 36 mm sensor width.
Out:  prints the best (position, target, lens) where every station pad (r 2.45), display + glyph top (h+5.7) and the
      whole island stay inside the frame with a margin, maximising the island's share of the frame width.
Used by: blender/bp_60_look.py (PS_CAM_ThreeQuarter values are copied from this output; rerun if the layout changes).
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "blender"))
import bp_common as C  # noqa: E402

ASPECT = 16 / 9
MARGIN = 0.04


def norm(v):
    l = math.sqrt(sum(c * c for c in v))
    return [c / l for c in v]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def project(cam, target, lens, p):
    f = norm([target[i] - cam[i] for i in range(3)])
    r = norm(cross(f, [0, 0, 1]))
    u = cross(r, f)
    d = [p[i] - cam[i] for i in range(3)]
    z = sum(d[i] * f[i] for i in range(3))
    if z <= 0.1:
        return None
    x = sum(d[i] * r[i] for i in range(3)) / z * lens / 18.0          # -1..1 across the width
    y = sum(d[i] * u[i] for i in range(3)) / z * lens / 18.0 * ASPECT  # -1..1 across the height
    return x, y


def key_points():
    pts = []
    for agent in C.AGENTS:
        x, y, _ = C.station_position(agent)
        h = C.STATION_LAYOUT[agent]["height"]
        for k in range(16):
            a = 2 * math.pi * k / 16
            pts.append((x + 2.45 * math.cos(a), y + 2.45 * math.sin(a), 0.0))
        pts.append((x, y, h + 5.7))
    island = []
    for k in range(48):
        a = 2 * math.pi * k / 48
        island += [(8.9 * math.cos(a), 8.9 * math.sin(a), 2.4), (8.6 * math.cos(a), 8.6 * math.sin(a), 1.0)]
    return pts, island


def main():
    pts, island = key_points()
    best = None
    for dist in [d * 0.5 for d in range(36, 53)]:      # <= 26 m: must stay inside the chamber wall (28 m)
        for height in [h * 0.5 for h in range(10, 40)]:
            for lens in (16, 18, 20, 22, 24, 26, 28, 30, 32, 35):
                for tz in (0.0, 1.0, 2.0):
                    for ty in (-2.0, -1.0, 0.0, 1.0):
                        cam, tgt = (0.0, -dist, height), (0.0, ty, tz)
                        proj = [project(cam, tgt, lens, p) for p in pts + island]
                        if any(p is None or abs(p[0]) > 1 - MARGIN or abs(p[1]) > 1 - MARGIN for p in proj):
                            continue
                        isl = proj[len(pts):]
                        width = (max(p[0] for p in isl) - min(p[0] for p in isl)) / 2
                        height_frac = (max(p[1] for p in isl) - min(p[1] for p in isl)) / 2
                        elev = math.degrees(math.atan2(height - tz, dist + ty))
                        if not 18 <= elev <= 32:          # cinematic: low-ish, still reads the base layout
                            continue
                        score = width * 0.7 + height_frac * 0.3
                        if best is None or score > best[0]:
                            best = (score, cam, tgt, lens, width, height_frac, elev)
    s, cam, tgt, lens, w, hf, elev = best
    print(f"camera {cam} target {tgt} lens {lens} mm  island width {w:.0%} height {hf:.0%}  elevation {elev:.1f} deg")


main()
