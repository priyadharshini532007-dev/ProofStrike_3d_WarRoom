"""
blender/bp_32_fantasy_kit.py - v2 building kit: detailed ORIGINAL fantasy structures (own design, no game assets).

In:   called by bp_30_assets.py (contract prototypes) and bp_35_showcase.py (layout + extra props).
Out:  functions that return a Kit (bmesh with per-face colour attribute "Col", material slot 0 = M_Build_VCol,
      slot 1 = M_Glow_Fire) for: castle (town_hall), archer_tower, cannon, ballista battery (air_defense),
      flame spire (inferno_tower), mortar pit (generic_defense), cottage (generic_building), wall pillar,
      wall link, windmill.
Used by: bp_30_assets.py, bp_35_showcase.py.

Conventions: origin at the footprint's bottom centre, front faces -Y (towards the main camera), metres,
footprint = tiles x 0.24 m. Colours are baked into the colour attribute so each building is one draw call.
"""

import math
import random

import bmesh
import bpy
from mathutils import Matrix

import bp_common as C

HEX = {
    "stone": "#B5AD9F", "stone2": "#A0988B", "stone_dark": "#77716A", "paving": "#C8B48A",
    "wood": "#82593A", "wood_dark": "#5A3B22", "roof_red": "#A9432C", "roof_blue": "#3D5F8F",
    "slate": "#55606E", "iron": "#3B3E44", "gold": "#D6A63A", "banner": "#1F9FD0", "banner2": "#C23B3B",
    "plaster": "#E6DDC8", "door": "#3B2717", "window": "#1E242C", "thatch": "#C9A45A", "sail": "#E9E2CF",
}
COL = {k: C.hex_to_linear(v) for k, v in HEX.items()}
STONE, GLOW = 0, 1


def fw(tiles):
    return tiles * C.T - 0.02


class Kit:
    def __init__(self, seed=1):
        self.bm = bmesh.new()
        self.layer = self.bm.loops.layers.color.new("Col")
        self.rng = random.Random(seed)

    def add(self, part, colour, jitter=0.05, mat=STONE, matrix=None):
        if matrix is not None:
            bmesh.ops.transform(part, matrix=matrix, verts=part.verts)
        layer = part.loops.layers.color.get("Col") or part.loops.layers.color.new("Col")
        rgb = COL[colour] if isinstance(colour, str) else colour
        for f in part.faces:
            k = 1.0 + self.rng.uniform(-jitter, jitter)
            c = tuple(max(0.0, min(1.0, v * k)) for v in rgb)
            f.material_index = mat
            for loop in f.loops:
                loop[layer] = (c[0], c[1], c[2], 1.0)
        mesh = bpy.data.meshes.new("_kit")
        part.to_mesh(mesh)
        part.free()
        self.bm.from_mesh(mesh)
        bpy.data.meshes.remove(mesh)


# ---------------------------------------------------------------- primitives (bottom at z0)

def box(sx, sy, sz, cx=0.0, cy=0.0, z0=0.0):
    return C.bm_box(sx, sy, sz, centre=(cx, cy, z0 + sz / 2))


def cyl(r, z0, h, seg=12, r_top=None, cx=0.0, cy=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r_top is None else r_top, depth=h)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(cx, cy, z0 + h / 2))
    return bm


def ball(r, cx, cy, cz):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(cx, cy, cz))
    return bm


def ring(r_in, r_out, z0, h, seg=16):
    return C.bm_annulus(r_in, r_out, z0, h, segments=seg)


def prism_roof(sx, sy, z0, rise):
    """Gable roof: ridge along X, eaves at +-sy/2."""
    bm = bmesh.new()
    hx, hy = sx / 2, sy / 2
    p = [(-hx, -hy, z0), (hx, -hy, z0), (hx, hy, z0), (-hx, hy, z0), (-hx, 0, z0 + rise), (hx, 0, z0 + rise)]
    v = [bm.verts.new(q) for q in p]
    for f in ((v[0], v[1], v[5], v[4]), (v[2], v[3], v[4], v[5]), (v[0], v[4], v[3]), (v[1], v[2], v[5]),
              (v[0], v[3], v[2], v[1])):
        bm.faces.new(f)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def merlons_square(k, half, z0, size=0.035, step=0.07, colour="stone"):
    n = max(2, int(2 * half / step))
    for i in range(n + 1):
        t = -half + 2 * half * i / n
        if i % 2 == 0:
            for cx, cy in ((t, -half), (t, half), (-half, t), (half, t)):
                k.add(box(size, size, size, cx, cy, z0), colour)


