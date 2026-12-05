"""
tools/grid_parity.py - proves Python tile_to_world and TypeScript tileToWorld agree (REQ-3D-003),
and prints the expanded scene-contract name list (REQ-3D-002).

In:   blender/bp_common.py, frontend/src/three/grid.ts, contracts/scene_contract.json
Out:  terminal report; exit code 1 on any mismatch or if the name count is not 74.
Used by: the developer and the requirements audit.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blender"))
import bp_common  # noqa: E402

TEST_TILES = [(0, 0), (21, 21), (43, 43)]
EXPECTED_NAME_COUNT = 74


def python_results():
    results = []
    for x, y in TEST_TILES:
        bx, by, bz = bp_common.tile_to_world(x, y)
        # glTF export converts Blender Z-up to Y-up: (x, y, z) -> (x, z, -y)
        results.append([round(bx, 6), round(bz, 6), round(-by, 6)])
    return results


def typescript_results():
    script = (
        "import { tileToWorld } from './frontend/src/three/grid.ts';"
        f"const tiles = {json.dumps(TEST_TILES)};"
        "console.log(JSON.stringify(tiles.map(([x, y]) => tileToWorld(x, y).map(v => Math.round(v * 1e6) / 1e6))));"
    )
    node = shutil.which("node")
    if node is None:
        raise SystemExit("Node.js is not installed: the TypeScript side of the comparison cannot run")
    out = subprocess.run([node, "--input-type=module", "-e", script],
                         cwd=ROOT, capture_output=True, text=True, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def main():
    ok = True

    names = bp_common.expanded_contract_names()
    total = sum(len(v) for v in names.values())
    print("contract names per group:", {k: len(v) for k, v in names.items()})
    print("total:", total)
    for group, items in names.items():
        print(f"  {group}: {', '.join(items)}")
    if total != EXPECTED_NAME_COUNT:
        print(f"FAIL: expected {EXPECTED_NAME_COUNT} names")
        ok = False

    py = python_results()
    ts = typescript_results()
    print()
    print("tile      python (Blender->Y-up)        typescript")
    for tile, p, t in zip(TEST_TILES, py, ts):
        same = "OK" if p == t else "MISMATCH"
        if p != t:
            ok = False
        print(f"{str(tile):9s} {str(p):30s} {str(t):30s} {same}")

    print()
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
