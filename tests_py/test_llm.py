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


def _llm(tmp_path, replies, waits, **kw):
    def h(req: httpx.Request):
        r = replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    return L.LLM(httpx.MockTransport(h), cache_dir=tmp_path, allow_fallback=False, sleep=waits.append, **kw)


def _ok(content='{"a":1}'):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                     "usage": {"prompt_tokens": 7, "completion_tokens": 3}})


def test_rate_limits_and_dropped_connections_are_retried_with_backoff(tmp_path):
    waits = []
    llm = _llm(tmp_path, [httpx.Response(429, headers={"retry-after": "99"}), httpx.ReadError("cut"), _ok()], waits)
    assert llm.complete("tactician", "s", "u").text == '{"a":1}'
    assert waits == [L.MAX_WAIT_S, 1.0]
    assert llm.complete("tactician", "s", "u").cached
    s = llm.stats()
    assert (s["calls"], s["retries"], s["cache_hits"], s["prompt_tokens"], s["completion_tokens"]) == (1, 2, 1, 7, 3)


@pytest.mark.parametrize("replies", [
    [httpx.Response(503)] * 3, [httpx.ReadError("cut")] * 3, [httpx.ReadTimeout("slow")], [httpx.Response(401)],
    [httpx.Response(200, json={"choices": []})], [httpx.Response(200, text="<html>")], [_ok("")], [_ok("not json")],
])
def test_failures_and_bad_replies_are_refused_and_never_cached(tmp_path, replies):
    left = list(replies)
    llm = _llm(tmp_path, left, [])
    with pytest.raises(L.LLMUnavailable):
        llm.complete("tactician", "s", "u")
    assert not left and not list(tmp_path.glob("*.json")) and llm.stats()["failures"] == 1


def test_a_damaged_cache_entry_is_a_miss_and_settings_come_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MAX_RETRIES", "0")
    monkeypatch.setenv("LLM_TIMEOUT_S", "5")
    llm = _llm(tmp_path, [_ok(), _ok()], [])
    assert llm.max_retries == 0 and llm.http.timeout.read == 5
    key = llm.complete("tactician", "s", "u").key
    (tmp_path / f"{key}.json").write_text("{broken", encoding="utf-8")
    assert not llm.complete("tactician", "s", "u").cached
