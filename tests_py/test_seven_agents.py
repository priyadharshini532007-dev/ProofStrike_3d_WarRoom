"""tests_py/test_seven_agents.py - the seven agents: MINER's inferred trap zones, GRAND WARDEN's funnel and blueprint,
CLOCKTOWER's timeline and replanning, HEADHUNTER's critique and bounded revision, GUARDIAN's four verdict states and
contradiction check, SCRIBE's final record, and the end-to-end run over HTTP with Build Mode and ledger verification."""
from agents import attack_flow as FLOW
from agents import critic as CRIT
from agents import run_trace as FLOW_TRACE
from agents import strategy as ST
from agents import timing as TIM
from agents import trapper as TRAP
from core import gate as GATE
from core.schemas import Verdict
from tests_py.fixtures import base_facts
from tests_py.test_api import client, start  # noqa: F401 - pytest fixture

SEVEN = {"scout", "trapper", "tactician", "timing", "critic", "reviewer", "ledger"}


def _b(i, cls, x, y, size=3, conf=0.9, status="accepted"):
    return {"id": f"B-{i:03d}", "status": status, "detection": {"cls": cls, "tile": [x, y], "size": size, "conf": conf}}


def _ring():
    """Buildings around an empty middle: an obvious pocket."""
    return [_b(1, "cannon", 10, 10), _b(2, "air_defense", 16, 10), _b(3, "generic_building", 10, 16),
            _b(4, "town_hall", 16, 16, 4), _b(5, "generic_building", 13, 10), _b(6, "generic_building", 10, 13),
            _b(7, "generic_building", 17, 13), _b(8, "generic_building", 13, 17)]


# ------------------------------------------------------------------ MINER

def test_trap_zones_are_inferred_ranked_and_evidenced():
    out = TRAP.predict(_ring())
    assert out["evidence_level"] == "heuristic" and out["zones"]
    scores = [z["score"] for z in out["zones"]]
    assert scores == sorted(scores, reverse=True) and all(0 <= s <= 1 for s in scores)
    ids = {f["id"] for f in _ring()}
    for z in out["zones"]:
        assert z["status"] == "inferred" and z["evidence"] and set(z["evidence"]) <= ids and z["reasons"]
    for a in out["zones"]:
        for b in out["zones"]:
            assert a is b or max(abs(a["tile"][0] - b["tile"][0]), abs(a["tile"][1] - b["tile"][1])) >= TRAP.SPACING
    assert "not a" in out["note"] and "probability" in out["note"]
    assert TRAP.predict(_ring()) == out


def test_trap_zones_need_evidence():
    out = TRAP.predict(_ring()[:2] + [{"id": "F-001", "detection": None}, _b(9, "cannon", 1, 1, status="unknown")])
    assert out["zones"] == [] and out["evidence_level"] == "insufficient"
    far = [_b(i, "cannon", 2 + 12 * i, 2 + 12 * (i % 2), 1) for i in range(4)]
    assert TRAP.predict(far)["zones"] == []
    no_hall = [f for f in _ring() if f["detection"]["cls"] != "town_hall"]
    assert TRAP.predict(no_hall, max_zones=1)["zones"].__len__() <= 1


# ------------------------------------------------------------------ GRAND WARDEN and CLOCKTOWER

def _pick(side="north", style="ground", rangers=10, **kw):
    steps = [{"at": 0.5, "text": f"2 × Titan from the {side}", "troop": "titan", "px": 20, "py": 1}]
    steps += [{"at": 3.0 + i * 0.15, "text": f"{rangers} × Ranger from the {side}" if i == 0 else "", "troop": "ranger",
               "px": 20, "py": 1} for i in range(rangers)]
    steps += [{"at": 2.0, "text": "Siege Ram", "troop": "ram"}, {"at": 6.0, "text": "Rage", "spell": "surge"}]
    return {"style": style, "side": side, "steps": steps, "army": {"troops": {"titan": 2, "ranger": rangers}},
            "side_cover": 10, "mean_cover": 20, "predicted_pct": 60, **kw}


