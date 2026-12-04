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


def test_workspace_lists_tool_calls_and_messages(tmp_path):
    """The workspace is built only from recorded agent.tool / agent.message events, never invented."""
    from app.agent_stats import profiles
    from core.ledger import Ledger
    lg = Ledger(tmp_path)
    rid = "R-TEST-WS"
    lg.upsert_run(rid, mode="live", status="finished", started_at="2026-12-05T00:00:00+00:00")
    lg.store_event({"run_id": rid, "seq": 1, "ts": "2026-12-05T00:00:00+00:00", "type": "agent.tool", "agent": "scout",
                     "payload": {"agent": "scout", "tool": "detector", "ok": True, "ms": 40, "summary": "12 boxes"}})
    lg.store_event({"run_id": rid, "seq": 2, "ts": "2026-12-05T00:00:01+00:00", "type": "agent.message", "agent": "tactician",
                     "payload": {"from": "tactician", "to": "critic", "kind": "proposal", "text": "attack north", "refs": []}})
    out = profiles(lg)["agents"]
    ws = out["scout"]["workspace"]
    assert ws["tools"][0]["tool"] == "detector" and ws["tool_stats"][0]["median_ms"] == 40
    assert ws["messages"] == []
    assert [m["text"] for m in out["critic"]["workspace"]["messages"]] == ["attack north"]
    assert out["reviewer"]["workspace"]["tools"] == [] and out["reviewer"]["workspace"]["messages"] == []
