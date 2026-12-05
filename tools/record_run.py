"""
tools/record_run.py - records a real pipeline run for REPLAY in the war room (REQ-EVT-007).

In:   --base eval/fixtures/showcase_base.json (default). Until the detector exists (BLK-002) the boxes are made
      from that fixture's layout and the run is labelled SYNTHETIC DETECTIONS; every other step is the real
      pipeline with the configured models (Groq/Gemini, or the local Ollama fallback).
Out:  fixtures/replay/<run_id>.json = {label, recorded_at, run_id, detector, models, events[], ledger[]}.
      Checks before writing: every event validates against the contract, seq is gap-free, every ledger_hash
      is a line in the exported ledger, and the exported ledger chain verifies.
The web app shows it as "REPLAY of run <id>, recorded <time>".
"""
import argparse
import json
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.llm import LLM  # noqa: E402
from agents.loop import RunInputs, run_pipeline  # noqa: E402
from app.events import EventBus, validation_errors  # noqa: E402
from core.ledger import Ledger, verify_chain  # noqa: E402
from rules import load_rules  # noqa: E402
from vision.grid import GridFit  # noqa: E402

FIT = GridFit(origin=(800.0, 120.0), u=(16.0, 12.0), v=(-16.0, 12.0), score=1, method="two_tap")



def _require(ok: bool, message: str) -> None:
    """A recording that breaks the event contract or the ledger is never written (checked even under python -O)."""
    if not ok:
        raise RuntimeError(message)

def synthetic_boxes(base):
    dets = []
    for f in base["facts"]:
        d = f["detection"]
        x, y, n = *d["tile"], d["size"]
        top, right = FIT.tile_to_px(x, y), FIT.tile_to_px(x + n, y)
        left, bottom = FIT.tile_to_px(x, y + n), FIT.tile_to_px(x + n, y + n)
        dets.append({"cls": d["cls"], "conf": 0.93, "box_px": (left[0], top[1] - 20, right[0], bottom[1])})
    if len(dets) > 8:
        dets[3]["conf"], dets[7]["conf"] = 0.62, 0.31      # one "confirm" and one hidden, like a real screenshot
    return dets


def record(base_path: Path, out_dir: Path) -> Path:
    base = json.loads(base_path.read_text())
    tmp = Path(tempfile.mkdtemp())
    ledger = Ledger(tmp / "store")
    bus = EventBus(ledger)
    detector = "SYNTHETIC-DETECTIONS(detector BLK-002)"
    out = run_pipeline(bus, load_rules.load(), RunInputs(base_path.read_bytes(), synthetic_boxes(base), detector,
                                                         base.get("th_level", 13), [], mode="replay",
                                                         taps=(FIT.tile_to_px(0, 0), FIT.tile_to_px(44, 0))), LLM())
    events = ledger.events(out.run_id)
    lines = list(ledger.read_lines())
    hashes = {l["hash"] for l in lines}
    errs = [e["seq"] for e in events if validation_errors(bus.validator, e)]
    _require(not errs, f"events failing the contract: {errs}")
    _require([e["seq"] for e in events] == list(range(1, len(events) + 1)), "seq has gaps")
    _require(all(e["ledger_hash"] in hashes for e in events if e["ledger_hash"]), "event points at a missing ledger line")
    _require(verify_chain(ledger.jsonl)["ok"], "the ledger chain does not verify")
    now = datetime.now(UTC)
    doc = {"label": f"REPLAY of run {out.run_id}, recorded {now:%Y-%m-%d %H:%M} UTC", "recorded_at": now.isoformat(),
           "run_id": out.run_id, "detector": detector, "base": str(base_path.relative_to(ROOT)),
           "status": out.status, "tactician": out.tactician, "receipt_hash": out.receipt_hash,
           "events": events, "ledger": lines}
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{out.run_id}.json"
    path.write_text(json.dumps(doc, indent=1, default=str), encoding="utf-8")
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=str(ROOT / "eval" / "fixtures" / "showcase_base.json"))
    a = ap.parse_args()
    p = record(Path(a.base), ROOT / "fixtures" / "replay")
    d = json.loads(p.read_text())
    from collections import Counter
    print(p, d["status"], len(d["events"]), "events", len(d["ledger"]), "ledger lines")
    print(dict(Counter(e["type"] for e in d["events"])))
    print("tactician:", d["tactician"])
