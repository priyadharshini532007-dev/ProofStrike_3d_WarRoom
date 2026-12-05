"""
vision/detect.py - screenshot -> boxes + class + confidence with the fine-tuned detector (REQ-SCOUT-001).

In:   image bytes; weights at models/detector.pt (trained by vision/train.py on data/labels).
Out:  Detector.detect(bytes) -> [{"cls", "conf", "box_px": (x0, y0, x1, y1)}] down to conf 0.05 (so the Scout can count
      the ones below 0.40 it does not place); Detector.name = "yolo@<first 12 hex of the weights' sha256>".
Used by: agents/scout.py via agents/loop.py, eval/detector_eval.py --predict.

BLOCKED (BLK-002): there are no trained weights until the labelled screenshots exist. Without weights this raises
DetectorUnavailable; nothing in Proofstrike substitutes fake detections for a live run.
"""
from __future__ import annotations

from pathlib import Path

from core.canonical import sha256_hex

ROOT = Path(__file__).resolve().parent.parent
WEIGHTS = ROOT / "models" / "detector.pt"
MIN_CONF = 0.05


class DetectorUnavailable(RuntimeError):
    """The detector weights are missing or cannot be loaded."""
    pass


class Detector:
    """The YOLO building detector (models/detector.pt)."""
    def __init__(self, weights: Path | None = None):
        weights = Path(weights or WEIGHTS)
        if not weights.exists():
            raise DetectorUnavailable(f"no detector weights at {weights} (BLK-002: label data, then vision/train.py)")
        from ultralytics import YOLO
        self.model = YOLO(str(weights))
        self.name = f"yolo@{sha256_hex(weights.read_bytes())[:12]}"
        self.names = self.model.names

    def detect(self, image_bytes: bytes) -> list[dict]:
        """Detected buildings in an image: class, confidence and box in pixels."""
        import cv2
        import numpy as np
        img = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("not a readable image")
        res = self.model.predict(img, conf=MIN_CONF, verbose=False)[0]
        out = []
        for box, conf, cls in zip(res.boxes.xyxy.tolist(), res.boxes.conf.tolist(), res.boxes.cls.tolist()):
            out.append({"cls": self.names[int(cls)], "conf": round(float(conf), 4),
                        "box_px": tuple(round(v, 1) for v in box)})
        return out
