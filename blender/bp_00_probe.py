"""
blender/bp_00_probe.py - W0 environment probe. Reads, changes nothing.

In:   the running Blender (headless: blender -b --factory-startup -P blender/bp_00_probe.py)
Out:  prints Blender/Python versions, render engines, GPU devices, scene contents,
      enabled add-ons, glTF exporter version and its real option names, Draco availability.
Used by: VERSIONS.md and bp_80_export.py (which must use the option names printed here).
"""

import sys

import addon_utils
import bpy

print("=== PROOFSTRIKE PROBE ===")
print("blender_version:", bpy.app.version_string)
print("build_date:", bpy.app.build_date.decode(), bpy.app.build_hash.decode())
print("python_version:", sys.version.split()[0])

engines = [item.identifier for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
print("render_engines:", engines)

try:
    cycles_prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            cycles_prefs.compute_device_type = backend
            cycles_prefs.get_devices()
            devices = [d.name for d in cycles_prefs.devices if d.type == backend]
            if devices:
                print(f"cycles_devices[{backend}]:", devices)
        except TypeError:
            pass
except KeyError:
    print("cycles: not available")

print("scene_objects:", [o.name for o in bpy.data.objects])
print("collections:", [c.name for c in bpy.data.collections])

enabled = sorted(m.__name__ for m in addon_utils.modules() if addon_utils.check(m.__name__)[1])
print("enabled_addons:", enabled)

for mod in addon_utils.modules():
    if mod.__name__ == "io_scene_gltf2":
        print("gltf_exporter_version:", ".".join(str(v) for v in mod.bl_info["version"]))

option_names = sorted(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
print("gltf_export_options:", option_names)
print("draco_option_present:", "export_draco_mesh_compression_enable" in option_names)
try:
    from io_scene_gltf2.io.com import draco
    print("draco_library_found:", bool(draco.dll_exists(quiet=True)))
except Exception as exc:  # module layout differs between versions
    print("draco_library_check_failed:", type(exc).__name__, exc)
print("=== END PROBE ===")
