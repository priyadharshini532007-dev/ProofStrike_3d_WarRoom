"""HTTP hardening (app/security.py): headers, bounded and type-checked uploads, form validation, rate limits."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.security import RateLimit, is_image
from tests_py.test_api import FakeDetector, FakeLLM, png
from tools import set_passphrase as set_passphrase_tool


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr("app.corrections.CORR_DIR", tmp_path / "corr")
    c = TestClient(create_app(tmp_path / "store", llm=FakeLLM(), detector_factory=FakeDetector))
    assert c.post("/api/session", json={"name": "tester", "passphrase": "test-passphrase"}).status_code == 200
    return c


def upload(client, data: bytes, **form):
    return client.post("/api/runs", files={"screenshot": ("s.png", data, "image/png")},
                       data={"th_level": "13", **form})


def test_security_headers_on_api(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["cross-origin-opener-policy"] == "same-origin"
    assert "strict-transport-security" not in r.headers        # plain HTTP on localhost: HSTS would be wrong here


def test_hsts_when_served_over_https(tmp_path, monkeypatch):
    monkeypatch.setenv("PROOFSTRIKE_SECURE_COOKIES", "1")
    c = TestClient(create_app(tmp_path / "store", llm=FakeLLM(), detector_factory=FakeDetector))
    assert c.get("/api/health").headers["strict-transport-security"].startswith("max-age=31536000")


def test_cross_site_writes_are_refused(client, monkeypatch):
    body = {"name": "tester", "passphrase": "test-passphrase"}
    for bad in ("https://evil.example", "null", "http://localhost.evil.example", "not a url"):
        r = client.post("/api/session", json=body, headers={"Origin": bad})
        assert r.status_code == 403, bad
        assert r.json()["detail"] == "cross-site request refused"
    assert client.post("/api/session", json=body, headers={"Origin": "http://localhost:5173"}).status_code == 200
    assert client.get("/api/health", headers={"Origin": "https://evil.example"}).status_code == 200   # reads: CORS decides
    monkeypatch.setenv("PROOFSTRIKE_ALLOWED_HOSTS", "*.example.org,localhost")
    from app.security import origin_allowed
    assert origin_allowed("https://app.example.org") and not origin_allowed("https://example.org.evil.net")


def test_session_cookie_flags(tmp_path, monkeypatch):
    monkeypatch.setenv("PROOFSTRIKE_SECURE_COOKIES", "1")
    c = TestClient(create_app(tmp_path / "s2", llm=FakeLLM(), detector_factory=FakeDetector))
    cookie = c.post("/api/session", json={"name": "x", "passphrase": "test-passphrase"}).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" in cookie


def test_upload_must_really_be_an_image(client):
    assert upload(client, b"GIF89a not an image at all").status_code == 415
    assert is_image(png()) and not is_image(b"<script>")


def test_oversize_upload_is_refused(client):
    big = png() + b"\0" * (15 * 1024 * 1024)
    assert upload(client, big).status_code == 413


@pytest.mark.parametrize("form", [{"taps": "not json"}, {"taps": "[[1,2]]"}, {"account": "[1,2]"}, {"th_level": "99"}])
def test_bad_form_fields_are_422_not_500(client, form):
    assert upload(client, png(), **form).status_code == 422


def test_runs_need_a_session(tmp_path):
    c = TestClient(create_app(tmp_path / "s3", llm=FakeLLM(), detector_factory=FakeDetector))
    assert upload(c, png(), taps=json.dumps([[0, 0], [10, 0]])).status_code == 401


def test_rate_limit_returns_429(tmp_path):
    from fastapi import FastAPI
    app = FastAPI()
    app.add_middleware(RateLimit, writes_per_min=3, runs_per_min=3)

    @app.post("/x")
    def x():
        return {"ok": True}

    c = TestClient(app)
    codes = [c.post("/x").status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[3:] == [429, 429]
    assert int(c.post("/x").headers["retry-after"]) >= 1


def answers(*typed):
    """A stand-in for getpass that returns what the owner would type, in order."""
    it = iter(typed)
    return lambda _prompt: next(it)


def test_profiles_need_their_passphrase_and_old_ones_are_claimed_only_on_this_computer(client):
    pid = client.get("/api/session").json()["profile"]["id"]
    listed = client.get("/api/profiles").json()["profiles"]
    assert listed[0]["has_passphrase"] and not {"player_tag", "pass_hash"} & set(listed[0])
    assert client.post("/api/session", json={"name": "short", "passphrase": "abc"}).status_code == 422
    client.delete("/api/session")
    assert client.post("/api/session", json={"profile_id": pid, "passphrase": "wrong-passphrase"}).status_code == 401
    assert client.post("/api/session", json={"profile_id": pid, "passphrase": "test-passphrase"}).status_code == 200
    db = client.app.state.ledger.db
    db.execute("UPDATE profiles SET pass_hash=NULL WHERE id=?", (pid,))       # a profile made before passphrases
    db.commit()
    client.delete("/api/session")
    r = client.post("/api/session", json={"profile_id": pid, "passphrase": "a-new-passphrase"})
    assert r.status_code == 403 and f"tools.set_passphrase {pid}" in r.json()["detail"]      # nobody claims it remotely
    assert db.execute("SELECT pass_hash FROM profiles WHERE id=?", (pid,)).fetchone()[0] is None
    assert client.get("/api/session").status_code == 401
    store = str(client.app.state.ledger.dir)
    assert set_passphrase_tool.main([pid, "--store", store], ask=answers("a-new-passphrase", "a-new-passphrase")) == 0
    assert client.post("/api/session", json={"profile_id": pid, "passphrase": "a-new-passphrase"}).status_code == 200
    for _ in range(5):
        assert client.post("/api/session", json={"profile_id": pid, "passphrase": "guess-guess"}).status_code == 401
    assert client.post("/api/session", json={"profile_id": pid, "passphrase": "a-new-passphrase"}).status_code == 429
    assert "test-passphrase" not in client.app.state.ledger.jsonl.read_text(encoding="utf-8")


def test_the_passphrase_tool_changes_nothing_unless_every_check_passes(client, tmp_path):
    pid = client.get("/api/session").json()["profile"]["id"]
    store, db = str(client.app.state.ledger.dir), client.app.state.ledger.db
    before = db.execute("SELECT pass_hash, session_gen FROM profiles WHERE id=?", (pid,)).fetchone()
    tool = set_passphrase_tool.main
    assert tool([pid, "--store", str(tmp_path / "nowhere")], ask=answers()) == 2               # no database there
    assert tool(["P-0000000000", "--store", store], ask=answers()) == 2                         # no such profile
    assert tool([pid, "--store", store], ask=answers()) == 2                                    # has one: needs --replace
    assert tool([pid, "--store", store, "--replace"], ask=answers("short")) == 2                # too short
    assert tool([pid, "--store", store, "--replace"], ask=answers("long-enough-1", "long-enough-2")) == 2  # differ
    assert db.execute("SELECT pass_hash, session_gen FROM profiles WHERE id=?", (pid,)).fetchone() == before
    assert client.get("/api/session").status_code == 200
    assert tool([pid, "--store", store, "--replace"], ask=answers("forgotten-reset", "forgotten-reset")) == 0
    assert client.get("/api/session").status_code == 401                     # the old cookie is signed out everywhere
    assert client.post("/api/session", json={"profile_id": pid, "passphrase": "test-passphrase"}).status_code == 401
    assert client.post("/api/session", json={"profile_id": pid, "passphrase": "forgotten-reset"}).status_code == 200


def test_set_passphrase_refuses_short_passphrases_and_unknown_profiles(client):
    from app.profiles import set_passphrase
    db = client.app.state.ledger.db
    with pytest.raises(ValueError):
        set_passphrase(db, "P-0000000000", "short")
    assert set_passphrase(db, "P-0000000000", "long-enough-passphrase") is False


def test_nobody_else_can_read_a_run(client):
    from tests_py.test_grid import TRUE
    r = upload(client, png(), taps=json.dumps([TRUE.tile_to_px(0, 0), TRUE.tile_to_px(44, 0)]))
    run_id = r.json()["run_id"]
    receipt = None
    for _ in range(200):
        run = client.get(f"/api/runs/{run_id}").json()["run"]
        if run["status"] in ("finished", "error"):
            receipt = run.get("receipt_hash")
            break
        time.sleep(0.05)
    fact = next(f["id"] for f in client.app.state.ledger.facts(run_id) if f["id"].startswith("B-"))
    reads = [f"/api/runs/{run_id}", f"/api/runs/{run_id}/events", f"/api/stream?run_id={run_id}",
             f"/api/runs/{run_id}/explain", f"/api/runs/{run_id}/callouts", f"/api/facts/{fact}"]
    if receipt:
        reads.append(f"/api/receipts/{receipt}/verify")
    mine = [line for line in client.get("/api/ledger/lines").json()["lines"] if line.get("run_id") == run_id]
    assert mine
    client.delete("/api/session")
    for url in [*reads, "/api/runs", "/api/ledger/lines", "/api/strategy/model", "/prep"]:
        assert client.get(url).status_code == 401, url
    anon = client.get("/api/agents").json()          # what the agents are is public; their work on runs is not
    assert anon["signed_in"] is False and anon["runs"] == 0 and len(anon["agents"]) == 7
    assert all(not a["intelligence"]["history"] for a in anon["agents"].values())
    assert client.get("/api/agents/scout").json()["identity"]["name"] == "ARCHER"
    assert client.post("/api/ledger/verify", json={}).status_code == 401
    assert client.post("/api/session", json={"name": "other", "passphrase": "other-passphrase"}).status_code == 200
    for url in reads:
        assert client.get(url).status_code == 403, url
    assert client.post("/api/ledger/verify", json={"run_id": run_id}).status_code == 403
    assert client.post(f"/api/runs/{run_id}/baseline").status_code == 403         # would spend a model call on it
    assert client.post(f"/api/runs/{run_id}/approval", json={"decision": "approved"}).status_code == 403
    assert run_id not in [x["run_id"] for x in client.get("/api/runs").json()["runs"]]
    assert client.get("/api/agents").json()["runs"] == 0
    assert client.get("/prep").json()["run"] is None
    lines = client.get("/api/ledger/lines").json()["lines"]
    hidden = [line for line in lines if line.get("redacted")]
    assert hidden and all(set(h) == {"seq", "prev_hash", "hash", "redacted"} for h in hidden)
    assert all(line.get("run_id") != run_id for line in lines)
    assert [line["seq"] for line in lines] == list(range(1, len(lines) + 1))


def test_signing_out_ends_the_session_everywhere(client):
    stolen = client.cookies.get("ps_session")
    assert client.get("/api/session").status_code == 200
    assert client.delete("/api/session").status_code == 200
    assert client.get("/api/session", cookies={"ps_session": stolen}).status_code == 401   # a copy made before
    pid = stolen.split(".", 1)[0]
    fresh = client.post("/api/session", json={"profile_id": pid, "passphrase": "test-passphrase"})
    assert fresh.status_code == 200
    assert client.get("/api/session", cookies={"ps_session": fresh.cookies["ps_session"]}).status_code == 200


def test_rate_limit_is_not_reset_by_dropping_the_cookie():
    from fastapi import FastAPI
    app = FastAPI()
    app.add_middleware(RateLimit, writes_per_min=2, runs_per_min=2)

    @app.post("/x")
    def x():
        return {"ok": True}

    c = TestClient(app)
    codes = [c.post("/x", cookies={"ps_session": f"fresh-{i}"}).status_code for i in range(3)]
    assert codes == [200, 200, 429]

