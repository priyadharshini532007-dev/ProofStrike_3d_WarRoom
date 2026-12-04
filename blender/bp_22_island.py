"""
blender/bp_22_island.py - v2 battlefield: a floating fantasy island with the 44x44 strategic grid integrated.

In:   called from bp_20_battlefield.build() (W4); platform from bp_10 (top 0.30 m in v2).
Out:  PS_BF_Terrain   one mesh: irregular grassy top with hills, layered soil/rock cliffs, rocky underside, colour
                      attribute "Col" (grass, dry patches, sand, soil strata, rock) -> glTF COLOR_0
      PS_BF_Lawn      the 44x44 build area: one quad per tile, two-tone checker (the grid integrated into the turf)
      PS_BF_Water     pond + stream (translucent water)
      PS_BF_Waterfall stream falling off the western rim, with mist
      PS_BF_Nature    pines, broadleaf trees, bushes and rocks merged into one vertex-coloured mesh (1 draw call)
      PS_LGT_IslandSun  warm spot light so grass, stone and shadows read inside the dark chamber
Used by: bp_20_battlefield.py, bp_35_showcase.py (top_height for placing things), bp_80_export.py (battlefield GLB).

Everything is generated from fixed seeds, so the island is identical on every rebuild. All shapes are our own;
no external models or textures.
"""

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

import bp_common as C

HALF = C.GRID_SIZE / 2                 # 5.28 m: half the 44x44 build area
TOP = C.GRID_TOP_Z - 0.008             # island ground under the lawn
LAWN_Z = C.GRID_TOP_Z - 0.003          # lawn surface (buildings stand on GRID_TOP_Z)
SEG = 144                              # segments around the island
R_MIN, R_MAX = 7.85, 8.9               # coastline radius limits (grid corners are at 7.47 m)
CLIFF_DROP = 0.42
CLIFF_ROWS = 7
UNDER_ROWS = 11
UNDER_DEPTH = 0.62                     # tip ends ~0.65 m, 0.35 m above the 0.30 m projector plinth
POND = Vector((-6.45, 1.05))
POND_R = 0.78
POND_LEVEL = TOP + 0.035
SEED = 7

# Palette (sRGB hex -> linear at use).
PAL = {
    "grass_a": "#5E9C3A", "grass_b": "#78B044", "grass_dry": "#A2B452", "grass_dark": "#46792D",
    "lawn_a": "#6CAA40", "lawn_b": "#61A03A", "lawn_edge": "#8E7448",
    "sand": "#CDB98A", "soil": "#7A5634", "soil_dark": "#563A24",
    "rock_a": "#8B8279", "rock_b": "#6A645D", "rock_dark": "#4A443E", "moss": "#5E7A3A",
    "bark": "#5C3F28", "pine_a": "#2E5B33", "pine_b": "#3B6E3A", "leaf_a": "#4E8E38", "leaf_b": "#69A23F",
    "leaf_autumn": "#B4862F", "bush_a": "#3F7A33", "bush_b": "#55913A", "stone_rock": "#9A9289",
}
LIN = {k: C.hex_to_linear(v) for k, v in PAL.items()}


# ---------------------------------------------------------------- shape functions (pure)

def boundary(theta):
    n = noise.noise(Vector((math.cos(theta) * 1.6, math.sin(theta) * 1.6, 3.7)))
    r = 8.3 + 0.55 * n + 0.18 * math.sin(5 * theta + 0.6) + 0.08 * math.sin(11 * theta + 2.0)
    return max(R_MIN, min(R_MAX, r))


def outside_square(x, y):
    dx = max(0.0, abs(x) - HALF)
    dy = max(0.0, abs(y) - HALF)
    return math.hypot(dx, dy)


def stream_y(x):
    return POND.y - 0.25 + 0.10 * math.sin(3.0 * x)


def in_stream(x, y, margin=0.0):
    return x < POND.x - POND_R * 0.6 and abs(y - stream_y(x)) < 0.16 + margin


