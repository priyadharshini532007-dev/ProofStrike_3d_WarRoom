"""
blender/bp_60_look.py - W8 lighting pass and the four remaining cameras.

In:   the W7 scene.
Out:  softened key light, station top lights retargeted onto the stations, a faint battlefield under-glow;
      cameras PS_CAM_Establishing, PS_CAM_Station, PS_CAM_Overview (PS_CAM_ThreeQuarter and PS_CAM_Battlefield
      already exist); art/lights.json (positions, colours, energies the web app recreates in code, because Blender
      light units do not transfer one-to-one to three.js).
Used by: bp_80_export.py (cameras -> agents GLB), frontend three/WarRoom.tsx (reads lights.json), CameraRig.tsx.
"""

import json
import math

import bpy

import bp_common as C


def add_camera(name, location, target, lens):
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.clip_end = 200
    cam = bpy.data.objects.new(name, data)
    cam.location = location
    C.coll("CAMERAS").objects.link(cam)
    C.look_at(cam, target)
    C.set_props(cam, "camera")
    return cam


def build():
    # Key: larger and softer so the metal platform top no longer flares (W4 note).
    key = bpy.data.objects["PS_LGT_Key"]
    key.data.energy = 3800
    key.data.size = 13.0

    # Station top lights: directly above each station body instead of beside it (W3 note).
    for agent in C.AGENTS:
        x, y, _ = C.station_position(agent)
        top = bpy.data.objects[f"PS_LGT_{agent.upper()}_Top"]
        top.location = (x, y, 6.5)
        C.look_at(top, (x, y, 1.0))
        top.data.energy = 650      # v2 stations: lighter bodies need a stronger top light to model form

    # Faint cyan under-glow from the holo base upward: sells the hologram as a light source.
    glow = bpy.data.lights.new("PS_LGT_HoloGlow", type="POINT")
    glow.energy = 400
    glow.color = (0.35, 0.85, 1.0)
    glow.shadow_soft_size = 3.0
    obj = bpy.data.objects.new("PS_LGT_HoloGlow", glow)
    obj.location = (0, 0, 2.6)
    C.coll("LIGHTING").objects.link(obj)

    # Remaining cameras (PART 10).
    # QC W9: establishing in the 270 deg camera gap (low, wide); station camera on the lit front side of the
    # Scout; overview below the ceiling (z 14) instead of above it.
    add_camera("PS_CAM_Establishing", (0.0, -26.8, 1.9), (0, 0, 3.4), 15)
    sx, sy, _ = C.station_position("scout")
    add_camera("PS_CAM_Station", (sx + 3.4, sy - 5.2, 3.6), (sx, sy, 2.3), 28)
    add_camera("PS_CAM_Overview", (0.0, -11.5, 12.8), (0, 1.5, 0), 14)

    # Lights as data for the web app.
    lights = []
    for o in C.coll("LIGHTING").objects:
        if o.type != "LIGHT":
            continue
        lights.append({"name": o.name, "type": o.data.type, "position": list(o.location),
                       "rotation_euler": list(o.rotation_euler), "colour": list(o.data.color),
                       "energy_w": o.data.energy, "size": getattr(o.data, "size", None)})
    out = C.ROOT / "art" / "lights.json"
    out.write_text(json.dumps({"note": "Blender Z-up coordinates; convert (x, y, z) -> (x, z, -y) for three.js",
                               "lights": lights}, indent=2), encoding="utf-8")
    print(f"[lights] {len(lights)} -> {out}")
