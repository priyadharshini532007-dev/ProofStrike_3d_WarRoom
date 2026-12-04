"""tests_py/test_track.py - REQ-MP-016/017: persistent ids across a panning camera, explicit uncertainty."""
from vision.track import camera_shift, iou, track


def box(x, y, s=40):
    return (x, y, x + s, y + s)


def frames(pan=25):
    out = []
    for i in range(6):
        dx = i * pan
        dets = [{"cls": "cannon", "conf": 0.9, "box_px": box(100 + dx, 100)},
                {"cls": "cannon", "conf": 0.9, "box_px": box(400 + dx, 300)},
                {"cls": "air_defense", "conf": 0.3, "box_px": box(250 + dx, 500)}]
        if i in (0, 1, 2, 4, 5):          # covered by a troop in frame 3 (the analysed one)
            dets.append({"cls": "inferno_tower", "conf": 0.8, "box_px": box(600 + dx, 120)})
        if i == 2:                         # a one-frame blip
            dets.append({"cls": "mortar", "conf": 0.7, "box_px": box(50 + dx, 600)})
        out.append({"index": i * 10, "detections": dets})
    return out


def test_ids_persist_under_camera_pan_and_statuses_are_explicit():
    r = track(frames(pan=30), analysed_index=30)
    by = {t["cls"]: t for t in r["tracks"]}
    cannons = [t for t in r["tracks"] if t["cls"] == "cannon"]
    assert len(cannons) == 2 and all(t["frames_seen"] == 6 and t["status"] == "visible" for t in cannons)
    assert by["inferno_tower"]["status"] == "inferred" and by["inferno_tower"]["frames_seen"] == 5
    assert by["air_defense"]["status"] == "unidentified"
    assert by["mortar"]["status"] == "uncertain"
    assert r["summary"] == {"visible": 2, "inferred": 1, "uncertain": 1, "unidentified": 1}
    assert len({t["track_id"] for t in r["tracks"]}) == len(r["tracks"])


def test_without_pan_compensation_a_fast_pan_would_break_tracks():
    f = frames(pan=60)
    assert iou(f[0]["detections"][0]["box_px"], f[1]["detections"][0]["box_px"]) < 0.3   # raw IoU fails
    assert camera_shift(f[0]["detections"], f[1]["detections"]) == (60.0, 0.0)
    r = track(f, analysed_index=0)
    assert sum(1 for t in r["tracks"] if t["cls"] == "cannon") == 2                     # still two persistent ids
