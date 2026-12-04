"""
blender/bp_30_assets.py - W5 asset kit: nine ORIGINAL building prototypes.

v2 (user direction 2026-12-04): eight prototypes are now detailed fantasy models from bp_32_fantasy_kit.py
(vertex-coloured stone, wood, roofs, iron; front faces -Y). Only "unknown" keeps the amber hologram, because it is
a UI state (low-confidence detection), not a building. The v1 holo-block builders below remain for reference.

In:   the W4 scene (grid exists), contracts/scene_contract.json footprints.
Out:  PS_ASSET_<key> prototypes at the world origin (origin at bottom centre, facing +Y, transforms applied,
      two materials: slot 0 M_Stone_Holo body, slot 1 M_Holo_Cyan_Edge glowing edges; the unknown marker uses
      M_Uncertain_Amber), a render-only labelled lineup + PS_RENDER_LineupCam, and art/ASSET_MANIFEST.json.
Used by: bp_80_export.py (battlefield GLB), frontend three/Battlefield.tsx (clones one per detected fact).

All silhouettes are our own design from simple shared parts (make_base, make_crenels, make_barrel ...).
No game models, textures or icons were used or traced. Budget: <= 1500 triangles (walls <= 200).
"""

import json
import math
from datetime import date

import bmesh
import bpy
from mathutils import Matrix

import bp_common as C
import bp_32_fantasy_kit as KIT

STONE, EDGE = 0, 1


def footprint_width(key):
    return C.CONTRACT["asset_footprint_tiles"][key] * C.T - 0.02


# ---------------------------------------------------------------- shared parts

def add(target, part, mat_index, matrix=None):
    """Merge a bmesh part into target with a material slot, optionally transformed."""
    if matrix is not None:
        bmesh.ops.transform(part, matrix=matrix, verts=part.verts)
    for face in part.faces:
        face.material_index = mat_index
    mesh = bpy.data.meshes.new("_part")
    part.to_mesh(mesh)
    part.free()
    target.from_mesh(mesh)
    bpy.data.meshes.remove(mesh)


def cyl(r, z0, h, seg=8, r_top=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r_top is None else r_top, depth=h)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, z0 + h / 2))
    return bm


def box(sx, sy, sz, cx=0.0, cy=0.0, z0=0.0):
    return C.bm_box(sx, sy, sz, centre=(cx, cy, z0 + sz / 2))


def make_base(bm, w, h=0.05):
    """Square plinth filling the footprint, with a glowing edge band on top."""
    add(bm, box(w, w, h), STONE)
    # QC W5: a thin glowing outline frame, not a full glowing plate.
    t = 0.014
    for sx, sy, cx, cy in ((w, t, 0, w / 2 - t / 2), (w, t, 0, -w / 2 + t / 2),
                           (t, w, w / 2 - t / 2, 0), (t, w, -w / 2 + t / 2, 0)):
        add(bm, box(sx + 0.004, sy + 0.004, 0.008, cx, cy, h - 0.002), EDGE)
    return h


def make_crenels(bm, radius, z0, count=8, size=0.06):
    for i in range(count):
        a = 2 * math.pi * i / count
        add(bm, box(size, size, size * 1.1, radius * math.cos(a), radius * math.sin(a), z0), STONE)


def make_barrel(bm, r, length, z, y_start=0.0, tilt_deg=0.0, x=0.0):
    """A tube pointing along +Y (tilted up by tilt_deg), with an edge ring at the muzzle."""
    tube = cyl(r, 0.0, length, seg=8)
    ring = cyl(r * 1.25, length - 0.02, 0.02, seg=8)
    rot = Matrix.Rotation(math.radians(-90 + tilt_deg), 4, "X")
    move = Matrix.Translation((x, y_start, z))
    add(bm, tube, STONE, move @ rot)
    add(bm, ring, EDGE, move @ rot)


def edge_ring(bm, r, z, seg=16, t=0.012):
    add(bm, C.bm_annulus(r - t, r + 0.004, z, t, segments=seg), EDGE)


