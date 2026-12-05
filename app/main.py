"""
app/main.py - the FastAPI app (M8a: REQ-APP-001, REQ-SCOUT-004/010, REQ-LED-003, REQ-SRC-*).

In:   HTTP from the web app (frontend/) and judges' curl.
Out:  JSON + the SSE event stream (app/events.py). Run with:  python -m uvicorn app.main:app --port 8000
Used by: frontend/src/events/bus.ts, frontend/src/api.ts, tools/record_run.py (in-process).

Routes (the run routes live in app/runs_api.py)
  GET  /api/health                       versions, which models/detector are available (no secrets)
  GET  /api/about                        limits statements + the Supercell disclaimer (REQ-SAFE-004/005)
  GET  /api/rules                        Rules Pack version, hash, stale banner, provisional rule ids
  POST /api/account                      {tag, api_token?} -> F- facts preview (live API or cached snapshot) + ownership
  POST /api/account/typed                typed levels form -> F- facts preview tagged "typed"
  POST /api/runs                         multipart: screenshot, th_level, account JSON, taps JSON -> 202 {run_id}
  GET  /api/runs                         list (events router)
  GET  /api/runs/{id}                    summary: status, claims, verdicts, wording, receipt
  GET  /api/runs/{id}/events?after=N     replay / gap repair (events router)
  GET  /api/stream?run_id=&after=        SSE "event: ps" + 15 s heartbeat (events router)
  GET  /api/facts/{id}                   one fact with its ledger hash
  POST /api/facts/{id}/correct           {run_id, kind, cls?, tile?, box_px?} one-tap correction + re-check
  POST /api/ledger/verify                {run_id?} re-verify the whole chain (+ ledger.verify event for that run)
  GET  /api/receipts/{hash}/verify       recompute one receipt
  POST /api/runs/{id}/baseline           the "ordinary AI" answer on the same facts, no templates, no gate (REQ-WEB-013);
                                         computed once, written to the ledger (kind run), then returned from there
  GET  /api/ledger/lines                 every ledger line, for the browser's own chain recompute (REQ-LED-004)
  POST /api/runs/{id}/approval           {decision: approved|rejected, note?} the person's final call on a finished,
                                         reviewed plan; written to the ledger first, then a human.approval event
  GET  /prep  /verify                    guide routes: latest run summary / verify result
  GET  /village  /live                   pointers to the village planner and the raid callouts (X2 / X3)
Nothing here sends input to the game, reads its memory, or asks for a game login (REQ-SAFE-001).
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from agents.llm import LLM
from app.agent_stats import make_router as make_agents_router
from app.events import EventBus, make_router
from app.kb_api import make_router as make_kb_router
from app.profiles import make_router as make_profiles_router
from app.runs_api import router as runs_router
from app.security import OriginCheck, RateLimit, SecurityHeaders, allowed_hosts
from app.strategy_api import make_router as make_strategy_router
from app.village_api import make_router as make_village_router
from core.ledger import PROOF_WORDING, Ledger
from rules import load_rules
from vision.detect import Detector, DetectorUnavailable

ROOT = Path(__file__).resolve().parent.parent
DISCLAIMER = "This material is unofficial and is not endorsed by Supercell."
LIMITS = [
    "Proofstrike is read-only: it never taps, automates, overlays or reads the game's memory, and never asks for your game login.",
    "The hash chain proves the record was not changed after it was written. It does not prove the facts were right or that the recorder was honest.",
    "Path checks are approximate: Proofstrike's own A* model, not the game's troop AI.",
    "Detections below 0.75 confidence wait for your tap; below 0.40 they are not placed, only counted.",
    "Claims the code cannot check (opinions, hidden risks) are shown as unverified, never as accepted.",
    "Rule values marked provisional have not yet been checked against their source.",
]


def create_app(store_dir: Path | None = None, llm: LLM | None = None, detector_factory=None) -> FastAPI:
    """Build the API: ledger, event bus, Rules Pack, security middleware and every router. Arguments replace the
    store, language model and detector in tests; the defaults are the real ones."""
    ledger = Ledger(store_dir or ROOT / "store")
    bus = EventBus(ledger)
    rules = load_rules.load(latest_game_update=os.environ.get("GAME_UPDATE_LATEST") or None)
    llm = llm if llm is not None else LLM()
    detector_factory = detector_factory or Detector
    app = FastAPI(title="Proofstrike", version="0.1")
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                       allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type"], allow_credentials=True)
    app.add_middleware(RateLimit)
    app.add_middleware(OriginCheck)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts())
    app.add_middleware(SecurityHeaders)
    app.state.bus, app.state.rules, app.state.ledger = bus, rules, ledger
    profiles_router, require_profile = make_profiles_router(ledger, Path(store_dir or ROOT / "store"))
    app.include_router(make_router(bus, require_profile), prefix="/api")
    app.include_router(make_agents_router(ledger, require_profile), prefix="/api")
    app.include_router(make_kb_router(rules), prefix="/api")
    app.include_router(profiles_router, prefix="/api")
    app.include_router(make_strategy_router(ledger, bus, require_profile), prefix="/api")
    app.include_router(make_village_router(ledger, require_profile), prefix="/api")
    app.include_router(runs_router)
    app.state.require_profile, app.state.llm = require_profile, llm
    det_cache: dict = {}

    def get_detector():
        """One detector per process: loading the weights takes seconds, so it is not repeated per upload."""
        if "d" not in det_cache:
            det_cache["d"] = detector_factory()
        return det_cache["d"]

    app.state.get_detector = get_detector

    @app.get("/api/health")
    def health():
        try:
            det = detector_factory().name
        except DetectorUnavailable as exc:
            det = f"unavailable: {exc}"
        stats = getattr(llm, "stats", None)
        return {"ok": True, "rules": rules.version, "detector": det, "ledger_lines": ledger.seq,
                "llm_usage": stats() if stats else None,
                "tactician_provider": os.environ.get("TACTICIAN_PROVIDER") or "groq (default)",
                "verifier_provider": os.environ.get("VERIFIER_PROVIDER") or "gemini (default)",
                "keys_present": {k: bool(os.environ.get(k)) for k in
                                 ("TACTICIAN_API_KEY", "VERIFIER_API_KEY", "VISION_API_KEY", "COC_API_TOKEN")}}

    @app.get("/api/about")
    def about():
        return {"disclaimer": DISCLAIMER, "limits": LIMITS, "proof_wording": PROOF_WORDING}

    @app.get("/api/rules")
    def rules_info():
        return {"version": rules.version, "hash": rules.hash, "stale_banner": rules.stale_banner,
                "provisional": rules.provisional,
                "contested": [i for i, e in rules.entries.items() if e["status"] == "contested"],
                "entries": {i: {k: e.get(k) for k in ("rule", "subject", "value", "unit", "min", "status", "sources", "note")}
                            for i, e in rules.entries.items()}}


    @app.get("/verify")
    def verify_page():
        return ledger.verify()

    @app.get("/village")
    def village():
        return {"status": "built", "ui": "/#/village", "api": "POST /api/village/plan",
                "note": "Upgrade & Economy agent; GUARDIAN verifies; sealed in the Proof Ledger. Timer OCR is not built: type the timers."}

    @app.get("/live")
    def live():
        return {"status": "built", "api": "GET /api/runs/{run_id}/callouts",
                "note": "Precomputed from the verified plan, spoken on a timer; not real-time vision coaching."}

    return app


app = create_app() if os.environ.get("PROOFSTRIKE_NO_APP") != "1" else None
