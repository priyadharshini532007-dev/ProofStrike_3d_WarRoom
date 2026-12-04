"""
blender/bp_10_blockout.py - W3 chamber blockout: room shell, central platform, five station pads,
floor rings, key light, main camera.

In:   an empty scene with the PART 2 collections (bp_common.build_collections()).
Out:  PS_ENV_* chamber objects, PS_BF_Platform, PS_ST_<AGENT>_Pad, PS_NET_FloorRing_Inner/Outer,
      PS_LGT_Key, PS_CAM_ThreeQuarter. Later stages add detail on top of these.
Used by: blender/run_all.py (stage "w3"); bp_20_battlefield.py builds on PS_BF_Platform;
         bp_40_stations.py builds on the pads.

Layout is from PART 6: floor r30, wall ring r28 x 14 m with 20 panels + 20 supports, ceiling ring
with an r8 oculus, platform r7.5 top 1.2 m, pads r2.2 on a r13 ring, camera at 270 deg / 24 m / 11 m.
"""

import math

import bmesh
import bpy

import bp_common as C
import bp_15_chamber_detail as DETAIL

WALL_R_IN = 28.0
WALL_T = 0.6
WALL_H = 14.0
PANELS = 20
CEILING_Z = 14.0
OCULUS_R = 8.0
PLATFORM_R = 7.5
PLATFORM_TOP = 0.30   # v2: low projector plinth; the floating island hovers above it (bp_22_island.py)


def build_chamber(mats):
    # Floor disc, slightly below z=0 so its top is the floor plane.
    floor = C.new_mesh_object("PS_ENV_Floor", C.bm_cylinder(30.0, -0.3, 0.3, segments=128),
                              "PROOFSTRIKE_ENVIRONMENT", [mats["M_Floor_Panel"]])
    C.set_props(floor, "floor")

    # Floor panel seams: thin dark rings that give the floor scale.
    bm = bmesh.new()
    for r in (10.5, 17.5, 22.0, 25.5):
        C.bm_merge(bm, C.bm_annulus(r, r + 0.06, 0.0, 0.01, segments=128))
    C.set_props(C.new_mesh_object("PS_ENV_FloorSeams", bm, "PROOFSTRIKE_ENVIRONMENT", [mats["M_Metal_Trim"]]), "floor_detail")

    # Wall ring: 20 panels with gaps where the supports stand.
    step = 360.0 / PANELS
    support_deg = 2.2
    bm = bmesh.new()
    for i in range(PANELS):
        start = i * step + support_deg / 2
        C.bm_merge(bm, C.bm_annulus(WALL_R_IN, WALL_R_IN + WALL_T, 0.0, WALL_H, segments=6,
                                    start_deg=start, sweep_deg=step - support_deg))
    C.set_props(C.new_mesh_object("PS_ENV_WallRing", bm, "PROOFSTRIKE_ENVIRONMENT", [mats["M_Navy_Wall"]]), "wall")

    # Vertical supports between panels, standing slightly proud of the wall.
    bm = bmesh.new()
    for i in range(PANELS):
        a = math.radians(i * step)
        r = WALL_R_IN - 0.2
        support = C.bm_box(1.0, 0.9, WALL_H, centre=(0, 0, WALL_H / 2))
        bmesh.ops.rotate(support, verts=support.verts, cent=(0, 0, 0),
                         matrix=__import__("mathutils").Matrix.Rotation(a, 3, "Z"))
        bmesh.ops.translate(support, verts=support.verts, vec=(r * math.cos(a), r * math.sin(a), 0))
        C.bm_merge(bm, support)
    C.set_props(C.new_mesh_object("PS_ENV_Supports", bm, "PROOFSTRIKE_ENVIRONMENT", [mats["M_Metal_Dark"]]), "support")

    # Recessed light lines on each wall panel (chamber tier: emission 1.5).
    bm = bmesh.new()
    for i in range(PANELS):
        start = i * step + support_deg / 2 + 1.0
        for z in (2.2, 10.8):
            C.bm_merge(bm, C.bm_annulus(WALL_R_IN - 0.03, WALL_R_IN + 0.01, z, 0.08, segments=6,
                                        start_deg=start, sweep_deg=step - support_deg - 2.0))
    # Cove light strip along the wall base (QC round 1: gives the wall a readable foot).
    C.bm_merge(bm, C.bm_annulus(WALL_R_IN - 0.35, WALL_R_IN - 0.05, 0.0, 0.12, segments=160))
    C.set_props(C.new_mesh_object("PS_ENV_WallLights", bm, "PROOFSTRIKE_ENVIRONMENT", [mats["M_Light_Line"]]), "light_line")

    # Ceiling ring with the central oculus, plus radial ribs under it.
    ceiling = C.new_mesh_object("PS_ENV_Ceiling", C.bm_annulus(OCULUS_R, WALL_R_IN + WALL_T, CEILING_Z, 0.6, segments=96),
                                "PROOFSTRIKE_ENVIRONMENT", [mats["M_Navy_Wall"]])
    C.set_props(ceiling, "ceiling")
    bm = bmesh.new()
    mathutils = __import__("mathutils")
    for i in range(PANELS):
        a = math.radians(i * step)
        length = WALL_R_IN - OCULUS_R
        rib = C.bm_box(length, 0.5, 0.7, centre=(OCULUS_R + length / 2, 0, CEILING_Z - 0.35))
        bmesh.ops.rotate(rib, verts=rib.verts, cent=(0, 0, 0), matrix=mathutils.Matrix.Rotation(a, 3, "Z"))
        C.bm_merge(bm, rib)
    C.set_props(C.new_mesh_object("PS_ENV_CeilingRibs", bm, "PROOFSTRIKE_ENVIRONMENT", [mats["M_Metal_Dark"]]), "ceiling_rib")
    oculus = C.new_mesh_object("PS_ENV_OculusRing", C.bm_annulus(OCULUS_R - 0.15, OCULUS_R, CEILING_Z - 0.05, 0.1, segments=96),
                               "PROOFSTRIKE_ENVIRONMENT", [mats["M_Light_Line"]])
    C.set_props(oculus, "light_line")


