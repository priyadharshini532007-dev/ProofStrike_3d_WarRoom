"""
blender/bp_20_battlefield.py - W4 central holographic battlefield.

In:   the W3 scene (PS_BF_Platform exists; PS_BLOCK_Battlefield stand-in is removed here).
Out:  PS_BF_HoloBase, PS_BF_HoloRings, PS_BF_Terrain, PS_BF_Grid, PS_BF_EdgeGlow, PS_HOOK_BF_Origin,
      effect templates PS_FX_ScanBeam, PS_FX_ScannerRing, PS_FX_RangeRing, PS_FX_RouteTube, PS_FX_RiskDisc,
      and the camera PS_CAM_Battlefield.
Used by: bp_30_assets.py (buildings sit on the grid), bp_35_showcase.py, bp_80_export.py (battlefield GLB),
         frontend three/Battlefield.tsx (attaches instances under PS_HOOK_BF_Origin with tileToWorld).

Layers bottom to top (PART 7): platform -> holo base (0.25 m above it) -> terrain -> grid (top at 1.75 m)
-> edge glow. Every pattern is real geometry because procedural textures do not export to glTF.
"""

import math

import bmesh
import bpy

import bp_common as C
import bp_22_island as ISLAND

HALF = C.GRID_SIZE / 2          # 5.28 m
HOLO_Z = 0.32                   # v2: projector disc on the 0.30 m plinth, under the floating island
TERRAIN_TOP = C.GRID_TOP_Z - 0.05   # QC W4: relief (max +0.035) must stay below the grid lines


def terrain_height(u, v):
    """Gentle deterministic relief (u, v in -1..1), fading to zero at the edges so the grid border stays flat."""
    fade = (1 - u * u) * (1 - v * v)
    h = 0.5 * math.sin(3.1 * u + 0.7) * math.cos(2.3 * v - 0.4) + 0.3 * math.sin(5.7 * u * v + 1.3)
    return 0.035 * h * fade


def build_holo_base(mats):
    disc = C.new_mesh_object("PS_BF_HoloBase", C.bm_cylinder(7.05, HOLO_Z, 0.02, segments=128),
                             "CENTRAL_BATTLEFIELD", [mats["M_Holo_Cyan"]])
    C.set_props(disc, "holo_base")
    # Concentric rings and radial ticks on the projection layer.
    bm = bmesh.new()
    for r in (6.2, 6.65):
        C.bm_merge(bm, C.bm_annulus(r, r + 0.025, HOLO_Z + 0.02, 0.006, segments=128))
    mathutils = __import__("mathutils")
    for i in range(72):
        a = math.radians(i * 5)
        length = 0.35 if i % 6 == 0 else 0.15
        tick = C.bm_box(length, 0.02, 0.006, centre=(6.95 - length / 2, 0, HOLO_Z + 0.023))
        bmesh.ops.rotate(tick, verts=tick.verts, cent=(0, 0, 0), matrix=mathutils.Matrix.Rotation(a, 3, "Z"))
        C.bm_merge(bm, tick)
    C.set_props(C.new_mesh_object("PS_BF_HoloRings", bm, "CENTRAL_BATTLEFIELD", [mats["M_Grid_Line"]]), "holo_rings")


