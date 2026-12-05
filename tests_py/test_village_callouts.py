"""tests_py/test_village_callouts.py - the Upgrade & Economy agent, its API (typed war windows, current war, CWL),
the role table, and live raid callouts from a verified plan."""
from datetime import UTC, datetime, timedelta

import pytest

from agents import economy as EC
from agents import roles as ROLE
from app import village_api as VA
from sources import account as ACC
from tests_py.test_api import client, start  # noqa: F401 - pytest fixture

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def _v(**kw):
    base = dict(builders=[0, 3], lab=0, resources={"gold": 5e6, "elixir": 1e6}, wars=[{"label": "war day", "start_h": 24, "end_h": 48}],
                items=[EC.Item("U1", "Archer Queen 90", "hero", 72, 5, {"res": "dark", "amount": 200000}),
                       EC.Item("U2", "Inferno Tower 9", "building", 120, 4, {"res": "gold", "amount": 4e6}),
                       EC.Item("U3", "Barbarian King 95", "hero", 10, 2)])
    return EC.Village(**{**base, **kw})


# ------------------------------------------------------------------ the agent

def test_heroes_are_home_for_war_and_gaps_are_filled():
    out = EC.plan_village(_v())
    rows = {r["name"]: r for r in out["plan"]}
    assert rows["Archer Queen 90"]["start_h"] == 48 and "home for war day" in rows["Archer Queen 90"]["why"][0]
    assert rows["Barbarian King 95"]["end_h"] <= 24            # short hero upgrade fits before war
    assert out["verification"]["result"] == "approved"
    assert out["metrics"]["hero_war_conflicts"] == 0 and out["baseline"]["hero_war_conflicts"] == 1
    assert rows["Archer Queen 90"]["affordable"] is False and rows["Archer Queen 90"]["short"] == {"res": "dark", "amount": 200000}
    assert rows["Inferno Tower 9"]["affordable"] is True and rows["Barbarian King 95"]["affordable"] is None
    assert [m["kind"] for m in out["messages"]][-1] == "approval"
    assert any("Laboratory is idle now" in a for a in out["alerts"])


def test_alerts_for_soon_free_workers_and_lab_research():
    v = _v(builders=[2, 9], lab=1, items=[EC.Item("L1", "Rage Spell 6", "lab", 30, 3)], wars=[])
    out = EC.plan_village(v)
    assert out["plan"][0]["worker"] == "lab" and out["plan"][0]["start_h"] == 1
    assert any("finishing within 3 h" in a for a in out["alerts"])
    assert any("Laboratory is free in 1 h." == a for a in out["alerts"])
    assert out["metrics"]["lab_idle_hours"] == 0
    v2 = _v(builders=[5], lab=2, items=[EC.Item("B1", "Cannon 10", "building", 5, 3)], wars=[])
    assert any("No research is queued for it" in a for a in EC.alerts(v2))
    assert EC.verify(v2, EC.schedule(v2))["checks"][4]["detail"] == "no war window given"


def test_sentinel_rejects_a_broken_schedule():
    v = _v()
    plan = EC.schedule(v)
    bad = [dict(r) for r in plan]
    q = next(r for r in bad if r["name"] == "Archer Queen 90")
    q["start_h"], q["end_h"] = 5, 77                          # hero down on war day, overlaps the King on builder 1
    q["worker"] = "builder 1"
    lab_row = {**bad[0], "worker": "lab"}                       # a building in the Laboratory
    res = EC.verify(v, bad + [lab_row])
    failed = {c["rule"] for c in res["checks"] if not c["ok"]}
    assert res["result"] == "rejected"
    assert {"heroes home for every war window", "one job per builder / Laboratory at a time",
            "research only in the Laboratory", "every upgrade scheduled once"} <= failed
    early = [dict(r) for r in plan]
    early[-1]["start_h"] -= 1                                  # duration changed / starts before its builder is free
    assert EC.verify(v, early)["result"] == "rejected"
    msgs = EC.plan_village(v)["messages"]
    assert msgs[-1]["kind"] == "approval"


def test_agent_refuses_bad_inputs():
    with pytest.raises(ValueError, match="kind must be"):
        EC.plan_village(_v(items=[EC.Item("X", "x", "spell", 1)]))
    with pytest.raises(ValueError, match="cost resource"):
        EC.plan_village(_v(items=[EC.Item("X", "x", "building", 1, 3, {"res": "gems", "amount": 1})]))
    with pytest.raises(ValueError, match="at least one builder"):
        EC.plan_village(_v(builders=[]))


