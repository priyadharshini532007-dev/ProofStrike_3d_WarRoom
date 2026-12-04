"""
tools/import_coco.py - converts a public COCO-format detection set (e.g. the CC BY 4.0 Find This Base set on Hugging
Face, keremberke/clash-of-clans-object-detection) into YOLO txt labels with Proofstrike class names (REQ-DATA-001).

In:   --src folder with train/valid/test subfolders, each holding images + _annotations.coco.json
Out:  data/hf_yolo/{train,valid,test}/{images,labels}, data/hf_yolo/data.yaml, data/hf_yolo/import_report.json
Used by: vision/train.py --data data/hf_yolo/data.yaml

The set's own split is kept, and the import refuses if one original screenshot shows up in two splits.
Classes the set does not label (archer_tower, wall) are listed in the report: the detector cannot find them.
"""
import argparse
import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAP = {"ad": "air_defense", "canon": "cannon", "inferno": "inferno_tower", "mortar": "mortar",
       "wizztower": "wizard_tower", "xbow": "x_bow", "scattershot": "scattershot", "eagle": "eagle_artillery",
       "clancastle": "clan_castle", "th13": "town_hall", "bombtower": "bomb_tower", "airsweeper": "air_sweeper",
       "kingpad": "hero_pad", "queenpad": "hero_pad", "wardenpad": "hero_pad", "rcpad": "hero_pad"}
CLASSES = sorted(set(MAP.values()))
NOT_LABELLED = ["archer_tower", "wall"]


def original(name: str) -> str:
    """Roboflow names files <original>_jpg.rf.<hash>.jpg; the original part identifies the screenshot."""
    return re.sub(r"\.rf\.[0-9a-f]+\.\w+$", "", name)


def convert(src: Path, out: Path) -> dict:
    seen, report = {}, {"source": str(src), "classes": CLASSES, "not_labelled": NOT_LABELLED, "splits": {}}
    if out.exists():
        shutil.rmtree(out)
    for split in ("train", "valid", "test"):
        d = json.loads((src / split / "_annotations.coco.json").read_text(encoding="utf-8"))
        cats = {c["id"]: c["name"] for c in d["categories"]}
        by_img = {}
        for a in d["annotations"]:
            if cats[a["category_id"]] in MAP:
                by_img.setdefault(a["image_id"], []).append(a)
        (out / split / "images").mkdir(parents=True)
        (out / split / "labels").mkdir(parents=True)
        counts = Counter()
        for im in d["images"]:
            o = original(im["file_name"])
            if seen.setdefault(o, split) != split:
                raise SystemExit(f"screenshot {o} is in both {seen[o]} and {split}: split leaks")
            shutil.copyfile(src / split / im["file_name"], out / split / "images" / im["file_name"])
            W, H, lines = im["width"], im["height"], []
            for a in by_img.get(im["id"], []):
                x, y, w, h = a["bbox"]
                c = MAP[cats[a["category_id"]]]
                counts[c] += 1
                lines.append(f"{CLASSES.index(c)} {(x + w / 2) / W:.6f} {(y + h / 2) / H:.6f} {w / W:.6f} {h / H:.6f}")
            (out / split / "labels" / (Path(im["file_name"]).stem + ".txt")).write_text("\n".join(lines) + "\n")
        report["splits"][split] = {"images": len(d["images"]), "boxes": dict(sorted(counts.items()))}
    (out / "data.yaml").write_text(json.dumps({"path": str(out), "train": "train/images", "val": "valid/images",
                                               "test": "test/images", "names": dict(enumerate(CLASSES))}, indent=1))
    (out / "import_report.json").write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(ROOT / "data" / "raw" / "hf_keremberke" / "x"))
    ap.add_argument("--out", default=str(ROOT / "data" / "hf_yolo"))
    a = ap.parse_args()
    print(json.dumps(convert(Path(a.src), Path(a.out)), indent=1))
