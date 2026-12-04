"""
blender/bp_01_testcube.py - W0 connection test: cube + material + camera + light -> render -> GLB.

In:   nothing (starts from --factory-startup).
Out:  art/renders/w0_test_01.png, art/glb/test_cube.glb,
      art/blend/checkpoints/proofstrike_w0_01.blend
Used by: tools/viewer.html (loads test_cube.glb) to prove Blender -> GLB -> three.js works.

Run: blender -b --factory-startup -P blender/bp_01_testcube.py
"""

import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bp_common  # noqa: E402

ROOT = bp_common.ROOT

# 1. Clear the default scene (factory startup: nothing of ours to lose).
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# 2. Cube with a glTF-safe material: dark metal body, cyan emission.
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.5))
cube = bpy.context.active_object
cube.name = "PS_TEST_Cube"
bpy.ops.object.modifier_add(type="BEVEL")
cube.modifiers["Bevel"].width = 0.05
cube.modifiers["Bevel"].segments = 2
cube["ps_role"] = "test"
cube["ps_agent"] = "none"
cube["ps_index"] = -1
mat = bp_common.material("M_Test_Cyan", bp_common.COLOURS["metal"], metallic=0.6, roughness=0.35,
                         emission_hex=bp_common.COLOURS["scout"], emission_strength=3.0)
cube.data.materials.append(mat)

# A dark floor so the emission has something to read against.
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
floor = bpy.context.active_object
floor.name = "PS_TEST_Floor"
floor.data.materials.append(bp_common.material("M_Test_Floor", bp_common.COLOURS["navy"], roughness=0.6))

# 3. Camera and one area light; 1280 x 720.
bpy.ops.object.camera_add(location=(3.2, -3.2, 2.4))
cam = bpy.context.active_object
cam.name = "PS_TEST_Camera"
direction = cube.location - cam.location
cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
scene.camera = cam

bpy.ops.object.light_add(type="AREA", location=(1.5, -1.0, 3.0))
light = bpy.context.active_object
light.name = "PS_TEST_Light"
light.data.energy = 300
light.data.size = 2.0

world = bpy.data.worlds.new("PS_World")
world.use_nodes = True
r, g, b = bp_common.hex_to_linear(bp_common.COLOURS["background"])
world.node_tree.nodes["Background"].inputs["Color"].default_value = (r, g, b, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.5
scene.world = world

scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.film_transparent = False
scene.view_settings.view_transform = "AgX"

# 4. Render.
out_png = ROOT / "art" / "renders" / "w0_test_01.png"
out_png.parent.mkdir(parents=True, exist_ok=True)
scene.render.filepath = str(out_png)
bpy.ops.render.render(write_still=True)
print("[render]", out_png)

# 6. Checkpoint.
bp_common.save_checkpoint("w0", 1)

# 7. Export the cube alone.
bpy.ops.object.select_all(action="DESELECT")
cube.select_set(True)
out_glb = ROOT / "art" / "glb" / "test_cube.glb"
out_glb.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.export_scene.gltf(filepath=str(out_glb), export_format="GLB", use_selection=True,
                          export_apply=True, export_yup=True, export_extras=True,
                          export_cameras=False, export_lights=False, export_materials="EXPORT")
print("[export]", out_glb, out_glb.stat().st_size, "bytes")
