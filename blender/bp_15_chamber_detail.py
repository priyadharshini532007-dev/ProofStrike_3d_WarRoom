"""
blender/bp_15_chamber_detail.py - v2 chamber architecture, lighting and holographic effects (PRIORITY 3, 2026-12-04).

In:   called from bp_10_blockout.build() after the base chamber (wall ring r28, 20 supports, ceiling at z14, oculus r8).
Out:  PS_ENV_Gallery (balcony walkway at z 5.2 with fascia + railing), PS_ENV_GalleryLights, PS_ENV_Pilasters
      (column plinths, capitals, brackets), PS_ENV_ColumnLights, PS_ENV_WallInsets (recessed panels),
      PS_ENV_WallScreens + PS_ENV_WallScreenChrome (panoramic screens, chrome only), PS_ENV_CeilingTier,
      PS_ENV_CeilingLights, PS_ENV_OculusSky, PS_ENV_FloorInlays, PS_ENV_FloorLights, PS_ENV_LightShaft,
      PS_ENV_HoloHalo (static rings above the island), PS_ENV_Motes; lights PS_LGT_Oculus, PS_LGT_Uplight_NN.
Used by: bp_80_export.py (environment GLB), renders.

Nothing here represents agent activity: screens show frame/grid chrome only, rings and motes are static decor.
"""

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

import bp_common as C

WALL_R = 28.0
PANELS = 20
STEP = 360.0 / PANELS
GALLERY_Z = 5.2


