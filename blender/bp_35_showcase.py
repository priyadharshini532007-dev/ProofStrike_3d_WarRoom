"""
blender/bp_35_showcase.py - W5b illustrative showcase base on the 44x44 grid (user direction 2026-12-04).

In:   the W5 scene (PS_ASSET_* prototypes from bp_30_assets.py, island from bp_22_island.py).
Out:  SHOWCASE_LAYOUT collection: castle in a walled core, four wall compartments with defences, cottages and
      windmills outside the walls, small obstacles; PS_SHOW_Walls (all wall pillars + links merged, 1 draw call).
      Prints an occupancy check (no two things on one tile).
Used by: renders, and the web app's idle "attract" view ONLY with the label
         "SHOWCASE LAYOUT - illustrative, not a detected base". During any run the app hides it and shows
         buildings from scout.detection_done facts instead (REQ-3D-014). It never stands in for a detection.

The layout is our own design; it is not copied from any published base or from clash-bases.json.
"""

import math

import bmesh
import bpy
from mathutils import Matrix

import bp_common as C
import bp_22_island as ISLAND
import bp_32_fantasy_kit as KIT

SIZE = C.CONTRACT["asset_footprint_tiles"]

# (key, tile x, tile y) - top-left tile of the footprint. Tile y grows towards the camera (south, -Y).
BUILDINGS = [
    ("town_hall", 20, 20),
    ("inferno_tower", 18, 18), ("inferno_tower", 24, 24),
    # north-west compartment
    ("archer_tower", 10, 10), ("cannon", 14, 10), ("air_defense", 18, 10), ("generic_defense", 10, 14),
    ("cannon", 12, 18),
    # north-east
    ("archer_tower", 31, 10), ("cannon", 27, 10), ("generic_defense", 23, 10), ("air_defense", 31, 14),
    ("archer_tower", 28, 18),
    # south-west
    ("archer_tower", 10, 31), ("cannon", 14, 31), ("generic_defense", 18, 31), ("air_defense", 10, 23),
    ("cannon", 13, 23),
    # south-east
    ("archer_tower", 31, 31), ("cannon", 27, 31), ("air_defense", 23, 31), ("generic_defense", 31, 23),
    ("archer_tower", 27, 23),
    # village outside the walls
    ("generic_building", 2, 3), ("generic_building", 2, 10), ("generic_building", 2, 24), ("generic_building", 2, 31),
    ("generic_building", 39, 4), ("generic_building", 39, 12), ("generic_building", 39, 27),
    ("generic_building", 39, 35), ("generic_building", 10, 39), ("generic_building", 18, 39),
    ("generic_building", 28, 39), ("generic_building", 14, 2), ("generic_building", 26, 2),
]
EXTRAS = [("windmill", 2, 38), ("windmill", 34, 2), ("windmill", 39, 19), ("cottage_blue", 6, 2), ("cottage_blue", 34, 39),
          ("cottage_blue", 2, 17)]
EXTRA_SIZE = {"windmill": 3, "cottage_blue": 3}
OBSTACLES = [(6, 7, "tree"), (37, 7, "tree"), (6, 36, "rock"), (37, 36, "tree"), (21, 4, "rock"), (22, 40, "bush"),
             (5, 21, "bush"), (40, 23, "rock"), (17, 5, "tree"), (31, 40, "tree"), (25, 6, "bush"), (8, 40, "rock")]


def wall_cells():
    cells = set()
    for a in range(8, 36):                       # outer ring 8..35
        cells |= {(a, 8), (a, 35), (8, a), (35, a)}
    for a in range(17, 27):                      # inner ring 17..26
        cells |= {(a, 17), (a, 26), (17, a), (26, a)}
    for a in list(range(9, 17)) + list(range(27, 35)):   # cross walls joining the rings
        cells |= {(21, a), (a, 21)}
    return cells


def occupancy_check(walls):
    grid = {}
    problems = []
    for cell in walls:
        grid[cell] = "wall"
    items = [(k, x, y, SIZE[k]) for k, x, y in BUILDINGS] + [(k, x, y, EXTRA_SIZE[k]) for k, x, y in EXTRAS]
    items += [(f"obstacle_{kind}", x, y, 1) for x, y, kind in OBSTACLES]
    for key, x, y, n in items:
        for dx in range(n):
            for dy in range(n):
                c = (x + dx, y + dy)
                if not (0 <= c[0] < C.TILES and 0 <= c[1] < C.TILES):
                    problems.append(f"{key}@{x},{y} off grid at {c}")
                elif c in grid:
                    problems.append(f"{key}@{x},{y} overlaps {grid[c]} at {c}")
                else:
                    grid[c] = key
    print(f"[showcase] occupancy: {len(grid)} tiles used, problems: {problems}")
    if problems:
        raise SystemExit("showcase layout overlaps: " + "; ".join(problems))


