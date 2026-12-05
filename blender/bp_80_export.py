"""
blender/bp_80_export.py - W10 export: three GLBs + the master .blend.

In:   a built scene (run after run_all.py, on the latest checkpoint):
      blender -b art/blend/checkpoints/proofstrike_w9_NN.blend -P blender/bp_80_export.py
Out:  art/glb/proofstrike_environment.glb   PROOFSTRIKE_ENVIRONMENT + DATA_INFRASTRUCTURE
      art/glb/proofstrike_battlefield.glb   CENTRAL_BATTLEFIELD (+ BUILDINGS, WALLS) + HOLOGRAPHIC_EFFECTS (no SHOWCASE_LAYOUT)
      art/glb/proofstrike_agents.glb        five station collections + ANIMATION_ELEMENTS + CAMERAS
      art/blend/proofstrike_master.blend    everything, editable
Used by: tools/glb_check.mjs (verification), frontend/public/models (copies).

Option names are the ones printed by bp_00_probe.py for exporter 5.2.40. Lights are not exported
(the web app recreates them from art/lights.json). RENDER_ONLY / RENDER_LINEUP / SHOWCASE_LAYOUT are never exported.
"""

import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bp_common as C  # noqa: E402

FILES = {
    "proofstrike_environment.glb": (["PROOFSTRIKE_ENVIRONMENT", "DATA_INFRASTRUCTURE"], False),
    "proofstrike_battlefield.glb": (["CENTRAL_BATTLEFIELD", "BATTLEFIELD_BUILDINGS", "BATTLEFIELD_WALLS",
                                     "HOLOGRAPHIC_EFFECTS"], False),
    # Illustrative showcase base: separate file so the web app loads it only for the labelled attract view.
    "proofstrike_showcase.glb": (["SHOWCASE_LAYOUT"], False),
    "proofstrike_agents.glb": (["SCOUT_STATION", "TACTICIAN_STATION", "CRITIC_STATION", "REVIEWER_STATION",
                                "PROOF_LEDGER_STATION", "ANIMATION_ELEMENTS", "CAMERAS"], True),
}
NEVER = {"RENDER_ONLY", "RENDER_LINEUP", "LIGHTING"}


def export(filename, collections, cameras):
    bpy.ops.object.select_all(action="DESELECT")
    chosen = []
    for name in collections:
        if name in NEVER:
            raise ValueError(f"collection {name} must never be exported")
        for obj in bpy.data.collections[name].objects:   # direct members only; children listed explicitly
            if obj.type == "LIGHT":
                continue
            if obj.type == "CAMERA" and not cameras:
                continue
            # glTF has no visibility flag: objects hidden in renders (FX templates, hand-off beams, prototypes)
            # carry ps_hidden_default=true so the web app hides them until a backend event shows them.
            obj["ps_hidden_default"] = bool(obj.hide_render)
            obj.hide_set(False)
            obj.select_set(True)
            chosen.append(obj.name)
    out = C.ROOT / "art" / "glb" / filename
    bpy.ops.export_scene.gltf(
        filepath=str(out), export_format="GLB", use_selection=True, export_apply=True, export_yup=True,
        export_extras=True, export_cameras=cameras, export_lights=False, export_materials="EXPORT",
        export_animations=False, export_texcoords=True, export_normals=True,
    )
    print(f"[export] {out.name}: {len(chosen)} objects, {out.stat().st_size} bytes")


def main():
    for filename, (collections, cameras) in FILES.items():
        export(filename, collections, cameras)
    master = C.ROOT / "art" / "blend" / "proofstrike_master.blend"
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(master), copy=True)
    print(f"[master] {master}")


main()
