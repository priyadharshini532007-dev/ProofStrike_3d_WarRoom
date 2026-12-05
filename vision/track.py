"""
vision/track.py - multi-frame object tracking for gameplay video (REQ-MP-016, REQ-MP-017).

In:   frames = [{"index": frame number, "detections": [{"cls", "conf", "box_px": (x0, y0, x1, y1)}]}] in time order
      (vision/video.py samples the frames, vision/detect.py detects on each), and the index of the analysed frame.
Out:  {"method", "frames", "tracks": [{track_id, cls, frames_seen, frames_total, mean_conf, status, in_analysed_frame,
      last_box_px}], "summary": {visible, inferred, uncertain, unidentified}}.
Method (stated): IoU + class association, greedy by IoU, in pan-compensated coordinates (the camera's pan between
frames is the median shift of nearest same-class detections, accumulated over the clip) (a ByteTrack-style tracker without a motion model or appearance
features). Statuses, never hidden:
  visible       stable track that is in the analysed frame
  inferred      stable track NOT in the analysed frame (seen in other frames: probably covered or off-screen there)
  uncertain     seen in too few frames, or its match was ambiguous (two candidates within IoU margin)
  unidentified  mean confidence below UNIDENTIFIED_CONF: something is there, the class is not trusted
"""
from __future__ import annotations

import statistics

IOU_MIN = 0.3
AMBIGUOUS_MARGIN = 0.1
STABLE_SHARE = 0.6
UNIDENTIFIED_CONF = 0.4


def iou(a, b) -> float:
    """Intersection over union of two boxes."""
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def _centre(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def camera_shift(prev: list[dict], cur: list[dict]) -> tuple[float, float]:
    """Median displacement from each current detection to the nearest previous one of the same class."""
    dx, dy = [], []
    for d in cur:
        same = [p for p in prev if p["cls"] == d["cls"]]
        if not same:
            continue
        c = _centre(d["box_px"])
        p = min(same, key=lambda q: (_centre(q["box_px"])[0] - c[0]) ** 2 + (_centre(q["box_px"])[1] - c[1]) ** 2)
        pc = _centre(p["box_px"])
        dx.append(c[0] - pc[0])
        dy.append(c[1] - pc[1])
    return (statistics.median(dx), statistics.median(dy)) if dx else (0.0, 0.0)


def track(frames: list[dict], analysed_index: int | None = None) -> dict:
    """Follow buildings across video frames, compensating for camera pan; each track says how often it was seen."""
    tracks: list[dict] = []
    prev_dets: list[dict] = []
    cx = cy = 0.0                       # cumulative camera pan: tracks live in pan-compensated (world) coordinates,
    for f in frames:                    # so a building hidden for a few frames is still matched where it should be
        dets = f["detections"]
        sx, sy = camera_shift(prev_dets, dets) if prev_dets else (0.0, 0.0)
        cx, cy = cx + sx, cy + sy
        world = [(d["box_px"][0] - cx, d["box_px"][1] - cy, d["box_px"][2] - cx, d["box_px"][3] - cy) for d in dets]
        used: set[int] = set()
        pairs = []                      # (iou, track, detection) in world coordinates
        for ti, t in enumerate(tracks):
            for di, d in enumerate(dets):
                if d["cls"] == t["cls"]:
                    v = iou(t["world_box"], world[di])
                    if v >= IOU_MIN:
                        pairs.append((v, ti, di))
        pairs.sort(reverse=True)
        matched_t: set[int] = set()
        for v, ti, di in pairs:
            if ti in matched_t or di in used:
                continue
            rivals = [w for w, tj, dj in pairs if dj == di and tj != ti and w >= v - AMBIGUOUS_MARGIN]
            t = tracks[ti]
            if rivals:
                t["ambiguous"] = True
            t["boxes"].append((f["index"], dets[di]["box_px"]))
            t["confs"].append(dets[di]["conf"])
            t["last_box_px"], t["last_frame"], t["world_box"] = dets[di]["box_px"], f["index"], world[di]
            matched_t.add(ti)
            used.add(di)
        for di, d in enumerate(dets):
            if di not in used:
                tracks.append({"cls": d["cls"], "boxes": [(f["index"], d["box_px"])], "confs": [d["conf"]],
                               "last_box_px": d["box_px"], "last_frame": f["index"], "world_box": world[di],
                               "ambiguous": False})
        prev_dets = dets
    n = len(frames)
    out, summary = [], {"visible": 0, "inferred": 0, "uncertain": 0, "unidentified": 0}
    for i, t in enumerate(tracks, 1):
        seen = len(t["boxes"])
        conf = statistics.mean(t["confs"])
        in_analysed = analysed_index is not None and any(fi == analysed_index for fi, _ in t["boxes"])
        if conf < UNIDENTIFIED_CONF:
            status = "unidentified"
        elif t["ambiguous"] or seen / max(1, n) < STABLE_SHARE:
            status = "uncertain"
        elif analysed_index is not None and not in_analysed:
            status = "inferred"
        else:
            status = "visible"
        summary[status] += 1
        out.append({"track_id": f"T-{i:03d}", "cls": t["cls"], "frames_seen": seen, "frames_total": n,
                    "mean_conf": round(conf, 3), "status": status, "in_analysed_frame": in_analysed,
                    "last_box_px": [round(v, 1) for v in t["last_box_px"]]})
    return {"method": "IoU + class association with camera-pan compensation (median nearest same-class shift); "
                      f"stable if seen in >= {int(STABLE_SHARE * 100)}% of frames",
            "frames": [f["index"] for f in frames], "tracks": out, "summary": summary}
