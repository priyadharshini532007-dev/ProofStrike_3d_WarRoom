"""tests_py/test_edges3.py - event bus refusals and subscribers, video frame picking with a fake decoder, knowledge-base
lookups for unknown or missing rules."""
import asyncio

import numpy as np
import pytest

from app.events import EventBus, EventError
from kb import knowledge as K
from rules import load_rules
from tests_py.test_api import client  # noqa: F401 - pytest fixture
from vision import video as V

# ------------------------------------------------------------------ event bus

def test_emit_refusals_and_run_id_limit(ledger, monkeypatch):
    bus = EventBus(ledger)
    with pytest.raises(EventError, match="bad run_id"):
        bus.emit("nope", "run.started", "system", {})
    with pytest.raises(EventError, match="never emits DEV"):
        bus.emit("DEV-20261204-0001", "run.started", "system", {})
    run = bus.new_run_id()
    with pytest.raises(EventError, match="dev_fixture"):
        bus.emit(run, "run.started", "system", {"mode": "dev_fixture"})
    with pytest.raises(EventError, match="rejected by contract"):
        bus.emit(run, "agent.started", "scout", {"agent": 5})
    ledger.upsert_run("R-20260101-9999", status="created")
    from datetime import datetime
    with pytest.raises(EventError, match="9999"):
        bus.new_run_id(datetime(2026, 1, 1))


def test_bad_timestamp_is_reported():
    from app.events import load_validator, validation_errors
    errs = validation_errors(load_validator(), {"ts": "yesterday"})
    assert any("ISO-8601" in e for e in errs)


def test_publish_filters_runs_and_drops_closed_loops(ledger):
    bus = EventBus(ledger)

    async def subscribe_two():
        return bus.subscribe("R-20261204-0001"), bus.subscribe()
    loop = asyncio.new_event_loop()
    q_run, q_all = loop.run_until_complete(subscribe_two())
    bus._publish({"run_id": "R-20261204-0002", "seq": 1})
    loop.run_until_complete(asyncio.sleep(0))
    assert q_run.empty() and q_all.qsize() == 1
    loop.close()
    bus._publish({"run_id": "R-20261204-0001", "seq": 2})   # closed loop: both subscribers dropped
    assert not bus._subs


# ------------------------------------------------------------------ video

class FakeCap:
    frames: list = []
    opened = True
    fps = 30.0

    def __init__(self, path):
        self.pos = 0

    def isOpened(self):
        return self.opened

    def get(self, prop):
        return len(self.frames) if prop == V.cv2.CAP_PROP_FRAME_COUNT else self.fps

    def set(self, prop, v):
        self.pos = int(v)

    def read(self):
        f = self.frames[self.pos]
        return (f is not None), f

    def release(self):
        pass


def _frame(noise):
    rng = np.random.default_rng(noise)
    return (rng.random((40, 40, 3)) * 255 * noise).astype(np.uint8)


def test_best_frame_with_a_fake_decoder(monkeypatch):
    monkeypatch.setattr(V.cv2, "VideoCapture", FakeCap)
    FakeCap.opened, FakeCap.frames, FakeCap.fps = False, [], 30.0
    with pytest.raises(V.VideoError, match="could not decode"):
        V.best_frame(b"x")
    FakeCap.opened = True
    with pytest.raises(V.VideoError, match="no readable frames"):
        V.best_frame(b"x")
    FakeCap.frames = [None, None]
    with pytest.raises(V.VideoError, match="no frame could be read"):
        V.best_frame(b"x")
    FakeCap.frames, FakeCap.fps = [_frame(0), _frame(1), None, _frame(0), _frame(0), _frame(0)], 0.0
    png, prov = V.best_frame(b"x", samples=6, keep_frames=2)
    assert prov["frame_index"] == 1 and prov["time_s"] is None
    assert 1 in [fi for fi, _ in prov["_frames"]]
    monkeypatch.setattr(V.cv2, "imencode", lambda ext, f: (False, None))
    with pytest.raises(V.VideoError, match="could not encode"):
        V.best_frame(b"x")
    monkeypatch.setattr(V.os, "remove", lambda p: (_ for _ in ()).throw(OSError("busy")))
    with pytest.raises(V.VideoError):
        V.best_frame(b"x")


# ------------------------------------------------------------------ knowledge base

def test_kb_lookups_without_rules_or_index(tmp_path):
    kb = K.KnowledgeBase(load_rules.load(), index_path=tmp_path / "none.json",
                         catalog={"buildings": [{"kind": "hall", "asset": "town_hall", "name": "Hall", "size": 4, "range": None, "targets": None}]})
    assert kb.coverage() == {"built": False}
    assert kb._model("town_hall")["kind"] == "hall"
    assert kb._model("nothing") is None
    r = kb.lookup("cannon", "colour")
    assert r["rule"] is None and "no Rules Pack rule" in r["reason"]
    r = kb.lookup("not_a_thing", "range")
    assert r["status"] == "unknown" and "reason" in r
    r = kb.lookup("cannon", "max count", th=99)
    assert r["status"] in ("unknown", "sourced", "provisional", "contested")
    K.engine_catalog.cache_clear()
    import sim.engine as E
    real = E.available
    try:
        E.available = lambda: (_ for _ in ()).throw(RuntimeError("x"))
        assert K.engine_catalog() is None
    finally:
        E.available = real
        K.engine_catalog.cache_clear()


# ------------------------------------------------------------------ receipts, engine process, kb route

def test_receipt_detects_a_changed_line_and_a_broken_chain(tmp_path, monkeypatch):
    from core.ledger import Ledger
    from core.receipt import make_receipt, verify_receipt
    lg = Ledger(tmp_path)
    line = lg.append("fact", {"id": "B-001", "cls": "cannon"}, run_id="R-20261204-0001", ref="B-001")
    receipt, _ = make_receipt(lg, "R-20261204-0001", [], [], "a" * 64, "b" * 64, append=False)
    receipt = receipt.model_copy(update={"fact_hashes": [line["hash"]]})
    real = lg.by_hash
    monkeypatch.setattr(lg, "by_hash", lambda h: {**real(h), "body": {"id": "B-001", "cls": "mortar"}})
    monkeypatch.setattr(lg, "verify", lambda: {"ok": False, "broken_at": 1, "reason": "edited", "checked": 1, "head": None})
    r = verify_receipt(lg, receipt)
    assert any("no longer matches" in p for p in r["problems"])
    assert any("chain broken at line 1" in p for p in r["problems"])
    lg.close()


def test_engine_process_that_cannot_be_written_to(monkeypatch):
    import sim.engine as E

    class Dead:
        stdin = type("S", (), {"write": lambda self, s: (_ for _ in ()).throw(OSError("pipe closed")), "flush": lambda self: None})()
        stdout = None

        def poll(self):
            return None

        def kill(self):
            raise OSError("already gone")
    monkeypatch.delenv("PROOFSTRIKE_ENGINE_ONESHOT", raising=False)
    E._stop()
    monkeypatch.setattr(E, "_proc", Dead())
    with pytest.raises(E.EngineError, match="engine process stopped"):
        E.call("catalog")
    assert E._proc is None


def test_kb_route_when_not_built(client, monkeypatch):
    monkeypatch.setattr(K.KnowledgeBase, "built", property(lambda self: False))
    assert client.get("/api/kb").status_code == 503
