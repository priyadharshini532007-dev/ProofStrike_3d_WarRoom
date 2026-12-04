"""tests_py/test_gate.py - REQ-REV-001/003/004/005/007."""
from datetime import datetime, timezone

from core.gate import Gate, plan_hash
from core.ids import RunIds
from core.schemas import Claim
from rules import load_rules
from tests_py.fixtures import IMAGE_HASH, base_facts, fact_by

R = load_rules.load()
NOW = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)


def gate(facts=None, **kw):
    f = facts or base_facts()
    for rid, rf in R.facts.items():
        f.setdefault(rid, rf.model_dump(mode="json"))
    return Gate(f, R, RunIds(), image_hash=IMAGE_HASH, now=NOW, **kw)


def C(i, template, args, cites, path=None, text="x"):
    return Claim(id=f"C-{i:03d}", agent="tactician", template=template, args=args, cites=cites, text=text,
                 path_tiles=path)


def ads(g):
    return [f["id"] for f in g.facts.values() if f.get("subject") == "air_defense"]


def test_agreement_matrix():
    g = gate()
    good = C(1, "count", {"cls": "air_defense", "zone": "all", "n": 4}, ads(g))
    bad = C(2, "count", {"cls": "air_defense", "zone": "all", "n": 3}, ads(g))
    assert g.judge(good, "supported").result == "accepted"
    assert g.judge(good, "not_supported", cause="t").result == "disputed"
    assert g.judge(good, None, cause="t").result == "disputed"                 # no verifier -> not accepted
    assert g.judge(bad, "supported").result == "struck"                        # vote cannot rescue a wrong claim
    assert gate(require_vote=False).judge(good, None).result == "accepted"


def test_missing_fact_struck():
    v = gate().judge(C(1, "count", {"cls": "cannon", "zone": "all", "n": 6}, ["B-999"]), "supported")
    assert v.result == "struck" and "B-999 which does not exist" in v.reason


def test_stale_and_contested():
    f = base_facts()
    f["F-001"] = {"id": "F-001", "kind": "account.hero_level", "subject": "Archer Queen", "value": {"level": 90},
                  "source": "typed", "fetched_at": "2026-11-01T00:00:00+00:00", "status": "confirmed", "detection": None}
    g = gate(f)
    v = g.judge(C(1, "level", {"fact": "F-001", "op": ">=", "value": 80}, ["F-001"]), "supported")
    assert v.code_check == "stale" and v.result == "disputed"
    other = gate()
    other.image_hash = "9" * 64                                                  # facts from another screenshot
    assert other.judge(C(2, "count", {"cls": "air_defense", "zone": "all", "n": 4}, ads(other)), "supported").code_check == "stale"
    v = gate().judge(C(3, "rule_allows", {"rule_id": "R-041", "value": True}, ["R-041"]), "supported")
    assert v.code_check == "contested" and v.result == "disputed" and "safe side" in v.reason


def test_flip_logged():
    flips = []
    g = gate(on_flip=flips.append)
    c = C(1, "count", {"cls": "air_defense", "zone": "all", "n": 4}, ads(g))
    g.judge(c, "supported")
    g.facts[ads(g)[0]]["status"] = "confirm"                                     # player un-confirms one
    v = g.judge(c, "supported", cause="correction")
    assert v.result != "accepted" and flips == [{"claim": "C-001", "from": "accepted", "to": v.result,
                                                  "cause": "correction"}]


def test_whole_plan():
    g = gate()
    inf = fact_by(g.facts, "inferno_tower")
    x, y = inf["detection"]["tile"]
    r1 = C(1, "path_crosses", {"defense": inf["id"], "crosses": True, "phase": 1}, [inf["id"]], path=[(x - 3, y), (x, y)])
    r2 = C(2, "path_crosses", {"defense": inf["id"], "crosses": True, "phase": 1}, [inf["id"]], path=[(x + 3, y), (x + 1, y)])
    verdicts = {c.id: g.judge(c, "supported") for c in (r1, r2)}
    assert all(v.result == "accepted" for v in verdicts.values())
    issues = g.check_plan([r1, r2], verdicts)
    assert issues and issues[0]["defense"] == inf["id"]
    new = g.apply_plan_issues(issues, verdicts)
    assert len(new) == 2 and all(v.result == "disputed" for v in verdicts.values())
    assert len(g.flips) == 2 and len(plan_hash(verdicts)) == 64
