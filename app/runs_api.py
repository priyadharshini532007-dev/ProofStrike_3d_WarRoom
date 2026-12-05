"""
app/runs_api.py - the routes about one analysis run: start it, read it, correct it, verify it, decide on it, and the
account preview that feeds it. Every route is a plain function; what they share (ledger, bus, rules, model, detector,
the sign-in check) comes from app.state, set up by app/main.py create_app().

Routes (all need a signed-in profile; a run's routes also need the profile that started it):
  POST /api/account, /api/account/typed     player facts preview (official API or cached snapshot; typed levels)
  POST /api/runs                             multipart: screenshot or video, th_level, account JSON, taps JSON -> 202
  GET  /api/runs/{id}                        summary: status, claims, verdicts, wording, receipt
  GET  /api/facts/{id}, POST .../correct     one fact; one-tap correction + re-check
  POST /api/ledger/verify                    re-verify the chain (+ ledger.verify event for an owned run)
  GET  /api/receipts/{hash}/verify           recompute one receipt
  GET  /api/ledger/lines                     the chain for the browser's own recompute (others' lines as hashes)
  POST /api/runs/{id}/baseline               the "ordinary AI" answer on the same facts (computed once, then cached)
  POST /api/runs/{id}/approval               the person's final call on a finished, reviewed plan
  GET  /prep                                 the latest run this profile may read
"""
from __future__ import annotations

import json
import threading

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel

from agents.loop import RunInputs, run_pipeline
from app import corrections as CORR
from app.events import RUN_ID_RE, EventError
from app.ownership import claim_run, ledger_view, owners, require_owner, visible
from app.security import MAX_SCREENSHOT, MAX_VIDEO, is_image, read_bounded
from core.ledger import PROOF_WORDING
from core.receipt import verify_receipt
from eval.baseline_chatbot import baseline as run_baseline
from sources import account as ACC
from vision.detect import DetectorUnavailable
from vision.redact import redact
from vision.track import track as track_frames
from vision.video import TRACK_FRAMES, VideoError, best_frame

router = APIRouter()
BAD_FORM = "account must be a JSON object and taps a JSON list of two [x, y] points"


class AccountReq(BaseModel):
    """A player tag to read from the official Clash of Clans API."""
    tag: str
    api_token: str | None = None


class Correction(BaseModel):
    """A player's correction of one detected building in a run."""
    run_id: str
    kind: str
    cls: str | None = None
    tile: list[int] | None = None
    box_px: list[float] | None = None


class VerifyReq(BaseModel):
    """Verify the whole ledger, or record a verification line for one run."""
    run_id: str | None = None


class ApprovalReq(BaseModel):
    """The player's decision on the verified attack plan, with an optional note."""
    decision: str
    note: str | None = None


def profile(request: Request) -> dict:
    """The signed-in profile (401 otherwise): app/profiles.py's check, shared through app.state."""
    return request.app.state.require_profile(request)


def owned_run(run_id: str, request: Request, prof: dict = Depends(profile)) -> str:
    """A run that exists (404) and that this profile started (403)."""
    ledger = request.app.state.ledger
    if not RUN_ID_RE.match(run_id) or ledger.run(run_id) is None:
        raise HTTPException(404, "unknown run")
    require_owner(ledger, run_id, prof)
    return run_id


# ------------------------------------------------------------------ account preview

@router.post("/api/account")
def account(req: AccountReq, prof: dict = Depends(profile)):
    """Read a player's public profile from the official API as account facts (503 when the API is unavailable)."""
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


@router.post("/api/account/typed")
def account_typed(form: dict, prof: dict = Depends(profile)):
    """Account facts typed in by the player, checked and labelled as typed (422 on a bad value)."""
    try:
        facts = ACC.typed_player_facts(form, ACC.FactIds())
    except (ACC.SourceError, ValueError, TypeError) as exc:          # typed by a person: a bad value is a 422, not a crash
        raise HTTPException(422, f"typed account: {exc}") from exc
    return {"mode": "typed", "facts": [f.model_dump(mode="json") for f in facts]}


# ------------------------------------------------------------------ starting a run

def _form(th_level: int, account_json: str, taps: str) -> tuple[dict, tuple | None]:
    """Untrusted form fields: parse and check their shape before anything uses them."""
    if not 1 <= th_level <= 17:
        raise HTTPException(422, "th_level must be between 1 and 17")
    try:
        acct = json.loads(account_json or "{}")
        tap_pts = tuple((float(p[0]), float(p[1])) for p in json.loads(taps)) if taps else None
    except (ValueError, TypeError, IndexError, KeyError) as exc:
        raise HTTPException(422, BAD_FORM) from exc
    if not isinstance(acct, dict) or (tap_pts is not None and len(tap_pts) != 2):
        raise HTTPException(422, BAD_FORM)
    return acct, tap_pts


