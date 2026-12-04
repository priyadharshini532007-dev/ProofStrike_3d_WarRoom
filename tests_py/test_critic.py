"""tests_py/test_critic.py - REQ-CRIT-001: objections only with evidence."""
from datetime import datetime, timezone

from agents.critic import objections_for
from core.gate import Gate
from core.ids import RunIds
from core.schemas import Claim
from rules import load_rules
from tests_py.fixtures import IMAGE_HASH, base_facts, fact_by

R = load_rules.load()


def g():
    f = base_facts()
    for rid, rf in R.facts.items():
        f[rid] = rf.model_dump(mode="json")
    return Gate(f, R, RunIds(), image_hash=IMAGE_HASH, now=datetime(2026, 12, 4, 12, tzinfo=timezone.utc)), f


def test_rule_objection():
    gate, f = g()
    c = Claim(id="C-001", agent="tactician", template="count", args={"cls": "cannon", "zone": "all", "n": 2},
              cites=[], text="2 cannons")
    obs = objections_for(c, gate, f, R)
    assert obs[0]["kind"] == "rule_check" and "recomputed count(cannon, all) = 6" in obs[0]["reason"]


def test_path_trace_objection_and_no_opinion_objection():
    gate, f = g()
    th, inf = fact_by(f, "town_hall"), fact_by(f, "inferno_tower")
    c = Claim(id="C-002", agent="tactician", template="path_crosses",
              args={"defense": inf["id"], "crosses": False, "target": th["id"]}, cites=[inf["id"]], text="safe route",
              path_tiles=[(0, 22), (1, 22)])
    obs = objections_for(c, gate, f, R)
    traces = [o for o in obs if o["kind"] == "path_trace"]
    assert traces and traces[0]["approximate"] and traces[0]["trace_tiles"] and traces[0]["exposure_tiles"] > 0
    op = Claim(id="C-003", agent="tactician", template="opinion", args={"note": "x"}, cites=[], text="meh")
    assert objections_for(op, gate, f, R) == []
