"""
vision/redact.py - blur chat and player-name areas before any screenshot is saved (REQ-DATA-003).

In:   image bytes (PNG/JPG) of a scouting screenshot.
Out:  redact(bytes) -> (redacted PNG bytes, list of blurred rectangles). crop_base(img) keeps only the village area.
      Only the redacted image (or the derived base map) is ever written to data/raw or store/.
Used by: app/main.py (upload), tools/* that save screenshots.

Areas (fractions of width/height, landscape phone screenshots): top-left name/trophy banner, top-right resources,
left-edge chat tab, bottom-left/right buttons. They are blurred hard (kernel 51) so names can't be read.
"""
from __future__ import annotations

import cv2
import numpy as np

# (x0, y0, x1, y1) as fractions of the image size
REDACT_AREAS = {
    "player_banner": (0.0, 0.0, 0.36, 0.22),   # 0.22, not 0.16: letterboxed captures push the name lower
    "resources": (0.62, 0.0, 1.0, 0.20),
    "chat_tab": (0.0, 0.25, 0.06, 0.75),
    "bottom_left": (0.0, 0.82, 0.22, 1.0),
    "bottom_right": (0.80, 0.82, 1.0, 1.0),
}


def decode(data: bytes) -> np.ndarray:
    """Decode image bytes; raises ValueError for anything that is not a readable image."""
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("not a readable image")
    return img


def redact_array(img: np.ndarray, areas=REDACT_AREAS) -> tuple[np.ndarray, list[dict]]:
    """Black out the screen areas that can show names or tags; returns the image and what was covered."""
    out = img.copy()
    h, w = out.shape[:2]
    done = []
    for name, (fx0, fy0, fx1, fy1) in areas.items():
        x0, y0, x1, y1 = int(fx0 * w), int(fy0 * h), int(fx1 * w), int(fy1 * h)
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        roi = out[y0:y1, x0:x1]
        small = cv2.resize(roi, (max(1, (x1 - x0) // 16), max(1, (y1 - y0) // 16)), interpolation=cv2.INTER_AREA)
        out[y0:y1, x0:x1] = cv2.GaussianBlur(cv2.resize(small, (x1 - x0, y1 - y0), interpolation=cv2.INTER_LINEAR),
                                             (51, 51), 0)
        done.append({"area": name, "rect": [x0, y0, x1, y1]})
    return out, done


def redact(data: bytes) -> tuple[bytes, list[dict]]:
    """Redact image bytes and return PNG bytes with the list of covered areas."""
    out, done = redact_array(decode(data))
    ok, buf = cv2.imencode(".png", out)
    if not ok:
        raise ValueError("could not encode redacted image")
    return buf.tobytes(), done


def crop_base(img: np.ndarray, margin=(0.06, 0.16, 0.94, 0.82)) -> np.ndarray:
    """Crop the base area out of a full screenshot."""
    h, w = img.shape[:2]
    return img[int(margin[1] * h):int(margin[3] * h), int(margin[0] * w):int(margin[2] * w)].copy()
