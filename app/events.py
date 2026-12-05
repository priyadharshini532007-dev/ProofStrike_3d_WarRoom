"""
app/events.py - the only broadcaster of war-room events (W2: REQ-EVT-002/003/004/005).

In:   emit(run_id, type, agent, payload, record=(kind, body, ref)) calls from agents/loop.py, agents/scout.py,
      app/main.py (corrections, verify) - never from the frontend.
Out:  1. payload + envelope validated against contracts/events.schema.json (bad events never leave the process);
      2. the record is written to the Proof Ledger FIRST (core/ledger.py) - ledger first, then screen;
      3. the envelope {v, seq, run_id, ts, type, agent, payload, ledger_seq, ledger_hash} is stored (SQLite events
         table, for replay and gap repair) and pushed to every SSE subscriber.
      Routes: GET /stream (SSE, "event: ps", 15 s heartbeat), GET /runs, GET /runs/{run_id}/events?after=N.
Used by: app/main.py (mounts the router), frontend/src/events/bus.ts (EventSource + gap refetch).

Rules kept here:
- agent.started / agent.progress carry no ledger record (ledger_seq/hash null); every other type must have one.
- seq is gap-free per run (one lock around allocate + store + publish).
- Each recorded event is followed by a ledger.appended event from the ledger agent for the same line, so the Ledger
  station only ever animates on a real write.
- mode "dev_fixture" is refused: the backend never produces fixture runs.
"""

from __future__ import annotations

import asyncio
import json
import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from jsonschema import Draft202012Validator

from app.ownership import owner_of, owners, require_owner, visible
from core.canonical import canonical_json
from core.ledger import Ledger, now_iso

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "contracts" / "events.schema.json"
HEARTBEAT_S = 15.0
NO_LEDGER_TYPES = ("agent.started", "agent.progress")
RUN_ID_RE = re.compile(r"^(R|DEV)-[0-9]{8}-[0-9]{4}$")


class EventError(ValueError):
    """An event envelope that breaks contracts/events.schema.json; it is never broadcast."""
    pass


def load_validator() -> Draft202012Validator:
    """The JSON Schema validator for event envelopes (contracts/events.schema.json, draft 2020-12)."""
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validation_errors(validator: Draft202012Validator, envelope: dict) -> list[str]:
    """Every way an envelope breaks the contract, as readable messages; an empty list means it is valid."""
    errs = [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in validator.iter_errors(envelope)]
    try:
        datetime.fromisoformat(envelope.get("ts", "").replace("Z", "+00:00"))
    except ValueError:
        errs.append("ts: not an ISO-8601 date-time")
    return errs


def sse_format(envelope: dict) -> str:
    """One SSE message. The id lets EventSource resume with Last-Event-ID."""
    data = canonical_json(envelope)
    return f"event: ps\nid: {envelope['run_id']}:{envelope['seq']}\ndata: {data}\n\n"