# ---------------------------------------------------------------- the nine prototypes

def make_town_hall(bm):
    w = footprint_width("town_hall")
    z = make_base(bm, w)
    add(bm, box(0.66, 0.66, 0.36, z0=z), STONE)                      # keep, step 1
    add(bm, box(0.68, 0.68, 0.014, z0=z + 0.35), EDGE)
    for sx in (-1, 1):                                                # four corner buttresses
        for sy in (-1, 1):
            add(bm, box(0.15, 0.15, 0.48, sx * 0.33, sy * 0.33, z), STONE)
            add(bm, cyl(0.06, z + 0.48, 0.12, seg=4, r_top=0.0), EDGE,
                Matrix.Translation((sx * 0.33, sy * 0.33, 0)))
    add(bm, box(0.44, 0.44, 0.26, z0=z + 0.36), STONE)               # step 2
    add(bm, box(0.46, 0.46, 0.014, z0=z + 0.61), EDGE)
    add(bm, cyl(0.12, z + 0.62, 0.38, seg=8, r_top=0.02), STONE)      # central spire
    add(bm, cyl(0.035, z + 0.98, 0.08, seg=6, r_top=0.0), EDGE)
    add(bm, box(0.14, 0.03, 0.2, 0, 0.335, z), EDGE)                  # gate facing +Y


def make_archer_tower(bm):
    w = footprint_width("archer_tower")
    z = make_base(bm, w)
    add(bm, cyl(0.22, z, 0.72, seg=8, r_top=0.17), STONE)             # tall tapered shaft
    edge_ring(bm, 0.21, z + 0.25, seg=8)
    add(bm, cyl(0.26, z + 0.72, 0.07, seg=8), STONE)                  # open top platform
    edge_ring(bm, 0.265, z + 0.785, seg=8)
    make_crenels(bm, 0.22, z + 0.79, count=8, size=0.07)
    add(bm, box(0.05, 0.02, 0.12, 0, 0.19, z + 0.45), EDGE)           # arrow slit facing +Y


def make_cannon(bm):
    w = footprint_width("cannon")
    z = make_base(bm, w)
    add(bm, cyl(0.31, z, 0.12, seg=16, r_top=0.29), STONE)            # low round emplacement
    edge_ring(bm, 0.29, z + 0.12, seg=16)
    add(bm, cyl(0.17, z + 0.12, 0.12, seg=12, r_top=0.15), STONE)     # turret drum
    make_barrel(bm, 0.055, 0.34, z + 0.19, y_start=0.02, tilt_deg=8)  # one short barrel


def make_air_defense(bm):
    w = footprint_width("air_defense")
    z = make_base(bm, w)
    add(bm, cyl(0.30, z, 0.14, seg=8, r_top=0.26), STONE)             # squat octagonal base
    edge_ring(bm, 0.26, z + 0.14, seg=8)
    add(bm, box(0.26, 0.22, 0.12, z0=z + 0.14), STONE)                # launcher mount
    for dx in (-0.055, 0.055):                                        # 2x2 launcher tubes angled up
        for dz in (0.0, 0.09):
            make_barrel(bm, 0.04, 0.36, z + 0.24 + dz, y_start=-0.08, tilt_deg=35, x=dx)


def make_inferno_tower(bm):
    w = footprint_width("inferno_tower")
    z = make_base(bm, w)
    add(bm, cyl(0.15, z, 0.52, seg=6, r_top=0.10), STONE)             # slim hex tower
    edge_ring(bm, 0.12, z + 0.3, seg=6)
    for i in range(3):                                                # three prongs holding the cage
        a = 2 * math.pi * i / 3
        add(bm, box(0.03, 0.03, 0.26, 0.11 * math.cos(a), 0.11 * math.sin(a), z + 0.5), STONE)
    edge_ring(bm, 0.12, z + 0.74, seg=12)                             # cage ring
    edge_ring(bm, 0.12, z + 0.58, seg=12)
    crystal = cyl(0.07, z + 0.66, 0.1, seg=4, r_top=0.0)              # floating crystal (octahedron)
    add(bm, crystal, EDGE)
    add(bm, cyl(0.0, z + 0.56, 0.1, seg=4, r_top=0.07), EDGE)