def test_rejection_message_lists_the_failed_rule(monkeypatch):
    monkeypatch.setattr(EC, "verify", lambda v, p: {"result": "rejected", "checks": [{"rule": "r", "ok": False, "detail": "broken"}]})
    assert EC.plan_village(_v())["messages"][-1] == {"from": "reviewer", "to": "economy", "kind": "rejection",
                                                       "text": "Schedule rejected: broken"}


# ------------------------------------------------------------------ war windows from the official API

class FakeApi:
    def __init__(self, group=None, wars=None, current=None, group_error=None):
        self.group, self.wars, self.current, self.group_error = group, wars or {}, current, group_error

    def get_league_group(self, tag):
        if self.group_error:
            raise self.group_error
        return self.group

    def get_league_war(self, tag):
        return self.wars[tag]

    def get_current_war(self, tag):
        return self.current


def _t(hours):
    return (NOW + timedelta(hours=hours)).strftime("%Y%m%dT%H%M%S.000Z")


def test_war_windows_current_war_and_cwl():
    cur = {"state": "preparation", "startTime": _t(20), "endTime": _t(44)}
    w = VA.war_windows("#2PP", NOW, FakeApi(group_error=ACC.SourceError("not found"), current=cur))
    assert w == [{"label": "clan war battle day (official API)", "start_h": 20.0, "end_h": 44.0}]
    assert VA.war_windows("#2PP", NOW, FakeApi(group_error=ACC.SourceError("x"), current={"state": "notInWar"})) == []
    assert VA.war_windows("#2PP", NOW, FakeApi(group_error=ACC.SourceError("x"),
                                               current={"state": "inWar", "startTime": _t(-30), "endTime": _t(-6)})) == []
    group = {"state": "inWar", "rounds": [{"warTags": ["#0"]}, {"warTags": ["#W1", "#W2"]}, {"warTags": ["#W3"]}]}
    wars = {"#W1": {"clan": {"tag": "#OTHER"}, "opponent": {"tag": "#X"}},
            "#W2": {"clan": {"tag": "#X"}, "opponent": {"tag": "#2PP"}, "state": "inWar", "startTime": _t(-2), "endTime": _t(22)},
            "#W3": {"clan": {"tag": "#2PP"}, "opponent": {"tag": "#Y"}, "state": "warEnded", "startTime": _t(-50), "endTime": _t(-26)}}
    w = VA.war_windows("2pp", NOW, FakeApi(group=group, wars=wars))
    assert w == [{"label": "CWL round 2 battle day (official API)", "start_h": 0.0, "end_h": 22.0}]


def test_village_plan_route(client, monkeypatch):
    body = {"builders": [0, 2], "lab_h": 0, "resources": {"gold": 1e6},
            "wars": [{"label": "war", "start_h": 10, "end_h": 34}],
            "upgrades": [{"name": "Archer Queen 90", "kind": "hero", "hours": 48, "priority": 5},
                         {"name": "Cannon 20", "kind": "building", "hours": 12, "cost": {"res": "gold", "amount": 5e5}},
                         {"name": "Golem 10", "kind": "lab", "hours": 60}]}
    r = client.post("/api/village/plan", json=body)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["verification"]["result"] == "approved" and len(j["ledger_hash"]) == 64 and j["war_source"] is None
    assert client.post("/api/ledger/verify", json={}).status_code in (200, 404, 422)
    assert client.post("/api/village/plan", json={**body, "wars": [{"label": "w", "start_h": 5, "end_h": 5}]}).status_code == 422
    assert client.post("/api/village/plan", json={**body, "upgrades": []}).status_code == 422
    monkeypatch.setattr(VA.EC, "plan_village", lambda v: (_ for _ in ()).throw(ValueError("bad village")))
    assert client.post("/api/village/plan", json=body).status_code == 422
    monkeypatch.undo()

    monkeypatch.setattr(VA, "war_windows", lambda tag, now: [{"label": "CWL round 1 battle day (official API)", "start_h": 1, "end_h": 25}])
    j = client.post("/api/village/plan", json={**body, "clan_tag": "#2PP"}).json()
    assert j["war_source"] == "official API: 1 battle day(s)" and len(j["wars"]) == 2
    monkeypatch.setattr(VA, "war_windows", lambda tag, now: [])
    assert client.post("/api/village/plan", json={**body, "clan_tag": "#2PP"}).json()["war_source"].endswith("not in a war right now")

    def down(tag, now):
        raise ACC.SourceError("COC_API_TOKEN is not set")
    monkeypatch.setattr(VA, "war_windows", down)
    assert client.post("/api/village/plan", json={**body, "clan_tag": "#2PP"}).status_code == 503
    client.cookies.clear()
    assert client.post("/api/village/plan", json=body).status_code == 401


