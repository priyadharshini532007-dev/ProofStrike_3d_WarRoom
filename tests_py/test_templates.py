"""tests_py/test_templates.py - REQ-TPL-001..004: 7 templates, recompute each, opinion/hidden_risk, planted wrong."""
from core.schemas import CLAIM_TEMPLATES, Claim
from core.templates import ARGS, recompute, zone_of
from rules import load_rules
from tests_py.fixtures import base_facts, fact_by

R = load_rules.load()


def C(template, args, cites, text="x", path=None):
    return Claim(id="C-001", agent="tactician", template=template, args=args, cites=cites, text=text, path_tiles=path)


def test_closed_set():
    assert set(ARGS) == set(CLAIM_TEMPLATES) and len(ARGS) == 7


def test_recompute_each():
    f = base_facts()
    ads = [x["id"] for x in f.values() if x["subject"] == "air_defense"]
    assert recompute(C("count", {"cls": "air_defense", "zone": "all", "n": 4}, ads), f, R).code_check == "agree"
    f["F-001"] = {"id": "F-001", "kind": "account.hero_level", "subject": "Archer Queen", "value": {"level": 90},
                  "source": "typed", "fetched_at": "2026-12-04T10:00:00+00:00", "status": "confirmed", "detection": None}
    assert recompute(C("level", {"fact": "F-001", "op": ">=", "value": 85}, ["F-001"]), f, R).code_check == "agree"
    assert recompute(C("level", {"fact": "F-001", "op": ">=", "value": 95}, ["F-001"]), f, R).code_check == "disagree"
    e = recompute(C("entry_exposure", {"entry": [0, 0], "n": 0}, []), f, R)
    assert e.code_check == "agree", e.reason
    inf = fact_by(f, "inferno_tower")
    t = inf["detection"]["tile"]
    through = C("path_crosses", {"defense": inf["id"], "crosses": True}, [inf["id"]], path=[(0, 0), (t[0], t[1])])
    assert recompute(through, f, R).code_check == "agree"
    away = C("path_crosses", {"defense": inf["id"], "crosses": False}, [inf["id"]], path=[(t[0], t[1])])
    assert recompute(away, f, R).code_check == "disagree"
    assert recompute(C("rule_allows", {"rule_id": "R-010", "value": 9}, []), f, R).code_check == "agree"
    assert recompute(C("rule_allows", {"rule_id": "R-041", "value": True}, []), f, R).code_check == "not_checkable"


def test_opinion_and_hidden_risk():
    f = base_facts()
    op = recompute(C("opinion", {"note": "I like air attacks"}, [], "I like air"), f, R)
    assert op.grey and op.code_check == "not_checkable" and op.reason == "opinion, not verified"
    ok = recompute(C("hidden_risk", {"what": "giant bomb near TH", "likelihood": "possible"}, [], "a bomb is possible"), f, R)
    assert ok.code_check == "not_checkable"
    sure = recompute(C("hidden_risk", {"what": "giant bomb", "likelihood": "likely"}, [], "there will definitely be a bomb"), f, R)
    assert sure.code_check == "disagree"
    bad = recompute(C("hidden_risk", {"what": "x", "likelihood": "certain"}, []), f, R)
    assert bad.code_check == "disagree"


def test_planted_wrong_conclusion():
    """Valid fact ids, wrong conclusion: the guide's example 'count(air_defense, bottom) = 3'."""
    f = base_facts()
    ads = [x for x in f.values() if x["subject"] == "air_defense"]
    in_bottom = [x["id"] for x in ads if zone_of(x["detection"]["tile"], 3) == "bottom"]
    wrong_n = len(in_bottom) + 2
    chk = recompute(C("count", {"cls": "air_defense", "zone": "bottom", "n": wrong_n}, [a["id"] for a in ads][:3]), f, R)
    assert chk.code_check == "disagree"
    assert chk.recomputed != chk.template_expr


def test_zones():
    assert zone_of((20, 20), 4) == "core"
    assert zone_of((40, 40), 3) == "bottom" and zone_of((0, 0), 3) == "top"
    assert zone_of((40, 2), 3) == "right" and zone_of((2, 40), 3) == "left"