def make_wall(bm):
    w = footprint_width("wall") + 0.02                                # walls touch neighbours
    add(bm, box(w, w, 0.17), STONE)
    add(bm, box(w * 0.86, w * 0.86, 0.03, z0=0.17), STONE)
    add(bm, box(w + 0.004, w + 0.004, 0.01, z0=0.165), EDGE)


def make_unknown(bm):
    # Translucent amber hexagonal prism with a floating "?" ring (slot 0 is amber for this asset).
    add(bm, cyl(0.2, 0.0, 0.3, seg=6), STONE)
    edge_ring(bm, 0.2, 0.3, seg=6)
    add(bm, C.bm_annulus(0.19, 0.22, 0.45, 0.02, segments=24), EDGE)  # floating ring
    q = C.bm_annulus(0.05, 0.075, 0.0, 0.025, segments=12, start_deg=-90, sweep_deg=270)
    add(bm, q, EDGE, Matrix.Translation((0, 0, 0.62)) @ Matrix.Rotation(math.radians(90), 4, "X"))
    add(bm, box(0.025, 0.025, 0.05, 0, 0, 0.5), EDGE)                 # stem
    add(bm, box(0.03, 0.03, 0.03, 0, 0, 0.44), EDGE)                  # dot


def make_generic_defense(bm):
    w = footprint_width("generic_defense")
    z = make_base(bm, w)
    add(bm, box(0.48, 0.48, 0.16, z0=z), STONE)                       # square base
    add(bm, box(0.5, 0.5, 0.012, z0=z + 0.155), EDGE)
    add(bm, cyl(0.17, z + 0.16, 0.16, seg=8), STONE)                  # stubby turret
    make_barrel(bm, 0.045, 0.2, z + 0.26, y_start=0.08, tilt_deg=5)


def make_generic_building(bm):
    w = footprint_width("generic_building")
    z = make_base(bm, w)
    add(bm, box(0.5, 0.46, 0.26, z0=z), STONE)                        # hut box
    roof = bmesh.new()                                                # sloped roof: a prism along X
    pts = [(-0.29, -0.27, 0), (0.29, -0.27, 0), (0.29, 0.27, 0), (-0.29, 0.27, 0), (-0.29, 0, 0.2), (0.29, 0, 0.2)]
    v = [roof.verts.new(p) for p in pts]
    for f in ((v[0], v[1], v[5], v[4]), (v[2], v[3], v[4], v[5]), (v[0], v[4], v[3]), (v[1], v[2], v[5]),
              (v[0], v[3], v[2], v[1])):
        roof.faces.new(f)
    bmesh.ops.translate(roof, verts=roof.verts, vec=(0, 0, z + 0.26))
    add(bm, roof, STONE)
    add(bm, box(0.6, 0.02, 0.012, 0, 0, z + 0.455), EDGE)             # ridge line
    add(bm, box(0.1, 0.02, 0.15, 0, 0.235, z), EDGE)                  # door facing +Y


BUILDERS = {
    "town_hall": make_town_hall,
    "archer_tower": make_archer_tower,
    "cannon": make_cannon,
    "air_defense": make_air_defense,
    "inferno_tower": make_inferno_tower,
    "wall": make_wall,
    "unknown": make_unknown,
    "generic_defense": make_generic_defense,
    "generic_building": make_generic_building,
}


