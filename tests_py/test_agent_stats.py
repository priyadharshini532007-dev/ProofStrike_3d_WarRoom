"""tests_py/test_agent_stats.py - REQ-MP-003: agent profiles are computed from recorded events only."""
from app.agent_stats import AGENT_KEYS, STATIC
from tests_py.test_api import client, start  # noqa: F401  (pytest fixture + helper)


def test_empty_store_reports_no_data_instead_of_numbers(client):
    p = client.get("/api/agents").json()
    assert p["runs"] == 0 and set(p["agents"]) == set(AGENT_KEYS)
    for a in p["agents"].values():
        m = {x["label"]: x for x in a["performance"]}
        assert m["Tasks completed"]["value"] == 0
        assert m["Median processing time (ms)"]["value"] is None
        assert "no completed task" in m["Median processing time (ms)"]["basis"]
        assert a["intelligence"]["history"] == [] and a["intelligence"]["status"] == "idle"
    assert client.get("/api/agents/nobody").status_code == 404


def test_profiles_match_the_recorded_run(client):
    run_id, s = start(client)
    evs = client.get(f"/api/runs/{run_id}/events").json()["events"]
    p = client.get("/api/agents").json()
    assert p["runs"] == 1
    for key in AGENT_KEYS:
        a = p["agents"][key]
        assert a["identity"] == STATIC[key]["identity"]
        m = {x["label"]: x["value"] for x in a["performance"]}
        assert m["Tasks completed"] == sum(1 for e in evs if e["type"] == "agent.done" and e["agent"] == key)
        assert all(h["run_id"] == run_id for h in a["intelligence"]["history"])
    scout = {x["label"]: x["value"] for x in p["agents"]["scout"]["performance"]}
    det = [e for e in evs if e["type"] == "scout.detection_done"][0]["payload"]["facts"]
    assert scout["Detections recorded"] == len(det)
    critic = {x["label"]: x["value"] for x in p["agents"]["critic"]["performance"]}
    assert critic["Objections raised"] == sum(1 for e in evs if e["type"] == "critic.objection")
    reviewer = {x["label"]: x["value"] for x in p["agents"]["reviewer"]["performance"]}
    assert reviewer["Verdicts"] == len(s["verdicts"])
    ledger = {x["label"]: x["value"] for x in p["agents"]["ledger"]["performance"]}
    assert ledger["Chain verified now"] == "ok"
    assert client.get("/api/agents/critic").json()["key"] == "critic"
