"""tests_py/test_api_edges.py - API error paths: unknown ids, wrong states, unavailable sources, bad corrections, worlds."""
import json

import pytest

from app.profiles import judge_place
from sources import account as ACC
from tests_py.test_api import client, start  # noqa: F401 - pytest fixture


def test_unknown_ids_are_404(client):
    for url in ("/api/runs/R-20990101-0001", "/api/facts/B-404", "/api/receipts/" + "a" * 64 + "/verify",
                "/api/runs/R-20990101-0001/explain"):
        assert client.get(url).status_code == 404, url
    assert client.post("/api/runs/R-20990101-0001/baseline").status_code == 404
    assert client.post("/api/runs/R-20990101-0001/outcome", json={"stars": 1, "pct": 50}).status_code == 404
    assert client.post("/api/ledger/verify", json={"run_id": "R-20990101-0001"}).status_code == 404
    assert client.get("/api/runs/bad id/events").status_code in (400, 404, 422)
    assert client.get("/verify").status_code == 200


def test_account_routes_with_a_stubbed_official_api(client, monkeypatch):
    class Res:
        mode, age_s, warnings, facts = "live", 3, [], []

    monkeypatch.setattr(ACC, "load_player", lambda tag: Res())
    monkeypatch.setattr(ACC, "CocApi", lambda: type("X", (), {"verify_player_token": lambda self, t, k: True})())
    assert client.post("/api/account", json={"tag": "#2PP", "api_token": "t"}).json()["ownership_verified"] is True

    def down(tag):
        raise ACC.SourceError("official API down")
    monkeypatch.setattr(ACC, "load_player", down)
    assert client.post("/api/account", json={"tag": "#2PP"}).status_code == 503
    assert client.post("/api/account/typed", json={"town_hall": 13}).json()["mode"] == "typed"
    assert client.post("/api/account/typed", json={"town_hall": "lots"}).status_code == 422


def test_run_with_failing_account_source(client, monkeypatch):
    def down(tag):
        raise ACC.SourceError("down")
    monkeypatch.setattr(ACC, "load_player", down)
    from tests_py.test_api import png
    r = client.post("/api/runs", files={"screenshot": ("s.png", png(), "image/png")},
                    data={"th_level": "13", "account": json.dumps({"tag": "#2PP"})})
    assert r.status_code == 503
    r = client.post("/api/runs", files={"screenshot": ("s.png", png(), "image/png")},
                    data={"th_level": "13", "account": json.dumps({"typed": {"town_hall": "lots"}})})
    assert r.status_code == 422


def test_finished_run_edges(client):
    run_id, s = start(client)
    assert client.post(f"/api/runs/{run_id}/approval", json={"decision": "approved", "note": "x" * 501}).status_code == 422
    assert client.get(f"/api/facts/{client.get(f'/api/runs/{run_id}').json()['facts'][0]['id']}").status_code == 200 \
        if client.get(f"/api/runs/{run_id}").json().get("facts") else True
    assert client.post("/api/ledger/verify", json={"run_id": run_id}).json()["ok"] is True
    # corrections: every refusal is a clear 4xx
    bad = [({"kind": "nope"}, "B-001"), ({"kind": "add_missing"}, "B-001"), ({"kind": "change_class"}, "B-001"),
           ({"kind": "move"}, "B-001"), ({"kind": "move", "tile": [1, 1]}, "T-001")]
    for body, fid in bad:
        assert client.post(f"/api/facts/{fid}/correct", json={"run_id": run_id, **body}).status_code in (404, 409, 422), body
    ok = client.post("/api/facts/B-001/correct", json={"run_id": run_id, "kind": "move", "tile": [3, 3], "box_px": [1, 2, 3, 4]})
    assert ok.status_code == 200, ok.text
    # outcome before / after a recommendation; explain
    r = client.post(f"/api/runs/{run_id}/outcome", json={"stars": 2, "pct": 70})
    assert r.status_code in (200, 409)
    assert client.get(f"/api/runs/{run_id}/explain").status_code == 200
    # worlds from this run's facts
    w = client.post("/api/worlds", json={"name": "from run", "role": "opponent", "source": "run", "run_id": run_id, "th": 13})
    assert w.status_code == 200, w.text
    assert client.post("/api/worlds", json={"name": "x", "role": "player", "source": "run"}).status_code == 422
    assert client.post("/api/worlds", json={"name": "x", "role": "player", "source": "run", "run_id": "R-20990101-0001"}).status_code == 404


