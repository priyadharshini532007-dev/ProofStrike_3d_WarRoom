"""
blender/bp_92_station_sheet.py - QC close-ups of all five stations and a contact sheet.

In:   a checkpoint: blender -b art/blend/checkpoints/proofstrike_w9_NN.blend -P blender/bp_92_station_sheet.py
Out:  art/renders/stations_<agent>_NN.png (960x720 each) and art/renders/stations_sheet_NN.png (3x2 grid).
Used by: the QC loop for REQ-3D-008 (stations). Cameras are created in RENDER_ONLY and never exported.
"""

import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bp_common as C  # noqa: E402
import bp_90_render as R  # noqa: E402

W, H = 960, 720


def shot(agent):
    x, y, _ = C.station_position(agent)
    h = C.STATION_LAYOUT[agent]["height"]
    centre = Vector((x, y, 0))
    to_cam = (Vector((0, -25.5, 0)) - centre).normalized()
    to_mid = (-centre).normalized()
    d = (to_cam * 0.55 + to_mid * 0.45).normalized()
    data = bpy.data.cameras.new(f"QC_{agent}")
    data.lens = 22
    cam = bpy.data.objects.new(f"QC_CAM_{agent}", data)
    cam.location = centre + d * 7.2 + Vector((0, 0, h + 3.0))
    C.coll("RENDER_ONLY").objects.link(cam)
    C.look_at(cam, (x, y, h + 2.55))
    path = R.render(cam.name, f"stations_{agent}", width=W, height=H, samples=32)
    return path


def sheet(paths):
    tiles = []
    for p in paths:
        img = bpy.data.images.load(str(p))
        px = np.empty(W * H * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        tiles.append(px.reshape(H, W, 4))
    blank = np.zeros((H, W, 4), dtype=np.float32)
    blank[..., 3] = 1
    while len(tiles) < 6:
        tiles.append(blank)
    top = np.concatenate(tiles[3:6], axis=1)          # Blender images are stored bottom row first
    bottom = np.concatenate(tiles[0:3], axis=1)
    full = np.concatenate([top, bottom], axis=0)
    out_img = bpy.data.images.new("sheet", width=W * 3, height=H * 2, alpha=True)
    out_img.pixels.foreach_set(full.ravel())
    out = C.next_render_path("stations", "sheet")
    out_img.filepath_raw = str(out)
    out_img.file_format = "PNG"
    out_img.save()
    print(f"[sheet] {out}")


def main():
    paths = [shot(a) for a in C.AGENTS]
    sheet(paths)


main()
