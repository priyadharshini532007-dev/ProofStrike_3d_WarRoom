"""
tools/data_report.py - counts of labelled data per class, Town Hall level and scenery (REQ-DATA-001).

In:   data/labels/*.txt (YOLO: "cls cx cy w h" per line), data/labels/classes.txt (one class name per line),
      data/labels/meta.csv (image,base_id,th,scenery) - written while labelling in Label Studio.
Out:  eval/results/data_report.json and a printed table; exit 1 when fewer than --min images (default 300 target).
Used by: the M2c done-check and governance/requirements.json REQ-DATA-001 evidence.
"""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MVP_CLASSES = ["town_hall", "archer_tower", "cannon", "air_defense", "inferno_tower", "wall", "mortar", "wizard_tower",
               "x_bow", "scattershot", "eagle_artillery", "clan_castle", "other_building", "unknown"]


def report(label_dir: Path, min_images: int = 300) -> dict:
    classes_file = label_dir / "classes.txt"
    classes = classes_file.read_text(encoding="utf-8").split() if classes_file.exists() else MVP_CLASSES
    per_class, images = Counter(), 0
    for f in sorted(label_dir.glob("*.txt")):
        if f.name == "classes.txt":
            continue
        images += 1
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                per_class[classes[int(line.split()[0])]] += 1
    th, scenery = Counter(), Counter()
    meta = label_dir / "meta.csv"
    if meta.exists():
        for row in csv.DictReader(meta.open(encoding="utf-8")):
            th[row.get("th", "?")] += 1
            scenery[row.get("scenery", "?")] += 1
    return {"images": images, "target_images": min_images, "boxes_per_class": dict(per_class),
            "classes_without_boxes": [c for c in classes if per_class[c] == 0], "per_town_hall": dict(th),
            "per_scenery": dict(scenery), "meets_target": images >= min_images}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default=str(ROOT / "data" / "labels"))
    ap.add_argument("--min", type=int, default=300)
    a = ap.parse_args()
    r = report(Path(a.labels), a.min)
    out = ROOT / "eval" / "results" / "data_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=2), encoding="utf-8")
    print(json.dumps(r, indent=2))
    sys.exit(0 if r["meets_target"] else 1)


if __name__ == "__main__":
    main()
