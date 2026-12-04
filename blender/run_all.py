"""
blender/run_all.py - headless runner. Rebuilds the whole scene from nothing up to a stage,
saves a checkpoint and renders the requested cameras.

In:   command line after "--":
        --stage w3|w4|w5|w6|w7|w8|w9   build every stage up to and including this one
        --render PS_CAM_A,PS_CAM_B      cameras to render (default: PS_CAM_ThreeQuarter)
        --size 1280x720  --samples 32
Out:  art/blend/checkpoints/proofstrike_<stage>_<NN>.blend, art/renders/<stage>_<cam>_<NN>.png
Used by: the developer:
  "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b --factory-startup -P blender/run_all.py -- --stage w3

Rebuilding from nothing every time keeps the scene reproducible from code (no hidden manual edits).
"""

import argparse
import importlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy  # noqa: E402

import bp_common as C  # noqa: E402

STAGES = [
    ("w3", "bp_10_blockout"),
    ("w4", "bp_20_battlefield"),
    ("w5", "bp_30_assets"),
    ("w5b", "bp_35_showcase"),
    ("w6", "bp_40_stations"),
    ("w6b", "bp_45_operators"),
    ("w7", "bp_50_network"),
    ("w8", "bp_60_look"),
    ("w9", "bp_70_anim_ready"),
]


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", default="w3")
    parser.add_argument("--render", default="PS_CAM_ThreeQuarter")
    parser.add_argument("--size", default="1280x720")
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--no-checkpoint", action="store_true")
    return parser.parse_args(argv)


def main():
    args = parse_args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    stage_names = [s for s, _ in STAGES]
    if args.stage not in stage_names:
        raise SystemExit(f"unknown stage {args.stage}; choose from {stage_names}")
    for stage, module_name in STAGES:
        module = importlib.import_module(module_name)
        print(f"[stage] {stage} {module_name}")
        module.build()
        if stage == args.stage:
            break

    if not args.no_checkpoint:
        C.save_checkpoint(args.stage)

    import bp_90_render as R
    width, height = (int(v) for v in args.size.split("x"))
    for cam in [c for c in args.render.split(",") if c]:
        R.render(cam, args.stage, width, height, args.samples)


if __name__ == "__main__":
    main()
