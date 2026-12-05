"""tests_py/test_api.py - REQ-APP-001, REQ-SCOUT-004/010, REQ-LED-003 through HTTP (fake detector + fake models)."""
import json
import time

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import DISCLAIMER, create_app
from tests_py.fake_llm import FakeLLM
from tests_py.test_grid import TRUE, synth


class FakeDetector:
    name = "test-detector@000000000000"

    def detect(self, img):
        d = synth(TRUE, [("town_hall", (20, 20)), ("air_defense", (10, 12)), ("air_defense", (30, 14)),
                         ("inferno_tower", (18, 30)), ("cannon", (25, 8))])
        for x in d:
            x.pop("true")
        d[2]["conf"] = 0.6
        return d


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr("app.corrections.CORR_DIR", tmp_path / "corr")
    app = create_app(tmp_path / "store", llm=FakeLLM(), detector_factory=FakeDetector)
    c = TestClient(app)
    assert c.post("/api/session", json={"name": "tester", "passphrase": "test-passphrase"}).status_code == 200    # local profile + signed session
    return c


def png():
    ok, buf = cv2.imencode(".png", np.full((720, 1280, 3), 80, np.uint8))
    return buf.tobytes()


def start(client):
    taps = json.dumps([TRUE.tile_to_px(0, 0), TRUE.tile_to_px(44, 0)])
    r = client.post("/api/runs", files={"screenshot": ("s.png", png(), "image/png")},
                    data={"th_level": "13", "account": json.dumps({"typed": {"town_hall": 13, "heroes": {"Archer Queen": 80}}}),
                          "taps": taps})
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]
    for _ in range(200):
        s = client.get(f"/api/runs/{run_id}").json()
        if s["run"]["status"] in ("finished", "error"):
            return run_id, s
        time.sleep(0.05)
    raise AssertionError("run did not finish")


def test_basics(client):
    assert client.get("/api/health").json()["detector"] == FakeDetector.name
    assert client.get("/api/about").json()["disclaimer"] == DISCLAIMER
    assert len(client.get("/api/rules").json()["hash"]) == 64
    assert client.get("/village").json()["api"] == "POST /api/village/plan"
    assert client.get("/live").json()["api"].endswith("/callouts")
    assert client.post("/api/account/typed", json={"town_hall": 99}).status_code == 422


def test_run_and_verify(client):
    run_id, s = start(client)
    assert s["run"]["status"] == "finished" and s["verdicts"] and s["wording"]
    evs = client.get(f"/api/runs/{run_id}/events").json()["events"]
    assert evs[0]["type"] == "run.started" and evs[-1]["type"] == "run.finished"
    v = client.post("/api/ledger/verify", json={"run_id": run_id}).json()
    assert v["ok"] and "does not prove" in v["wording"]
    rh = s["run"]["receipt_hash"]
    assert client.get(f"/api/receipts/{rh}/verify").json()["ok"]
    assert client.get("/prep").json()["run"]["run_id"] == run_id


def test_correction(client):
    run_id, s = start(client)
    facts = [e for e in client.get(f"/api/runs/{run_id}/events").json()["events"] if e["type"] == "scout.detection_done"][0]["payload"]["facts"]
    pending = [f for f in facts if f["status"] == "confirm"][0]
    r = client.post(f"/api/facts/{pending['fact_id']}/correct", json={"run_id": run_id, "kind": "confirm"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["fact"]["status"] == "accepted" and body["fact"]["source"].startswith("player-corrected:confirm")
    assert body["rejudged"]                                         # the air-defense count claim was re-checked
    types = [e["type"] for e in client.get(f"/api/runs/{run_id}/events").json()["events"]]
    assert "scout.correction" in types


def test_correction_kinds(client, tmp_path):
    run_id, _ = start(client)
    facts = [e for e in client.get(f"/api/runs/{run_id}/events").json()["events"] if e["type"] == "scout.detection_done"][0]["payload"]["facts"]
    fid = facts[-1]["fact_id"]
    assert client.post(f"/api/facts/{fid}/correct", json={"run_id": run_id, "kind": "change_class", "cls": "mortar"}).json()["fact"]["subject"] == "mortar"
    assert client.post(f"/api/facts/{fid}/correct", json={"run_id": run_id, "kind": "move", "tile": [2, 2]}).json()["fact"]["detection"]["tile"] == [2, 2]
    new = client.post("/api/facts/B-000/correct", json={"run_id": run_id, "kind": "add_missing", "cls": "air_defense", "tile": [36, 36]}).json()
    assert new["fact"]["id"].startswith("B-") and new["fact"]["detection"]["size"] == 3
    assert client.post(f"/api/facts/{fid}/correct", json={"run_id": run_id, "kind": "delete"}).status_code == 422
    saved = list((tmp_path / "corr").glob("*.jsonl"))
    assert saved and len(saved[0].read_text().splitlines()) == 3
    assert client.post("/api/ledger/verify", json={}).json()["ok"]


def test_no_detector_is_503(tmp_path):
    from vision.detect import Detector
    c = TestClient(create_app(tmp_path / "s2", llm=FakeLLM(), detector_factory=lambda: Detector(tmp_path / "none.pt")))
    c.post("/api/session", json={"name": "tester", "passphrase": "test-passphrase"})
    r = c.post("/api/runs", files={"screenshot": ("s.png", png(), "image/png")}, data={"th_level": "13"})
    assert r.status_code == 503 and "BLK-002" in r.json()["detail"]


def test_human_approval(client):
    run_id, s = start(client)
    assert client.post(f"/api/runs/{run_id}/approval", json={"decision": "maybe"}).status_code == 422
    r = client.post(f"/api/runs/{run_id}/approval", json={"decision": "approved", "note": "checked the evidence"})
    assert r.status_code == 200, r.text
    p = r.json()["event"]["payload"]
    assert p["decision"] == "approved" and p["receipt_hash"] == s["run"]["receipt_hash"]
    assert client.post(f"/api/runs/{run_id}/approval", json={"decision": "rejected"}).status_code == 409
    lines = client.get("/api/ledger/lines").json()["lines"]
    assert any(l["kind"] == "approval" and l["run_id"] == run_id for l in lines)
    evs = client.get(f"/api/runs/{run_id}/events").json()["events"]
    assert [e["type"] for e in evs][-2:] == ["human.approval", "ledger.appended"]
    assert client.post("/api/ledger/verify", json={}).json()["ok"]
    assert client.post("/api/runs/R-20991231-0001/approval", json={"decision": "approved"}).status_code == 404


def test_baseline_and_rule_sources(client):
    run_id, _ = start(client)
    r = client.post(f"/api/runs/{run_id}/baseline")
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["statements"] and b["cached"] is False and "no checks" in b["label"]
    assert client.post(f"/api/runs/{run_id}/baseline").json()["cached"] is True
    entries = client.get("/api/rules").json()["entries"]
    assert entries["R-013"]["sources"][0]["url"].startswith("https://")
    assert client.post("/api/ledger/verify", json={}).json()["ok"]
