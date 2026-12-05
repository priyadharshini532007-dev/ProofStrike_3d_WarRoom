"""
agents/llm.py - model routing + answer cache for every AI call (REQ-LLM-001, guide D9 / W21).

In:   role ("tactician" | "verifier" | "vision" | "reviewer_wording" | "baseline"), system + user text (+ optional
      image bytes for vision), settings from .env (see .env.example).
Out:  LLMAnswer(text, provider, model, cached, fallback_used, key). Raises LLMUnavailable when no model can answer,
      NotIndependent when the verifier would end up on the same provider as the Tactician.
Used by: agents/tactician.py, agents/verifier.py, agents/reviewer.py, vision/crosscheck.py, eval/baseline_chatbot.py.

Routing: Groq for agents, Gemini for the verifier and the vision cross-check, Ollama (local) as the offline fallback.
Every answer is cached in store/llm_cache/<sha256>.json keyed by (provider, model, system, user, image hashes,
json_mode, temperature 0), so the demo can be warmed and replayed without the network.
All calls are plain HTTPS/HTTP with httpx (no SDKs); temperature is 0.

Reliability: a rate limit or a temporary server error (429, 502, 503, 504) or a dropped connection is retried with
backoff (Retry-After honoured, capped), a timeout is not retried; a reply of the wrong shape, or not JSON when JSON
was asked for, is refused and never cached; stats() counts calls, cache hits, retries, failures, latency and the
tokens the provider reports. Money is not computed: the repository holds no price table.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from core.canonical import hash_record, sha256_hex

log = logging.getLogger(__name__)
RETRY_STATUS = (429, 502, 503, 504)
MAX_WAIT_S = 8.0

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "store" / "llm_cache"

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:          # .env is optional; real environment variables still work
    pass

DEFAULTS = {
    "tactician": ("TACTICIAN", "groq", "llama-3.3-70b-versatile"),
    "baseline": ("TACTICIAN", "groq", "llama-3.3-70b-versatile"),     # same model as the Tactician (fair baseline)
    "reviewer_wording": ("TACTICIAN", "groq", "llama-3.3-70b-versatile"),
    "verifier": ("VERIFIER", "gemini", "gemini-2.5-flash"),
    "vision": ("VISION", "gemini", "gemini-2.5-flash"),
}


class LLMUnavailable(RuntimeError):
    """No language model could answer (no key, provider down or every route failed)."""
    pass


class NotIndependent(RuntimeError):
    """The verifier would run on the same provider as the Tactician, so its vote would not be independent."""
    pass


@dataclass
class LLMAnswer:
    """A model's answer with the provider and model that produced it."""
    text: str
    provider: str
    model: str
    cached: bool
    fallback_used: bool
    key: str


@dataclass
class Route:
    """Which provider, model and key a role uses."""
    provider: str
    model: str
    api_key: str


def route_for(role: str) -> Route:
    """The route for a role, from environment variables with built-in defaults."""
    prefix, provider, model = DEFAULTS[role]
    return Route(provider=os.environ.get(f"{prefix}_PROVIDER") or provider,
                 model=os.environ.get(f"{prefix}_MODEL") or model,
                 api_key=os.environ.get(f"{prefix}_API_KEY", ""))


def ollama_route() -> Route:
    """The local Ollama route (no key; model from OLLAMA_MODEL)."""
    return Route("ollama", os.environ.get("OLLAMA_MODEL", "qwen2.5:3b"), "")