def test_funnel_moves_clearing_troops_to_both_flanks():
    p = ST.funnel(_pick())
    assert p["funnel"]["unit"] == "ranger" and len(p["steps"]) == len(_pick()["steps"])
    flank = [s for s in p["steps"] if s.get("text", "").startswith("Funnel")]
    assert len(flank) == 2 and flank[0]["px"] != flank[1]["px"]
    assert any(s.get("text") == "6 × Ranger from the north" for s in p["steps"])
    assert [s["at"] for s in p["steps"]] == sorted(s["at"] for s in p["steps"])
    assert "funnel" not in ST.funnel(_pick(rangers=3))
    for side in ("south", "west", "east"):
        assert ST.funnel(_pick(side))["funnel"]["points"]


def test_blueprint_names_objectives_and_the_tradeoff():
    p = _pick()
    bp = ST.blueprint(p, _ring(), [p, _pick("east", predicted_pct=40)])
    assert bp["objectives"][0]["cls"] == "town_hall" and bp["spells"] == ["surge"] and "east" in bp["tradeoff"]
    assert ST.blueprint(p, [], [p])["tradeoff"].startswith("No other")


def test_timeline_phases_dependencies_check_and_replan():
    plan = TIM.timeline(ST.funnel(_pick()))
    assert plan["phases"][0]["phase"] == "opening" and plan["events"][0]["text"].startswith("Funnel")
    first_main = next(e for e in plan["events"] if e["phase"] == "main")
    assert first_main["depends_on"] == [plan["phases"][0]["events"][0]]
    spell = next(e for e in plan["events"] if e["phase"] == "spells")
    assert spell["depends_on"] and TIM.check(plan) == []
    moved = TIM.replan(plan, 2.0, 5.0)
    assert moved["duration_s"] == plan["duration_s"] + 5 and moved["events"][0]["at"] == plan["events"][0]["at"]
    assert TIM.check(moved) == []
    early = TIM.replan(plan, 3.0, -60)
    assert min(e["at"] for e in early["events"] if e["id"] == spell["id"]) >= 3.0
    assert TIM.check(TIM.timeline({"steps": []})) == ["the timeline has no deployments"]
    bad = {"events": [{"id": "T-01", "at": 5, "depends_on": ["T-02", "T-09"]}, {"id": "T-02", "at": -1, "depends_on": []},
                      {"id": "T-03", "at": 1, "depends_on": ["T-01"]}]}
    problems = " ".join(TIM.check(bad))
    assert "out of order" in problems and "does not exist" in problems and "before the start" in problems and "depends on" in problems


# ------------------------------------------------------------------ HEADHUNTER

def test_critique_finds_each_risk_kind():
    weak = _pick(side_cover=40, mean_cover=20, rangers=3, army={"troops": {"ranger": 20}})
    zones = [{"id": "Z-01", "tile": [12, 2], "level": "high"}, {"id": "Z-02", "tile": [12, 40], "level": "high"}]
    risks = CRIT.critique_strategy(weak, zones, _ring(), TIM.timeline(weak))
    kinds = {r["kind"] for r in risks}
    assert kinds == {"weak_entry", "funnel_failure", "concentration", "trap_overlap"}
    assert next(r for r in risks if r["kind"] == "trap_overlap")["evidence"] == ["Z-01"]
    assert CRIT.high_risks(risks) == 2
    blind = CRIT.critique_strategy(ST.funnel(_pick()), [], [], {"events": []})
    assert [r["kind"] for r in blind if r["kind"] == "unsupported"] == ["unsupported", "unsupported"]