def top_height(x, y):
    """Ground height of the island top at (x, y), Blender Z-up metres. Flat (TOP) over the build area."""
    d = outside_square(x, y)
    theta = math.atan2(y, x)
    r = math.hypot(x, y)
    rfrac = r / boundary(theta)
    if d <= 0.0:
        return TOP
    rise = C.smoothstep(0.08, 1.6, d)
    north = max(0.0, math.sin(theta))
    south = max(0.0, -math.sin(theta))
    amp = 0.10 + 0.85 * north ** 1.5 + 0.30 * max(0.0, math.cos(theta)) + 0.12 * max(0.0, -math.cos(theta))
    amp -= 0.06 * south
    hill = amp * (0.55 + 0.45 * noise.noise(Vector((x * 0.55, y * 0.55, 1.3))))
    bumps = 0.025 * noise.noise(Vector((x * 2.2, y * 2.2, 5.1)))
    h = TOP + rise * (hill + bumps)
    h -= C.smoothstep(0.88, 1.0, rfrac) * 0.08 * rise          # soft roll-off to the rim
    pd = (Vector((x, y)) - POND).length
    if pd < POND_R + 0.55:
        bowl = 1.0 - C.smoothstep(POND_R * 0.55, POND_R + 0.55, pd)
        h = h * (1 - bowl) + (POND_LEVEL - 0.09) * bowl
    if in_stream(x, y, margin=0.18):
        edge = C.smoothstep(0.16, 0.34, abs(y - stream_y(x)))
        h = h * edge + (POND_LEVEL - 0.06) * (1 - edge)
    return h


def top_colour(x, y, h):
    d = outside_square(x, y)
    n1 = noise.noise(Vector((x * 0.9, y * 0.9, 9.0)))
    n2 = noise.noise(Vector((x * 2.7, y * 2.7, 2.0)))
    col = C.lerp3(LIN["grass_a"], LIN["grass_b"], 0.5 + 0.5 * n1)
    col = C.lerp3(col, LIN["grass_dry"], C.smoothstep(0.35, 0.75, n2) * 0.6)
    col = C.lerp3(col, LIN["grass_dark"], C.smoothstep(0.12, 0.45, h - TOP) * 0.45)   # shaded hill tops/sides
    pd = (Vector((x, y)) - POND).length
    if pd < POND_R + 0.35 or in_stream(x, y, margin=0.1):
        col = C.lerp3(col, LIN["sand"], 0.85)
    if d <= 0.0:
        col = C.lerp3(col, LIN["soil"], 0.15)
    return col


# ---------------------------------------------------------------- mesh helpers

def colour_mesh(bm, vcol):
    """Apply per-vertex colours (dict vert -> rgb) to the corner colour layer 'Col'."""
    layer = bm.loops.layers.color.get("Col") or bm.loops.layers.color.new("Col")
    for face in bm.faces:
        for loop in face.loops:
            r, g, b = vcol.get(loop.vert, (1.0, 0.0, 1.0))
            loop[layer] = (r, g, b, 1.0)


def face_colour(bm, faces, rgb):
    layer = bm.loops.layers.color.get("Col") or bm.loops.layers.color.new("Col")
    for face in faces:
        for loop in face.loops:
            loop[layer] = (rgb[0], rgb[1], rgb[2], 1.0)


def jitter(rgb, rng, amount=0.08):
    k = 1.0 + rng.uniform(-amount, amount)
    return tuple(max(0.0, min(1.0, c * k)) for c in rgb)


# ---------------------------------------------------------------- island

def ring_fractions():
    inner = [0.12, 0.25, 0.38, 0.5]
    outer = [0.55 + 0.45 * (i / 23) for i in range(24)]
    return inner + outer