class EventBus:
    """Writes each event to the ledger first, then broadcasts it to the live subscribers (server-sent events)."""
    def __init__(self, ledger: Ledger):
        self.ledger = ledger
        self.validator = load_validator()
        self._lock = threading.RLock()
        self._subs: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue, str | None]] = set()

    # ------------------------------------------------------------ run ids

    def new_run_id(self, when: datetime | None = None) -> str:
        """The next free run id for the day, R-YYYYMMDD-NNNN, allocated under a lock so parallel uploads never collide."""
        day = (when or datetime.now(UTC)).strftime("%Y%m%d")
        with self._lock:
            rows = self.ledger.db.execute("SELECT run_id FROM runs WHERE run_id LIKE ?", (f"R-{day}-%",)).fetchall()
            n = max([int(r["run_id"][-4:]) for r in rows] + [0]) + 1
            if n > 9999:
                raise EventError("more than 9999 runs today")
            run_id = f"R-{day}-{n:04d}"
            self.ledger.upsert_run(run_id, started_at=now_iso(), status="created")
            return run_id

    # ------------------------------------------------------------ emit

    def emit(self, run_id: str, type: str, agent: str, payload: dict, *,
             record: tuple[str, Any, str | None] | None = None, announce: bool = True) -> dict:
        """Validate -> ledger write -> store -> broadcast. Returns the stored envelope."""
        if not RUN_ID_RE.match(run_id or ""):
            raise EventError(f"bad run_id {run_id!r}")
        if run_id.startswith("DEV-"):
            raise EventError("the backend never emits DEV fixture runs")
        if type == "run.started" and payload.get("mode") == "dev_fixture":
            raise EventError("mode dev_fixture is only for files in fixtures/dev")
        if type in NO_LEDGER_TYPES and record is not None:
            raise EventError(f"{type} must not carry a ledger record")
        if type not in NO_LEDGER_TYPES and record is None:
            raise EventError(f"{type} needs a ledger record (ledger first, then screen)")

        with self._lock:
            seq = self.ledger.last_event_seq(run_id) + 1
            probe = self._envelope(seq, run_id, type, agent, payload,
                                   None if record is None else 1, None if record is None else "0" * 64)
            errs = validation_errors(self.validator, probe)
            if errs:
                raise EventError(f"{type} rejected by contract: " + "; ".join(errs[:5]))

            line = None
            if record is not None:
                kind, body, ref = record
                line = self.ledger.append(kind, body, run_id=run_id, ref=ref)       # 1. ledger first
            env = self._envelope(seq, run_id, type, agent, payload,
                                 line["seq"] if line else None, line["hash"] if line else None)
            self.ledger.store_event(env)                                            # 2. stored for replay
            self._publish(env)                                                      # 3. then screen
            if line is not None and announce and type != "ledger.appended":
                self._announce(run_id, line)
            return env

    def record(self, run_id: str, kind: str, body: Any, ref: str | None = None) -> dict:
        """Write one ledger line that has no event of its own (e.g. each B- fact) and announce it with
        ledger.appended. Ledger first, then screen."""
        with self._lock:
            line = self.ledger.append(kind, body, run_id=run_id, ref=ref)
            self._announce(run_id, line)
            return line

    def _announce(self, run_id: str, line: dict) -> None:
        seq = self.ledger.last_event_seq(run_id) + 1
        env = self._envelope(seq, run_id, "ledger.appended", "ledger",
                             {"seq": line["seq"], "kind": line["kind"], "hash": line["hash"],
                              "prev_hash": line["prev_hash"]},
                             line["seq"], line["hash"])
        errs = validation_errors(self.validator, env)
        if errs:
            raise EventError("ledger.appended rejected: " + "; ".join(errs))
        self.ledger.store_event(env)
        self._publish(env)

    @staticmethod
    def _envelope(seq, run_id, type, agent, payload, ledger_seq, ledger_hash) -> dict:
        return {"v": 1, "seq": seq, "run_id": run_id, "ts": now_iso(), "type": type, "agent": agent,
                "payload": json.loads(canonical_json(payload)), "ledger_seq": ledger_seq, "ledger_hash": ledger_hash}

    # ------------------------------------------------------------ subscribers

    def subscribe(self, run_id: str | None = None) -> asyncio.Queue:
        """A queue that receives every new event (or one run's events) on the caller's event loop."""
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue(maxsize=10000)
        with self._lock:
            self._subs.add((loop, q, run_id))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        """Stop delivering events to a queue (the stream closed or its loop ended)."""
        with self._lock:
            self._subs = {s for s in self._subs if s[1] is not q}

    def _publish(self, env: dict) -> None:
        for loop, q, run_filter in list(self._subs):
            if run_filter and run_filter != env["run_id"]:
                continue
            try:
                loop.call_soon_threadsafe(q.put_nowait, env)
            except RuntimeError:          # loop closed: drop the subscriber; it refetches gaps via /runs/.../events
                self.unsubscribe(q)


# ---------------------------------------------------------------- HTTP routes

async def live_events(bus: EventBus, request: Request, q: asyncio.Queue, run_id: str | None, after: int, pid: str):
    """Server-sent events: one run's missed events first, then live ones, with heartbeats; runs of other profiles skipped."""
    try:
        yield ": connected\n\n"
        last = None
        if run_id is not None:                    # replay what was missed, then go live (gap-free)
            for env in bus.ledger.events(run_id, after):
                yield sse_format(env)
            last = bus.ledger.last_event_seq(run_id)
        while not await request.is_disconnected():
            try:
                env = await asyncio.wait_for(q.get(), timeout=HEARTBEAT_S)
            except TimeoutError:
                yield f": hb {now_iso()}\n\n"
                continue
            if run_id is None and owner_of(bus.ledger, env["run_id"]) not in (None, pid):
                continue                          # the all-runs stream carries only runs this profile may read
            if last is not None and env["run_id"] == run_id and env["seq"] <= last:
                continue                          # already sent during catch-up
            yield sse_format(env)
    finally:
        bus.unsubscribe(q)


def make_router(bus: EventBus, require_profile) -> APIRouter:
    """The /api/stream, /api/runs and /api/runs/{id}/events routes; every read is limited to the profile's own runs."""
    router = APIRouter()

    @router.get("/stream")
    async def stream(request: Request, run_id: str | None = None, after: int = 0,
                     prof: dict = Depends(require_profile)):
        if run_id is not None and not RUN_ID_RE.match(run_id):
            raise HTTPException(400, "bad run_id")
        if run_id is not None:
            require_owner(bus.ledger, run_id, prof)
        q = bus.subscribe(run_id)

        return StreamingResponse(live_events(bus, request, q, run_id, after, prof["id"]), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @router.get("/runs")
    def runs(prof: dict = Depends(require_profile)):
        owned = owners(bus.ledger)
        return {"runs": [r for r in bus.ledger.runs() if visible(owned, r["run_id"], prof["id"])]}

    @router.get("/runs/{run_id}/events")
    def run_events(run_id: str, after: int = Query(0, ge=0), prof: dict = Depends(require_profile)):
        if not RUN_ID_RE.match(run_id):
            raise HTTPException(400, "bad run_id")
        if bus.ledger.run(run_id) is None:
            raise HTTPException(404, "unknown run")
        require_owner(bus.ledger, run_id, prof)
        return {"run_id": run_id, "after": after, "events": bus.ledger.events(run_id, after)}

    return router
