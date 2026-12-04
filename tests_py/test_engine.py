"""tests_py/test_engine.py - the backend runs the browser game's own engine (sim/engine.mjs) and matches the shared
vectors in contracts/engine_vectors.json (REQ-MP-008 / REQ-MP-012)."""
import json
from pathlib import Path

import pytest

from sim import engine as E

V = json.loads((Path(__file__).resolve().parent.parent / "contracts" / "engine_vectors.json").read_text(encoding="utf-8"))
pytestmark = pytest.mark.skipif(not E.available(), reason="Node.js or sim/engine.mjs missing")


def test_check_place_vectors():
    st = E.call("starter")["base"]
    for v in V["check_place"]:
        assert E.call("check_place", base=st, kind=v["kind"], x=v["x"], y=v["y"])["ok"] == v["ok"], v


def test_planned_base_and_simulated_candidates_match_vectors():
    pb = E.call("plan_base", hall=2)["base"]
    assert len(pb["buildings"]) == V["plan_base_hall2"]["buildings"]
    c = E.call("candidates", defender=pb)
    assert [[x["style"], x["side"], x["stars"], x["pct"]] for x in c["candidates"]] == V["plan_base_hall2"]["all"]
    assert "approximation" in c["note"]


def test_apply_rejects_invalid_actions_with_the_engine_reason():
    st = E.call("starter")["base"]
    r = E.call("apply", base=st, action={"type": "place", "kind": "cannon", "x": 23, "y": 23}, now=0)
    assert r["ok"] is False and r["reason"]
    r = E.call("apply", base=st, action={"type": "place", "kind": "cannon", "x": 10, "y": 10}, now=0)
    assert r["ok"] is True and any(b["kind"] == "cannon" for b in r["base"]["buildings"])


def test_from_facts_maps_classes_and_reports_what_it_skipped():
    facts = [{"id": "B-1", "cls": "town_hall", "tile": [20, 20]}, {"id": "B-2", "cls": "cannon", "tile": [5, 5]},
             {"id": "B-3", "cls": "cannon", "tile": None}, {"id": "B-4", "cls": "no_such_class", "tile": [30, 30]}]
    r = E.call("from_facts", facts=facts, th=14)
    assert r["hall"] == 2 and [m["kind"] for m in r["mapped"]] == ["hall", "cannon"]
    assert {s["fact"] for s in r["skipped"]} == {"B-3", "B-4"}
    assert "approximation" in r["note"]


def test_unknown_op_is_an_error():
    with pytest.raises(E.EngineError):
        E.call("nope")


def test_persistent_engine_is_reused_and_recovers():
    """One Node process serves many calls; after it dies the next call starts a fresh one."""
    from sim import engine as E
    E.call("starter")
    first = E._proc
    E.call("starter")
    assert E._proc is first and first.poll() is None
    first.kill()
    first.wait()
    assert len(E.call("starter")["base"]["buildings"]) > 0
    assert E._proc is not first
