"""
blender/bp_93_flythrough.py - demo-video camera move through the war room (presentation only, never exported).

In:   a checkpoint: blender -b art/blend/checkpoints/proofstrike_w9_07.blend -P blender/bp_93_flythrough.py -- [frames]
Out:  art/video/fly/fly_####.png (960x540, 24 fps). Shot 1: slow orbit of the chamber from the main-camera height;
      shot 2: push-in to the battlefield camera. The showcase base is the illustrative layout, labelled in the video.
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bp_common as C  # noqa: E402
import bp_90_render as R  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
FRAMES = int(argv[0]) if argv else 192
ORBIT = max(2, int(FRAMES * 0.6))

R.setup_render(960, 540, 12)
scene = bpy.context.scene
scene.render.fps = 24
scene.frame_start, scene.frame_end = 1, FRAMES
for name in ("RENDER_LINEUP",):
    if bpy.data.collections.get(name):
        bpy.data.collections[name].hide_render = True

data = bpy.data.cameras.new("FLY")
data.lens = 28
cam = bpy.data.objects.new("FLY_CAM", data)
C.coll("RENDER_ONLY").objects.link(cam)
target = bpy.data.objects.new("FLY_TARGET", None)
C.coll("RENDER_ONLY").objects.link(target)
con = cam.constraints.new("TRACK_TO")
con.target, con.track_axis, con.up_axis = target, "TRACK_NEGATIVE_Z", "UP_Y"
scene.camera = cam

bf = bpy.data.objects["PS_CAM_Battlefield"]
bf_loc = bf.matrix_world.translation.copy()


def smooth(t):
    return t * t * (3 - 2 * t)


for f in range(1, ORBIT + 1):                            # shot 1: orbit
    t = smooth((f - 1) / max(1, ORBIT - 1))
    ang = math.radians(-90 - 70 + 140 * t)                # sweep 140 degrees across the main-camera side
    r, z = 24.5 - 1.5 * t, 13.0 - 1.0 * t
    cam.location = (r * math.cos(ang), r * math.sin(ang), z)
    target.location = (0, 0, 1.2)
    data.lens = 28
    cam.keyframe_insert("location", frame=f)
    target.keyframe_insert("location", frame=f)
    data.keyframe_insert("lens", frame=f)

# Shot 2: push-in from the last orbit position to the battlefield camera.
scene.frame_set(ORBIT)
p0 = cam.matrix_world.translation.copy()
for f in range(ORBIT + 1, FRAMES + 1):
    t = smooth((f - ORBIT) / (FRAMES - ORBIT))
    cam.location = p0.lerp(bf_loc, t)
    target.location = Vector((0, 0, 1.2)).lerp(Vector((0, 0.6, C.GRID_TOP_Z - 0.45)), t)
    data.lens = 28 + (26 - 28) * t
    cam.keyframe_insert("location", frame=f)
    target.keyframe_insert("location", frame=f)
    data.keyframe_insert("lens", frame=f)

out = Path(__file__).resolve().parent.parent / "art" / "video" / "fly"
out.mkdir(parents=True, exist_ok=True)
scene.render.filepath = str(out / "fly_")
scene.render.image_settings.file_format = "PNG"
bpy.ops.render.render(animation=True)
print("[fly] done", FRAMES)