def _image(screenshot: UploadFile | None, video: UploadFile | None) -> tuple[bytes, dict | None]:
    """The image to analyse (a video's sharpest frame, with frames kept for tracking), names and chat blurred."""
    source = None
    if video is not None:
        try:
            raw, source = best_frame(read_bounded(video, MAX_VIDEO, "video"), keep_frames=TRACK_FRAMES)
        except VideoError as exc:
            raise HTTPException(422, f"video: {exc}") from exc
    else:
        raw = read_bounded(screenshot, MAX_SCREENSHOT, "screenshot")
        if not is_image(raw):
            raise HTTPException(415, "screenshot must be a PNG or JPEG image (checked from its bytes)")
    try:
        return redact(raw)[0], source
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def _account_facts(acct: dict) -> list:
    try:
        if acct.get("tag"):
            return ACC.load_player(acct["tag"]).facts
        if acct.get("typed"):
            return ACC.typed_player_facts(acct["typed"], ACC.FactIds())
    except ACC.SourceError as exc:
        raise HTTPException(503, f"account: {exc}") from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, f"typed account: {exc}") from exc
    return []


def _tracks(det, source: dict | None) -> dict | None:
    """Detections followed across the video's sampled frames (each frame redacted first)."""
    if not source or not source.get("_frames"):
        return None
    frames = []
    for idx, png in source.pop("_frames"):
        try:
            frames.append({"index": idx, "detections": det.detect(redact(png)[0])})
        except ValueError:
            continue
    source["frames_tracked"] = len(frames)
    return track_frames(frames, source["frame_index"]) if frames else None


@router.post("/api/runs", status_code=202)
def start_run(request: Request, screenshot: UploadFile | None = File(None), video: UploadFile | None = File(None),
              th_level: int = Form(...), account: str = Form("{}"), taps: str = Form(""),
              prof: dict = Depends(profile)):
    # a plain def: FastAPI runs it on a worker thread, so detection never blocks the SSE stream
    """Start an analysis from a screenshot or a video: checked, bounded upload; the agents run in the background
    and their events stream on /api/stream (202)."""
    if (screenshot is None) == (video is None):
        raise HTTPException(422, "send exactly one of: screenshot (PNG/JPG) or video")
    acct, tap_pts = _form(th_level, account, taps)
    clean, source = _image(screenshot, video)
    st = request.app.state
    try:
        det = st.get_detector()
    except DetectorUnavailable as exc:
        raise HTTPException(503, f"detector not available: {exc}") from exc
    facts = _account_facts(acct)
    tracks = _tracks(det, source)
    inputs = RunInputs(clean, det.detect(clean), det.name, th_level, facts, tap_pts, source=source, tracks=tracks)
    run_id = st.bus.new_run_id()
    claim_run(st.ledger, run_id, prof["id"])
    threading.Thread(target=run_pipeline, args=(st.bus, st.rules, inputs, st.llm), kwargs={"run_id": run_id},
                     daemon=True).start()
    return {"run_id": run_id, "stream": f"/api/stream?run_id={run_id}", "source": source}


# ------------------------------------------------------------------ reading and checking a run

def summary(ledger, run_id: str) -> dict:
    """One run's record: status, facts, claims with their latest verdicts, receipt and timing."""
    claims = [json.loads(r["body"]) for r in ledger.db.execute("SELECT body FROM claims WHERE run_id=? ORDER BY seq", (run_id,))]
    latest = {r["claim_id"]: json.loads(r["body"])
              for r in ledger.db.execute("SELECT claim_id, body FROM verdicts WHERE run_id=? ORDER BY seq", (run_id,))}
    plan = ledger.db.execute("SELECT body FROM ledger WHERE run_id=? AND kind='plan' ORDER BY seq DESC LIMIT 1",
                             (run_id,)).fetchone()
    return {"run": ledger.run(run_id), "claims": claims, "verdicts": latest,
            "wording": json.loads(plan["body"])["wording"] if plan else {}, "proof_wording": PROOF_WORDING}


@router.get("/api/runs/{run_id}")
def run_summary(request: Request, run_id: str = Depends(owned_run)):
    """One of the profile's runs (404 unknown, 403 another profile's)."""
    return summary(request.app.state.ledger, run_id)


@router.get("/api/facts/{fact_id}")
def get_fact(fact_id: str, request: Request, prof: dict = Depends(profile)):
    """One fact with its source, confidence and status; only from the profile's own runs."""
    ledger = request.app.state.ledger
    f = ledger.fact(fact_id)
    if f is None:
        raise HTTPException(404, "unknown fact")
    if f.get("run_id"):
        require_owner(ledger, f["run_id"], prof)
    return f


