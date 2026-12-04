"""tests_py/test_loop.py - REQ-LOOP-001/002/003, REQ-TAC-004, REQ-EVT-006 (partial) end to end with fake models."""
import pytest

from agents.loop import RunInputs, run_pipeline
from app.events import EventBus, validation_errors
from core.schemas import Fact
from rules import load_rules
from tests_py.fake_llm import FakeLLM
from tests_py.test_grid import TRUE, synth
from datetime import datetime, timezone

R = load_rules.load()


def inputs():
    d = synth(TRUE, [("town_hall", (20, 20)), ("air_defense", (10, 12)), ("air_defense", (30, 14)),
                     ("inferno_tower", (18, 30)), ("cannon", (25, 8))])
    for x in d:
        x.pop("true")
    acct = [Fact(id="F-001", kind="account.hero_level", subject="Archer Queen", value={"level": 90, "max": 95},
                 source="typed", fetched_at=datetime.now(timezone.utc), status="confirmed")]
    return RunInputs(b"img", d, "yolo@test", 13, acct, taps=(TRUE.tile_to_px(0, 0), TRUE.tile_to_px(44, 0)))


def test_loop(ledger):
    bus = EventBus(ledger)
    out = run_pipeline(bus, R, inputs(), FakeLLM())
    assert out.status == "finished" and out.receipt_hash
    evs = ledger.events(out.run_id)
    types = [e["type"] for e in evs]
    firsts = [next(i for i, e in enumerate(evs) if e["type"] == "agent.started" and e["agent"] == a)
              for a in ("scout", "tactician", "critic", "reviewer", "ledger")]
    assert firsts == sorted(firsts)
    assert types[0] == "run.started" and types[-1] == "run.finished"
    assert all(not validation_errors(bus.validator, e) for e in evs)
    assert [e["seq"] for e in evs] == list(range(1, len(evs) + 1))
    res = {v.claim: v.result for v in out.verdicts.values()}
    assert "struck" in res.values() and "accepted" in res.values()
    assert ledger.verify()["ok"]


def test_revision(ledger):
    bus = EventBus(ledger)
    out = run_pipeline(bus, R, inputs(), FakeLLM())
    revised = [c for c in out.claims if c.revision_of]
    assert out.objections and revised and out.tactician.get("revision")


def test_bad_json_retry_then_fail_safe(ledger):
    bus = EventBus(ledger)
    out = run_pipeline(bus, R, inputs(), FakeLLM(tactician=lambda u, n: "garbage"))
    assert out.status == "finished" and out.tactician["failed_safely"]
    stages = [e["payload"].get("stage") for e in ledger.events(out.run_id) if e["type"] == "agent.progress"]
    assert "failed_safely" in stages


def test_error(ledger):
    bus = EventBus(ledger)
    bad = inputs()
    bad.taps = ((100, 100), (50, 50))             # invalid taps -> Scout raises
    out = run_pipeline(bus, R, bad, FakeLLM())
    evs = ledger.events(out.run_id)
    err = [e for e in evs if e["type"] == "run.error"]
    assert out.status == "error" and len(err) == 1 and evs[-1]["type"] == "run.finished"
    assert err[0]["payload"]["agent"] == "scout" and evs[-1]["payload"]["receipt_hash"] is None
    assert ledger.verify()["ok"] and ledger.run(out.run_id)["status"] == "error"


def test_no_model_is_honest(ledger):
    out = run_pipeline(EventBus(ledger), R, inputs(), None)
    assert out.tactician["failed_safely"] == "no language model configured"
    assert all(v.result != "accepted" for v in out.verdicts.values())       # no verifier -> nothing accepted
