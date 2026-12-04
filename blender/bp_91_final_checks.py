"""
blender/bp_91_final_checks.py - closing checks for REQ-3D-010 and REQ-3D-011.

In:   the final checkpoint:  blender -b art/blend/checkpoints/proofstrike_w9_NN.blend -P blender/bp_91_final_checks.py
Out:  art/renders/final_<camera>_NN.png   five cameras at 1920x1080 (REQ-3D-010)
      art/renders/final_<camera>_squint_NN.png   the same five, 1/16 size, for the squint test (brightness hierarchy)
      art/renders/rot90_<camera>_NN.png   ScoutHead, ScannerRing, EvidenceRing rotated 90 deg about their pivots
      governance/evidence/w10/pivot_rotation.txt   numeric check: each object's bbox centre before/after rotation
Used by: governance/requirements.json evidence for REQ-3D-010 / REQ-3D-011.

The rotation test proves the web app can spin these objects about their own pivot without them drifting off
their station. It does not represent agent activity; it is a geometry test render.
"""

import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bp_common as C  # noqa: E402
import bp_90_render as R  # noqa: E402

CAMERAS = ["PS_CAM_Establishing", "PS_CAM_ThreeQuarter", "PS_CAM_Battlefield", "PS_CAM_Station", "PS_CAM_Overview"]
# object -> the axis it must spin about (plan position). The Scout dish is tilted forward on purpose, so its bbox
# swings round the mast like a radar dish; the requirement is that its pivot sits on the mast (Body) axis.
ROTATE = {
    "PS_ST_SCOUT_Head": "PS_ST_SCOUT_Body",          # mast axis
    "PS_FX_ScannerRing": None,                       # battlefield centre (0, 0)
    "PS_ST_REVIEWER_EvidenceRing": "self_bbox",      # symmetric ring: its own centre
}


def bbox_centre(obj):
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return sum(corners, Vector()) / 8


def main():
    for cam in CAMERAS:
        R.render(cam, "final", width=1920, height=1080, samples=64)
    for cam in CAMERAS:
        R.render(cam, "final_squint", width=120, height=68, samples=16)

    lines = ["Pivot rotation test (90 deg about world Z through each object's origin)",
             "PASS rule: the pivot (object origin) lies within 0.01 m, in plan, of the axis it must spin about.",
             "bbox drift is reported for information (non-zero for the tilted Scout dish by design).", ""]
    worst = 0.0
    for name, axis_ref in ROTATE.items():
        obj = bpy.data.objects[name]
        before = bbox_centre(obj)
        pivot = obj.matrix_world.translation.copy()
        if axis_ref is None:
            axis = Vector((0.0, 0.0, 0.0))
        elif axis_ref == "self_bbox":
            axis = before.copy()
        else:
            axis = bpy.data.objects[axis_ref].matrix_world.translation.copy()
        axis_error = ((pivot.x - axis.x) ** 2 + (pivot.y - axis.y) ** 2) ** 0.5
        rot = Matrix.Translation(pivot) @ Matrix.Rotation(1.5707963, 4, "Z") @ Matrix.Translation(-pivot)
        obj.matrix_world = rot @ obj.matrix_world
        bpy.context.view_layer.update()
        after = bbox_centre(obj)
        # A symmetric object spun about its own axis keeps its plan-view centre; drift = distance moved in plan.
        drift = ((after.x - before.x) ** 2 + (after.y - before.y) ** 2) ** 0.5
        worst = max(worst, axis_error)
        lines.append(f"{name:30s} pivot=({pivot.x:.3f},{pivot.y:.3f},{pivot.z:.3f}) axis={axis_ref or 'centre'} "
                     f"axis error={axis_error:.4f} m  bbox drift after 90deg={drift:.4f} m")
    verdict = "PASS" if worst <= 0.01 else "FAIL"
    lines += ["", f"worst axis error {worst:.4f} m, limit 0.01 m -> {verdict}"]
    # ScanBeam's origin is deliberately on the grid edge (it sweeps across the grid), so it is not spun here.
    R.render("PS_CAM_Station", "rot90", width=1280, height=720, samples=32)
    R.render("PS_CAM_ThreeQuarter", "rot90", width=1280, height=720, samples=32)
    out = C.ROOT / "governance" / "evidence" / "w10" / "pivot_rotation.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


main()