def footprint_centre(x, y, n):
    cx, cy, _ = C.tile_to_world(x + (n - 1) / 2, y + (n - 1) / 2)
    return cx, cy


def build_walls(walls, mats):
    """All pillars and links merged into one mesh."""
    out = bmesh.new()
    out.loops.layers.color.new("Col")

    def stamp(kit_fn, matrix):
        kit = kit_fn()
        bmesh.ops.scale(kit.bm, vec=(1, 1, 1.2), verts=kit.bm.verts)        # same as the wall prototype
        bmesh.ops.transform(kit.bm, matrix=matrix, verts=kit.bm.verts)
        mesh = bpy.data.meshes.new("_wall")
        kit.bm.to_mesh(mesh)
        kit.bm.free()
        out.from_mesh(mesh)
        bpy.data.meshes.remove(mesh)

    for x, y in walls:
        cx, cy, z = C.tile_to_world(x, y)
        stamp(KIT.wall_pillar, Matrix.Translation((cx, cy, z)))
        if (x + 1, y) in walls:
            stamp(KIT.wall_link, Matrix.Translation((cx + C.T / 2, cy, z)))
        if (x, y + 1) in walls:
            stamp(KIT.wall_link, Matrix.Translation((cx, cy - C.T / 2, z)) @ Matrix.Rotation(math.pi / 2, 4, "Z"))
    obj = C.new_mesh_object("PS_SHOW_Walls", out, "SHOWCASE_LAYOUT", mats)
    C.set_props(obj, "showcase")
    return obj


def build():
    walls = wall_cells()
    occupancy_check(walls)
    mats = KIT.materials()
    build_walls(walls, mats)

    counts = {}
    for key, x, y in BUILDINGS:
        proto = bpy.data.objects[f"PS_ASSET_{key}"]
        n = counts.get(key, 0) + 1
        counts[key] = n
        obj = bpy.data.objects.new(f"PS_SHOW_{key}_{n:02d}", proto.data)      # linked copy: shares the mesh
        cx, cy = footprint_centre(x, y, SIZE[key])
        obj.location = (cx, cy, C.GRID_TOP_Z)
        # Defences in the back half face the centre; everything else faces the main camera.
        if key in ("cannon", "air_defense", "generic_defense", "archer_tower") and y < 21:
            obj.rotation_euler.z = math.pi
        C.coll("SHOWCASE_LAYOUT").objects.link(obj)
        C.set_props(obj, "showcase")
        obj["ps_asset"] = key

    extra_kits = {"windmill": KIT.windmill, "cottage_blue": lambda: KIT.cottage(roof="roof_blue", seed=31)}
    extra_meshes = {}
    for key, x, y in EXTRAS:
        if key not in extra_meshes:
            kit = extra_kits[key]()
            bmesh.ops.scale(kit.bm, vec=(1, 1, 1.35), verts=kit.bm.verts)
            mesh_obj = C.new_mesh_object(f"_mesh_{key}", kit.bm, "RENDER_ONLY", mats)
            extra_meshes[key] = mesh_obj.data
            bpy.data.objects.remove(mesh_obj)
        n = counts.get(key, 0) + 1
        counts[key] = n
        obj = bpy.data.objects.new(f"PS_SHOW_{key}_{n:02d}", extra_meshes[key])
        cx, cy = footprint_centre(x, y, EXTRA_SIZE[key])
        obj.location = (cx, cy, C.GRID_TOP_Z)
        C.coll("SHOWCASE_LAYOUT").objects.link(obj)
        C.set_props(obj, "showcase")

    # Small obstacles on the lawn (trees, rocks, bushes) using the island's own prop builders.
    import random
    rng = random.Random(44)
    bm = bmesh.new()
    for x, y, kind in OBSTACLES:
        cx, cy, z = C.tile_to_world(x, y)
        if kind == "tree":
            part = ISLAND.broadleaf(rng, 0.42) if rng.random() < 0.5 else ISLAND.pine(rng, 0.5)
        elif kind == "rock":
            part = ISLAND.rock_mesh(rng, 0.08)
            ISLAND.face_colour(part, part.faces, ISLAND.LIN["rock_a"])
        else:
            part = ISLAND.bush(rng, 0.08)
        bmesh.ops.transform(part, matrix=Matrix.Translation((cx, cy, z)), verts=part.verts)
        ISLAND.merge(bm, part)
    obs = C.new_mesh_object("PS_SHOW_Obstacles", bm, "SHOWCASE_LAYOUT", [bpy.data.materials["M_Nature_VCol"]])
    C.set_props(obs, "showcase")
    print(f"[showcase] placed: {counts}, wall tiles: {len(walls)}")
