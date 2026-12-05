"""
app/main.py - the FastAPI app (M8a: REQ-APP-001, REQ-SCOUT-004/010, REQ-LED-003, REQ-SRC-*).

In:   HTTP from the web app (frontend/) and judges' curl.
Out:  JSON + the SSE event stream (app/events.py). Run with:  python -m uvicorn app.main:app --port 8000
Used by: frontend/src/events/bus.ts, frontend/src/api.ts, tools/record_run.py (in-process).

Routes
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

import json
import os
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel

from agents.llm import LLM
from agents.loop import RunInputs, run_pipeline
from app import corrections as CORR
from app.agent_stats import make_router as make_agents_router
from app.events import RUN_ID_RE, EventBus, EventError, make_router
from app.kb_api import make_router as make_kb_router
from app.ownership import claim_run, ledger_view, owners, require_owner, visible
from app.profiles import make_router as make_profiles_router
from app.security import MAX_SCREENSHOT, MAX_VIDEO, RateLimit, SecurityHeaders, allowed_hosts, is_image, read_bounded
from app.strategy_api import make_router as make_strategy_router
from app.village_api import make_router as make_village_router
from core.ledger import PROOF_WORDING, Ledger
from core.receipt import verify_receipt
from eval.baseline_chatbot import baseline as run_baseline
from rules import load_rules
from sources import account as ACC
from vision.detect import Detector, DetectorUnavailable
from vision.redact import redact
from vision.track import track as track_frames
from vision.video import TRACK_FRAMES, VideoError, best_frame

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


class AccountReq(BaseModel):
    tag: str
    api_token: str | None = None

class Correction(BaseModel):
    run_id: str
    kind: str
    cls: str | None = None
    tile: list[int] | None = None
    box_px: list[float] | None = None

class VerifyReq(BaseModel):
    run_id: str | None = None

class ApprovalReq(BaseModel):
    decision: str
    note: str | None = None


def create_app(store_dir: Path | None = None, llm: LLM | None = None, detector_factory=None) -> FastAPI:
    ledger = Ledger(store_dir or ROOT / "store")
    bus = EventBus(ledger)
    rules = load_rules.load(latest_game_update=os.environ.get("GAME_UPDATE_LATEST") or None)
    llm = llm if llm is not None else LLM()
    detector_factory = detector_factory or Detector
    app = FastAPI(title="Proofstrike", version="0.1")
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                       allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type"], allow_credentials=True)
    app.add_middleware(RateLimit)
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


    @app.post("/api/account")
    def account(req: AccountReq, prof: dict = Depends(require_profile)):
        try:
            res = ACC.load_player(req.tag)
        except ACC.SourceError as exc:
            raise HTTPException(503, str(exc)) from exc
        owned = None
        if req.api_token:
            try:
                owned = ACC.CocApi().verify_player_token(req.tag, req.api_token)
            except ACC.SourceError as exc:
                owned = f"unknown: {exc}"
        return {"mode": res.mode, "age_s": res.age_s, "warnings": res.warnings, "ownership_verified": owned,
                "facts": [f.model_dump(mode="json") for f in res.facts]}

    @app.post("/api/account/typed")
    def account_typed(form: dict, prof: dict = Depends(require_profile)):
        try:
            facts = ACC.typed_player_facts(form, ACC.FactIds())
        except (ACC.SourceError, ValueError, TypeError) as exc:      # typed by a person: a bad value is a 422, not a crash
            raise HTTPException(422, f"typed account: {exc}") from exc
        return {"mode": "typed", "facts": [f.model_dump(mode="json") for f in facts]}

    det_cache: dict = {}

    def get_detector():
        """One detector per process: loading the weights takes seconds, so it is not repeated per upload."""
        if "d" not in det_cache:
            det_cache["d"] = detector_factory()
        return det_cache["d"]

    @app.post("/api/runs", status_code=202)
    def start_run(screenshot: UploadFile | None = File(None), video: UploadFile | None = File(None),
                  th_level: int = Form(...), account: str = Form("{}"), taps: str = Form(""),
                  prof: dict = Depends(require_profile)):
        # a plain def: FastAPI runs it on a worker thread, so detection never blocks the SSE stream
        if (screenshot is None) == (video is None):
            raise HTTPException(422, "send exactly one of: screenshot (PNG/JPG) or video")
        if not 1 <= th_level <= 17:
            raise HTTPException(422, "th_level must be between 1 and 17")
        try:                                            # untrusted form fields: parse and check shape before use
            acct = json.loads(account or "{}")
            tap_pts = tuple((float(p[0]), float(p[1])) for p in json.loads(taps)) if taps else None
        except (ValueError, TypeError, IndexError, KeyError) as exc:
            raise HTTPException(422, "account must be a JSON object and taps a JSON list of two [x, y] points") from exc
        if not isinstance(acct, dict) or (tap_pts is not None and len(tap_pts) != 2):
            raise HTTPException(422, "account must be a JSON object and taps a JSON list of two [x, y] points")
        source = None
        if video is not None:
            try:
                raw, source = best_frame(read_bounded(video, MAX_VIDEO, "video"), keep_frames=TRACK_FRAMES)   # sharpest frame + frames to track
            except VideoError as exc:
                raise HTTPException(422, f"video: {exc}") from exc
        else:
            raw = read_bounded(screenshot, MAX_SCREENSHOT, "screenshot")
            if not is_image(raw):
                raise HTTPException(415, "screenshot must be a PNG or JPEG image (checked from its bytes)")
        try:
            clean, _ = redact(raw)                      # names and chat blurred before anything else
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        try:
            det = get_detector()
        except DetectorUnavailable as exc:
            raise HTTPException(503, f"detector not available: {exc}") from exc
        facts = []
        try:
            if acct.get("tag"):
                facts = ACC.load_player(acct["tag"]).facts
            elif acct.get("typed"):
                facts = ACC.typed_player_facts(acct["typed"], ACC.FactIds())
        except ACC.SourceError as exc:
            raise HTTPException(503, f"account: {exc}") from exc
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, f"typed account: {exc}") from exc
        tracks = None
        if source and source.get("_frames"):
            frames = []
            for idx, png in source.pop("_frames"):
                try:
                    frames.append({"index": idx, "detections": det.detect(redact(png)[0])})   # each frame redacted first
                except ValueError:
                    continue
            tracks = track_frames(frames, source["frame_index"]) if frames else None
            source["frames_tracked"] = len(frames)
        inputs = RunInputs(clean, det.detect(clean), det.name, th_level, facts, tap_pts, source=source, tracks=tracks)
        run_id = bus.new_run_id()
        claim_run(ledger, run_id, prof["id"])
        threading.Thread(target=run_pipeline, args=(bus, rules, inputs, llm), kwargs={"run_id": run_id},
                         daemon=True).start()
        return {"run_id": run_id, "stream": f"/api/stream?run_id={run_id}", "source": source}

    @app.get("/api/runs/{run_id}")
    def run_summary(run_id: str, prof: dict = Depends(require_profile)):
        if not RUN_ID_RE.match(run_id) or ledger.run(run_id) is None:
            raise HTTPException(404, "unknown run")
        require_owner(ledger, run_id, prof)
        claims = [json.loads(r["body"]) for r in ledger.db.execute(
            "SELECT body FROM claims WHERE run_id=? ORDER BY seq", (run_id,))]
        latest = {}
        for r in ledger.db.execute("SELECT claim_id, body FROM verdicts WHERE run_id=? ORDER BY seq", (run_id,)):
            latest[r["claim_id"]] = json.loads(r["body"])
        plan = ledger.db.execute("SELECT body FROM ledger WHERE run_id=? AND kind='plan' ORDER BY seq DESC LIMIT 1",
                                 (run_id,)).fetchone()
        return {"run": ledger.run(run_id), "claims": claims, "verdicts": latest,
                "wording": json.loads(plan["body"])["wording"] if plan else {}, "proof_wording": PROOF_WORDING}

    @app.get("/api/facts/{fact_id}")
    def get_fact(fact_id: str, prof: dict = Depends(require_profile)):
        f = ledger.fact(fact_id)
        if f is None:
            raise HTTPException(404, "unknown fact")
        if f.get("run_id"):
            require_owner(ledger, f["run_id"], prof)
        return f


    @app.post("/api/facts/{fact_id}/correct")
    def correct(fact_id: str, req: Correction, prof: dict = Depends(require_profile)):
        require_owner(ledger, req.run_id, prof)
        try:
            return CORR.correct(bus, rules, req.run_id, fact_id, req.model_dump(exclude_none=True))
        except (CORR.CorrectionError, EventError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc


    @app.post("/api/ledger/verify")
    def verify(req: VerifyReq = VerifyReq(), prof: dict = Depends(require_profile)):
        if req.run_id:
            require_owner(ledger, req.run_id, prof)
        res = ledger.verify()
        if req.run_id:
            if ledger.run(req.run_id) is None:
                raise HTTPException(404, "unknown run")
            p = {"ok": res["ok"], "checked": res["checked"]}
            if res.get("broken_at"):
                p["broken_at"] = res["broken_at"]
            if res["ok"]:                               # a broken chain cannot take new lines; report only
                bus.emit(req.run_id, "ledger.verify", "ledger", p, record=("verify", dict(p, head=res["head"]), None))
        return res

    @app.get("/api/receipts/{receipt_hash}/verify")
    def receipt_verify(receipt_hash: str, prof: dict = Depends(require_profile)):
        row = ledger.db.execute("SELECT run_id, body FROM receipts WHERE receipt_hash=?", (receipt_hash,)).fetchone()
        if row is None:
            raise HTTPException(404, "unknown receipt")
        require_owner(ledger, row["run_id"], prof)
        return verify_receipt(ledger, json.loads(row["body"]))

    @app.get("/api/ledger/lines")
    def ledger_lines(prof: dict = Depends(require_profile)):
        return {"lines": ledger_view(ledger, prof["id"]), "proof_wording": PROOF_WORDING}

    @app.post("/api/runs/{run_id}/baseline")
    def baseline(run_id: str, prof: dict = Depends(require_profile)):   # it spends a model call: signed in only
        if not RUN_ID_RE.match(run_id) or ledger.run(run_id) is None:
            raise HTTPException(404, "unknown run")
        row = ledger.db.execute("SELECT body FROM ledger WHERE run_id=? AND kind='run' AND ref='baseline' "
                                "ORDER BY seq DESC LIMIT 1", (run_id,)).fetchone()
        if row:
            return {**json.loads(row["body"]), "cached": True}
        facts = {f["id"]: f for f in ledger.facts(run_id)}
        if not any(i.startswith("B-") for i in facts):
            raise HTTPException(409, "this run has no base facts yet")
        try:
            ans = run_baseline(facts, llm)
        except Exception as exc:                                  # no model reachable: say so, never invent an answer
            raise HTTPException(503, f"ordinary model unavailable: {exc}") from exc
        body = {**ans, "label": "ordinary AI: same facts, no templates, no checks"}
        bus.record(run_id, "run", body, "baseline")
        return {**body, "cached": False}

    @app.post("/api/runs/{run_id}/approval")
    def approval(run_id: str, req: ApprovalReq, prof: dict = Depends(require_profile)):
        if not RUN_ID_RE.match(run_id) or ledger.run(run_id) is None:
            raise HTTPException(404, "unknown run")
        require_owner(ledger, run_id, prof)
        if req.decision not in ("approved", "rejected"):
            raise HTTPException(422, "decision must be 'approved' or 'rejected'")
        if req.note is not None and len(req.note) > 500:
            raise HTTPException(422, "note is longer than 500 characters")
        run = ledger.run(run_id)
        if run.get("status") != "finished" or not run.get("receipt_hash"):
            raise HTTPException(409, "the run has not finished review yet; nothing to approve")
        if ledger.db.execute("SELECT 1 FROM ledger WHERE run_id=? AND kind='approval'", (run_id,)).fetchone():
            raise HTTPException(409, "this run already has a decision; start a new run to decide again")
        plan = ledger.db.execute("SELECT body FROM ledger WHERE run_id=? AND kind='plan' ORDER BY seq DESC LIMIT 1",
                                 (run_id,)).fetchone()
        counts = json.loads(plan["body"])["counts"] if plan else {"accepted": 0, "struck": 0, "disputed": 0}
        payload = {"decision": req.decision, "receipt_hash": run["receipt_hash"], **{k: int(counts.get(k, 0)) for k in
                   ("accepted", "struck", "disputed")}}
        if req.note:
            payload["note"] = req.note
        env = bus.emit(run_id, "human.approval", "system", payload,
                       record=("approval", dict(payload, run_id=run_id), run_id))
        return {"ok": True, "event": env}

    @app.get("/prep")
    def prep(prof: dict = Depends(require_profile)):
        owned = owners(ledger)
        mine = [r for r in ledger.runs() if visible(owned, r["run_id"], prof["id"])]
        return run_summary(mine[0]["run_id"], prof) if mine else {"run": None, "note": "no runs yet"}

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