def rot(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Z")


def place(bm, matrix):
    bmesh.ops.transform(bm, matrix=matrix, verts=bm.verts)
    return bm


def mats_v2():
    return {
        "inset": C.material("M_Wall_Inset", "#101C33", metallic=0.45, roughness=0.45),
        "gallery": C.material("M_Gallery", "#1C2639", metallic=0.7, roughness=0.35),
        "pilaster": C.material("M_Pilaster", "#2A354B", metallic=0.75, roughness=0.3),
        "strip": C.material("M_Column_Light", "#7FE3FF", emission_hex="#5FD6FF", emission_strength=2.2),
        "screen": C.material("M_Wall_Screen", "#06121F", roughness=0.1, emission_hex="#1B7FB0",
                             emission_strength=0.35, alpha=0.7),
        "chrome": C.material("M_Wall_Screen_Chrome", "#19E6FF", emission_hex="#19E6FF", emission_strength=0.9,
                             alpha=0.5),
        "sky": C.material("M_Oculus_Sky", "#0B2546", emission_hex="#1E5C9A", emission_strength=1.2),
        "shaft": C.material("M_Light_Shaft", "#BFE8FF", emission_hex="#9FDCFF", emission_strength=0.25, alpha=0.018),
        "halo": C.material("M_Holo_Halo", "#19E6FF", emission_hex="#19E6FF", emission_strength=1.2, alpha=0.35),
        "mote": C.material("M_Mote", "#9FEFFF", emission_hex="#9FEFFF", emission_strength=1.0),
        "floor_light": C.material("M_Floor_Light", "#9FDFFF", emission_hex="#7FD8FF", emission_strength=3.0),
    }


def obj(name, bm, mat, role):
    o = C.new_mesh_object(name, bm, "PROOFSTRIKE_ENVIRONMENT", [mat])
    C.set_props(o, role)
    return o


def build_gallery(M, lib):
    walk = C.bm_annulus(25.4, WALL_R, GALLERY_Z, 0.22, segments=160)
    fascia = C.bm_annulus(25.25, 25.45, GALLERY_Z - 0.35, 0.57, segments=160)
    C.bm_merge(walk, fascia)
    for i in range(PANELS):                                       # brackets under the walkway at every support
        br = C.bm_box(2.4, 0.4, 0.6, centre=(26.6, 0, GALLERY_Z - 0.4))
        C.bm_merge(walk, place(br, rot(i * STEP)))
    obj("PS_ENV_Gallery", walk, M["gallery"], "gallery")
    rail = C.bm_annulus(25.32, 25.4, GALLERY_Z + 1.0, 0.06, segments=160)
    for i in range(80):
        post = C.bm_box(0.06, 0.06, 1.0, centre=(25.36, 0, GALLERY_Z + 0.72))
        C.bm_merge(rail, place(post, rot(i * 4.5)))
    obj("PS_ENV_GalleryRail", rail, lib["M_Metal_Trim"], "gallery_rail")
    lights = C.bm_annulus(25.2, 25.24, GALLERY_Z - 0.2, 0.06, segments=160)       # fascia light line
    C.bm_merge(lights, C.bm_annulus(25.3, 25.33, GALLERY_Z + 1.06, 0.02, segments=160))
    obj("PS_ENV_GalleryLights", lights, M["strip"], "light_line")


def build_columns(M):
    body = bmesh.new()
    strips = bmesh.new()
    for i in range(PANELS):
        a = i * STEP
        r = WALL_R - 0.2
        parts = [C.bm_box(1.5, 1.3, 0.6, centre=(r - 0.1, 0, 0.3)),             # plinth
                 C.bm_box(1.35, 1.2, 0.3, centre=(r - 0.1, 0, GALLERY_Z + 1.4)),  # mid capital at the gallery
                 C.bm_box(1.4, 1.25, 0.5, centre=(r - 0.1, 0, 13.4))]            # top capital
        for p in parts:
            C.bm_merge(body, place(p, rot(a)))
        for z0, z1 in ((0.7, GALLERY_Z - 0.5), (GALLERY_Z + 1.7, 13.0)):
            s = C.bm_box(0.08, 0.12, z1 - z0, centre=(r - 0.52, 0, (z0 + z1) / 2))
            C.bm_merge(strips, place(s, rot(a)))
    obj("PS_ENV_Pilasters", body, M["pilaster"], "pilaster")
    obj("PS_ENV_ColumnLights", strips, M["strip"], "light_line")


def build_wall_insets(M):
    bm = bmesh.new()
    for i in range(PANELS):
        start = i * STEP + 2.6
        sweep = STEP - 5.2
        for z0, h in ((0.9, GALLERY_Z - 1.5), (GALLERY_Z + 1.9, 13.0 - GALLERY_Z - 2.3)):
            C.bm_merge(bm, C.bm_annulus(WALL_R - 0.12, WALL_R - 0.02, z0, h, segments=4, start_deg=start, sweep_deg=sweep))
            # horizontal seam lines on each inset
            for k in range(1, 4):
                C.bm_merge(bm, C.bm_annulus(WALL_R - 0.16, WALL_R - 0.11, z0 + h * k / 4, 0.03, segments=4,
                                            start_deg=start, sweep_deg=sweep))
    obj("PS_ENV_WallInsets", bm, M["inset"], "wall_inset")


def build_wall_screens(M):
    """Three panoramic curved screens above the gallery behind the far stations (chrome only, no data)."""
    screens, chrome = bmesh.new(), bmesh.new()
    for centre_deg in (90.0, 162.0, 18.0):
        start, sweep = centre_deg - 15.5, 31.0
        r = WALL_R - 0.35
        z0, h = GALLERY_Z + 2.3, 4.6
        C.bm_merge(screens, C.bm_annulus(r, r + 0.05, z0, h, segments=24, start_deg=start, sweep_deg=sweep))
        C.bm_merge(chrome, C.bm_annulus(r - 0.03, r, z0 + h - 0.25, 0.08, segments=24, start_deg=start + 0.5,
                                        sweep_deg=sweep - 1.0))
        for k in range(1, 9):
            C.bm_merge(chrome, C.bm_annulus(r - 0.02, r, z0 + 0.3 + 0.45 * k, 0.012, segments=24,
                                            start_deg=start + 1.0, sweep_deg=sweep - 2.0))
        for k in range(13):
            a = start + 1.0 + (sweep - 2.0) * k / 12
            v = C.bm_box(0.012, 0.03, h - 0.6, centre=(r - 0.02, 0, z0 + h / 2 - 0.05))
            C.bm_merge(chrome, place(v, rot(a)))
        for a in (start, start + sweep):                     # frame posts
            C.bm_merge(chrome, place(C.bm_box(0.12, 0.08, h + 0.2, centre=(r - 0.03, 0, z0 + h / 2)), rot(a)))
    obj("PS_ENV_WallScreens", screens, M["screen"], "wall_screen")
    obj("PS_ENV_WallScreenChrome", chrome, M["chrome"], "wall_screen_chrome")


def build_ceiling(M, lib):
    tier = C.bm_annulus(8.6, 24.0, 13.1, 0.3, segments=128)
    C.bm_merge(tier, C.bm_annulus(8.0, 9.4, 12.7, 0.4, segments=96))
    obj("PS_ENV_CeilingTier", tier, lib["M_Metal_Dark"], "ceiling_tier")
    lights = bmesh.new()
    for i in range(PANELS):
        strip = C.bm_box(14.0, 0.08, 0.04, centre=(9.6 + 7.0, 0, 13.06))
        C.bm_merge(lights, place(strip, rot(i * STEP + STEP / 2)))
    C.bm_merge(lights, C.bm_annulus(23.9, 24.05, 13.05, 0.05, segments=128))
    C.bm_merge(lights, C.bm_annulus(9.35, 9.45, 12.65, 0.05, segments=96))
    obj("PS_ENV_CeilingLights", lights, M["strip"], "light_line")
    obj("PS_ENV_OculusSky", C.bm_cylinder(8.0, 14.4, 0.05, segments=96), M["sky"], "oculus_sky")
    shaft = bmesh.new()
    bmesh.ops.create_cone(shaft, cap_ends=False, segments=48, radius1=9.2, radius2=7.7, depth=12.0)
    bmesh.ops.translate(shaft, verts=shaft.verts, vec=(0, 0, 2.4 + 6.0))
    obj("PS_ENV_LightShaft", shaft, M["shaft"], "light_shaft")


def build_floor(M, lib):
    inlays = bmesh.new()
    for i in range(24):
        a = i * 15.0 + 7.5
        s = C.bm_box(9.0, 0.07, 0.012, centre=(16.5 + 4.5, 0, 0.0))
        C.bm_merge(inlays, place(s, rot(a)))
    for r in (18.5, 23.6):
        C.bm_merge(inlays, C.bm_annulus(r, r + 0.12, 0.0, 0.012, segments=160))
    obj("PS_ENV_FloorInlays", inlays, lib["M_Metal_Trim"], "floor_detail")
    dots = bmesh.new()
    for i in range(72):
        a = math.radians(i * 5.0)
        d = C.bm_cylinder(0.09, 0.0, 0.02, segments=8)
        C.bm_merge(dots, place(d, Matrix.Translation((23.0 * math.cos(a), 23.0 * math.sin(a), 0))))
    obj("PS_ENV_FloorLights", dots, M["floor_light"], "floor_light")


def build_holo(M):
    halo = bmesh.new()
    for r, z in ((9.9, 12.1), (10.6, 12.35)):     # QC: up under the ceiling tier, out of the main view
        C.bm_merge(halo, C.bm_annulus(r, r + 0.05, z, 0.02, segments=128))
    for i in range(36):                                               # tick marks on the lower ring
        t = C.bm_box(0.35 if i % 3 == 0 else 0.18, 0.04, 0.02, centre=(9.9 - 0.2, 0, 12.1))
        C.bm_merge(halo, place(t, rot(i * 10.0)))
    obj("PS_ENV_HoloHalo", halo, M["halo"], "holo_halo")
    rng = random.Random(9)
    motes = bmesh.new()
    for _ in range(90):                      # QC: 220 read as noise
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(9.5, 25.0)
        z = rng.uniform(1.5, 11.5)
        m = bmesh.new()
        bmesh.ops.create_icosphere(m, subdivisions=0, radius=rng.uniform(0.012, 0.022))
        bmesh.ops.translate(m, verts=m.verts, vec=(r * math.cos(a), r * math.sin(a), z))
        C.bm_merge(motes, m)
    obj("PS_ENV_Motes", motes, M["mote"], "motes")


def build_lights():
    for i in range(10):
        a = math.radians(i * 36.0)
        d = bpy.data.lights.new(f"PS_LGT_Uplight_{i:02d}", type="SPOT")
        d.energy = 500
        d.color = (0.5, 0.78, 1.0)
        d.spot_size = math.radians(40)
        d.spot_blend = 0.6
        o = bpy.data.objects.new(f"PS_LGT_Uplight_{i:02d}", d)
        o.location = (26.2 * math.cos(a), 26.2 * math.sin(a), 0.4)
        C.coll("LIGHTING").objects.link(o)
        C.look_at(o, (27.9 * math.cos(a), 27.9 * math.sin(a), 9.0))
    d = bpy.data.lights.new("PS_LGT_Oculus", type="SPOT")
    d.energy = 3500
    d.color = (0.72, 0.86, 1.0)
    d.spot_size = math.radians(55)
    d.spot_blend = 0.8
    d.shadow_soft_size = 2.0
    o = bpy.data.objects.new("PS_LGT_Oculus", d)
    o.location = (0, 0, 15.5)
    C.coll("LIGHTING").objects.link(o)
    C.look_at(o, (0, 0, 0))


def build(lib):
    M = mats_v2()
    build_gallery(M, lib)
    build_columns(M)
    build_wall_insets(M)
    build_wall_screens(M)
    build_ceiling(M, lib)
    build_floor(M, lib)
    build_holo(M)
    build_lights()
