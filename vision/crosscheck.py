"""
vision/crosscheck.py - a vision-language model's second opinion on each placed detection (REQ-SCOUT-006).

In:   the redacted screenshot bytes, the Scout's detections with box_px and class, an agents/llm.LLM.
Out:  crosscheck(...) -> CrossCheck(ran, model, results {index: {"vlm_cls", "agree"}}, error). A disagreement moves that
      detection to status "confirm" (the one-tap confirm queue) - the VLM can never upgrade a detection.
Used by: agents/scout.py.

When no vision model is reachable (no VISION key and no vision-capable local model), ran=False and the reason is
recorded; the Scout then keeps the detector's own statuses and says the cross-check did not run.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from agents.llm import LLM, LLMUnavailable, parse_json

SYSTEM = (Path(__file__).resolve().parent.parent / "agents" / "prompts" / "vision.txt").read_text(encoding="utf-8")


@dataclass
class CrossCheck:
    """The optional vision-model cross-check: whether it ran, which model, and its answer per detection."""
    ran: bool
    model: str | None = None
    results: dict[int, dict] = field(default_factory=dict)
    error: str | None = None


def crosscheck(image_bytes: bytes, dets: list[dict], classes: list[str], llm: LLM) -> CrossCheck:
    """Ask a vision model what each box shows; disagreement can only downgrade a detection to confirm."""
    if not dets:
        return CrossCheck(ran=True, model=None)
    lines = [f"{i}: box {tuple(int(v) for v in d['box_px'])}" for i, d in enumerate(dets)]
    user = f"Classes: {', '.join(classes)}\nBoxes (x0, y0, x1, y1 pixels):\n" + "\n".join(lines)
    try:
        ans = llm.complete("vision", SYSTEM, user, images=[image_bytes])
        data = parse_json(ans.text)
    except (LLMUnavailable, ValueError, KeyError) as exc:
        return CrossCheck(ran=False, error=f"cross-check did not run: {exc}")
    out = {}
    for a in data.get("answers", []):
        i = a.get("i")
        if isinstance(i, int) and 0 <= i < len(dets):
            out[i] = {"vlm_cls": str(a.get("cls")), "agree": str(a.get("cls")) == dets[i]["cls"]}
    return CrossCheck(ran=True, model=f"{ans.provider}:{ans.model}", results=out)
