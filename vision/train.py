"""
vision/train.py - fine-tune the YOLO detector on data/labels (REQ-SCOUT-001, M3).

In:   data/labels (YOLO txt) + data/raw images, data/labels/classes.txt; the frozen split must pass
      tools/split_by_base.py --check first (no test base in training).
Out:  models/detector.pt and eval/results/train_run.json (epochs, image counts, weights hash).
Used by: vision/detect.py.

BLOCKED (BLK-002) until the ~300 labelled screenshots exist. Starting weights (e.g. yolo11n.pt) are downloaded by
ultralytics on first use - ask before running on a new machine.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.canonical import sha256_hex  # noqa: E402
from tools.split_by_base import check  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="yolo11n.pt")
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--imgsz", type=int, default=1280)
    a = ap.parse_args()
    problems = check()
    if problems:
        raise SystemExit("refusing to train: " + "; ".join(problems))
    labels = ROOT / "data" / "labels"
    classes = (labels / "classes.txt").read_text(encoding="utf-8").split()
    images = sorted((ROOT / "data" / "raw").glob("*.png")) + sorted((ROOT / "data" / "raw").glob("*.jpg"))
    if len(images) < 50:
        raise SystemExit(f"only {len(images)} labelled images; collect more first (target ~300)")
    cfg = ROOT / "data" / "proofstrike.yaml"
    cfg.write_text(json.dumps({"path": str(ROOT / "data"), "train": "raw", "val": "raw",
                               "names": dict(enumerate(classes))}), encoding="utf-8")
    from ultralytics import YOLO
    model = YOLO(a.base)
    res = model.train(data=str(cfg), epochs=a.epochs, imgsz=a.imgsz, seed=44, deterministic=True)
    best = Path(res.save_dir) / "weights" / "best.pt"
    out = ROOT / "models" / "detector.pt"
    out.parent.mkdir(exist_ok=True)
    shutil.copyfile(best, out)
    (ROOT / "eval" / "results" / "train_run.json").write_text(json.dumps(
        {"images": len(images), "epochs": a.epochs, "weights_sha256": sha256_hex(out.read_bytes())}, indent=2))


if __name__ == "__main__":
    main()