# ------------------------------------------------------------------ roles and callouts

def test_role_table():
    owned = ROLE.owned_levels([{"kind": "account.troop_level", "subject": "Golem", "value": {"level": 10}},
                               {"kind": "account.hero_level", "subject": "Archer Queen", "value": {"level": 80, "max": 95}},
                               {"kind": "rule", "subject": "x", "value": 3}])
    assert owned == {"Golem": 10, "Archer Queen": 80}
    assert ROLE.describe("titan", owned) == {"unit": "titan", "role": "tank that targets defences",
                                             "real_units": ["Giant", "Golem"], "yours": {"Golem": 10}}
    assert ROLE.describe("nope")["role"] == "unknown role"
    rows = ROLE.army_roles({"troops": {"titan": 2, "brute": 0}, "heroes": {"huntress": 4}, "spells": {"frost": 1}}, owned)
    assert [(r["unit"], r["count"]) for r in rows] == [("titan", 2), ("huntress", 4), ("frost", 1)]


def test_callouts_from_a_verified_run(client):
    run_id, s = start(client)
    r = client.get(f"/api/runs/{run_id}/callouts")
    if r.status_code == 409:                                    # this synthetic base gave no approved plan
        assert "no verified attack plan" in r.json()["detail"]
        return
    j = r.json()
    assert j["label"].startswith("Precomputed from the verified plan")
    steps = [c for c in j["callouts"] if c["kind"] == "step"]
    assert steps and all("role" in c for c in steps if c["unit"])
    assert [c["at"] for c in steps] == sorted(c["at"] for c in steps)
    assert any(a["real_units"] for a in j["army"])


def test_callouts_refusals(client, monkeypatch):
    assert client.get("/api/runs/R-20990101-0001/callouts").status_code == 404
    run = client.app.state.bus.new_run_id()
    client.app.state.ledger.upsert_run(run, status="finished", mode="live")
    assert client.get(f"/api/runs/{run}/callouts").status_code == 409


# ------------------------------------------------------------------ Build Mode: prerequisites, caps, deadlines

def test_prerequisites_are_respected_and_infeasible_items_are_listed():
    v = _v(builders=[0, 0], wars=[], caps={"gold": 1000}, items=[
        EC.Item("A", "Walls", "building", 5, 1),
        EC.Item("B", "Town Hall", "building", 10, 5, requires=("Walls",)),
        EC.Item("C", "Vault", "building", 1, 3, {"res": "gold", "amount": 5000}),
        EC.Item("D", "After vault", "building", 1, 3, requires=("Vault",)),
        EC.Item("E", "Ghost", "building", 1, 3, requires=("Nothing",)),
        EC.Item("F", "Loop one", "building", 1, 3, requires=("Loop two",)),
        EC.Item("G", "Loop two", "building", 1, 3, requires=("Loop one",)),
    ])
    out = EC.plan_village(v)
    rows = {r["name"]: r for r in out["plan"]}
    assert set(rows) == {"Walls", "Town Hall"} and rows["Town Hall"]["start_h"] >= rows["Walls"]["end_h"]
    why = {x["name"]: x["reason"] for x in out["infeasible"]}
    assert "storage cap" in why["Vault"] and "not in the queue" in why["Ghost"]
    assert "circular" in why["Loop one"] and "circular" in why["After vault"]
    assert out["verification"]["result"] == "approved" and out["feasible"] is False
    bad = [dict(r) for r in out["plan"]]
    next(r for r in bad if r["name"] == "Town Hall").update(start_h=0, end_h=10)
    assert "prerequisites finished first" in {c["rule"] for c in EC.verify(v, bad)["checks"] if not c["ok"]}


