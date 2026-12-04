"""tests_py/test_edges2.py - engine bridge failures, pipeline stages when the engine fails or is missing, strategy,
verifier, reviewer and tactician edge cases."""
import json

import pytest

from agents import loop as LOOP
from agents import reviewer as RV
from agents import strategy as ST
from agents import tactician as T
from agents import verifier as VF
from agents.llm import LLMAnswer, LLMUnavailable
from app.events import EventBus
from core.ids import RunIds
from core.schemas import Claim, Verdict
from rules import load_rules
from sim import engine as E
from tests_py.fake_llm import FakeLLM
from tests_py.test_loop import inputs

R = load_rules.load()


# ------------------------------------------------------------------ engine bridge

def _script(tmp_path, body):
    p = tmp_path / "fake.mjs"
    p.write_text(body)
    return p


def test_engine_reports_missing_bundle_and_node(tmp_path, monkeypatch):
    monkeypatch.setattr(E, "BUNDLE", tmp_path / "missing.mjs")
    with pytest.raises(E.EngineError, match="engine.mjs missing"):
        E._node()
    monkeypatch.setattr(E, "BUNDLE", _script(tmp_path, ""))
    monkeypatch.setattr(E.shutil, "which", lambda name: None)
    with pytest.raises(E.EngineError, match="Node.js is not installed"):
        E._node()


def test_engine_oneshot_mode_and_garbage_answers(tmp_path, monkeypatch):
    monkeypatch.setenv("PROOFSTRIKE_ENGINE_ONESHOT", "1")
    assert E.call("catalog")["grid"] == 50
    with pytest.raises(E.EngineError, match="unknown op"):
        E.call("nope")
    monkeypatch.setattr(E, "BUNDLE", _script(tmp_path, "process.stdout.write('garbage')"))
    with pytest.raises(E.EngineError, match="gave no answer"):
        E.call("catalog")
    monkeypatch.setattr(E, "BUNDLE", _script(tmp_path, "setTimeout(() => {}, 5000)"))
    with pytest.raises(E.EngineError, match="took longer"):
        E.call("catalog", timeout=0.5)


def test_persistent_engine_exit_and_hang(tmp_path, monkeypatch):
    monkeypatch.delenv("PROOFSTRIKE_ENGINE_ONESHOT", raising=False)
    E._stop()
    monkeypatch.setattr(E, "BUNDLE", _script(tmp_path, "process.exit(0)"))
    with pytest.raises(E.EngineError, match="exited|stopped"):
        E.call("catalog")
    E._stop()
    monkeypatch.setattr(E, "BUNDLE", _script(tmp_path, "process.stdin.on('data', () => {}); setTimeout(() => {}, 10000)"))
    with pytest.raises(E.EngineError, match="took longer"):
        E.call("catalog", timeout=0.5)
    assert E._proc is None
    E._stop()


# ------------------------------------------------------------------ pipeline stages around the engine

def _run(ledger):
    out = LOOP.run_pipeline(EventBus(ledger), R, inputs(), FakeLLM())
    return out, {e["payload"]["stage"]: e["payload"] for e in ledger.events(out.run_id) if e["type"] == "pipeline.stage"
                 and e["payload"]["status"] != "running"}


def test_pipeline_without_engine(ledger, monkeypatch):
    monkeypatch.setattr(LOOP.ENGINE, "available", lambda: False)
    out, st = _run(ledger)
    assert out.status == "finished"
    assert st[2]["status"] == "skipped" and st[5]["status"] == "skipped" and st[8]["status"] == "skipped"
    assert st[9]["status"] == "skipped" and st[10]["status"] == "skipped"


def test_pipeline_engine_errors(ledger, monkeypatch):
    monkeypatch.setattr(LOOP.ENGINE, "available", lambda: True)

    def boom(op, **kw):
        raise E.EngineError(f"{op} failed")
    monkeypatch.setattr(LOOP.ENGINE, "call", boom)
    monkeypatch.setattr(ST.E, "call", boom)
    out, st = _run(ledger)
    assert st[2]["status"] == "failed" and "game engine error" in st[2]["detail"]


def test_pipeline_engine_fails_late(ledger, monkeypatch):
    real = E.call
    monkeypatch.setattr(LOOP.ENGINE, "available", lambda: True)

    def late(op, **kw):
        if op in ("candidate_features", "simulate"):
            raise E.EngineError(f"{op} failed")
        return real(op, **kw)
    monkeypatch.setattr(LOOP.ENGINE, "call", late)
    monkeypatch.setattr(ST.E, "call", late)
    out, st = _run(ledger)
    assert st[5]["status"] == "failed"