def merlons_ring(k, r, z0, count=10, size=0.035, colour="stone"):
    for i in range(count):
        a = 2 * math.pi * i / count
        k.add(box(size, size, size * 1.1, r * math.cos(a), r * math.sin(a), z0), colour,
              matrix=None)


def aim(tilt_deg, x=0.0, y=0.0, z=0.0, yaw_deg=0.0):
    """Matrix turning a +Z-built tube to point towards -Y, raised tilt_deg above horizontal."""
    return (Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
            @ Matrix.Rotation(math.radians(90 - tilt_deg), 4, "X"))


# ---------------------------------------------------------------- buildings

def castle():
    """Town hall: walled keep with four round corner towers, a gatehouse, banners and a tall roofed keep tower."""
    k = Kit(11)
    w = fw(4)
    k.add(box(w, w, 0.05), "stone_dark")
    k.add(box(w - 0.05, w - 0.05, 0.012, z0=0.05), "paving")
    s, t, h = 0.74, 0.06, 0.2
    for cx, cy, sx, sy in ((0, -s / 2, s, t), (0, s / 2, s, t), (-s / 2, 0, t, s), (s / 2, 0, t, s)):
        k.add(box(sx, sy, h, cx, cy, 0.05), "stone")
        k.add(box(sx + 0.008, sy + 0.008, 0.018, cx, cy, 0.05 + h * 0.55), "stone_dark")
    merlons_square(k, s / 2, 0.25, size=0.04, step=0.075)
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * s / 2, sy * s / 2
            k.add(cyl(0.095, 0.05, 0.34, 14, cx=x, cy=y), "stone2")
            k.add(cyl(0.104, 0.28, 0.03, 14, cx=x, cy=y), "stone_dark")
            k.add(cyl(0.122, 0.31, 0.2, 14, r_top=0.0, cx=x, cy=y), "roof_red")
            k.add(cyl(0.01, 0.5, 0.05, 6, cx=x, cy=y), "gold")
            k.add(box(0.012, 0.004, 0.03, x, y + (-0.096 if sy < 0 else 0.096), 0.17), "window")
    # Keep.
    k.add(box(0.36, 0.36, 0.44, z0=0.05), "stone")
    k.add(box(0.38, 0.38, 0.025, z0=0.27), "stone_dark")
    k.add(box(0.38, 0.38, 0.03, z0=0.49), "stone2")
    merlons_square(k, 0.18, 0.52, size=0.04, step=0.06)
    for x in (-0.09, 0.0, 0.09):
        k.add(box(0.035, 0.008, 0.065, x, -0.183, 0.33), "window")
        k.add(box(0.008, 0.035, 0.065, -0.183, x, 0.33), "window")
        k.add(box(0.008, 0.035, 0.065, 0.183, x, 0.33), "window")
    # Keep tower and main roof with flag.
    k.add(cyl(0.11, 0.52, 0.2, 14), "stone2")
    k.add(cyl(0.118, 0.7, 0.025, 14), "stone_dark")
    k.add(cyl(0.145, 0.725, 0.3, 14, r_top=0.0), "roof_blue")
    k.add(cyl(0.007, 1.0, 0.16, 6), "iron")
    k.add(box(0.075, 0.005, 0.05, 0.04, 0.0, 1.1), "banner")
    # Gatehouse on the front wall.
    for gx in (-0.105, 0.105):
        k.add(box(0.11, 0.13, 0.31, gx, -s / 2, 0.05), "stone2")
        merlons_square(k, 0.05, 0.36, size=0.03, step=0.05)
    k.add(box(0.1, 0.02, 0.14, 0, -s / 2 - 0.032, 0.05), "door")
    k.add(box(0.13, 0.03, 0.035, 0, -s / 2 - 0.03, 0.19), "stone_dark")
    for gx in (-0.105, 0.105):
        k.add(box(0.05, 0.005, 0.11, gx, -s / 2 - 0.068, 0.19), "banner")
        k.add(box(0.05, 0.006, 0.012, gx, -s / 2 - 0.068, 0.3), "gold")
    return k