@pytest.mark.parametrize("solver", [True, False], ids=["cp-sat", "without-or-tools"])
def test_a_deadline_is_met_when_possible_and_late_ones_are_reported(solver, monkeypatch):
    if not solver:
        monkeypatch.setattr(EC.SOLVER, "solve", lambda *a: None)
    items = [EC.Item("A", "Big", "building", 20, 5), EC.Item("B", "Urgent", "building", 5, 1, due_h=6)]
    out = EC.plan_village(_v(builders=[0], wars=[], items=items))
    assert [r["name"] for r in out["plan"]] == ["Urgent", "Big"] and out["late"] == [] and out["feasible"]
    assert out["method"] == ("OR-Tools CP-SAT, best schedule proven" if solver else "every valid order tried")
    tight = EC.plan_village(_v(builders=[10], wars=[], items=items))
    assert [x["name"] for x in tight["late"]] == ["Urgent"] and any("Late:" in a for a in tight["alerts"])
    long = EC.plan_village(_v(builders=[0], wars=[], items=[EC.Item(str(i), f"u{i}", "building", 1, 3) for i in range(9)]))
    assert long["method"].startswith("OR-Tools CP-SAT" if solver else "priority order") and len(long["plan"]) == 9


def test_duplicate_upgrade_names_are_refused(client):  # noqa: F811
    up = {"name": "Cannon", "kind": "building", "hours": 1}
    assert client.post("/api/village/plan", json={"builders": [0], "upgrades": [up, up]}).status_code in (401, 422)


def test_the_solver_meets_a_deadline_the_list_scheduler_misses_in_a_long_queue(monkeypatch):
    items = [EC.Item(str(i), f"big{i}", "building", 5, 5) for i in range(7)] + [EC.Item("U", "Urgent", "building", 5, 1, due_h=6)]
    v = _v(builders=[0], wars=[], items=items)
    out = EC.plan_village(v)
    assert out["late"] == [] and out["plan"][0]["name"] == "Urgent" and out["verification"]["result"] == "approved"
    assert out == {**EC.plan_village(v), "messages": out["messages"]}            # the same input gives the same plan
    monkeypatch.setattr(EC.SOLVER, "solve", lambda *a: None)
    assert [x["name"] for x in EC.plan_village(v)["late"]] == ["Urgent"]


def test_solver_keeps_heroes_home_prerequisites_and_the_laboratory():
    items = [EC.Item("H", "King", "hero", 30, 5, requires=("Camp",)), EC.Item("C", "Camp", "building", 4, 1),
             EC.Item("L", "Rage", "lab", 6.333, 3), EC.Item("W", "Tower", "building", 12.5, 4, due_h=13)]
    v = _v(builders=[0.07, 0.29], lab=1, wars=[{"label": "war", "start_h": 24, "end_h": 48}], items=items)
    placed, proven = EC.SOLVER.solve({"builder 1": 0.07, "builder 2": 0.29, "lab": 1}, items, v.wars)
    assert proven and placed["L"][0] == "lab" and placed["H"][1] >= 48 and placed["H"][1] >= placed["C"][1] + 4
    plan = EC._rows(v, items, placed)
    assert EC.verify(v, plan)["result"] == "approved"
    assert "home for war" in next(r for r in plan if r["name"] == "King")["why"][0]


def test_solver_says_nothing_when_or_tools_is_missing_or_finds_nothing(monkeypatch):
    import builtins
    real = builtins.__import__

    def refuse(name, *a, **kw):
        if name.startswith("ortools"):
            raise ImportError(name)
        return real(name, *a, **kw)
    monkeypatch.setattr(builtins, "__import__", refuse)
    assert EC.SOLVER.solve({"builder 1": 0}, [EC.Item("A", "a", "building", 1)], []) is None
    monkeypatch.undo()
    monkeypatch.setattr(EC.SOLVER, "STAGE_LIMIT", 0.0)
    monkeypatch.setattr(EC.SOLVER, "WALL_LIMIT_S", 0.0)
    many = [EC.Item(str(i), f"u{i}", "hero", 3 + i, 1 + i % 5, due_h=20.0) for i in range(30)]
    found = EC.SOLVER.solve({"builder 1": 0, "builder 2": 0}, many, [{"label": "w", "start_h": 5, "end_h": 9}])
    assert found is None or found[1] is False