def triangle_count(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def build_lineup(prototypes):
    """Render-only: copies of each prototype in a row on the grid, labelled, with their own camera."""
    keys = list(BUILDERS.keys())
    spacing = 1.15
    x0 = -spacing * (len(keys) - 1) / 2
    label_mat = C.material("M_Label", "#DDEBFF", emission_hex="#DDEBFF", emission_strength=1.2)
    for i, key in enumerate(keys):
        proto = prototypes[key]
        copy = proto.copy()            # linked duplicate: same mesh
        copy.name = f"PS_RENDER_Lineup_{key}"
        copy.hide_render = False
        copy.location = (x0 + i * spacing, 0.6, C.GRID_TOP_Z)
        C.coll("RENDER_LINEUP").objects.link(copy)
        curve = bpy.data.curves.new(f"PS_RENDER_Label_{key}", type="FONT")
        curve.body = key.replace("_", " ")
        curve.size = 0.13
        curve.align_x = "CENTER"
        label = bpy.data.objects.new(f"PS_RENDER_Label_{key}", curve)
        label.location = (x0 + i * spacing, -0.05, C.GRID_TOP_Z + 0.02)
        label.rotation_euler = (math.radians(50), 0, 0)
        label.data.materials.append(label_mat)
        C.coll("RENDER_LINEUP").objects.link(label)
    cam_data = bpy.data.cameras.new("PS_RENDER_LineupCam")
    cam_data.lens = 26
    cam = bpy.data.objects.new("PS_RENDER_LineupCam", cam_data)
    cam.location = (0, -7.4, 3.6)
    C.coll("RENDER_ONLY").objects.link(cam)
    C.look_at(cam, (0, 0.5, C.GRID_TOP_Z + 0.25))


def build():
    mats = C.material_library()
    amber_body = C.material("M_Uncertain_Amber", C.COLOURS["uncertain"], emission_hex=C.COLOURS["uncertain"],
                            emission_strength=1.2, alpha=0.45)
    prototypes = {}
    manifest = []
    kit_mats = KIT.materials()
    for key, builder in BUILDERS.items():
        name = f"PS_ASSET_{key}"
        collection = "BATTLEFIELD_WALLS" if key == "wall" else "BATTLEFIELD_BUILDINGS"
        if key in KIT.BUILDERS:
            kit = KIT.BUILDERS[key]()
            # QC W5b: strategy-view proportions - heights exaggerated so buildings read from the main camera.
            bmesh.ops.scale(kit.bm, vec=(1, 1, 1.2 if key == "wall" else 1.35), verts=kit.bm.verts)
            bmesh.ops.recalc_face_normals(kit.bm, faces=kit.bm.faces)
            obj = C.new_mesh_object(name, kit.bm, collection, kit_mats)
            builder = KIT.BUILDERS[key]
        else:
            bm = bmesh.new()
            builder(bm)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            obj = C.new_mesh_object(name, bm, collection, [amber_body, mats["M_Uncertain_Amber"]])
        C.set_props(obj, "asset_prototype")
        obj["ps_asset"] = key
        obj["ps_footprint"] = C.CONTRACT["asset_footprint_tiles"][key]
        obj.hide_render = True            # prototypes stay at the origin; the web app places copies
        prototypes[key] = obj
        tris = triangle_count(obj)
        budget = {"wall": 300, "town_hall": 6000}.get(key, 2500)   # v2 budgets (detailed models)
        status = "OK" if tris <= budget else "OVER BUDGET"
        print(f"[asset] {name:28s} tris={tris:5d} budget={budget} {status}")
        manifest.append({
            "object": name, "origin": "procedural",
            "script": f"{builder.__module__}.py:{builder.__name__}",
            "source_url": None, "author": "Proofstrike team", "licence": "own work",
            "licence_checked": date.today().isoformat(), "triangles": tris,
            "materials": [m.name for m in obj.data.materials], "in_glb": "proofstrike_battlefield.glb",
        })
    build_lineup(prototypes)
    out = C.ROOT / "art" / "ASSET_MANIFEST.json"
    out.write_text(json.dumps({"assets": manifest, "external_assets": []}, indent=2), encoding="utf-8")
    print(f"[manifest] {out}")
