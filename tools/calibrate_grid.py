"""
tools/calibrate_grid.py - measure, from labelled screenshots, what vision/grid.py needs to read the tile grid, then
measure how well the fit works on the splits that were not used.

In:   data/hf_yolo (YOLO labels; train for calibration, valid + test held out), models/detector.pt (optional).
Out:  vision/grid_calibration.json (per class: box width as a share of the footprint, lift above it) and
      eval/results/grid_fit.json (pass rate, independent scale agreement, impossible overlaps,
      detector boxes against label boxes).
Run:  python tools/calibrate_grid.py [--no-detector]
Nothing here uses hand-placed grid positions: the dataset has none. The checks are therefore internal ones - two
independent estimates of the scale that must agree, and footprints that must not overlap - not tile accuracy.
"""
import json
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agents.scout import asset_of, status_for  # noqa: E402
from rules import load_rules  # noqa: E402
from vision import grid as G  # noqa: E402

DATA = ROOT / "data" / "hf_yolo"
CALIB = ROOT / "vision" / "grid_calibration.json"
OUT = ROOT / "eval" / "results" / "grid_fit.json"
AGREE = 0.005                    # two scales agree when within 0.5 %


def load(split: str, names: dict) -> list[tuple[Path, list[dict]]]:
    from PIL import Image

    out = []
    for label in sorted((DATA / split / "labels").glob("*.txt")):
        image = DATA / split / "images" / f"{label.stem}.jpg"
        w, h = Image.open(image).size
        dets = []
        for line in label.read_text().split("\n"):
            if not line.strip():
                continue
            k, cx, cy, bw, bh = line.split()
            cx, cy, bw, bh = float(cx) * w, float(cy) * h, float(bw) * w, float(bh) * h
            dets.append({"cls": names[k], "conf": 1.0, "box_px": [cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2]})
        out.append((image, dets))
    return out


def arrays(dets, sizes):
    box = np.array([d["box_px"] for d in dets], dtype=float)
    return (box[:, 0] + box[:, 2]) / 2, box[:, 3], box[:, 2] - box[:, 0], np.array([sizes[d["cls"]] for d in dets])


def peak(guess: float, span: float, coherence) -> float:
    scales = np.linspace(guess * (1 - span), guess * (1 + span), 3001)[:, None]
    return float(scales[int(coherence(scales).argmax()), 0])


def horizontal(cx):
    return lambda a: np.abs(np.exp(2j * np.pi * cx / a).mean(axis=1))


def vertical(bottom, classes):
    """Coherence of the box bottoms within each class: needs no calibration, so it is an independent estimate."""
    def f(a):
        total = np.zeros(len(a))
        for c in set(classes):
            m = np.array([k == c for k in classes])
            if m.sum() > 1:
                z = np.exp(2j * np.pi * bottom[m] / (G.ISO_RATIO * a))
                total += (np.abs(z.sum(axis=1)) ** 2 - m.sum()) / (m.sum() - 1)
        return total / len(classes)
    return f


def scales_of(dets, sizes) -> tuple[float, float]:
    cx, bottom, w, n = arrays(dets, sizes)
    guess = float(np.median(w / (2 * n * G.DEFAULT_WIDTH)))
    return peak(guess, 0.3, horizontal(cx)), peak(guess, 0.3, vertical(bottom, [d["cls"] for d in dets]))


def overlaps(dets, tiles, sizes) -> tuple[int, int]:
    bad = total = 0
    for (a, p), (b, q) in combinations(zip(dets, tiles), 2):
        total += 1
        bad += all(p[i] < q[i] + sizes[b["cls"]] and q[i] < p[i] + sizes[a["cls"]] for i in (0, 1))
    return bad, total


def calibrate(train, sizes) -> dict:
    good = [(d, h) for _, d in train for h, v in [scales_of(d, sizes)] if abs(h - v) / h < AGREE]
    widths = defaultdict(list)
    for dets, a in good:
        _, _, w, n = arrays(dets, sizes)
        for d, share in zip(dets, w / (2 * n * a)):
            widths[d["cls"]].append(share)
    width = {c: float(np.median(v)) for c, v in widths.items()}
    # lift: bottom / half-height minus (x - y) leaves the same value (mod 2) for a class in every image, up to one
    # per-image origin; solve for both alternately. The most frequent class is the zero of the scale.
    ref = Counter(d["cls"] for dets, _ in good for d in dets).most_common(1)[0][0]
    lift = {c: 0.0 for c in width}
    for _ in range(40):
        acc = defaultdict(complex)
        for dets, a in good:
            cx, bottom, _, _ = arrays(dets, sizes)
            phase = np.angle(np.exp(2j * np.pi * cx / a).mean()) / (2 * np.pi)
            rest = bottom / (G.ISO_RATIO * a) - np.round(cx / a - phase)
            z = np.exp(1j * np.pi * (rest - np.array([lift[d["cls"]] for d in dets])))
            origin = np.angle(z.mean()) / np.pi
            for d, r in zip(dets, rest):
                acc[d["cls"]] += np.exp(1j * np.pi * (r - origin))
        angles = {c: np.angle(v) / np.pi for c, v in acc.items()}
        lift = {c: float((v - angles[ref] + 1) % 2 - 1) for c, v in angles.items()}
    # a lift is only known modulo 2; footprints cannot overlap, so keep the branch that overlaps least
    for cls in sorted(lift):
        if cls == ref:
            continue
        def clashes(value, cls=cls):
            calib = {c: (width[c], value if c == cls else lift[c]) for c in width}
            total = 0
            for dets, _ in good:
                fit = G.auto_fit(dets, sizes, calib=calib)
                tiles = [G.place(d["box_px"], sizes[d["cls"]], fit, d["cls"]) for d in dets]
                total += overlaps(dets, tiles, sizes)[0]
            return total
        lift[cls] = min((lift[cls], lift[cls] - 2, lift[cls] + 2), key=clashes)
    return {"fitted_on": f"data/hf_yolo train labels: {len(good)} of {len(train)} images whose two scale estimates agree",
            "classes": {c: {"width": round(width[c], 4), "lift": round(lift[c], 4)} for c in sorted(width)}}