def build_terrain(mats):
    bm = bmesh.new()
    n = C.TILES
    verts = []
    for j in range(n + 1):
        row = []
        for i in range(n + 1):
            u = -1 + 2 * i / n
            v = -1 + 2 * j / n
            x = -HALF + C.GRID_SIZE * i / n
            y = HALF - C.GRID_SIZE * j / n
            row.append(bm.verts.new((x, y, TERRAIN_TOP + terrain_height(u, v))))
        verts.append(row)
    for j in range(n):
        for i in range(n):
            bm.faces.new((verts[j][i], verts[j + 1][i], verts[j + 1][i + 1], verts[j][i + 1]))
    # A thin slab underneath so the terrain has a visible edge thickness.
    C.bm_merge(bm, C.bm_box(C.GRID_SIZE, C.GRID_SIZE, 0.06, centre=(0, 0, TERRAIN_TOP - 0.05)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    terrain = C.new_mesh_object("PS_BF_Terrain", bm, "CENTRAL_BATTLEFIELD", [mats["M_Terrain_Holo"]])
    C.set_props(terrain, "terrain")


def build_grid(mats):
    major = C.material("M_Grid_Major", C.COLOURS["scout"], emission_hex=C.COLOURS["scout"],
                       emission_strength=0.45, alpha=0.2)
    field = C.material("M_Grid_Field", C.COLOURS["scout"], emission_hex=C.COLOURS["scout"],
                       emission_strength=0.25, alpha=0.09)   # v2: thin holographic lines over the turf
    bm_minor, bm_major = bmesh.new(), bmesh.new()
    z = C.GRID_TOP_Z + 0.004
    for k in range(C.TILES + 1):
        offset = -HALF + k * C.T
        is_major = k % 11 == 0
        width = 0.018 if is_major else 0.006
        target = bm_major if is_major else bm_minor
        C.bm_merge(target, C.bm_box(width, C.GRID_SIZE + width, 0.006, centre=(offset, 0, z)))
        C.bm_merge(target, C.bm_box(C.GRID_SIZE + width, width, 0.006, centre=(0, offset, z)))
    # One object, two materials: slot 0 minor lines, slot 1 major lines (every 11th tile).
    mesh_major = bpy.data.meshes.new("_major")
    bm_major.to_mesh(mesh_major)
    bm_major.free()
    for poly in mesh_major.polygons:
        poly.material_index = 1
    bm_minor.from_mesh(mesh_major)
    bpy.data.meshes.remove(mesh_major)
    grid = C.new_mesh_object("PS_BF_Grid", bm_minor, "CENTRAL_BATTLEFIELD", [field, major])
    C.set_props(grid, "grid")


def build_edge_glow(mats):
    bm = bmesh.new()
    z = C.GRID_TOP_Z + 0.01
    w = 0.025                            # v2: thin holo frame around the build area
    for sx, sy, cx, cy in ((C.GRID_SIZE + 2 * w, w, 0, HALF + w / 2), (C.GRID_SIZE + 2 * w, w, 0, -HALF - w / 2),
                           (w, C.GRID_SIZE, HALF + w / 2, 0), (w, C.GRID_SIZE, -HALF - w / 2, 0)):
        C.bm_merge(bm, C.bm_box(sx, sy, 0.03, centre=(cx, cy, z)))
    edge = C.new_mesh_object("PS_BF_EdgeGlow", bm, "CENTRAL_BATTLEFIELD", [C.material("M_Holo_Frame", C.COLOURS["scout"], emission_hex=C.COLOURS["scout"], emission_strength=1.6)])
    C.set_props(edge, "edge_glow")


def build_hooks():
    origin = bpy.data.objects.new("PS_HOOK_BF_Origin", None)
    origin.empty_display_type = "ARROWS"
    origin.empty_display_size = 0.5
    # Corner of tile (0,0): tile y=0 is at +Y in Blender (tile_to_world flips y).
    origin.location = (-HALF, HALF, C.GRID_TOP_Z)
    C.coll("CENTRAL_BATTLEFIELD").objects.link(origin)
    C.set_props(origin, "grid_origin")


def build_fx_templates(mats):
    """Hidden templates the web app clones; never shown as agent activity by themselves."""
    beam_mat = C.material("M_Scan_Beam", C.COLOURS["scout"], emission_hex=C.COLOURS["scout"],
                          emission_strength=3.0, alpha=0.3)
    # Scan beam: vertical sheet across the grid; origin on the grid's -X edge so the app sweeps it along +X.
    bm = C.bm_box(0.03, C.GRID_SIZE, 1.1, centre=(0, 0, 0.55))
    beam = C.new_mesh_object("PS_FX_ScanBeam", bm, "HOLOGRAPHIC_EFFECTS", [beam_mat])
    beam.location = (-HALF, 0, C.GRID_TOP_Z)
    C.set_props(beam, "scan_beam", "scout")

    ring = C.new_mesh_object("PS_FX_ScannerRing", C.bm_annulus(9.2, 9.35, -0.02, 0.04, segments=128),
                             "HOLOGRAPHIC_EFFECTS", [mats["M_Holo_Cyan_Edge"]])
    ring.location = (0, 0, C.GRID_TOP_Z + 0.15)
    C.set_props(ring, "scanner_ring", "scout")

    range_ring = C.new_mesh_object("PS_FX_RangeRing", C.bm_annulus(0.985, 1.0, 0.0, 0.01, segments=96),
                                   "HOLOGRAPHIC_EFFECTS", [mats["M_Grid_Line"]])
    C.set_props(range_ring, "range_ring_template")

    tube = bmesh.new()
    bmesh.ops.create_cone(tube, cap_ends=True, segments=12, radius1=0.03, radius2=0.03, depth=1.0)
    bmesh.ops.rotate(tube, verts=tube.verts, cent=(0, 0, 0),
                     matrix=__import__("mathutils").Matrix.Rotation(math.radians(90), 3, "X"))
    route = C.new_mesh_object("PS_FX_RouteTube", tube, "HOLOGRAPHIC_EFFECTS", [mats["M_Route_Violet"]])
    C.set_props(route, "route_template", "tactician")

    risk = C.new_mesh_object("PS_FX_RiskDisc", C.bm_cylinder(1.0, 0.0, 0.01, segments=64),
                             "HOLOGRAPHIC_EFFECTS", [mats["M_Risk_Red"]])
    C.set_props(risk, "risk_template", "critic")

    for obj in (beam, ring, range_ring, route, risk):
        obj.hide_render = True


def build_camera():
    cam_data = bpy.data.cameras.new("PS_CAM_Battlefield")
    cam_data.lens = 30
    cam = bpy.data.objects.new("PS_CAM_Battlefield", cam_data)
    a = math.radians(270)
    cam.location = (0.0, -15.2, 5.9)     # v2: closer, lower battlefield shot that fills the frame with the island
    cam_data.lens = 26
    C.coll("CAMERAS").objects.link(cam)
    C.look_at(cam, (0, 0.6, C.GRID_TOP_Z - 0.45))
    C.set_props(cam, "camera")


def build():
    mats = C.material_library()
    stand_in = bpy.data.objects.get("PS_BLOCK_Battlefield")
    if stand_in:
        bpy.data.objects.remove(stand_in, do_unlink=True)
    build_holo_base(mats)
    ISLAND.build(mats)          # v2: floating island + lawn + water + nature (replaces the flat holo terrain)
    build_grid(mats)
    build_edge_glow(mats)
    build_hooks()
    build_fx_templates(mats)
    build_camera()
