"""
app/corrections.py - one-tap corrections of base facts and the re-check they trigger (REQ-SCOUT-004/010, REQ-REV-007).

In:   run_id, fact id, a correction {kind: confirm | change_class | move | add_missing, cls?, tile?, box_px?}.
Out:  a new version of the fact (status accepted, source "player-corrected:<kind>") written to the ledger as kind
      "correction", a scout.correction event, a line in data/corrections/<image_hash>.jsonl (kept for retraining),
      then every claim of the run citing that fact is re-judged; changed results emit gate.verdict and are logged as
      claim flips. Returns {"fact": ..., "rejudged": [...], "flips": [...]}.
Used by: app/main.py POST /api/facts/{fact_id}/correct.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from agents.reviewer import _verdict_payload
from agents.scout import asset_of
from core.gate import Gate
from core.ids import RunIds
from core.schemas import Claim, Detection, Fact

ROOT = Path(__file__).resolve().parent.parent
CORR_DIR = ROOT / "data" / "corrections"
KINDS = ("confirm", "change_class", "move", "add_missing")


class CorrectionError(ValueError):
    """A correction the run cannot accept (unknown kind, fact or value); reported to the caller, never applied."""
    pass


def _run_image(ledger, run_id):
    row = ledger.db.execute("SELECT body FROM ledger WHERE run_id=? AND kind='image' ORDER BY seq DESC LIMIT 1",
                            (run_id,)).fetchone()
    if row is None:
        raise CorrectionError("this run has no ARCHER (Scout) result to correct")
    return json.loads(row["body"])


def correct(bus, rules, run_id: str, fact_id: str, body: dict, corr_dir: Path | None = None) -> dict:
    """Record a player's correction of one detected building in the ledger and re-judge the claims that depend on it."""
    corr_dir = corr_dir or CORR_DIR
    ledger = bus.ledger
    kind = body.get("kind")
    if kind not in KINDS:
        raise CorrectionError(f"kind must be one of {KINDS}")
    image = _run_image(ledger, run_id)
    ids = RunIds(ledger)
    now = datetime.now(UTC)
    if kind == "add_missing":
        cls = body.get("cls")
        if not cls or "tile" not in body:
            raise CorrectionError("add_missing needs cls and tile")
        n, _, _ = rules.footprint_of(asset_of(cls))
        fact_id = ids.next("B")
        det = Detection(cls=cls, tile=tuple(body["tile"]), size=int(n or 3), conf=1.0,
                        box_px=tuple(body["box_px"]) if body.get("box_px") else None)
        old = None
    else:
        old = ledger.fact(fact_id)
        if old is None or not fact_id.startswith("B-"):
            raise CorrectionError(f"{fact_id} is not a base fact")
        if old["run_id"] != run_id:
            raise CorrectionError(f"{fact_id} belongs to another run")
        d = dict(old["detection"])
        if kind == "change_class":
            if not body.get("cls"):
                raise CorrectionError("change_class needs cls")
            d["cls"] = body["cls"]
            n, _, _ = rules.footprint_of(asset_of(d["cls"]))
            d["size"] = int(n or d["size"])
        if kind == "move":
            if "tile" not in body:
                raise CorrectionError("move needs tile")
            d["tile"] = body["tile"]
            if body.get("box_px"):
                d["box_px"] = body["box_px"]
        det = Detection(cls=d["cls"], tile=tuple(d["tile"]), size=d["size"], conf=d["conf"],
                        box_px=tuple(d["box_px"]) if d.get("box_px") else None)
    fact = Fact(id=fact_id, kind="base.building", subject=det.cls,
                value={"asset": asset_of(det.cls), "level": None, "corrected_from": old["detection"] if old else None},
                source=f"player-corrected:{kind}@image:{image['image_hash'][:12]}", fetched_at=now, status="accepted",
                detection=det)
    bus.emit(run_id, "scout.correction", "scout", {"fact_id": fact_id, "new_cls": det.cls, "new_status": "accepted"},
             record=("correction", fact, fact_id))
    corr_dir.mkdir(parents=True, exist_ok=True)
    with (corr_dir / f"{image['image_hash'][:16]}.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"run_id": run_id, "fact_id": fact_id, "kind": kind, "before": old and old["detection"],
                             "after": det.model_dump(mode="json"), "at": now.isoformat()}) + "\n")
    rejudged, flips = rejudge(bus, rules, run_id, image, {fact_id})
    return {"fact": fact.model_dump(mode="json"), "rejudged": rejudged, "flips": flips}


def rejudge(bus, rules, run_id, image, changed: set) -> tuple[list, list]:
    """Re-run the claim gate after facts changed; returns every re-judged claim's verdict and the verdicts that flipped
    (each flip is also written to the ledger)."""
    ledger = bus.ledger
    ids = RunIds(ledger)
    fact_ids = set(image["fact_ids"]) | changed
    fact_ids |= {r["id"] for r in ledger.db.execute("SELECT id FROM facts WHERE run_id=? AND id LIKE 'F-%'", (run_id,))}
    facts = {i: ledger.fact(i) for i in fact_ids if ledger.fact(i)}
    facts.update({i: ledger.fact(i) for i in rules.facts if ledger.fact(i)})
    flips = []
    gate = Gate(facts, rules, ids, image_hash=image["image_hash"],
                on_flip=lambda f: (flips.append(f), bus.record(run_id, "claim_flip", f, f["claim"])))
    for r in ledger.db.execute("SELECT claim_id, result FROM verdicts WHERE run_id=? ORDER BY seq", (run_id,)):
        gate.history[r["claim_id"]] = r["result"]
    votes = {}
    for r in ledger.db.execute("SELECT body FROM ledger WHERE run_id=? AND kind='vote' ORDER BY seq", (run_id,)):
        b = json.loads(r["body"])
        votes[b["claim"]] = (b["vote"], b["provider"])
    out = []
    for r in ledger.db.execute("SELECT body FROM claims WHERE run_id=? ORDER BY seq", (run_id,)).fetchall():
        c = Claim.model_validate(json.loads(r["body"]))
        uses = set(c.cites) | {c.args.get("fact"), c.args.get("defense")}
        if c.template in ("count", "entry_exposure"):
            uses |= changed                         # counts/exposure depend on every building, not just the cited ones
        if not (uses & changed):
            continue
        vote, provider = votes.get(c.id, (None, None))
        v = gate.judge(c, vote, provider, cause="player correction")
        bus.emit(run_id, "gate.verdict", "reviewer", _verdict_payload(v, facts), record=("verdict", v, v.id))
        out.append({"claim": c.id, "result": v.result, "reason": v.reason})
    return out, flips
