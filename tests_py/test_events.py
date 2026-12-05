"""tests_py/test_events.py - REQ-EVT-002/003/004/005: contract validation, ledger before emit, SSE format, replay."""
import asyncio
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.events as E
from app.events import EventBus, EventError, make_router, sse_format

H = "a" * 64


@pytest.fixture
def bus(ledger):
    return EventBus(ledger)


def started(bus, run):
    return bus.emit(run, "run.started", "system", {"input_hash": H, "rules_version": "rp-test", "mode": "live"},
                    record=("run", {"input_hash": H}, run))


def test_run_ids_are_sequential_and_valid(bus):
    a, b = bus.new_run_id(), bus.new_run_id()
    assert E.RUN_ID_RE.match(a) and int(b[-4:]) == int(a[-4:]) + 1


def test_contract_rejects_bad_payload_before_ledger_write(bus):
    run = bus.new_run_id()
    before = bus.ledger.seq
    with pytest.raises(EventError):
        bus.emit(run, "gate.verdict", "reviewer", {"claim_id": "C-001", "result": "maybe"},
                 record=("verdict", {"id": "V-001"}, "V-001"))
    assert bus.ledger.seq == before          # nothing written when the event is invalid


def test_ledger_record_rules(bus):
    run = bus.new_run_id()
    with pytest.raises(EventError):
        bus.emit(run, "agent.started", "scout", {"agent": "scout"}, record=("run", {}, None))
    with pytest.raises(EventError):
        bus.emit(run, "agent.done", "scout", {"agent": "scout", "outputs": 1})
    with pytest.raises(EventError):
        bus.emit("DEV-20261204-0001", "agent.started", "scout", {"agent": "scout"})
    with pytest.raises(EventError):
        bus.emit(run, "run.started", "system", {"input_hash": H, "rules_version": "x", "mode": "dev_fixture"},
                 record=("run", {}, None))


def test_ledger_before_emit(bus):
    """At the moment a subscriber receives an event, its ledger line already exists and matches."""
    run = bus.new_run_id()
    seen = []

    async def main():
        q = bus.subscribe(run)
        env = started(bus, run)
        got = await asyncio.wait_for(q.get(), 2)
        line = bus.ledger.line(got["ledger_seq"])
        seen.append((got, line))
        nxt = await asyncio.wait_for(q.get(), 2)
        seen.append((nxt, None))
        assert env == got

    asyncio.run(main())
    got, line = seen[0]
    assert line is not None and line["hash"] == got["ledger_hash"]
    assert seen[1][0]["type"] == "ledger.appended" and seen[1][0]["payload"]["hash"] == got["ledger_hash"]


def test_seq_gap_free_and_after(bus):
    run = bus.new_run_id()
    started(bus, run)
    bus.emit(run, "agent.started", "scout", {"agent": "scout"})
    bus.emit(run, "agent.progress", "scout", {"agent": "scout", "stage": "detect", "fraction": 0.5})
    bus.emit(run, "agent.done", "scout", {"agent": "scout", "outputs": 0}, record=("run", {"done": "scout"}, None))
    evs = bus.ledger.events(run)
    assert [e["seq"] for e in evs] == list(range(1, len(evs) + 1))
    for e in evs:
        assert not E.validation_errors(bus.validator, e)
    assert [e["seq"] for e in bus.ledger.events(run, after=3)] == list(range(4, len(evs) + 1))
    app = FastAPI()
    app.include_router(make_router(bus, lambda: {"id": "P-test"}))
    c = TestClient(app)
    r = c.get(f"/runs/{run}/events", params={"after": 2})
    assert r.status_code == 200 and r.json()["events"][0]["seq"] == 3
    assert run in [x["run_id"] for x in c.get("/runs").json()["runs"]]
    assert c.get("/runs/R-20990101-0001/events").status_code == 404
    assert c.get("/runs/bad/events").status_code == 400


def test_sse_format(bus):
    run = bus.new_run_id()
    env = started(bus, run)
    text = sse_format(env)
    assert text.startswith("event: ps\n") and text.endswith("\n\n")
    assert f"id: {run}:1\n" in text
    data = [l for l in text.splitlines() if l.startswith("data: ")][0][6:]
    assert json.loads(data) == env


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_sse_stream_live_catchup_and_heartbeat(bus, monkeypatch):
    monkeypatch.setattr(E, "HEARTBEAT_S", 0.3)
    app = FastAPI()
    app.include_router(make_router(bus, lambda: {"id": "P-test"}))
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    while not server.started:
        time.sleep(0.05)
    run = bus.new_run_id()
    started(bus, run)                                  # emitted before connecting: must arrive via catch-up
    lines = []
    try:
        with httpx.stream("GET", f"http://127.0.0.1:{port}/stream", params={"run_id": run}, timeout=5) as r:
            assert r.headers["content-type"].startswith("text/event-stream")
            fired = False
            for line in r.iter_lines():
                lines.append(line)
                if not fired and sum(l.startswith("data: ") for l in lines) == 2:
                    bus.emit(run, "agent.started", "scout", {"agent": "scout"})     # live
                    fired = True
                if fired and any(l.startswith(": hb") for l in lines) and sum(l.startswith("data: ") for l in lines) >= 3:
                    break
    finally:
        server.should_exit = True
        t.join(5)
    seqs = [json.loads(l[6:])["seq"] for l in lines if l.startswith("data: ")]
    assert seqs[:3] == [1, 2, 3]
    assert "event: ps" in lines and any(l.startswith(": hb") for l in lines)
