"""tests_py/test_redact.py - REQ-DATA-003: name and chat areas are blurred, the village area is untouched."""
import cv2
import numpy as np

from vision import redact as R


def test_redact_blurs_text_areas_only():
    img = np.full((720, 1280, 3), 90, np.uint8)
    cv2.putText(img, "PlayerName123", (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 3)
    cv2.putText(img, "CHAT", (5, 360), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    cv2.rectangle(img, (500, 300), (700, 450), (0, 0, 255), -1)            # "village" content
    ok, buf = cv2.imencode(".png", img)
    out_bytes, areas = R.redact(buf.tobytes())
    out = R.decode(out_bytes)
    assert {a["area"] for a in areas} >= {"player_banner", "chat_tab"}
    banner_before, banner_after = img[0:115, 0:460], out[0:115, 0:460]
    assert banner_after.std() < banner_before.std() * 0.5                 # text detail destroyed
    assert np.array_equal(img[300:450, 500:700], out[300:450, 500:700])   # village untouched


def test_crop_base():
    img = np.zeros((100, 200, 3), np.uint8)
    assert R.crop_base(img).shape[:2] == (66, 176)
