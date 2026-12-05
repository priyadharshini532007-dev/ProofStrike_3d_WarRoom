"""
agents/run_trace.py - what one pipeline run carries: its inputs and outcome, the stage names, and Trace, which emits
the pipeline.stage, agent.message and agent.tool events (each written to the ledger first).
Used by: agents/loop.py, agents/attack_flow.py.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from core.schemas import Fact

STAGE_NAMES = {1: "perception", 2: "state_reconstruction", 3: "knowledge_retrieval", 4: "agent_analysis",
               5: "strategy_generation", 6: "agent_debate", 7: "decision_verification", 8: "simulation",
               9: "outcome_evaluation", 10: "improvement"}
STAGE_AGENT = {1: "scout", 2: "scout", 3: "scout", 4: "tactician", 5: "tactician", 6: "critic", 7: "reviewer",
               8: "critic", 9: "ledger", 10: "ledger"}


class Trace:
    """Emits the pipeline's stage, message and tool events (each written to the ledger first)."""

    def __init__(self, bus, run_id):
        self.bus, self.run_id = bus, run_id

    def stage(self, n: int, status: str, detail: str, data: dict | None = None):
        """Emit a pipeline.stage event (one of the ten stages) with its status and detail."""
        p = {"stage": n, "name": STAGE_NAMES[n], "status": status, "detail": detail[:600], "agent": STAGE_AGENT[n]}
        if data is not None:
            p["data"] = data
        self.bus.emit(self.run_id, "pipeline.stage", STAGE_AGENT[n], p, record=("stage", p, None))

    def msg(self, frm: str, to: str, kind: str, text: str, refs: list | None = None):
        """Emit an agent.message event between two agents."""
        p = {"from": frm, "to": to, "kind": kind, "text": text[:600], "refs": refs or []}
        self.bus.emit(self.run_id, "agent.message", frm if frm in AGENT_KEYS else "system", p, record=("message", p, None))

    def tool(self, agent: str, name: str, fn, summary=lambda r: "ok"):
        """Run one tool call for an agent, timed, and emit agent.tool with its result or its error."""
        t = time.monotonic()
        try:
            r = fn()
        except Exception as exc:
            ms = int((time.monotonic() - t) * 1000)
            p = {"agent": agent, "tool": name, "ok": False, "ms": ms, "summary": f"{exc.__class__.__name__}: {exc}"[:300]}
            self.bus.emit(self.run_id, "agent.tool", agent, p, record=("tool", p, None))
            raise
        ms = int((time.monotonic() - t) * 1000)
        p = {"agent": agent, "tool": name, "ok": True, "ms": ms, "summary": str(summary(r))[:300]}
        self.bus.emit(self.run_id, "agent.tool", agent, p, record=("tool", p, None))
        return r


AGENT_KEYS = ("scout", "tactician", "critic", "reviewer", "ledger", "trapper", "timing")


@dataclass
class RunInputs:
    """Everything one analysis starts from: image, detections, detector, hall level, account facts, taps and tracks."""
    image_bytes: bytes
    detections: list[dict]
    detector_name: str
    th_level: int
    account_facts: list[Fact] = field(default_factory=list)
    taps: tuple | None = None
    mode: str = "live"
    source: dict | None = None        # e.g. vision/video.py provenance when the image is a frame from a video
    tracks: dict | None = None        # vision/track.py result when the input was a video


@dataclass
class RunOutcome:
    """What a run produced: status, receipt, claims, objections, verdicts and any error."""
    run_id: str
    status: str                          # finished | error
    receipt_hash: str | None = None
    verdicts: dict = field(default_factory=dict)
    wording: dict = field(default_factory=dict)
    claims: list = field(default_factory=list)
    objections: list = field(default_factory=list)
    error: str | None = None
    tactician: dict = field(default_factory=dict)
    strategy: dict = field(default_factory=dict)


def fact_view(ledger, ids: list[str]) -> dict:
    """The current state of the given facts from the ledger, keyed by id."""
    out = {}
    for i in ids:
        f = ledger.fact(i)
        if f:
            out[i] = f
    return out
