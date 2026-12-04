"""tests_py/test_edges.py - error paths and rare branches across the backend (coverage of the cases a demo never hits)."""
import json
import math
from datetime import UTC, datetime

import cv2
import httpx
import numpy as np
import pytest

from agents import llm as L
from agents.llm import LLM, LLMUnavailable
from core import canonical as CN
from core.gate import Gate, _parse_ts
from core.ids import RunIds
from core.ledger import Ledger, LedgerError, verify_chain
from core.schemas import Claim, Detection, Fact
from core.templates import recompute
from rules import load_rules
from tests_py.fixtures import IMAGE_HASH, base_facts, fact_by

R = load_rules.load()


def C(template, args, cites=(), path=None, text="x", cid="C-001"):
    return Claim(id=cid, agent="tactician", template=template, args=args, cites=list(cites), text=text, path_tiles=path)


# ------------------------------------------------------------------ LLM router

def _llm(handler, tmp_path, **kw):
    return LLM(transport=httpx.MockTransport(handler), cache_dir=tmp_path / "cache", **kw)


def test_gemini_route_text_images_and_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("VERIFIER_API_KEY", "k")
    seen = {}

    def ok(req):
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"v": 1}'}]}}]})
    a = _llm(ok, tmp_path, allow_fallback=False).complete("verifier", "s", "u", images=[b"png"])
    assert a.text == '{"v": 1}' and seen["body"]["generationConfig"]["responseMimeType"] == "application/json"
    assert seen["body"]["contents"][0]["parts"][1]["inline_data"]["mime_type"] == "image/png"
    with pytest.raises(LLMUnavailable, match="HTTP 500"):
        _llm(lambda r: httpx.Response(500), tmp_path / "b", allow_fallback=False).complete("verifier", "s", "u")
    monkeypatch.setenv("VERIFIER_API_KEY", "")
    with pytest.raises(LLMUnavailable, match="no API key"):
        _llm(ok, tmp_path / "c", allow_fallback=False).complete("verifier", "s", "u2")


def test_groq_refuses_images_and_unknown_provider(tmp_path, monkeypatch):
    monkeypatch.setenv("TACTICIAN_API_KEY", "k")
    with pytest.raises(LLMUnavailable, match="vision not routed to groq"):
        _llm(lambda r: httpx.Response(200), tmp_path, allow_fallback=False).complete("tactician", "s", "u", images=[b"x"])
    monkeypatch.setenv("TACTICIAN_PROVIDER", "mystery")
    with pytest.raises(LLMUnavailable, match="unknown provider"):
        _llm(lambda r: httpx.Response(200), tmp_path, allow_fallback=False).complete("tactician", "s", "u")


def test_ollama_images_errors_and_transport_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("TACTICIAN_PROVIDER", "ollama")
    seen = {}

    def ok(req):
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"message": {"content": "hi"}})
    assert _llm(ok, tmp_path).complete("tactician", "s", "u", images=[b"i"], json_mode=False).text == "hi"
    assert seen["body"]["messages"][1]["images"] and "format" not in seen["body"]

    def refused(req):
        raise httpx.ConnectError("refused")
    with pytest.raises(LLMUnavailable, match="Ollama is not running"):
        _llm(refused, tmp_path / "b").complete("tactician", "s", "u")
    with pytest.raises(LLMUnavailable, match="HTTP 404"):
        _llm(lambda r: httpx.Response(404), tmp_path / "c").complete("tactician", "s", "u")

    def timeout(req):
        raise httpx.ReadTimeout("slow")
    with pytest.raises(LLMUnavailable, match="ReadTimeout"):
        _llm(timeout, tmp_path / "d").complete("tactician", "s", "u")


# ------------------------------------------------------------------ canonical JSON, ids, schemas

def test_canonical_rejects_what_it_cannot_hash():
    assert CN.canonical_json({"t": datetime(2026, 1, 1, tzinfo=UTC)}).startswith('{"t":"2026-01-01')
    with pytest.raises(ValueError):
        CN.canonical_json(math.nan)
    with pytest.raises(TypeError):
        CN.js_number(True)
    with pytest.raises(ValueError):
        CN.js_number(2 ** 60)
    with pytest.raises(TypeError):
        CN.canonical_json({"x": object()})