class LLM:
    """The one client for every language-model call: routing per role, fallback to a local model, retries with
    backoff, reply validation, a response cache and usage counts."""
    def __init__(self, transport: httpx.BaseTransport | None = None, cache_dir: Path = CACHE_DIR,
                 allow_fallback: bool = True, timeout: float | None = None, max_retries: int | None = None,
                 sleep=time.sleep):
        timeout = float(os.environ.get("LLM_TIMEOUT_S") or 120.0) if timeout is None else timeout
        self.max_retries = int(os.environ.get("LLM_MAX_RETRIES") or 2) if max_retries is None else max_retries
        self.sleep = sleep
        self._lock = threading.Lock()
        self._stats = {"calls": 0, "cache_hits": 0, "retries": 0, "failures": 0, "latency_ms": 0,
                       "prompt_tokens": 0, "completion_tokens": 0}
        self.http = httpx.Client(transport=transport, timeout=timeout)
        self.cache_dir = cache_dir
        self.allow_fallback = allow_fallback
        self.last_provider: dict[str, str] = {}

    # ------------------------------------------------------------ public

    def stats(self) -> dict:
        """Call and token counts so far, per provider."""
        with self._lock:
            return dict(self._stats)

    def _count(self, **add: int) -> None:
        with self._lock:
            for k, v in add.items():
                self._stats[k] += int(v)

    def complete(self, role: str, system: str, user: str, *, json_mode: bool = True,
                 images: list[bytes] | None = None, independent_of: str | None = None) -> LLMAnswer:
        """One completion for a role: the role's own route first, then the local fallback; raises LLMUnavailable."""
        primary = route_for(role)
        routes = [primary]
        if self.allow_fallback and primary.provider != "ollama":
            routes.append(ollama_route())
        errors = []
        for i, r in enumerate(routes):
            if independent_of and r.provider == independent_of:
                errors.append(f"{r.provider}: same provider as the Tactician, not independent")
                continue
            key = hash_record({"provider": r.provider, "model": r.model, "system": system, "user": user,
                               "images": [sha256_hex(b) for b in images or []], "json": json_mode, "t": 0})
            cached = self._cache_get(key)
            if cached is not None:
                self._count(cache_hits=1)
                self.last_provider[role] = r.provider
                return LLMAnswer(cached, r.provider, r.model, True, i > 0, key)
            started = time.perf_counter()
            try:
                text = self._call(r, system, user, json_mode, images)
                self._check(text, json_mode)
            except LLMUnavailable as exc:
                self._count(failures=1)
                log.warning("model call failed: role=%s provider=%s: %s", role, r.provider, exc)
                errors.append(f"{r.provider}: {exc}")
                continue
            self._count(calls=1, latency_ms=round((time.perf_counter() - started) * 1000))
            self._cache_put(key, r, text)
            self.last_provider[role] = r.provider
            return LLMAnswer(text, r.provider, r.model, False, i > 0, key)
        if independent_of and any("not independent" in e for e in errors):
            raise NotIndependent("; ".join(errors))
        raise LLMUnavailable("; ".join(errors) or "no route")

    # ------------------------------------------------------------ cache

    def _cache_get(self, key: str) -> str | None:
        p = self.cache_dir / f"{key}.json"
        if not p.exists():
            return None
        try:
            return str(json.loads(p.read_text(encoding="utf-8"))["text"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.warning("ignoring a damaged cache entry %s: %s", p.name, exc.__class__.__name__)
            return None

    def _cache_put(self, key: str, r: Route, text: str) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        (self.cache_dir / f"{key}.json").write_text(
            json.dumps({"provider": r.provider, "model": r.model, "text": text}), encoding="utf-8")

    # ------------------------------------------------------------ providers

    def _call(self, r: Route, system: str, user: str, json_mode: bool, images) -> str:
        try:
            if r.provider == "groq":
                return self._groq(r, system, user, json_mode, images)
            if r.provider == "gemini":
                return self._gemini(r, system, user, json_mode, images)
            if r.provider == "ollama":
                return self._ollama(r, system, user, json_mode, images)
        except httpx.HTTPError as exc:
            raise LLMUnavailable(f"{exc.__class__.__name__}") from exc
        except (ValueError, KeyError, IndexError, TypeError) as exc:     # a reply that is not the documented shape
            raise LLMUnavailable("malformed response") from exc
        raise LLMUnavailable(f"unknown provider {r.provider}")

    @staticmethod
    def _check(text, json_mode: bool) -> None:
        if not isinstance(text, str) or not text.strip():
            raise LLMUnavailable("empty response")
        if json_mode:
            try:
                parse_json(text)
            except ValueError as exc:
                raise LLMUnavailable("response is not the JSON that was asked for") from exc

    def _post(self, url: str, **kw) -> httpx.Response:
        for attempt in range(self.max_retries + 1):
            last = attempt == self.max_retries
            try:
                resp = self.http.post(url, **kw)
            except (httpx.TimeoutException, httpx.ConnectError):
                raise
            except httpx.TransportError:
                if last:
                    raise
                wait = 0.5 * 2 ** attempt
            else:
                if resp.status_code not in RETRY_STATUS or last:
                    return resp
                try:
                    wait = float(resp.headers.get("retry-after", ""))
                except ValueError:
                    wait = 0.5 * 2 ** attempt
            self._count(retries=1)
            self.sleep(min(max(wait, 0.0), MAX_WAIT_S))
        raise LLMUnavailable("no attempt was made")               # only reachable with a negative retry count

    def _tokens(self, prompt, completion) -> None:
        self._count(prompt_tokens=prompt or 0, completion_tokens=completion or 0)

    def _groq(self, r, system, user, json_mode, images):
        if not r.api_key:
            raise LLMUnavailable("no API key")
        if images:
            raise LLMUnavailable("vision not routed to groq")
        body = {"model": r.model, "temperature": 0, "messages": [{"role": "system", "content": system},
                                                                  {"role": "user", "content": user}]}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        resp = self._post("https://api.groq.com/openai/v1/chat/completions", json=body,
                              headers={"Authorization": f"Bearer {r.api_key}"})
        if resp.status_code != 200:
            raise LLMUnavailable(f"HTTP {resp.status_code}")
        data = resp.json()
        use = data.get("usage") or {}
        self._tokens(use.get("prompt_tokens"), use.get("completion_tokens"))
        return data["choices"][0]["message"]["content"]

    def _gemini(self, r, system, user, json_mode, images):
        if not r.api_key:
            raise LLMUnavailable("no API key")
        parts = [{"text": user}] + [{"inline_data": {"mime_type": "image/png",
                                                     "data": base64.b64encode(b).decode()}} for b in images or []]
        body = {"system_instruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": parts}],
                "generationConfig": {"temperature": 0}}
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"
        resp = self._post(f"https://generativelanguage.googleapis.com/v1beta/models/{r.model}:generateContent",
                              json=body, headers={"x-goog-api-key": r.api_key})
        if resp.status_code != 200:
            raise LLMUnavailable(f"HTTP {resp.status_code}")
        data = resp.json()
        use = data.get("usageMetadata") or {}
        self._tokens(use.get("promptTokenCount"), use.get("candidatesTokenCount"))
        return data["candidates"][0]["content"]["parts"][0]["text"]

    def _ollama(self, r, system, user, json_mode, images):
        url = os.environ.get("OLLAMA_URL", "http://localhost:11434")
        msg = {"role": "user", "content": user}
        if images:
            msg["images"] = [base64.b64encode(b).decode() for b in images]
        body = {"model": r.model, "stream": False, "options": {"temperature": 0, "seed": 44},
                "messages": [{"role": "system", "content": system}, msg]}
        if json_mode:
            body["format"] = "json"
        try:
            resp = self._post(f"{url}/api/chat", json=body)
        except httpx.ConnectError as exc:
            raise LLMUnavailable("Ollama is not running") from exc
        if resp.status_code != 200:
            raise LLMUnavailable(f"HTTP {resp.status_code}")
        data = resp.json()
        self._tokens(data.get("prompt_eval_count"), data.get("eval_count"))
        return data["message"]["content"]


def parse_json(text: str) -> dict:
    """Models sometimes wrap JSON in ``` fences; strip them, then parse strictly."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    return json.loads(t)