def test_one_bounded_revision(ledger):
    from app.events import EventBus
    bus = EventBus(ledger)
    run = bus.new_run_id()
    bad = _pick("north", side_cover=40, mean_cover=20)
    good = _pick("east", side_cover=10, mean_cover=20, predicted_pct=50)
    for c in (bad, good):
        c.update(spell_space=0, housing=1, defences=1)
    pick, timeline, risks, rev = FLOW.challenge(bus, run, FLOW_TRACE.Trace(bus, run), bad, [bad, good], [], _ring(),
                                                 TIM.timeline(bad), 1)
    assert pick["side"] == "east" and CRIT.high_risks(risks) == 0 and rev == 2 and TIM.check(timeline) == []
    critiques = [e["payload"] for e in ledger.events(run) if e["type"] == "strategy.critique"]
    assert [c["action"] for c in critiques] == ["revised", "keep"]
    assert FLOW.guard(pick, {"housing": 9, "spellSpace": 9}, {"events": []})["result"] == "rejected"


# ------------------------------------------------------------------ GUARDIAN

def _v(result, code="agree", reason="ok", facts=("B-001",)):
    return Verdict(id="V-001", claim="C-001", template_expr="x", recomputed=None, code_check=code, result=result,
                   reason=reason, checked_facts=list(facts))


def test_four_verdict_states_and_confidence():
    assert GATE.status_of(_v("accepted")) == "VERIFIED"
    assert GATE.status_of(_v("struck", "disagree")) == "REJECTED"
    assert GATE.status_of(_v("struck", "disagree", "cites B-9 which does not exist")) == "INSUFFICIENT_EVIDENCE"
    assert GATE.status_of(_v("disputed", "stale")) == "NEEDS_REVIEW"
    assert GATE.status_of(_v("disputed", "contested", facts=())) == "INSUFFICIENT_EVIDENCE"
    assert GATE.status_of(_v("disputed", "not_checkable", facts=())) == "NEEDS_REVIEW"
    facts = {f["id"]: f for f in [_b(1, "cannon", 1, 1, conf=0.4), _b(2, "cannon", 9, 9, conf=0.8)]}
    assert GATE.confidence_of(_v("accepted", facts=("B-001", "B-002")), facts) == 0.4
    assert GATE.confidence_of(_v("accepted", facts=()), facts) is None


def test_overlapping_facts_of_different_classes_are_contradictory(ledger):
    from core.ids import RunIds
    from core.schemas import Claim
    from rules import load_rules
    rules, ids = load_rules.load(), RunIds(ledger)
    facts = base_facts()
    a = next(f for f in facts.values() if f["id"].startswith("B-"))
    twin = {**a, "id": "B-900", "detection": {**a["detection"], "cls": "cannon" if a["detection"]["cls"] != "cannon" else "mortar"}}
    facts["B-900"] = twin
    gate = GATE.Gate(facts, rules, ids)
    claim = Claim(id="C-001", agent="tactician", template="hidden_risk", args={"what": "x", "likelihood": "possible"},
                  cites=[a["id"]], text="x")
    gate._stale = lambda fid: None
    check = gate.precheck(claim)
    assert check.code_check == "contested" and "overlaps B-900" in check.reason


# ------------------------------------------------------------------ the whole workflow over HTTP

def test_all_seven_agents_run_end_to_end(client):  # noqa: F811
    run_id, s = start(client)
    assert s["run"]["status"] == "finished", s["run"]
    ledger = client.app.state.ledger
    events = ledger.events(run_id)
    done = {e["payload"]["agent"] for e in events if e["type"] == "agent.done"}
    assert SEVEN <= done
    assert [e for e in events if e["type"] == "trap.zones"]
    final = [b for b in _bodies(ledger, run_id, "run") if "final_decision" in b]
    assert len(final) == 1
    assert all("status" in e["payload"] for e in events if e["type"] == "gate.verdict")
    why = client.get(f"/api/runs/{run_id}/explain").json()
    assert set(why["opinion_names"]) == SEVEN == set(why["opinions"])
    assert set(client.get("/api/agents").json()["agents"]) == SEVEN
    assert ledger.verify()["ok"]
    r = client.post(f"/api/runs/{run_id}/replan", json={"after_s": 0, "delay_s": 5})
    assert r.status_code in (200, 409), r.text
    if r.status_code == 200:
        assert r.json()["timeline"]["events"] and len(r.json()["ledger_hash"]) == 64
    plan = client.post("/api/village/plan", json={"builders": [0], "upgrades": [{"name": "Cannon", "kind": "building", "hours": 5}]})
    assert plan.status_code == 200 and ledger.verify()["ok"]