def test_not_finished_and_no_facts(client):
    run = client.app.state.bus.new_run_id()
    client.app.state.ledger.upsert_run(run, status="running", mode="live")
    assert client.post(f"/api/runs/{run}/approval", json={"decision": "approved"}).status_code == 409
    assert client.post(f"/api/runs/{run}/baseline").status_code == 409
    assert client.post(f"/api/runs/{run}/outcome", json={"stars": 1, "pct": 10}).status_code == 409
    assert client.post("/api/facts/B-001/correct", json={"run_id": run, "kind": "move", "tile": [1, 1]}).status_code in (404, 409, 422)


def test_profiles_and_worlds_edges(client, monkeypatch):
    pid = client.get("/api/session").json()["profile"]["id"]
    assert client.post("/api/session", json={"profile_id": pid, "passphrase": "test-passphrase"}).status_code == 200
    assert client.post("/api/session", json={"profile_id": "P-nope", "passphrase": "test-passphrase"}).status_code == 404
    assert client.post("/api/session", json={}).status_code == 422
    assert client.get("/api/worlds/W-nope").status_code == 404
    me = client.post("/api/worlds", json={"name": "me", "role": "player", "source": "plan", "hall": 3}).json()["world"]["id"]
    foe = client.post("/api/worlds", json={"name": "foe", "role": "opponent", "source": "plan", "hall": 3}).json()["world"]["id"]
    assert client.post(f"/api/worlds/{me}/actions", json={"type": "place"}).status_code == 422
    import app.profiles as P
    real_verify = P.ST.verify
    monkeypatch.setattr(P.ST, "verify", lambda pick, limits: {"result": "rejected", "reason": "no space"})
    r = client.post(f"/api/worlds/{me}/attack/{foe}").json()
    assert r["ok"] is False and r["reason"] == "no space"
    monkeypatch.setattr(P.ST, "verify", real_verify)
    real_call = P.E.call
    monkeypatch.setattr(P.E, "call", lambda op, **kw: {"candidates": []} if op == "candidate_features" else real_call(op, **kw))
    assert client.post(f"/api/worlds/{me}/attack/{foe}").status_code == 422


def _exp(before_best, after_best, spread_b, spread_a, alts=()):
    cov = {"weakest_ground": 1, "weakest_air": 1}
    return {"valid": True, "before": {"cover": cov, "attack": {"best": before_best, "spread": spread_b}},
            "after": {"cover": cov, "attack": {"best": after_best, "spread": spread_a}}, "alternatives": list(alts)}


def test_judge_place_verdicts():
    b = {"style": "air", "side": "north", "stars": 2, "pct": 60}
    sb = [{"style": "air", "side": "north", "pct": 60}]
    good = judge_place(_exp(b, {**b, "pct": 50}, sb, [{"style": "air", "side": "north", "pct": 50}],
                            [{"x": 3, "y": 3, "attack": {"stars": 1, "pct": 30}}]))
    assert good["verdict"] == "good" and "would hold the best attack" in good["opinions"]["tactician"]
    assert judge_place(_exp(b, {**b, "pct": 70}, sb, [{"style": "air", "side": "north", "pct": 70}]))["verdict"] == "bad"
    assert judge_place({"valid": False, "reason": "overlaps"})["verdict"] == "invalid"


@pytest.mark.parametrize("path", ["/api/kb", "/api/kb/lookup?subject=cannon&aspect=range"])
def test_kb_routes(client, path):
    assert client.get(path).status_code in (200, 503)
