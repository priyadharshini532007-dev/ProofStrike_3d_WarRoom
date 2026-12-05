"""tests_py/test_video.py - gameplay video upload: the sharpest sampled frame is analysed and its provenance is ledgered."""
import json

import cv2
import numpy as np
import pytest

from tests_py.test_api import TRUE, client  # noqa: F401  (fixture)
from vision.video import VideoError, best_frame


def make_video(tmp_path, sharp_at=7, n=12):
    path = tmp_path / "clip.avi"
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (320, 240))
    rng = np.random.default_rng(1)
    for i in range(n):
        noise = rng.integers(0, 255, (240, 320, 3), dtype=np.uint8)
        frame = noise if i == sharp_at else cv2.GaussianBlur(noise, (31, 31), 0)
        w.write(frame)
    w.release()
    return path.read_bytes()


def test_best_frame_picks_the_sharpest(tmp_path):
    png, src = best_frame(make_video(tmp_path), samples=12)
    assert src["kind"] == "video" and src["frame_index"] == 7 and src["frames_sampled"] == 12
    assert src["time_s"] == pytest.approx(0.7) and len(src["sha256"]) == 64
    assert cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR).shape == (240, 320, 3)


def test_oversized_frames_are_refused_before_decoding(tmp_path, monkeypatch):
    monkeypatch.setattr("vision.video.MAX_SIDE", 200)             # the test clip is 320 x 240
    with pytest.raises(VideoError, match="at most 200 pixels"):
        best_frame(make_video(tmp_path))


def test_decoding_stops_at_the_time_budget_and_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr("vision.video.DECODE_BUDGET_S", -1.0)     # already over budget after the first frame
    _, src = best_frame(make_video(tmp_path), samples=12)
    assert src["frames_sampled"] == 1
    assert "decode budget" in src["method"]


def test_bad_videos_are_refused():
    with pytest.raises(VideoError):
        best_frame(b"")
    with pytest.raises(VideoError):
        best_frame(b"not a video at all")


def test_video_upload_runs_and_ledgers_the_frame(client, tmp_path):  # noqa: F811
    assert client.post("/api/runs", data={"th_level": "13"}).status_code == 422
    vid = make_video(tmp_path)
    taps = json.dumps([TRUE.tile_to_px(0, 0), TRUE.tile_to_px(44, 0)])
    r = client.post("/api/runs", files={"video": ("clip.avi", vid, "video/x-msvideo")}, data={"th_level": "13", "taps": taps})
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]
    assert r.json()["source"]["frame_index"] == 7
    import time
    for _ in range(200):
        if client.get(f"/api/runs/{run_id}").json()["run"]["status"] in ("finished", "error"):
            break
        time.sleep(0.05)
    lines = client.get("/api/ledger/lines").json()["lines"]
    run_lines = [l for l in lines if l["run_id"] == run_id and l["kind"] == "run" and "source" in l["body"]]
    assert run_lines and run_lines[0]["body"]["source"]["sha256"] == r.json()["source"]["sha256"]
    assert client.post("/api/ledger/verify", json={}).json()["ok"]
    bad = client.post("/api/runs", files={"video": ("x.mp4", b"junk", "video/mp4")}, data={"th_level": "13"})
    assert bad.status_code == 422 and bad.json()["detail"].startswith("video:")