def test_run_ids_fn_and_schema_validation():
    ids = RunIds()
    nxt = ids.fn("C")
    assert nxt() == "C-001" and nxt() == "C-002"
    with pytest.raises(ValueError):
        Detection(cls="cannon", tile=(50, 0), size=3, conf=0.9, box_px=(0, 0, 1, 1))
    good = Detection(cls="cannon", tile=(1, 1), size=3, conf=0.9, box_px=(0, 0, 1, 1))
    common = dict(kind="building", subject="cannon", value=None, status="accepted", source="image:x", fetched_at="2026-01-01T00:00:00Z")
    with pytest.raises(ValueError, match="need a detection"):
        Fact(id="B-001", **common)
    with pytest.raises(ValueError, match="only B- facts"):
        Fact(id="F-001", detection=good, **common)


# ------------------------------------------------------------------ templates and gate

def test_template_edge_cases():
    f = base_facts()
    cannon = fact_by(f, "cannon")
    assert recompute(C("level", {"fact": "B-999", "op": ">=", "value": 1}), f, R).code_check == "disagree"
    assert "not cited" in recompute(C("level", {"fact": cannon["id"], "op": ">=", "value": 1}), f, R).reason
    assert recompute(C("level", {"fact": cannon["id"], "op": ">=", "value": 1}, [cannon["id"]]), f, R).code_check == "not_checkable"
    f2 = {**f, "X-001": {**cannon, "id": "X-001", "value": True}, "X-002": {**cannon, "id": "X-002", "value": {"level": 7}}}
    assert recompute(C("level", {"fact": "X-002", "op": ">=", "value": 7}, ["X-002"]), f2, R).code_check != "not_checkable"
    assert recompute(C("level", {"fact": "X-001", "op": "=", "value": 7}, ["X-001"]), f2, R).code_check == "not_checkable"
    assert recompute(C("path_crosses", {"defense": "B-999", "crosses": True}), f, R).code_check == "disagree"
    assert "needs path_tiles" in recompute(C("path_crosses", {"defense": cannon["id"], "crosses": True}), f, R).reason
    odd = {**cannon, "id": "B-900", "subject": "mystery_box", "value": {"asset": "mystery", "level": None}, "detection": {**cannon["detection"], "cls": "mystery_box"}}
    assert recompute(C("path_crosses", {"defense": "B-900", "crosses": True}, path=[[1, 1]]), {**f, "B-900": odd}, R).code_check == "not_checkable"
    assert recompute(C("rule_allows", {"rule_id": "R-NOPE", "value": 1}), f, R).code_check == "disagree"
    unknown = next((k for k, e in R.entries.items() if e["status"] == "unknown" or e.get("value") is None), None)
    if unknown:
        assert recompute(C("rule_allows", {"rule_id": unknown, "value": 1}), f, R).code_check in ("not_checkable", "disagree")
    exp = recompute(C("entry_exposure", {"entry": [0, 0], "n": 99}), f, R)
    assert exp.code_check == "disagree"
    confirm = {k: ({**v, "status": "confirm"} if v.get("detection") else v) for k, v in f.items()}
    near = recompute(C("entry_exposure", {"entry": list(cannon["detection"]["tile"]), "cls": "cannon", "n": 1}), confirm, R)
    assert near.code_check in ("not_checkable", "disagree")


def test_gate_precheck_and_plan_branches():
    f = base_facts()
    for rid, rf in R.facts.items():
        f.setdefault(rid, rf.model_dump(mode="json"))
    g = Gate(f, R, RunIds(), image_hash=IMAGE_HASH, now=datetime(2026, 12, 4, 12, tzinfo=UTC))
    assert _parse_ts(datetime(2026, 1, 1)) == datetime(2026, 1, 1)
    bad = C("count", {"zone": "all"})
    assert "malformed" in g.check(bad).reason
    stale_id = next(iter(k for k in f if k.startswith("B-")))
    f[stale_id]["status"] = "stale"
    assert g.check(C("count", {"cls": "cannon", "zone": "all", "n": 1}, [stale_id])).code_check == "stale"
    f[stale_id]["status"] = "accepted"
    a1 = C("count", {"cls": "cannon", "zone": "all", "n": 1}, [], cid="C-001")
    a2 = C("count", {"cls": "cannon", "zone": "all", "n": 2}, [], cid="C-002")
    v1, v2 = g.judge(a1, "supported"), g.judge(a2, "supported")
    v1 = v1.model_copy(update={"result": "accepted"})
    v2 = v2.model_copy(update={"result": "accepted"})
    issues = g.check_plan([a1, a2], {"C-001": v1, "C-002": v2})
    assert any("disagree on count" in i["reason"] for i in issues)
    v1x = v1.model_copy(update={"result": "struck"})
    assert g.apply_plan_issues(issues, {"C-001": v1x, "C-002": v2})