@router.post("/api/facts/{fact_id}/correct")
def correct(fact_id: str, req: Correction, request: Request, prof: dict = Depends(profile)):
    """Apply a correction to a fact in the profile's own run and return the re-judged claims."""
    st = request.app.state
    require_owner(st.ledger, req.run_id, prof)
    try:
        return CORR.correct(st.bus, st.rules, req.run_id, fact_id, req.model_dump(exclude_none=True))
    except (CORR.CorrectionError, EventError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/api/ledger/verify")
def verify(request: Request, req: VerifyReq = VerifyReq(), prof: dict = Depends(profile)):
    """Verify the hash chain of the whole ledger, or of one of the profile's runs (recorded as a ledger line)."""
    st = request.app.state
    if not req.run_id:
        return st.ledger.verify()
    require_owner(st.ledger, req.run_id, prof)
    if st.ledger.run(req.run_id) is None:
        raise HTTPException(404, "unknown run")
    res = st.ledger.verify()
    p = {"ok": res["ok"], "checked": res["checked"], **({"broken_at": res["broken_at"]} if res.get("broken_at") else {})}
    if res["ok"]:                                   # a broken chain cannot take new lines; report only
        st.bus.emit(req.run_id, "ledger.verify", "ledger", p, record=("verify", dict(p, head=res["head"]), None))
    return res


@router.get("/api/receipts/{receipt_hash}/verify")
def receipt_verify(receipt_hash: str, request: Request, prof: dict = Depends(profile)):
    """Check a run receipt against the ledger: the hash it seals and whether the chain still verifies."""
    ledger = request.app.state.ledger
    row = ledger.db.execute("SELECT run_id, body FROM receipts WHERE receipt_hash=?", (receipt_hash,)).fetchone()
    if row is None:
        raise HTTPException(404, "unknown receipt")
    require_owner(ledger, row["run_id"], prof)
    return verify_receipt(ledger, json.loads(row["body"]))


@router.get("/api/ledger/lines")
def ledger_lines(request: Request, prof: dict = Depends(profile)):
    """The ledger lines this profile may read; other profiles' lines appear as hashes only."""
    return {"lines": ledger_view(request.app.state.ledger, prof["id"]), "proof_wording": PROOF_WORDING}


@router.post("/api/runs/{run_id}/baseline")
def baseline(request: Request, run_id: str = Depends(owned_run)):     # spends a model call: the run's owner only
    """Compare the verified answer with a plain model answer for one run (spends one model call; owner only)."""
    st = request.app.state
    row = st.ledger.db.execute("SELECT body FROM ledger WHERE run_id=? AND kind='run' AND ref='baseline' "
                               "ORDER BY seq DESC LIMIT 1", (run_id,)).fetchone()
    if row:
        return {**json.loads(row["body"]), "cached": True}
    facts = {f["id"]: f for f in st.ledger.facts(run_id)}
    if not any(i.startswith("B-") for i in facts):
        raise HTTPException(409, "this run has no base facts yet")
    try:
        ans = run_baseline(facts, st.llm)
    except Exception as exc:                                         # no model reachable: say so, never invent an answer
        raise HTTPException(503, f"ordinary model unavailable: {exc}") from exc
    body = {**ans, "label": "ordinary AI: same facts, no templates, no checks"}
    st.bus.record(run_id, "run", body, "baseline")
    return {**body, "cached": False}


@router.post("/api/runs/{run_id}/approval")
def approval(req: ApprovalReq, request: Request, run_id: str = Depends(owned_run)):
    """Record the player's approval or rejection of the attack plan in the ledger."""
    st = request.app.state
    if req.decision not in ("approved", "rejected"):
        raise HTTPException(422, "decision must be 'approved' or 'rejected'")
    if req.note is not None and len(req.note) > 500:
        raise HTTPException(422, "note is longer than 500 characters")
    run = st.ledger.run(run_id)
    if run.get("status") != "finished" or not run.get("receipt_hash"):
        raise HTTPException(409, "the run has not finished review yet; nothing to approve")
    if st.ledger.db.execute("SELECT 1 FROM ledger WHERE run_id=? AND kind='approval'", (run_id,)).fetchone():
        raise HTTPException(409, "this run already has a decision; start a new run to decide again")
    plan = st.ledger.db.execute("SELECT body FROM ledger WHERE run_id=? AND kind='plan' ORDER BY seq DESC LIMIT 1",
                                (run_id,)).fetchone()
    counts = json.loads(plan["body"])["counts"] if plan else {}
    payload = {"decision": req.decision, "receipt_hash": run["receipt_hash"],
               **{k: int(counts.get(k, 0)) for k in ("accepted", "struck", "disputed")},
               **({"note": req.note} if req.note else {})}
    env = st.bus.emit(run_id, "human.approval", "system", payload, record=("approval", dict(payload, run_id=run_id), run_id))
    return {"ok": True, "event": env}


@router.get("/prep")
def prep(request: Request, prof: dict = Depends(profile)):
    """The profile's latest run, ready to review."""
    ledger = request.app.state.ledger
    owned = owners(ledger)
    mine = [r for r in ledger.runs() if visible(owned, r["run_id"], prof["id"])]
    return summary(ledger, mine[0]["run_id"]) if mine else {"run": None, "note": "no runs yet"}
