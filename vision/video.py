"""
vision/video.py - pick one still frame from an uploaded gameplay video so the normal Scout pipeline can read it.

In:   video bytes (mp4 / webm / mov; whatever the local OpenCV build can decode), at most MAX_BYTES.
Out:  (png_bytes, provenance) where provenance = {kind:"video", sha256, frames_total, fps, frames_sampled,
      frame_index, time_s, sharpness, method}. The provenance is written to the Proof Ledger with the run
      (agents/loop.py: run record "source"), so the receipt says which frame was analysed.
Used by: app/main.py POST /api/runs (field `video`).

Method (stated, not hidden): sample up to SAMPLES frames evenly across the clip and keep the sharpest one
(variance of the Laplacian). A battle video usually shows the base before troops land; the sharpest frame is a
heuristic, not a guarantee that the whole base is visible - Scout's own grid fit and confidence still apply.
The video file is written to a temporary file only because OpenCV cannot decode from memory; it is deleted at once.
"""
from __future__ import annotations

import hashlib
import os
import tempfile
import time

import cv2
import numpy as np

MAX_BYTES = 80 * 1024 * 1024
SAMPLES = 24
MAX_SIDE = 4096            # pixels per frame side: a larger frame is refused before any is decoded
DECODE_BUDGET_S = 20.0    # wall-clock budget for sampling; past it, the frames read so far are used (and said so)


class VideoError(ValueError):
    """A video that cannot be read, is too long or has no usable frame."""
    pass


def sharpness(frame: np.ndarray) -> float:
    """Sharpness of a frame (variance of the Laplacian); used to pick the clearest frames."""
    grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(grey, cv2.CV_64F).var())


TRACK_FRAMES = 8


def _sample(cap, idxs: list[int], keep: bool):
    """Read the frames at `idxs` and keep the sharpest; stops early (after at least one frame) at the decode budget.
    Returns (best (sharpness, index, frame) or None, frames read, kept frames when `keep`, whether the budget hit)."""
    best = None
    read = 0
    kept: list[tuple[int, np.ndarray]] = []
    started, budget_hit = time.monotonic(), False
    for i in idxs:
        if read and time.monotonic() - started > DECODE_BUDGET_S:   # always at least one frame
            budget_hit = True
            break
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        read += 1
        if keep:                                  # frames are held in memory only when tracking needs them
            kept.append((i, frame))
        s = sharpness(frame)
        if best is None or s > best[0]:
            best = (s, i, frame)
    return best, read, kept, budget_hit


def best_frame(data: bytes, samples: int = SAMPLES, keep_frames: int = 0) -> tuple[bytes, dict]:
    """keep_frames > 0: also return up to that many evenly spaced sampled frames (PNG) in provenance["_frames"]
    for vision/track.py; the caller removes "_frames" before the provenance is recorded."""
    if not data:
        raise VideoError("video is empty")
    if len(data) > MAX_BYTES:
        raise VideoError("video is larger than 80 MB")
    fd, path = tempfile.mkstemp(suffix=".video")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        cap = cv2.VideoCapture(path)
        try:
            if not cap.isOpened():
                raise VideoError("could not decode the video (try MP4/H.264)")
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            if total <= 0:
                raise VideoError("the video has no readable frames")
            w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            if w > MAX_SIDE or h > MAX_SIDE:
                raise VideoError(f"video frames are {w}x{h} pixels; at most {MAX_SIDE} pixels a side")
            n = max(1, min(samples, total))
            idxs = sorted({round(i * (total - 1) / max(1, n - 1)) for i in range(n)})
            best, read, kept, budget_hit = _sample(cap, idxs, keep_frames > 0)
        finally:
            cap.release()
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if best is None:
        raise VideoError("no frame could be read from the video")
    s, i, frame = best
    ok, buf = cv2.imencode(".png", frame)
    if not ok:
        raise VideoError("could not encode the chosen frame")
    prov = {
        "kind": "video",
        "sha256": hashlib.sha256(data).hexdigest(),
        "frames_total": total,
        "fps": round(fps, 3),
        "frames_sampled": read,
        "frame_index": int(i),
        "time_s": round(i / fps, 3) if fps > 0 else None,
        "sharpness": round(s, 2),
        "method": f"sharpest of {read} evenly sampled frames (variance of Laplacian)"
                  + (f"; sampling stopped at the {DECODE_BUDGET_S:.0f} s decode budget" if budget_hit else ""),
    }
    if keep_frames > 0 and kept:
        step = max(1, len(kept) // keep_frames)
        chosen = kept[::step][:keep_frames]
        if all(fi != i for fi, _ in chosen):
            chosen = sorted(chosen[:-1] + [(i, frame)], key=lambda x: x[0])   # the analysed frame is always tracked
        prov["_frames"] = [(fi, cv2.imencode(".png", fr)[1].tobytes()) for fi, fr in chosen]
    return buf.tobytes(), prov
