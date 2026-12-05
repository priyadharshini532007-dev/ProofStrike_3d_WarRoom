"""tests_py/test_profiles_worlds.py - REQ-MP-010/011/012/019/021: local profiles, signed sessions, access control,
server-side worlds whose actions are explained and recorded before they run."""
import json

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.profiles import sign, unsign
from sim import engine as E
from tests_py.fake_llm import FakeLLM
from tests_py.test_api import FakeDetector, client, start  # noqa: F401

pytestmark = pytest.mark.skipif(not E.available(), reason="game engine needs Node.js")


def test_signed_cookie_round_trip_and_tamper():
    tok = sign(b"k", "P-1")
    assert unsign(b"k", tok) == ("P-1", 0)
    assert unsign(b"k", sign(b"k", "P-1", generation=3)) == ("P-1", 3)
    assert unsign(b"k", "P-1.123.abc") is None                          # old three-part tokens are not accepted
    assert unsign(b"other", tok) is None
    assert unsign(b"k", tok[:-1] + ("0" if tok[-1] != "0" else "1")) is None
    assert unsign(b"k", sign(b"k", "P-1", issued=1)) is None             # expired


def test_state_changing_endpoints_need_a_session(tmp_path):
    c = TestClient(create_app(tmp_path / "s", llm=FakeLLM(), detector_factory=FakeDetector))
    assert c.post("/api/runs", data={"th_level": "13"}).status_code == 401
    assert c.get("/api/worlds").status_code == 401
    assert c.get("/api/session").status_code == 401
    assert c.post("/api/session", json={"name": "a", "passphrase": "test-passphrase", "player_tag": "not a tag"}).status_code == 422
    r = c.post("/api/session", json={"name": "Priya", "passphrase": "test-passphrase", "player_tag": "#2pp"})
    assert r.status_code == 200 and r.json()["profile"]["player_tag"] == "#2PP"
    assert c.get("/api/session").json()["profile"]["name"] == "Priya"
    assert [p["name"] for p in c.get("/api/profiles").json()["profiles"]] == ["Priya"]
    c.delete("/api/session")
    c.cookies.clear()
    assert c.get("/api/session").status_code == 401


def test_worlds_are_private_and_actions_are_explained_first(client, tmp_path):
    w = client.post("/api/worlds", json={"name": "Home", "role": "player", "source": "starter"}).json()["world"]
    opp = client.post("/api/worlds", json={"name": "Rival", "role": "opponent", "source": "plan", "hall": 2}).json()["world"]
    assert {x["id"] for x in client.get("/api/worlds").json()["worlds"]} == {w["id"], opp["id"]}
    st = client.get(f"/api/worlds/{w['id']}").json()
    assert st["base"]["buildings"] and "weakest_ground" in st["cover"]

    bad = client.post(f"/api/worlds/{w['id']}/actions", json={"type": "place", "kind": "cannon", "x": 23, "y": 23}).json()
    assert bad["ok"] is False and bad["rationale"]["verdict"] == "invalid" and bad["decision_hash"]

    ex = client.post(f"/api/worlds/{w['id']}/explain", json={"kind": "cannon", "x": 18, "y": 18}).json()
    assert ex["verdict"] in ("good", "neutral", "bad") and set(ex["opinions"]) == {"scout", "tactician", "critic", "reviewer", "ledger"}
    assert ex["explanation"]["alternatives"] and 0 <= ex["confidence"] <= 1
    ok = client.post(f"/api/worlds/{w['id']}/actions", json={"type": "place", "kind": "cannon", "x": 18, "y": 18}).json()
    assert ok["ok"] is True and ok["decision_hash"]
    # the rationale line comes before the action line in the ledger
    lines = [json.loads(l) for l in (tmp_path / "store" / "ledger.jsonl").read_text().splitlines()]
    dec = next(i for i, l in enumerate(lines) if l["hash"] == ok["decision_hash"])
    act = next(i for i, l in enumerate(lines) if l["hash"] == ok["ledger_hash"])
    assert lines[dec]["kind"] == "decision" and lines[act]["kind"] == "world" and dec < act
    assert lines[act]["body"]["decision_hash"] == ok["decision_hash"]
    assert any(b["kind"] == "cannon" for b in client.get(f"/api/worlds/{w['id']}").json()["base"]["buildings"])

    atk = client.post(f"/api/worlds/{opp['id']}/attack/{w['id']}").json()
    assert atk["ok"] and atk["verification"]["result"] == "approved" and 0 <= atk["simulation"]["pct"] <= 100
    assert [m["kind"] for m in atk["debate"]][0] == "proposal"

    # another profile cannot see or change these worlds
    other = TestClient(client.app)
    other.post("/api/session", json={"name": "someone else", "passphrase": "test-passphrase"})
    assert other.get(f"/api/worlds/{w['id']}").status_code == 403


def test_run_has_ten_stages_explain_and_reported_outcome(client):
    run_id, s = start(client)
    evs = client.get(f"/api/runs/{run_id}/events").json()["events"]
    stages = [e["payload"] for e in evs if e["type"] == "pipeline.stage"]
    assert [p["stage"] for p in stages] == list(range(1, 11))
    assert any(e["type"] == "agent.message" for e in evs) and any(e["type"] == "agent.tool" for e in evs)
    ex = client.get(f"/api/runs/{run_id}/explain").json()
    assert set(ex["opinions"]) == {"scout", "trapper", "tactician", "timing", "critic", "reviewer", "ledger"}
    if ex["recommendation"]:
        before = client.get("/api/strategy/model").json()["n"]
        r = client.post(f"/api/runs/{run_id}/outcome", json={"stars": 2, "pct": 71})
        assert r.status_code == 200 and r.json()["outcome"]["source"] == "reported"
        assert client.get("/api/strategy/model").json()["n"] == before + 1
        assert client.get(f"/api/runs/{run_id}/events").json()["events"][-2]["type"] == "outcome.recorded"
