"""tests_py/test_llm.py - REQ-LLM-001: routing, cache by input hash, Ollama fallback, verifier independence."""
import json

import httpx
import pytest

from agents import llm as L


@pytest.fixture(autouse=True)
def env(monkeypatch):
    for k in ("TACTICIAN", "VERIFIER", "VISION"):
        for s in ("_PROVIDER", "_MODEL", "_API_KEY"):
            monkeypatch.delenv(k + s, raising=False)
    monkeypatch.setenv("TACTICIAN_API_KEY", "gk")


def handler(calls, groq_ok=True):
    def h(req: httpx.Request):
        calls.append(req.url.host)
        if req.url.host == "api.groq.com":
            if not groq_ok:
                return httpx.Response(503)
            return httpx.Response(200, json={"choices": [{"message": {"content": '{"from":"groq"}'}}]})
        if req.url.port == 11434:
            return httpx.Response(200, json={"message": {"content": '{"from":"ollama"}'}})
        return httpx.Response(500)
    return h


def test_cache_and_fallback(tmp_path):
    calls = []
    llm = L.LLM(httpx.MockTransport(handler(calls)), cache_dir=tmp_path)
    a = llm.complete("tactician", "sys", "user")
    b = llm.complete("tactician", "sys", "user")
    assert a.provider == "groq" and not a.cached and b.cached and b.text == a.text
    assert calls == ["api.groq.com"]                                     # second answer came from the cache
    calls.clear()
    llm2 = L.LLM(httpx.MockTransport(handler(calls, groq_ok=False)), cache_dir=tmp_path / "2")
    c = llm2.complete("tactician", "sys", "other")
    assert c.provider == "ollama" and c.fallback_used and json.loads(c.text) == {"from": "ollama"}


def test_no_fallback_raises(tmp_path):
    llm = L.LLM(httpx.MockTransport(handler([], groq_ok=False)), cache_dir=tmp_path, allow_fallback=False)
    with pytest.raises(L.LLMUnavailable):
        llm.complete("tactician", "s", "u")


def test_verifier_must_be_independent(tmp_path):
    # verifier has no Gemini key -> would fall back to ollama; if the tactician ran on ollama that is not independent
    llm = L.LLM(httpx.MockTransport(handler([])), cache_dir=tmp_path)
    with pytest.raises(L.NotIndependent):
        llm.complete("verifier", "s", "u", independent_of="ollama")
    ok = llm.complete("verifier", "s", "u", independent_of="groq")      # ollama differs from groq: allowed
    assert ok.provider == "ollama"


def test_parse_json():
    assert L.parse_json('```json\n{"a": 1}\n```') == {"a": 1}
