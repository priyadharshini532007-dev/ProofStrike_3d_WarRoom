"""tests_py/test_scout.py - REQ-SCOUT-003/007/008/011/012 with synthetic detector output (the real detector is BLK-002)."""
import pytest

from agents import scout as S
from app.events import EventBus
from core.canonical import sha256_hex
from core.ids import RunIds
from rules import load_rules
from tests_py.test_grid import TRUE, synth
from vision.crosscheck import CrossCheck

IMG = b"\x89PNG fake bytes for hashing only"


def dets():
    d = synth(TRUE, [("town_hall", (20, 20)), ("air_defense", (10, 12)), ("air_defense", (30, 14)),
                     ("inferno_tower", (18, 30)), ("cannon", (25, 8)), ("cannon", (33, 30))])
    confs = [0.95, 0.9, 0.6, 0.8, 0.85, 0.3]           # one confirm, one hidden
    for x, c in zip(d, confs):
        x["conf"] = c
        x.pop("true")
    return d


def run(ledger, **kw):
    bus = EventBus(ledger)
    run_id = bus.new_run_id()
    res = S.run_scout(bus, run_id, IMG, dets(), "yolo@test", load_rules.load(), 13, RunIds(ledger),
                      taps=(TRUE.tile_to_px(0, 0), TRUE.tile_to_px(44, 0)), **kw)
    return bus, run_id, res


def test_thresholds(ledger):
    _, _, res = run(ledger)
    st = {f.subject + str(f.detection.tile): f.status for f in res.facts}
    assert st["air_defense(30, 14)"] == "confirm" and st["town_hall(20, 20)"] == "accepted"
    assert res.hidden_count == 1 and len(res.facts) == 5
    assert S.status_for("unknown", 0.99) == "unknown" and S.status_for("cannon", 0.39) is None


def test_count_check(ledger):
    _, _, res = run(ledger)
    w = {x["cls"]: x for x in res.count_warnings}
    assert w["air_defense"] == {"cls": "air_defense", "detected": 2, "expected_max": 4}
    assert res.needs_second_screenshot


def test_threat_claims(ledger):
    _, _, res = run(ledger)
    by = {c.args["cls"]: c for c in res.claims}
    assert by["air_defense"].args["n"] == 1             # only the accepted one is claimed
    assert by["inferno_tower"].template == "count" and by["inferno_tower"].agent == "scout"
    for c in res.claims:
        assert all(ledger.fact(fid) for fid in c.cites)


def test_image_hash(ledger):
    bus, run_id, res = run(ledger)
    assert res.image_hash == sha256_hex(IMG)
    assert all(res.image_hash[:12] in f.source for f in res.facts)
    ev = [e for e in ledger.events(run_id) if e["type"] == "scout.detection_done"][0]
    assert ev["payload"]["image_hash"] == res.image_hash
    assert ledger.line(ev["ledger_seq"])["kind"] == "image"


def test_events_order_and_ledger_first(ledger):
    bus, run_id, _ = run(ledger)
    types = [e["type"] for e in ledger.events(run_id)]
    assert types[0] == "agent.started" and types[-2:] == ["agent.done", "ledger.appended"]
    assert types.index("scout.detection_done") < types.index("grid.ranges_ready") < types.index("tactician.claim")
    for e in ledger.events(run_id):
        if e["ledger_seq"] is not None:
            assert ledger.line(e["ledger_seq"])["hash"] == e["ledger_hash"]
    assert ledger.verify()["ok"]


def test_vlm_disagreement_only_downgrades(ledger):
    def cc(img, placed):
        return CrossCheck(ran=True, model="test:vlm", results={0: {"vlm_cls": "cannon", "agree": False},
                                                              2: {"vlm_cls": "air_defense", "agree": False}})
    _, _, res = run(ledger, crosscheck=cc)
    th = [f for f in res.facts if f.subject == "town_hall"][0]
    assert th.status == "confirm" and th.value["vlm_says"] == "cannon"
    ad = [f for f in res.facts if f.detection.tile == (30, 14)][0]
    assert ad.status == "confirm"                      # was confirm, stays confirm (never upgraded)


def test_low_fit_needs_two_tap(ledger):
    bus = EventBus(ledger)
    with pytest.raises(S.NeedTwoTap):
        S.run_scout(bus, bus.new_run_id(), IMG, dets()[:2], "yolo@test", load_rules.load(), 13, RunIds(ledger))