def build_platform(mats):
    bm = C.bm_cylinder(PLATFORM_R, 0.0, PLATFORM_TOP, segments=96)
    C.bm_merge(bm, C.bm_cylinder(PLATFORM_R + 0.8, 0.0, 0.20, segments=96))  # step 1
    C.bm_merge(bm, C.bm_cylinder(PLATFORM_R + 1.6, 0.0, 0.10, segments=96))  # step 2
    platform = C.new_mesh_object("PS_BF_Platform", bm, "CENTRAL_BATTLEFIELD", [mats["M_Metal_Dark"]])
    C.set_props(platform, "platform")
    inlay = C.new_mesh_object("PS_BF_PlatformInlay",
                              C.bm_annulus(PLATFORM_R - 0.35, PLATFORM_R - 0.2, PLATFORM_TOP, 0.02, segments=96),
                              "CENTRAL_BATTLEFIELD", [mats["M_Holo_Cyan_Edge"]])
    C.set_props(inlay, "platform_inlay")


def build_floor_rings(mats):
    idle = C.material("M_Conduit_Idle", C.COLOURS["metal"], metallic=0.5, roughness=0.4,
                      emission_hex=C.COLOURS["scout"], emission_strength=0.6)
    # QC round 1 fix: inner ring moved out from the platform's bottom step (r9.1) to avoid a double band.
    for name, r in (("PS_NET_FloorRing_Inner", 10.4), ("PS_NET_FloorRing_Outer", 15.8)):
        ring = C.new_mesh_object(name, C.bm_annulus(r, r + 0.22, 0.0, 0.03, segments=128),
                                 "DATA_INFRASTRUCTURE", [idle])
        C.set_props(ring, "floor_ring")


def build_pads(mats):
    for agent in C.AGENTS:
        x, y, _ = C.station_position(agent)
        h = C.STATION_LAYOUT[agent]["height"]
        coll_name = C.STATION_COLLECTION[agent]
        bm = C.bm_cylinder(2.2, 0.0, h, segments=64)
        C.bm_merge(bm, C.bm_cylinder(2.45, 0.0, h * 0.5, segments=64))
        pad = C.new_mesh_object(f"PS_ST_{agent.upper()}_Pad", bm, coll_name, [mats["M_Metal_Dark"]])
        pad.location = (x, y, 0)
        C.set_props(pad, "pad", agent)
        inlay = C.new_mesh_object(f"PS_ST_{agent.upper()}_PadInlay", C.bm_annulus(1.9, 2.05, h, 0.02, segments=64),
                                  coll_name, [mats[f"M_Agent_{agent.upper()}"]])
        inlay.location = (x, y, 0)
        C.set_props(inlay, "pad_inlay", agent)
        # Blockout body: a simple box facing the centre; replaced by real stations in W6.
        body = C.new_mesh_object(f"PS_BLOCK_{agent.upper()}_Body", C.bm_box(1.8, 0.9, 2.2, centre=(0, 0, h + 1.1)),
                                 "RENDER_ONLY", [mats["M_Metal_Trim"]])
        body.location = (x, y, 0)
        body.rotation_euler.z = C.face_centre_rotation(x, y)