def archer_tower():
    k = Kit(12)
    k.add(box(0.5, 0.5, 0.04), "stone_dark")
    k.add(cyl(0.2, 0.04, 0.06, 14), "stone_dark")
    k.add(cyl(0.165, 0.1, 0.48, 14, r_top=0.13), "stone")
    k.add(cyl(0.17, 0.22, 0.022, 14), "stone_dark")
    k.add(cyl(0.148, 0.42, 0.022, 14), "stone_dark")
    for a in range(4):
        ang = math.pi / 2 * a + math.pi / 4
        r = 0.152
        k.add(box(0.022, 0.022, 0.07, r * math.cos(ang), r * math.sin(ang), 0.29), "window",
              matrix=None)
    k.add(box(0.025, 0.01, 0.07, 0, -0.152, 0.3), "window")
    k.add(cyl(0.215, 0.58, 0.035, 14), "wood")
    for i in range(10):
        a = 2 * math.pi * i / 10
        k.add(box(0.016, 0.016, 0.075, 0.198 * math.cos(a), 0.198 * math.sin(a), 0.615), "wood_dark")
    k.add(ring(0.188, 0.208, 0.675, 0.016, 14), "wood")
    for a in range(4):
        ang = math.pi / 2 * a + math.pi / 4
        k.add(box(0.02, 0.02, 0.14, 0.145 * math.cos(ang), 0.145 * math.sin(ang), 0.615), "wood_dark")
    k.add(cyl(0.255, 0.755, 0.22, 14, r_top=0.0), "roof_red")
    k.add(cyl(0.008, 0.97, 0.08, 6), "iron")
    k.add(box(0.05, 0.004, 0.032, 0.026, 0, 1.01), "banner")
    return k


def cannon():
    k = Kit(13)
    k.add(box(0.5, 0.5, 0.04), "stone_dark")
    k.add(cyl(0.3, 0.04, 0.07, 18, r_top=0.285), "stone")
    k.add(ring(0.235, 0.29, 0.11, 0.05, 18), "stone2")
    merlons_ring(k, 0.262, 0.16, count=10, size=0.045, colour="stone2")
    k.add(cyl(0.236, 0.11, 0.012, 18), "wood")
    for cx in (-0.05, 0.05):
        k.add(box(0.025, 0.17, 0.075, cx, 0.0, 0.122), "wood")
    for cx in (-0.078, 0.078):
        k.add(cyl(0.055, -0.0125, 0.025, 12), "wood_dark",
              matrix=Matrix.Translation((cx, -0.03, 0.17)) @ Matrix.Rotation(math.radians(90), 4, "Y"))
    k.add(cyl(0.012, -0.08, 0.16, 6), "iron",
          matrix=Matrix.Translation((0, -0.03, 0.17)) @ Matrix.Rotation(math.radians(90), 4, "Y"))
    m = aim(12, 0, 0.07, 0.2)
    k.add(cyl(0.046, 0.0, 0.3, 14, r_top=0.035), "iron", matrix=m)
    k.add(cyl(0.05, 0.27, 0.028, 14), "iron", matrix=aim(12, 0, 0.07, 0.2))
    k.add(cyl(0.053, 0.02, 0.03, 14), "gold", matrix=aim(12, 0, 0.07, 0.2))
    k.add(ball(0.032, 0, 0.0, 0.0), "iron", matrix=aim(12, 0, 0.07, 0.2) @ Matrix.Translation((0, 0, -0.03)))
    for bx, by in ((0.14, 0.12), (0.17, 0.1), (0.155, 0.145)):
        k.add(ball(0.028, bx, by, 0.15), "iron")
    return k


