"""
eval/detector_eval.py - detector report on the frozen test split (REQ-EVAL-005, M3 done-when).

In:   --labels data/test_locked (YOLO txt ground truth), --pred <dir> (YOLO txt + confidence as 6th column, written by
      --predict with models/detector.pt), data/labels/meta.csv for scenery, data/corrections/*.jsonl.
Out:  eval/results/detector.json: per-class precision/recall at IoU 0.5 and conf >= 0.40 (the placement threshold),
      per-scenery recall with the weakest scenery named, corrections per screenshot, n for every number.
Used by: eval/make_slide.py (weakest-class recall).
BLOCKED (BLK-002) for real numbers: needs the frozen labelled split and trained weights.
"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.split_by_base import iou, read_yolo  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONF_MIN = 0.40


def read_pred(p: Path):
    out = []
    for l in p.read_text(encoding="utf-8").splitlines():
        v = l.split()
        if v and float(v[5]) >= CONF_MIN:
            out.append((int(v[0]), [float(x) for x in v[1:5]], float(v[5])))
    return out


def evaluate(label_dir: Path, pred_dir: Path, classes: list[str], scenery: dict[str, str] | None = None,
             corrections_dir: Path | None = None) -> dict:
    tp, fp, fn = defaultdict(int), defaultdict(int), defaultdict(int)
    sc_tp, sc_n = defaultdict(int), defaultdict(int)
    images = 0
    for lf in sorted(label_dir.glob("*.txt")):
        if lf.name == "classes.txt":
            continue
        images += 1
        gt = read_yolo(lf)
        pf = pred_dir / lf.name
        preds = sorted(read_pred(pf), key=lambda p: -p[2]) if pf.exists() else []
        used = set()
        for c, box, _ in preds:
            best, bj = 0.0, None
            for j, (gc, gb) in enumerate(gt):
                if j in used or gc != c:
                    continue
                o = iou(box, gb)
                if o > best:
                    best, bj = o, j
            if bj is not None and best >= 0.5:
                used.add(bj)
                tp[c] += 1
            else:
                fp[c] += 1
        sc = (scenery or {}).get(lf.stem, "unknown")
        for j, (gc, _) in enumerate(gt):
            sc_n[sc] += 1
            if j in used:
                sc_tp[sc] += 1
            else:
                fn[gc] += 1
    per_class = {}
    for i, name in enumerate(classes):
        n_gt = tp[i] + fn[i]
        n_pred = tp[i] + fp[i]
        per_class[name] = {"precision": tp[i] / n_pred if n_pred else None, "recall": tp[i] / n_gt if n_gt else None,
                           "n_ground_truth": n_gt, "n_predicted": n_pred}
    per_scenery = {s: {"recall": sc_tp[s] / sc_n[s], "n": sc_n[s]} for s in sc_n}
    scored = [(v["recall"], k) for k, v in per_class.items() if v["recall"] is not None]
    corrections = 0
    if corrections_dir and corrections_dir.exists():
        corrections = sum(len(f.read_text(encoding="utf-8").splitlines()) for f in corrections_dir.glob("*.jsonl"))
    return {"images": images, "iou": 0.5, "conf_min": CONF_MIN, "per_class": per_class, "per_scenery": per_scenery,
            "weakest_class": min(scored)[1] if scored else None,
            "weakest_scenery": min(per_scenery, key=lambda s: per_scenery[s]["recall"]) if per_scenery else None,
            "corrections_total": corrections,
            "corrections_per_screenshot": corrections / images if images else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default=str(ROOT / "data" / "test_locked"))
    ap.add_argument("--pred", default=str(ROOT / "eval" / "results" / "detector_pred"))
    ap.add_argument("--data", default=None, help="YOLO data.yaml: predict its test split with models/detector.pt")
    a = ap.parse_args()
    if a.data:
        return eval_yaml(Path(a.data))
    labels = Path(a.labels)
    classes_file = ROOT / "data" / "labels" / "classes.txt"
    if not classes_file.exists() or not any(labels.glob("*.txt")):
        raise SystemExit("no frozen labelled test split yet (BLK-002)")
    classes = classes_file.read_text(encoding="utf-8").split()
    meta = ROOT / "data" / "labels" / "meta.csv"
    scenery = {Path(r["image"]).stem: r.get("scenery", "?") for r in csv.DictReader(meta.open())} if meta.exists() else {}
    r = evaluate(labels, Path(a.pred), classes, scenery, ROOT / "data" / "corrections")
    out = ROOT / "eval" / "results" / "detector.json"
    out.write_text(json.dumps(r, indent=2), encoding="utf-8")
    print(json.dumps(r, indent=2))


def predict(weights: Path, images: Path, out: Path) -> None:
    """Writes one YOLO txt per image with confidence as the 6th column (all boxes >= 0.01; CONF_MIN filters later)."""
    from ultralytics import YOLO
    model = YOLO(str(weights))
    out.mkdir(parents=True, exist_ok=True)
    for im in sorted(images.glob("*")):
        r = model.predict(str(im), conf=0.01, device="cpu", verbose=False, imgsz=640)[0]
        lines = [f"{int(c)} {x:.6f} {y:.6f} {w:.6f} {h:.6f} {float(cf):.4f}"
                 for (x, y, w, h), c, cf in zip(r.boxes.xywhn.tolist(), r.boxes.cls.tolist(), r.boxes.conf.tolist())]
        (out / (im.stem + ".txt")).write_text("\n".join(lines) + "\n", encoding="utf-8")


def eval_yaml(cfg: Path) -> dict:
    d = json.loads(cfg.read_text(encoding="utf-8"))
    names = d["names"]
    classes = [names[str(i)] if str(i) in names else names[i] for i in range(len(names))]
    base = Path(d["path"])
    pred = ROOT / "eval" / "results" / "detector_pred"
    predict(ROOT / "models" / "detector.pt", base / d["test"], pred)
    r = evaluate(base / "test" / "labels", pred, classes)
    r["data"] = str(cfg)
    r["note"] = ("public CC BY set (Find This Base), Town Hall 13 bases only; archer_tower and wall are not labelled "
                 "in it, so the detector cannot find them")
    out = ROOT / "eval" / "results" / "detector.json"
    out.write_text(json.dumps(r, indent=2), encoding="utf-8")
    print(json.dumps(r, indent=2))
    return r


if __name__ == "__main__":
    main()