def build_light_and_camera():
    scene = bpy.context.scene
    key_data = bpy.data.lights.new("PS_LGT_Key", type="AREA")
    key_data.energy = 6000
    key_data.size = 9.0
    key_data.color = (0.75, 0.88, 1.0)
    key = bpy.data.objects.new("PS_LGT_Key", key_data)
    key.location = (0, 0, 12.5)
    C.coll("LIGHTING").objects.link(key)

    # Coloured low area light over each station so bodies separate from the dark room,
    # plus a rim light behind each station (between it and the wall).
    for agent in C.AGENTS:
        x, y, ang = C.station_position(agent)
        r, g, b = C.hex_to_linear(C.COLOURS[C.AGENT_COLOUR[agent]])
        top = bpy.data.lights.new(f"PS_LGT_{agent.upper()}_Top", type="AREA")
        top.energy = 450
        top.size = 3.0
        top.color = (0.55 + 0.45 * r, 0.55 + 0.45 * g, 0.55 + 0.45 * b)
        top_obj = bpy.data.objects.new(f"PS_LGT_{agent.upper()}_Top", top)
        top_obj.location = (x * 0.92, y * 0.92, 6.0)
        C.coll("LIGHTING").objects.link(top_obj)
        C.look_at(top_obj, (x, y, 0.5))
        rim = bpy.data.lights.new(f"PS_LGT_{agent.upper()}_Rim", type="AREA")
        rim.energy = 600
        rim.size = 2.5
        rim.color = (r * 0.6 + 0.2, g * 0.6 + 0.2, b * 0.6 + 0.2)
        rim_obj = bpy.data.objects.new(f"PS_LGT_{agent.upper()}_Rim", rim)
        rim_obj.location = (x * 1.35, y * 1.35, 4.5)
        C.coll("LIGHTING").objects.link(rim_obj)
        C.look_at(rim_obj, (x, y, 1.5))

    # Soft wall wash: eight dim lights near the floor aimed at the wall, so the chamber reads.
    for i in range(8):
        a = math.radians(i * 45 + 22.5)
        wash = bpy.data.lights.new(f"PS_LGT_WallWash_{i:02d}", type="AREA")
        wash.energy = 900
        wash.size = 6.0
        wash.color = (0.45, 0.6, 1.0)
        wash_obj = bpy.data.objects.new(f"PS_LGT_WallWash_{i:02d}", wash)
        wash_obj.location = (21 * math.cos(a), 21 * math.sin(a), 1.0)
        C.coll("LIGHTING").objects.link(wash_obj)
        C.look_at(wash_obj, (28 * math.cos(a), 28 * math.sin(a), 7.0))

    # v2 (PRIORITY 4): solved by tools/solve_main_camera.py - island 57% of frame width, all five stations,
    # their displays and the whole island inside the frame, 27 deg elevation, inside the chamber wall.
    cam_data = bpy.data.cameras.new("PS_CAM_ThreeQuarter")
    cam_data.lens = 30
    cam_data.clip_end = 200
    cam = bpy.data.objects.new("PS_CAM_ThreeQuarter", cam_data)
    a = math.radians(270)
    cam.location = (25.5 * math.cos(a), 25.5 * math.sin(a), 12.5)
    C.coll("CAMERAS").objects.link(cam)
    C.look_at(cam, (0, -1.0, 0.0))
    C.set_props(cam, "camera")
    scene.camera = cam

    world = bpy.data.worlds.get("PS_World") or bpy.data.worlds.new("PS_World")
    world.use_nodes = True
    r, g, b = C.hex_to_linear(C.COLOURS["background"])
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (r, g, b, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
    scene.world = world


def build():
    C.build_collections()
    mats = C.material_library()
    build_chamber(mats)
    DETAIL.build(mats)          # v2 architecture, lighting and holographic effects (PRIORITY 3)
    build_platform(mats)
    build_floor_rings(mats)
    build_pads(mats)
    build_light_and_camera()
    # Blockout stand-in for the battlefield until W4 builds the real one.
    holo = C.new_mesh_object("PS_BLOCK_Battlefield",
                             C.bm_box(C.GRID_SIZE, C.GRID_SIZE, 0.02, centre=(0, 0, C.GRID_TOP_Z)),
                             "RENDER_ONLY", [mats["M_Holo_Cyan"]])
    return holo
