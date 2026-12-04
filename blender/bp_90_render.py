"""
blender/bp_90_render.py - renders preview images from the named PS_CAM_* cameras.

In:   the built scene, a camera name, a stage tag, resolution and sample count.
Out:  art/renders/<stage>_<camera>_<NN>.png (never overwrites an earlier render).
Used by: blender/run_all.py after each stage, so every milestone has an image to inspect.
"""

import bpy

import bp_common as C


def setup_render(width, height, samples):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
    # QC W10: the default 512 MB shadow pool overflowed ("Shadow buffer full", ~2400/2048 pages) -> missing shadows.
    scene.eevee.shadow_pool_size = "1024"
    try:
        scene.eevee.taa_render_samples = samples
    except AttributeError:
        pass


def render(camera_name, stage, width=1280, height=720, samples=32, hide_collections=()):
    scene = bpy.context.scene
    setup_render(width, height, samples)
    scene.camera = bpy.data.objects[camera_name]
    hidden = []
    # The labelled asset lineup is only for its own camera; it must never look like a detected base.
    if camera_name != "PS_RENDER_LineupCam":
        hide_collections = tuple(hide_collections) + ("RENDER_LINEUP",)
    else:
        hide_collections = tuple(hide_collections) + ("SHOWCASE_LAYOUT",)
    for name in hide_collections:
        coll = bpy.data.collections.get(name)
        if coll and not coll.hide_render:
            coll.hide_render = True
            hidden.append(coll)
    tag = camera_name.replace("PS_CAM_", "").lower()
    path = C.next_render_path(stage, tag)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    for coll in hidden:
        coll.hide_render = False
    print(f"[render] {path}")
    return path