def ballista_battery():
    """air_defense: a turntable of four heavy bolt throwers aimed at the sky."""
    k = Kit(14)
    k.add(box(0.5, 0.5, 0.04), "stone_dark")
    k.add(cyl(0.3, 0.04, 0.1, 8, r_top=0.27), "stone")
    k.add(cyl(0.225, 0.14, 0.08, 8, r_top=0.2), "stone2")
    k.add(ring(0.17, 0.21, 0.22, 0.025, 16), "iron")
    k.add(cyl(0.16, 0.245, 0.04, 14), "wood_dark")
    for cx in (-0.11, 0.11):
        k.add(box(0.03, 0.06, 0.2, cx, 0.03, 0.285), "wood")
    k.add(box(0.26, 0.045, 0.035, 0, 0.03, 0.46), "wood")
    for dx in (-0.06, 0.06):
        for dz in (0.0, 0.085):
            m = aim(38, dx, 0.07, 0.33 + dz)
            k.add(box(0.03, 0.03, 0.3, 0, 0, -0.02), "wood", matrix=m)
            k.add(cyl(0.009, 0.0, 0.34, 6), "plaster", matrix=aim(38, dx, 0.07, 0.35 + dz))
            k.add(cyl(0.02, 0.34, 0.05, 6, r_top=0.0), "iron", matrix=aim(38, dx, 0.07, 0.35 + dz))
    k.add(box(0.28, 0.018, 0.018, 0, -0.09, 0.44), "iron")
    k.add(box(0.28, 0.018, 0.018, 0, -0.09, 0.525), "iron")
    k.add(box(0.06, 0.004, 0.09, 0, 0.24, 0.16), "banner")
    return k


def flame_spire():
    """inferno_tower: a hexagonal obelisk carrying an iron brazier with a glowing crystal."""
    k = Kit(15)
    k.add(box(0.42, 0.42, 0.04), "stone_dark")
    k.add(cyl(0.19, 0.04, 0.06, 6), "stone_dark")
    k.add(cyl(0.14, 0.1, 0.42, 6, r_top=0.09), "stone")
    k.add(cyl(0.147, 0.18, 0.022, 6), "iron")
    k.add(cyl(0.106, 0.4, 0.022, 6), "iron")
    k.add(cyl(0.08, 0.52, 0.05, 12, r_top=0.12), "iron")
    for i in range(3):
        a = 2 * math.pi * i / 3
        k.add(box(0.018, 0.018, 0.22, 0.105 * math.cos(a), 0.105 * math.sin(a), 0.55), "iron")
    k.add(ring(0.098, 0.114, 0.76, 0.016, 12), "iron")
    k.add(cyl(0.0, 0.56, 0.09, 4, r_top=0.07), "gold", mat=GLOW)
    k.add(cyl(0.07, 0.65, 0.1, 4, r_top=0.0), "gold", mat=GLOW)
    return k


def mortar_pit():
    """generic_defense: a squat iron mortar in a ring of stone."""
    k = Kit(16)
    k.add(box(0.5, 0.5, 0.04), "stone_dark")
    k.add(ring(0.2, 0.3, 0.04, 0.09, 18), "stone2")
    merlons_ring(k, 0.25, 0.13, count=12, size=0.05, colour="stone")
    k.add(cyl(0.2, 0.04, 0.02, 18), "paving")
    k.add(cyl(0.1, 0.06, 0.06, 12), "wood_dark")
    m = Matrix.Translation((0, 0, 0.1)) @ Matrix.Rotation(math.radians(28), 4, "X")
    k.add(cyl(0.085, 0.0, 0.17, 16, r_top=0.075), "iron", matrix=m)
    k.add(cyl(0.093, 0.145, 0.028, 16), "iron",
          matrix=Matrix.Translation((0, 0, 0.1)) @ Matrix.Rotation(math.radians(28), 4, "X"))
    k.add(cyl(0.058, 0.171, 0.004, 16), "window",
          matrix=Matrix.Translation((0, 0, 0.1)) @ Matrix.Rotation(math.radians(28), 4, "X"))
    for bx, by in ((-0.14, 0.1), (-0.12, 0.13)):
        k.add(ball(0.03, bx, by, 0.09), "iron")
    return k