def test_replan_refusals(client):  # noqa: F811
    assert client.post("/api/runs/R-20990101-0001/replan", json={"after_s": 0, "delay_s": 1}).status_code == 404
    run = client.app.state.bus.new_run_id()
    client.app.state.ledger.upsert_run(run, status="finished", mode="live")
    assert client.post(f"/api/runs/{run}/replan", json={"after_s": 0, "delay_s": 1}).status_code == 409
    assert client.post(f"/api/runs/{run}/replan", json={"after_s": -1, "delay_s": 1}).status_code == 422
    client.app.state.ledger.append("strategy", {"plan": {"timeline": {"events": [], "phases": []}}}, run_id=run)
    assert client.post(f"/api/runs/{run}/replan", json={"after_s": 0, "delay_s": 1}).status_code == 422
    client.cookies.clear()
    assert client.post(f"/api/runs/{run}/replan", json={"after_s": 0, "delay_s": 1}).status_code == 401


def _bodies(ledger, run_id, kind):
    import json
    return [json.loads(r["body"]) for r in ledger.db.execute(
        "SELECT body FROM ledger WHERE run_id=? AND kind=?", (run_id, kind))]


def test_another_profile_cannot_change_your_run(client):  # noqa: F811
    run_id, _ = start(client)
    mine = dict(client.cookies)
    assert client.post("/api/session", json={"name": "someone else", "passphrase": "test-passphrase"}).status_code == 200
    for url, body in ((f"/api/runs/{run_id}/approval", {"decision": "approved"}),
                      (f"/api/runs/{run_id}/outcome", {"stars": 1, "pct": 40}),
                      (f"/api/runs/{run_id}/replan", {"after_s": 0, "delay_s": 1}),
                      ("/api/facts/B-001/correct", {"run_id": run_id, "action": "confirm"})):
        r = client.post(url, json=body)
        assert r.status_code in (403, 422), (url, r.text)
        if "facts" not in url:
            assert r.status_code == 403, (url, r.text)
    client.cookies.clear()
    client.cookies.update(mine)
    assert client.post(f"/api/runs/{run_id}/replan", json={"after_s": 0, "delay_s": 1}).status_code != 403
    client.cookies.clear()
    assert client.post(f"/api/runs/{run_id}/baseline").status_code == 401
    assert client.get(f"/api/runs/{run_id}").status_code == 401


def test_guardian_never_approves_an_attack_on_an_unseen_base():
    """Regression (live run R-20261205-0001): nothing was detected, yet the attack was approved."""
    p = ST.funnel(_pick(housing=1, spell_space=0))
    plan = TIM.timeline(p)
    risks = CRIT.critique_strategy(p, [], [], plan)
    d = FLOW.guard(p, {"housing": 9, "spellSpace": 9}, plan, risks)
    assert d["result"] == "rejected" and "no observed base" in d["reason"]
    assert FLOW.guard(p, {"housing": 9, "spellSpace": 9}, plan)["result"] == "approved"


def test_a_foreign_host_name_is_refused(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app
    monkeypatch.setenv("PROOFSTRIKE_ALLOWED_HOSTS", "localhost, 127.0.0.1")
    app = create_app(tmp_path)
    with TestClient(app, base_url="http://localhost") as c:
        assert c.get("/api/health").status_code == 200
        assert c.get("/api/health", headers={"Host": "rebound.example"}).status_code == 400
    app.state.ledger.close()