def test_pipeline_first_pick_rejected(ledger, monkeypatch):
    calls = {"n": 0}
    real = ST.verify

    def first_rejected(pick, limits):
        calls["n"] += 1
        return {"result": "rejected", "reason": "too big", "checks": {}} if calls["n"] == 1 else real(pick, limits)
    monkeypatch.setattr(ST, "verify", first_rejected)
    out, st = _run(ledger)
    assert calls["n"] >= 2

    monkeypatch.setattr(ST, "verify", lambda pick, limits: {"result": "rejected", "reason": "never", "checks": {}})
    out, st = _run(ledger)
    assert st[8]["status"] == "skipped"


def test_pipeline_reports_broken_ledger(ledger, monkeypatch):
    monkeypatch.setattr(type(ledger), "verify", lambda self: {"ok": False, "checked": 3, "broken_at": 2, "reason": "x", "head": "0"*64})
    out, _ = _run(ledger)
    assert any(e["type"] == "ledger.verify" and e["payload"].get("broken_at") == 2 for e in ledger.events(out.run_id))


# ------------------------------------------------------------------ strategy

def test_strategy_debate_verify_and_facts():
    c = lambda side, cover, pct: {"style": "air", "side": side, "side_cover": cover, "predicted_pct": pct,
                                  "housing": 10, "spell_space": 1, "steps": [1]}
    pick, msgs = ST.debate([c("north", 500, 60), c("south", 100, 50)])
    assert pick["side"] == "south" and [m["kind"] for m in msgs] == ["proposal", "challenge", "revision"]
    v = ST.verify({"housing": 99, "spell_space": 9, "steps": []}, {"housing": 10, "spellSpace": 1})
    assert v["result"] == "rejected" and v["reason"].count(";") == 2
    r = ST.base_from_facts([{"id": "B-001", "detection": json.dumps({"cls": "cannon", "tile": [10, 10], "conf": 0.9})},
                            {"id": "B-002", "status": "unknown", "detection": {"cls": "cannon"}}], 13)
    assert len(r["mapped"]) == 1


# ------------------------------------------------------------------ verifier, reviewer, tactician

class Scripted:
    def __init__(self, text=None, fail=False):
        self.text, self.fail = text, fail

    def complete(self, role, system, user, **kw):
        if self.fail:
            raise LLMUnavailable("down")
        return LLMAnswer(self.text, "gemini", "m", False, False, "k")


def _claim():
    return Claim(id="C-001", agent="tactician", template="count", args={"cls": "cannon", "zone": "all", "n": 1}, cites=[], text="x")


def test_verifier_odd_answers():
    assert VF.vote(_claim(), {}, Scripted("not json"), "groq")[0] == "cant_tell"
    assert VF.vote(_claim(), {}, Scripted('{"vote": "maybe"}'), "groq")[0] == "cant_tell"


def _verdict(result="accepted"):
    return Verdict(id="V-001", claim="C-001", result=result, reason="r", template_expr="e", recomputed="e",
                   code_check="agree", checked_facts=[])


def test_reviewer_wording_falls_back():
    v = _verdict()
    assert RV.safe_wording(v, None).startswith("Checked and accepted")
    assert RV.word(v, Scripted(fail=True)).startswith("Checked and accepted")
    assert RV.word(v, Scripted("not json")).startswith("Checked and accepted")


def test_tactician_rejects_bad_answers_and_no_model():
    with pytest.raises(ValueError):
        T.parse_claims('{"claims": []}', RunIds())
    with pytest.raises(ValueError):
        T.parse_claims('{"claims": [1]}', RunIds())
    with pytest.raises(T.TacticianFailed):
        T.propose({}, Scripted(fail=True), RunIds())


def test_air_candidates_without_air_units_are_not_offered(monkeypatch):
    """Regression (live run R-20261204-0012): an empty base at hall level 1 gave an 'air' army of Rangers only."""
    cand = lambda style, troops: {"style": style, "side": "north", "side_cover": 0, "mean_cover": 0, "defences": 0,
                                   "housing": 20, "spell_space": 0, "army": {"troops": troops}, "steps": [{"text": "x"}]}
    feats = {"candidates": [cand("air", {"ranger": 20}), cand("air", {"glider": 2, "ranger": 4}), cand("ground", {"brute": 20})],
             "limits": {"housing": 20, "spellSpace": 0}}
    monkeypatch.setattr(ST.E, "call", lambda *a, **k: feats)
    out, _ = ST.generate({}, 1, type("Est", (), {"predict": lambda self, c: 50.0})())
    assert sorted((c["style"], tuple(c["army"]["troops"])) for c in out) == [("air", ("glider", "ranger")), ("ground", ("brute",))]