def cottage(roof="roof_red", seed=17):
    """generic_building: stone ground floor, timber-framed upper floor, steep roof, chimney."""
    k = Kit(seed)
    k.add(box(0.6, 0.5, 0.03), "stone_dark")
    k.add(box(0.46, 0.36, 0.14, z0=0.03), "stone")
    k.add(box(0.48, 0.38, 0.12, z0=0.17), "plaster", jitter=0.02)
    for x in (-0.225, -0.08, 0.08, 0.225):
        k.add(box(0.018, 0.008, 0.12, x, -0.194, 0.17), "wood_dark")
        k.add(box(0.018, 0.008, 0.12, x, 0.194, 0.17), "wood_dark")
    for z in (0.17, 0.272):
        k.add(box(0.49, 0.008, 0.018, 0, -0.194, z), "wood_dark")
        k.add(box(0.49, 0.008, 0.018, 0, 0.194, z), "wood_dark")
    k.add(prism_roof(0.56, 0.48, 0.29, 0.21), roof)
    k.add(box(0.06, 0.06, 0.22, 0.15, 0.08, 0.32), "stone2")
    k.add(box(0.075, 0.075, 0.02, 0.15, 0.08, 0.54), "stone_dark")
    k.add(box(0.075, 0.01, 0.115, 0, -0.184, 0.03), "door")
    for x in (-0.15, 0.15):
        k.add(box(0.05, 0.01, 0.05, x, -0.196, 0.2), "window")
        k.add(box(0.045, 0.01, 0.045, x, -0.184, 0.07), "window")
    return k


def wall_pillar():
    k = Kit(18)
    k.add(box(0.16, 0.16, 0.03), "stone_dark")
    k.add(box(0.14, 0.14, 0.19, z0=0.03), "stone", jitter=0.08)
    k.add(box(0.16, 0.16, 0.025, z0=0.22), "stone2")
    k.add(box(0.08, 0.08, 0.045, z0=0.245), "stone")
    return k


def wall_link():
    """Wall section between two adjacent pillars, along X (the layout rotates it for Y)."""
    k = Kit(19)
    k.add(box(0.12, 0.1, 0.17, z0=0.03), "stone2", jitter=0.08)
    k.add(box(0.12, 0.11, 0.02, z0=0.2), "stone_dark")
    k.add(box(0.05, 0.05, 0.04, z0=0.22), "stone")
    return k


def windmill(seed=20):
    k = Kit(seed)
    k.add(box(0.6, 0.6, 0.03), "stone_dark")
    k.add(cyl(0.2, 0.03, 0.5, 12, r_top=0.14), "plaster", jitter=0.02)
    k.add(cyl(0.21, 0.03, 0.06, 12), "stone")
    k.add(cyl(0.17, 0.53, 0.18, 12, r_top=0.0), "thatch")
    k.add(box(0.07, 0.01, 0.11, 0, -0.185, 0.03), "door")
    hub = Matrix.Translation((0, -0.19, 0.52))
    k.add(cyl(0.03, -0.03, 0.06, 8), "wood_dark", matrix=hub @ Matrix.Rotation(math.radians(90), 4, "X"))
    for i in range(4):
        rot = hub @ Matrix.Rotation(math.radians(20 + 90 * i), 4, "Y")
        k.add(box(0.018, 0.012, 0.42, 0, -0.02, 0.0), "wood", matrix=rot)
        k.add(box(0.07, 0.006, 0.3, 0.045, -0.02, 0.1), "sail", jitter=0.02, matrix=rot)
    return k


BUILDERS = {
    "town_hall": castle,
    "archer_tower": archer_tower,
    "cannon": cannon,
    "air_defense": ballista_battery,
    "inferno_tower": flame_spire,
    "generic_defense": mortar_pit,
    "generic_building": cottage,
    "wall": wall_pillar,
}


def materials():
    return [C.material_vcol("M_Build_VCol", roughness=0.72),
            C.material("M_Glow_Fire", "#FF8A2A", emission_hex="#FF7A1A", emission_strength=6.0)]
