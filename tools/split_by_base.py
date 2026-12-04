"""
tools/split_by_base.py - freeze a 20% test split BY BASE before any training (REQ-DATA-002).

In:   data/labels/meta.csv (image,base_id,th,scenery), data/raw/<image> + data/labels/<stem>.txt.
Out:  moves the test images and labels to data/test_locked/, writes data/test_locked/FROZEN.json
      (image list + sha256 of each file + date). --check proves no base_id is in both splits and that the frozen
      files are unchanged. --agreement A_dir B_dir writes eval/results/label_agreement.json (two labellers).
Used by: vision/train.py (refuses to train if --check fails), eval/detector_eval.py.
"""
import argparse
import csv
import hashlib
import json
import random
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW, LABELS, LOCKED = ROOT / "data" / "raw", ROOT / "data" / "labels", ROOT / "data" / "test_locked"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_meta(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open(encoding="utf-8")))


def choose_test_bases(rows: list[dict], fraction=0.2, seed=44) -> set[str]:
    bases = sorted({r["base_id"] for r in rows})
    rng = random.Random(seed)
    rng.shuffle(bases)
    return set(bases[:max(1, round(len(bases) * fraction))])


def freeze(meta: Path = LABELS / "meta.csv", fraction=0.2) -> dict:
    if (LOCKED / "FROZEN.json").exists():
        raise SystemExit("test split already frozen; it is never re-drawn")
    rows = read_meta(meta)
    test = choose_test_bases(rows, fraction)
    LOCKED.mkdir(parents=True, exist_ok=True)
    files = {}
    for r in rows:
        if r["base_id"] in test:
            for src in (RAW / r["image"], LABELS / (Path(r["image"]).stem + ".txt")):
                if src.exists():
                    dst = LOCKED / src.name
                    shutil.move(str(src), dst)
                    files[dst.name] = sha(dst)
    frozen = {"frozen_on": date.today().isoformat(), "test_bases": sorted(test), "files": files}
    (LOCKED / "FROZEN.json").write_text(json.dumps(frozen, indent=1), encoding="utf-8")
    return frozen


def check(meta: Path = LABELS / "meta.csv") -> list[str]:
    problems = []
    frozen_path = LOCKED / "FROZEN.json"
    if not frozen_path.exists():
        return ["test split not frozen yet"]
    frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
    for name, h in frozen["files"].items():
        p = LOCKED / name
        if not p.exists() or sha(p) != h:
            problems.append(f"frozen file changed or missing: {name}")
    test_bases = set(frozen["test_bases"])
    for r in read_meta(meta) if meta.exists() else []:
        if r["base_id"] in test_bases and (RAW / r["image"]).exists():
            problems.append(f"base {r['base_id']} appears in training data ({r['image']})")
    return problems


def iou(a, b) -> float:
    ax0, ay0, ax1, ay1 = a[0] - a[2] / 2, a[1] - a[3] / 2, a[0] + a[2] / 2, a[1] + a[3] / 2
    bx0, by0, bx1, by1 = b[0] - b[2] / 2, b[1] - b[3] / 2, b[0] + b[2] / 2, b[1] + b[3] / 2
    iw, ih = max(0, min(ax1, bx1) - max(ax0, bx0)), max(0, min(ay1, by1) - max(ay0, by0))
    inter = iw * ih
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union else 0.0


def read_yolo(p: Path) -> list[tuple[int, list[float]]]:
    return [(int(l.split()[0]), [float(v) for v in l.split()[1:5]])
            for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def agreement(dir_a: Path, dir_b: Path, thr=0.5) -> dict:
    """Two people labelled the same test images separately: share of boxes matched with same class and IoU>=thr."""
    matched = total = 0
    for fa in sorted(dir_a.glob("*.txt")):
        fb = dir_b / fa.name
        if fa.name == "classes.txt" or not fb.exists():
            continue
        a, b = read_yolo(fa), read_yolo(fb)
        used = set()
        for ca, ba in a:
            for j, (cb, bb) in enumerate(b):
                if j not in used and ca == cb and iou(ba, bb) >= thr:
                    used.add(j)
                    matched += 1
                    break
        total += max(len(a), len(b))
    return {"boxes_compared": total, "matched": matched, "agreement": (matched / total) if total else None,
            "iou_threshold": thr}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--agreement", nargs=2)
    a = ap.parse_args()
    if a.freeze:
        print(json.dumps(freeze(), indent=1))
    if a.agreement:
        r = agreement(Path(a.agreement[0]), Path(a.agreement[1]))
        out = ROOT / "eval" / "results" / "label_agreement.json"
        out.write_text(json.dumps(r, indent=2), encoding="utf-8")
        print(json.dumps(r, indent=2))
    if a.check:
        p = check()
        print("\n".join(p) or "split OK: no base in both splits, frozen files unchanged")
        sys.exit(1 if p else 0)


if __name__ == "__main__":
    main()