def build_terrain(mats):
    rng = random.Random(SEED)
    bm = bmesh.new()
    vcol = {}
    thetas = [2 * math.pi * i / SEG for i in range(SEG)]
    radii = [boundary(t) for t in thetas]

    centre = bm.verts.new((0, 0, TOP))
    vcol[centre] = LIN["soil"]
    rings = []
    for s in ring_fractions():
        ring = []
        for t, R in zip(thetas, radii):
            x, y = s * R * math.cos(t), s * R * math.sin(t)
            h = top_height(x, y)
            v = bm.verts.new((x, y, h))
            vcol[v] = top_colour(x, y, h)
            ring.append(v)
        rings.append(ring)
    # The outermost top ring is the grassy lip: tint its colour towards soil so the edge reads.
    for v in rings[-1]:
        vcol[v] = C.lerp3(vcol[v], LIN["grass_dark"], 0.4)

    # Cliffs: rows below the rim, strata colours, rocky in/out jag.
    rim = rings[-1]
    cliff_rows = []
    for k in range(1, CLIFF_ROWS + 1):
        row = []
        for i, (t, R) in enumerate(zip(thetas, radii)):
            jag = 0.07 * noise.noise(Vector((math.cos(t) * 6, math.sin(t) * 6, k * 0.8)))
            lean = 0.03 * k - (0.05 if k == 1 else 0.0)                     # lip overhangs slightly
            r = R * (1.0 + jag * 0.5) - lean
            z = rim[i].co.z - CLIFF_DROP * (k / CLIFF_ROWS) ** 0.9
            v = bm.verts.new((r * math.cos(t), r * math.sin(t), z))
            if k == 1:
                c = C.lerp3(LIN["soil_dark"], LIN["moss"], 0.5)
            else:
                band = 0.5 + 0.5 * math.sin(z * 38.0 + 2.0 * noise.noise(Vector((t * 3, k, 0.5))))
                c = C.lerp3(LIN["rock_a"], LIN["soil"], band * 0.7)
                c = C.lerp3(c, LIN["rock_b"], 0.3 * (0.5 + 0.5 * jag / 0.07))
            vcol[v] = c
            row.append(v)
        cliff_rows.append(row)

    # Underside: cone of rock narrowing to a tip with bulges.
    base_z = [v.co.z for v in cliff_rows[-1]]
    base_r = [Vector((v.co.x, v.co.y)).length for v in cliff_rows[-1]]
    under_rows = []
    for m in range(1, UNDER_ROWS):
        f = m / UNDER_ROWS
        row = []
        for i, t in enumerate(thetas):
            bulge = 1.0 + 0.16 * noise.noise(Vector((math.cos(t) * 3, math.sin(t) * 3, m * 0.6)))
            r = base_r[i] * (1 - f) ** 0.85 * bulge
            z = base_z[i] - UNDER_DEPTH * f ** 0.9 - 0.04 * noise.noise(Vector((t * 4, m, 2.0)))
            v = bm.verts.new((r * math.cos(t), r * math.sin(t), z))
            vcol[v] = C.lerp3(LIN["rock_b"], LIN["rock_dark"], f)
            row.append(v)
        under_rows.append(row)
    tip = bm.verts.new((0.0, 0.0, min(base_z) - UNDER_DEPTH - 0.05))
    vcol[tip] = LIN["rock_dark"]

    # Faces.
    for i in range(SEG):
        j = (i + 1) % SEG
        bm.faces.new((centre, rings[0][i], rings[0][j]))
    strips = rings + cliff_rows + under_rows
    for a, b in zip(strips[:-1], strips[1:]):
        for i in range(SEG):
            j = (i + 1) % SEG
            bm.faces.new((a[i], b[i], b[j], a[j]))
    for i in range(SEG):
        j = (i + 1) % SEG
        bm.faces.new((under_rows[-1][i], tip, under_rows[-1][j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    colour_mesh(bm, vcol)

    # Hanging rocks under the island (floating-island silhouette).
    for k in range(11):
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(3.0, 6.5)                 # not near the tip: the platform is 0.30 m high
        z = TOP - CLIFF_DROP - UNDER_DEPTH * (1 - r / 8.0) ** 0.9 * 0.9
        size = rng.uniform(0.1, 0.2)
        rock = rock_mesh(rng, size, stretch=(1.0, 1.0, 1.6))
        bmesh.ops.transform(rock, matrix=Matrix.Translation((r * math.cos(a), r * math.sin(a), z - size * 0.6)),
                            verts=rock.verts)
        face_colour(rock, rock.faces, jitter(LIN["rock_dark"], rng))
        merge(bm, rock)

    terrain = C.new_mesh_object("PS_BF_Terrain", bm, "CENTRAL_BATTLEFIELD", [mats["M_Island_VCol"]])
    C.set_props(terrain, "terrain")
    return terrain


def merge(target, part):
    mesh = bpy.data.meshes.new("_island_part")
    part.to_mesh(mesh)
    part.free()
    target.from_mesh(mesh)
    bpy.data.meshes.remove(mesh)


def build_lawn(mats):
    """44x44 tiles, two-tone checker with per-tile variation, plus a dirt border strip."""
    rng = random.Random(SEED + 1)
    bm = bmesh.new()
    layer = bm.loops.layers.color.new("Col")
    n = C.TILES
    for ty in range(n):
        for tx in range(n):
            cx, cy, _ = C.tile_to_world(tx, ty)
            h = C.T / 2
            vs = [bm.verts.new((cx + dx, cy + dy, LAWN_Z)) for dx, dy in ((-h, -h), (h, -h), (h, h), (-h, h))]
            f = bm.faces.new(vs)
            base = LIN["lawn_a"] if (tx + ty) % 2 == 0 else LIN["lawn_b"]
            wash = 0.5 + 0.5 * noise.noise(Vector((tx * 0.15, ty * 0.15, 4.0)))
            col = C.lerp3(base, LIN["grass_dry"], 0.18 * wash)
            col = jitter(col, rng, 0.04)
            for loop in f.loops:
                loop[layer] = (*col, 1.0)
    # Border: a 0.10 m packed-earth strip around the build area.
    w = 0.10
    for sx, sy, cx, cy in ((C.GRID_SIZE + 2 * w, w, 0, HALF + w / 2), (C.GRID_SIZE + 2 * w, w, 0, -HALF - w / 2),
                           (w, C.GRID_SIZE, HALF + w / 2, 0), (w, C.GRID_SIZE, -HALF - w / 2, 0)):
        vs = [bm.verts.new((cx + dx * sx / 2, cy + dy * sy / 2, LAWN_Z - 0.001))
              for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        f = bm.faces.new(vs)
        for loop in f.loops:
            loop[layer] = (*LIN["lawn_edge"], 1.0)
    lawn = C.new_mesh_object("PS_BF_Lawn", bm, "CENTRAL_BATTLEFIELD", [mats["M_Island_VCol"]])
    C.set_props(lawn, "build_area")
    return lawn


# ---------------------------------------------------------------- water

def build_water(mats):
    bm = bmesh.new()
    # Pond: irregular disc.
    centre = bm.verts.new((POND.x, POND.y, POND_LEVEL))
    ring = []
    for i in range(40):
        a = 2 * math.pi * i / 40
        r = POND_R * (1.0 + 0.12 * noise.noise(Vector((math.cos(a) * 2, math.sin(a) * 2, 8.0))))
        ring.append(bm.verts.new((POND.x + r * math.cos(a), POND.y + r * math.sin(a), POND_LEVEL)))
    for i in range(40):
        bm.faces.new((centre, ring[i], ring[(i + 1) % 40]))
    # Stream: strip from the pond to the rim.
    x0 = POND.x - POND_R * 0.6
    theta_out = math.atan2(stream_y(-8.3), -8.3)
    x_end = boundary(theta_out) * math.cos(theta_out) - 0.02
    steps = 14
    prev = None
    level = POND_LEVEL - 0.012
    for k in range(steps + 1):
        x = x0 + (x_end - x0) * k / steps
        y = stream_y(x)
        pair = (bm.verts.new((x, y - 0.13, level)), bm.verts.new((x, y + 0.13, level)))
        if prev:
            bm.faces.new((prev[0], pair[0], pair[1], prev[1]))
        prev = pair
    water = C.new_mesh_object("PS_BF_Water", bm, "CENTRAL_BATTLEFIELD", [mats["M_Water"]])
    C.set_props(water, "water")

    # Waterfall: curved sheet over the rim, falling past the cliffs and fading into mist.
    fall = bmesh.new()
    rows = 16
    prev = None
    for k in range(rows + 1):
        t = k / rows
        x = x_end - 0.04 - 0.38 * t ** 0.7
        z = level - 1.25 * t ** 1.5
        y = stream_y(x_end)
        half = 0.13 + 0.12 * t
        pair = (fall.verts.new((x, y - half, z)), fall.verts.new((x, y + half, z)))
        if prev:
            fall.faces.new((prev[0], pair[0], pair[1], prev[1]))
        prev = pair
    rng = random.Random(SEED + 5)
    for k in range(7):                                                    # mist puffs at the bottom
        puff = bmesh.new()
        bmesh.ops.create_icosphere(puff, subdivisions=1, radius=rng.uniform(0.10, 0.2))
        bmesh.ops.transform(puff, matrix=Matrix.Translation(
            (x_end - 0.42 + rng.uniform(-0.15, 0.15), stream_y(x_end) + rng.uniform(-0.25, 0.25),
             level - 1.25 + rng.uniform(-0.05, 0.12))), verts=puff.verts)
        for f in puff.faces:
            f.material_index = 1
        merge(fall, puff)
    waterfall = C.new_mesh_object("PS_BF_Waterfall", fall, "CENTRAL_BATTLEFIELD", [mats["M_Waterfall"], mats["M_Mist"]])
    C.set_props(waterfall, "waterfall")


# ---------------------------------------------------------------- nature props

def rock_mesh(rng, size, stretch=(1.0, 0.85, 0.6)):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=size)
    seed = rng.uniform(0, 100)
    for v in bm.verts:
        n = noise.noise(Vector((v.co.x * 6 + seed, v.co.y * 6, v.co.z * 6)))
        v.co *= 1.0 + 0.28 * n
        v.co.x *= stretch[0]
        v.co.y *= stretch[1]
        v.co.z *= stretch[2]
    return bm


def pine(rng, height):
    bm = bmesh.new()
    trunk = C.bm_cone(0.035 * height / 0.6, 0.025 * height / 0.6, -0.02, height * 0.28, segments=6)
    face_colour(trunk, trunk.faces, jitter(LIN["bark"], rng))
    merge(bm, trunk)
    tone = C.lerp3(LIN["pine_a"], LIN["pine_b"], rng.random())
    tiers = 3 if height < 0.6 else 4
    for k in range(tiers):
        f = k / tiers
        r = height * (0.34 - 0.2 * f)
        z0 = height * (0.18 + 0.2 * k)
        cone = C.bm_cone(r, 0.0, z0, height * (0.42 - 0.04 * k), segments=8)
        for v in cone.verts:                                   # slight wobble so tiers are not machined
            v.co.x += 0.012 * noise.noise(Vector((v.co.x * 9, v.co.y * 9, z0 * 5)))
            v.co.y += 0.012 * noise.noise(Vector((v.co.y * 9, v.co.z * 9, z0 * 3)))
        face_colour(cone, cone.faces, jitter(C.lerp3(tone, LIN["leaf_a"], 0.15 * k), rng, 0.06))
        merge(bm, cone)
    return bm


def broadleaf(rng, height, autumn=False):
    bm = bmesh.new()
    trunk = C.bm_cone(0.035, 0.022, -0.02, height * 0.5, segments=6)
    face_colour(trunk, trunk.faces, jitter(LIN["bark"], rng))
    merge(bm, trunk)
    base = LIN["leaf_autumn"] if autumn else C.lerp3(LIN["leaf_a"], LIN["leaf_b"], rng.random())
    for k in range(3):
        blob = bmesh.new()
        r = height * rng.uniform(0.2, 0.28)
        bmesh.ops.create_icosphere(blob, subdivisions=1, radius=r)
        for v in blob.verts:
            v.co *= 1.0 + 0.15 * noise.noise(Vector((v.co.x * 12, v.co.y * 12, k)))
        off = (rng.uniform(-0.06, 0.06) * height / 0.5, rng.uniform(-0.06, 0.06) * height / 0.5,
               height * (0.55 + 0.12 * k))
        bmesh.ops.translate(blob, verts=blob.verts, vec=off)
        face_colour(blob, blob.faces, jitter(base, rng, 0.07))
        merge(bm, blob)
    return bm


def bush(rng, size):
    bm = bmesh.new()
    base = C.lerp3(LIN["bush_a"], LIN["bush_b"], rng.random())
    for k in range(3):
        blob = bmesh.new()
        bmesh.ops.create_icosphere(blob, subdivisions=1, radius=size * rng.uniform(0.6, 1.0))
        bmesh.ops.scale(blob, vec=(1, 1, 0.75), verts=blob.verts)
        bmesh.ops.translate(blob, verts=blob.verts, vec=(rng.uniform(-size, size) * 0.6,
                                                         rng.uniform(-size, size) * 0.6, size * 0.45))
        face_colour(blob, blob.faces, jitter(base, rng, 0.08))
        merge(bm, blob)
    return bm


def scatter_points(rng, count, min_dist, accept, tries=4000):
    pts = []
    for _ in range(tries):
        if len(pts) >= count:
            break
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(5.0, 8.6)
        x, y = r * math.cos(a), r * math.sin(a)
        if not accept(x, y):
            continue
        if any((x - px) ** 2 + (y - py) ** 2 < min_dist ** 2 for px, py in pts):
            continue
        pts.append((x, y))
    return pts


def on_island_top(x, y, margin=0.35, rim=0.93):
    if outside_square(x, y) < margin:
        return False
    theta = math.atan2(y, x)
    if math.hypot(x, y) > boundary(theta) * rim:
        return False
    if (Vector((x, y)) - POND).length < POND_R + 0.3 or in_stream(x, y, margin=0.2):
        return False
    return True


def build_nature(mats):
    rng = random.Random(SEED + 2)
    bm = bmesh.new()
    placed = []

    def place(part, x, y, rot=None):
        rot = rng.uniform(0, 2 * math.pi) if rot is None else rot
        z = top_height(x, y) - 0.01
        bmesh.ops.transform(part, matrix=Matrix.Translation((x, y, z)) @ Matrix.Rotation(rot, 4, "Z"),
                            verts=part.verts)
        merge(bm, part)
        placed.append((x, y))

    # Pine forest on the northern (back) hills, broadleaf groves east and west, a few autumn trees.
    north = scatter_points(rng, 34, 0.42, lambda x, y: on_island_top(x, y) and y > 3.0)
    for x, y in north:
        place(pine(rng, rng.uniform(0.5, 0.85)), x, y)
    sides = scatter_points(rng, 26, 0.48, lambda x, y: on_island_top(x, y) and abs(x) > 5.6 and -3.5 < y <= 3.0)
    for x, y in sides:
        if rng.random() < 0.35:
            place(pine(rng, rng.uniform(0.45, 0.7)), x, y)
        else:
            place(broadleaf(rng, rng.uniform(0.4, 0.62), autumn=rng.random() < 0.18), x, y)
    # The front (south) stays low so the camera sees the base: bushes, rocks and a few small trees.
    front = scatter_points(rng, 8, 0.8, lambda x, y: on_island_top(x, y, margin=0.6) and y < -5.9)
    for x, y in front:
        place(broadleaf(rng, rng.uniform(0.32, 0.45)), x, y)
    bushes = scatter_points(rng, 40, 0.3, lambda x, y: on_island_top(x, y, margin=0.18, rim=0.96))
    for x, y in bushes:
        place(bush(rng, rng.uniform(0.06, 0.1)), x, y)
    rocks = scatter_points(rng, 34, 0.3, lambda x, y: on_island_top(x, y, margin=0.15, rim=0.98))
    for x, y in rocks:
        rock = rock_mesh(rng, rng.uniform(0.05, 0.16))
        face_colour(rock, rock.faces, jitter(C.lerp3(LIN["rock_a"], LIN["stone_rock"], rng.random()), rng))
        place(rock, x, y)
    # Rocks along the pond shore.
    for i in range(10):
        a = 2 * math.pi * i / 10 + rng.uniform(-0.2, 0.2)
        x, y = POND.x + (POND_R + 0.1) * math.cos(a), POND.y + (POND_R + 0.1) * math.sin(a)
        if in_stream(x, y, margin=0.1):
            continue
        rock = rock_mesh(rng, rng.uniform(0.05, 0.1))
        face_colour(rock, rock.faces, jitter(LIN["rock_a"], rng))
        place(rock, x, y)

    nature = C.new_mesh_object("PS_BF_Nature", bm, "CENTRAL_BATTLEFIELD", [mats["M_Nature_VCol"]])
    C.set_props(nature, "nature")
    print(f"[island] nature props: {len(placed)}  trees north={len(north)} sides={len(sides)} front={len(front)}")
    return nature


# ---------------------------------------------------------------- light

def build_sun():
    data = bpy.data.lights.new("PS_LGT_IslandSun", type="SPOT")
    data.energy = 9000
    data.color = (1.0, 0.93, 0.82)
    data.spot_size = math.radians(70)
    data.spot_blend = 0.35
    data.shadow_soft_size = 0.6
    sun = bpy.data.objects.new("PS_LGT_IslandSun", data)
    sun.location = (-4.0, -6.0, 13.0)
    C.coll("LIGHTING").objects.link(sun)
    C.look_at(sun, (0, 0.5, C.GRID_TOP_Z))


def island_materials():
    return {
        "M_Island_VCol": C.material_vcol("M_Island_VCol", roughness=0.9),
        "M_Nature_VCol": C.material_vcol("M_Nature_VCol", roughness=0.75),
        "M_Water": C.material("M_Water", "#2C7DA6", metallic=0.0, roughness=0.06,
                              emission_hex="#3FA6D6", emission_strength=0.12, alpha=0.82),
        "M_Waterfall": C.material("M_Waterfall", "#D4F1FF", roughness=0.15,
                                  emission_hex="#BFEFFF", emission_strength=0.35, alpha=0.7),
        "M_Mist": C.material("M_Mist", "#F2FBFF", roughness=0.9, emission_hex="#E8F8FF",
                             emission_strength=0.2, alpha=0.3),
    }


def build(mats):
    mats = {**mats, **island_materials()}
    build_terrain(mats)
    build_lawn(mats)
    build_water(mats)
    build_nature(mats)
    build_sun()
