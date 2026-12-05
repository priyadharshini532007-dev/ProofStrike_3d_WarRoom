"""
vision/train.py - fine-tune the YOLO detector on data/labels (REQ-SCOUT-001, M3).

In:   data/labels (YOLO txt) + data/raw images, data/labels/classes.txt; the frozen split must pass
      tools/split_by_base.py --check first (no test base in training).
Out:  models/detector.pt and eval/results/train_run.json (epochs, image counts, weights hash).
Used by: vision/detect.py.

Two inputs:
  --data data/hf_yolo/data.yaml   the public CC BY set imported by tools/import_coco.py (its own train/valid/test split)
  (no --data)                     our own screenshots in data/raw + data/labels, after tools/split_by_base.py --check
Starting weights (e.g. yolo11n.pt) are downloaded by ultralytics on first use - ask before running on a new machine.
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
    """Train the detector from the command line (offline tool)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="yolo11n.pt")
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--data", default=None, help="ready YOLO data.yaml with its own train/val split")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--batch", type=int, default=8)
    a = ap.parse_args()
    if a.data:
        return train(Path(a.data).resolve(), a, images=len(list((Path(a.data).parent / "train" / "images").glob("*"))))
    problems = check()
    if problems:
        raise SystemExit("refusing to train: " + "; ".join(problems))
    images = sorted((ROOT / "data" / "raw").glob("*.png")) + sorted((ROOT / "data" / "raw").glob("*.jpg"))
    if len(images) < 50:
        raise SystemExit(f"only {len(images)} labelled images; collect more first (target ~300)")
    raise SystemExit("own-screenshot training needs a held-out val split; use --data until data/labels has one")


def train(cfg: Path, a, images: int):
    """Run one YOLO training with fixed seeds and return its metrics."""
    from ultralytics import YOLO
    model = YOLO(a.base)
    res = model.train(data=str(cfg), epochs=a.epochs, imgsz=a.imgsz, seed=44, deterministic=True, device=a.device,
                      batch=a.batch, cache="ram", workers=4, project=str(ROOT / "runs"), name="detector", exist_ok=True, plots=False)
    best = Path(res.save_dir) / "weights" / "best.pt"
    out = ROOT / "models" / "detector.pt"
    out.parent.mkdir(exist_ok=True)
    shutil.copyfile(best, out)
    (ROOT / "eval" / "results" / "train_run.json").write_text(json.dumps(
        {"data": str(cfg.relative_to(ROOT)), "train_images": images, "epochs": a.epochs, "imgsz": a.imgsz,
         "base": a.base, "batch": a.batch, "weights_sha256": sha256_hex(out.read_bytes())}, indent=2))
    print("wrote", out)


if __name__ == "__main__":
    main()