def iou(a, b) -> float:
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    both = max(0.0, w) * max(0.0, h)
    return both / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both)


def agreement(labels, found, sizes) -> dict:
    """Tiles from the detector's boxes against tiles from the hand-drawn boxes, after removing the shared offset."""
    same = near = total = 0
    for (_, lab), (_, det) in zip(labels, found):
        a, b = G.auto_fit(det, sizes), G.auto_fit(lab, sizes)
        if a is None or b is None or min(a.score, b.score) < G.FIT_MIN:
            continue
        gaps = []
        for d in det:
            m = max(lab, key=lambda x: iou(x["box_px"], d["box_px"]))
            if m["cls"] == d["cls"] and iou(m["box_px"], d["box_px"]) > 0.5:
                p, q = (G.place(x["box_px"], sizes[x["cls"]], f, x["cls"]) for x, f in ((d, a), (m, b)))
                gaps.append((p[0] - q[0], p[1] - q[1]))
        off = np.abs(np.array(gaps) - np.round(np.median(gaps, axis=0))).max(axis=1)
        same, near, total = same + int((off == 0).sum()), near + int((off <= 1).sum()), total + len(off)
    return {"same_tile": f"{same}/{total}", "within_one_tile": f"{near}/{total}"}


def evaluate(images, sizes, truth_scale: dict | None = None) -> dict:
    scores, agree, bad, total, passed, same = [], [], 0, 0, 0, []
    for image, dets in images:
        fit = G.auto_fit(dets, sizes)
        scores.append(0.0 if fit is None else fit.score)
        if fit is None or fit.score < G.FIT_MIN:
            continue
        passed += 1
        h, v = scales_of(dets, sizes)
        agree.append(abs(h - v) / h < AGREE)
        tiles = [G.place(d["box_px"], sizes[d["cls"]], fit, d["cls"]) for d in dets]
        b, t = overlaps(dets, tiles, sizes)
        bad, total = bad + b, total + t
        if truth_scale:
            same.append(abs(fit.u[0] - truth_scale[image.name]) / truth_scale[image.name] < AGREE)
    out = {"images": len(images), "passed": passed, "median_score": round(float(np.median(scores)), 3),
           "min_score": round(float(min(scores)), 3),
           "independent_scales_agree": f"{int(sum(agree))}/{len(agree)}",
           "overlapping_footprint_pairs": f"{bad}/{total}"}
    if truth_scale:
        out["scale_matches_label_fit"] = f"{int(sum(same))}/{len(same)}"
    return out


def chance(sizes, calib, n: int, trials: int = 1000) -> dict:
    """Scores of boxes at random positions: how often noise alone would pass FIT_MIN."""
    rng, classes, scores = np.random.default_rng(44), sorted(calib), []
    for _ in range(trials):
        dets = []
        for c in rng.choice(classes, n):
            w = 2 * sizes[c] * 16 * calib[c][0]
            tx, ty = rng.uniform(0, G.TILES - 4, 2)                  # anywhere on the grid, not on whole tiles
            x, y = 960 + (tx - ty) * 16, 300 + (tx + ty) * 12
            dets.append({"cls": str(c), "box_px": [x - w / 2, y - w, x + w / 2, y]})
        scores.append(G.auto_fit(dets, sizes).score)
    s = np.array(scores)
    return {"boxes": n, "trials": trials, "share_passing": round(float((s >= G.FIT_MIN).mean()), 4),
            "p99_score": round(float(np.quantile(s, 0.99)), 3)}


def main() -> None:
    names = json.loads((DATA / "data.yaml").read_text(encoding="utf-8"))["names"]
    rules = load_rules.load()
    sizes = {c: int(rules.footprint_of(asset_of(c))[0] or 3) for c in names.values()}
    splits = {s: load(s, names) for s in ("train", "valid", "test")}
    CALIB.write_text(json.dumps(calibrate(splits["train"], sizes), indent=1) + "\n", encoding="utf-8")
    G.calibration.cache_clear()
    held = splits["valid"] + splits["test"]
    result = {"fit_min": G.FIT_MIN, "min_boxes": G.MIN_BOXES, "train_labels": evaluate(splits["train"], sizes),
              "held_out_labels": evaluate(held, sizes),
              "random_positions": [chance(sizes, G.calibration(), n) for n in (G.MIN_BOXES, 20, 37)],
              "limit": "the dataset has no grid positions, so tile accuracy itself is not measured"}
    weights = ROOT / "models" / "detector.pt"
    if "--no-detector" not in sys.argv and weights.exists():
        from vision.detect import Detector

        det = Detector(weights)
        found = [(image, [d for d in det.detect(image.read_bytes()) if status_for(d["cls"], d["conf"])]) for image, _ in held]
        label_scale = {image.name: G.auto_fit(dets, sizes).u[0] for image, dets in held}
        result["held_out_detector"] = {**evaluate(found, sizes, label_scale),
                                       "tiles_vs_label_boxes": agreement(held, found, sizes)}
    OUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