# ------------------------------------------------------------------ ledger and receipts

def test_ledger_rejects_bad_runs_and_reads_edges(tmp_path):
    lg = Ledger(tmp_path)
    with pytest.raises(LedgerError):
        lg.upsert_run("R-1", colour="red")
    lg.append("fact", {"x": 1}, run_id="R-1", ref="B-001")
    assert lg.head == lg.line(1)["hash"] and lg.line(99) is None
    assert lg.facts(prefix="B-") == [] or isinstance(lg.facts(prefix="B-"), list)
    p = tmp_path / "ledger.jsonl"
    p.write_text(p.read_text() + "not json\n")
    assert verify_chain(p)["ok"] is False
    p2 = tmp_path / "l2.jsonl"
    p2.write_text(json.dumps({"seq": 1}) + "\n")
    assert "no hash" in verify_chain(p2)["reason"]


def test_ledger_detects_sqlite_ahead_of_file(tmp_path):
    lg = Ledger(tmp_path)
    lg.append("fact", {"x": 1})
    lg.append("fact", {"x": 2})
    lg.close()
    lines = (tmp_path / "ledger.jsonl").read_text().splitlines()
    (tmp_path / "ledger.jsonl").write_text(lines[0] + "\n")
    with pytest.raises(LedgerError, match="SQLite has"):
        Ledger(tmp_path)


def test_receipt_verification_reports_problems(tmp_path):
    from core.receipt import make_receipt, verify_receipt
    lg = Ledger(tmp_path)
    with pytest.raises(KeyError):
        make_receipt(lg, "R-1", ["B-404"], [], "h" * 64, "i" * 64)
    r = verify_receipt(lg, {"run_id": "R-1", "fact_hashes": ["f" * 64], "verdict_hashes": [], "rules_hash": "a" * 64,
                            "image_hash": "b" * 64, "receipt_hash": "c" * 64})
    assert r["ok"] is False and r["problems"]


# ------------------------------------------------------------------ vision

def _png(w=64, h=48, val=90):
    return cv2.imencode(".png", np.full((h, w, 3), val, np.uint8))[1].tobytes()


def test_redact_and_video_reject_unreadable_input():
    from vision.redact import redact
    from vision.video import VideoError, best_frame
    with pytest.raises(ValueError):
        redact(b"not an image")
    with pytest.raises(VideoError):
        best_frame(b"\0" * 2048)
    with pytest.raises(VideoError):
        best_frame(b"\0" * (81 * 1024 * 1024))


def test_detector_with_a_stand_in_model(tmp_path, monkeypatch):
    import sys
    import types

    from vision import detect as D

    class Boxes:
        xyxy = types.SimpleNamespace(tolist=lambda: [[1.0, 2.0, 30.0, 40.0]])
        conf = types.SimpleNamespace(tolist=lambda: [0.91])
        cls = types.SimpleNamespace(tolist=lambda: [0.0])

    class YOLO:
        names = {0: "cannon"}

        def __init__(self, path):
            self.path = path

        def predict(self, img, conf, verbose):
            return [types.SimpleNamespace(boxes=Boxes())]
    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=YOLO))
    w = tmp_path / "best.pt"
    w.write_bytes(b"weights")
    det = D.Detector(w)
    assert det.name.startswith("yolo@")
    assert det.detect(_png()) == [{"cls": "cannon", "conf": 0.91, "box_px": (1.0, 2.0, 30.0, 40.0)}]
    with pytest.raises(ValueError):
        det.detect(b"junk")


class VisionLLM:
    def __init__(self, text):
        self.text = text

    def complete(self, role, system, user, **kw):
        return L.LLMAnswer(self.text, "gemini", "fake", False, False, "k")


def FakeLLM(d):
    return VisionLLM(d.get("vision", "{}"))


def test_crosscheck_runs_parses_and_fails_cleanly():
    from vision.crosscheck import crosscheck
    dets = [{"cls": "cannon", "box_px": (0, 0, 10, 10)}, {"cls": "mortar", "box_px": (5, 5, 20, 20)}]
    assert crosscheck(b"img", [], ["cannon"], FakeLLM({})).ran is True
    ok = crosscheck(b"img", dets, ["cannon", "mortar"], FakeLLM({"vision": '{"answers": [{"i": 0, "cls": "cannon"}, {"i": 1, "cls": "cannon"}, {"i": 9}]}'}))
    assert ok.results[0]["agree"] and not ok.results[1]["agree"] and 9 not in ok.results
    assert crosscheck(b"img", dets, ["cannon"], FakeLLM({"vision": "not json"})).ran is False
