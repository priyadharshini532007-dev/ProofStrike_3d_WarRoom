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
"""
from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import httpx

from core.canonical import hash_record, sha256_hex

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
    pass


class NotIndependent(RuntimeError):
    pass


@dataclass
class LLMAnswer:
    text: str
    provider: str
    model: str
    cached: bool
    fallback_used: bool
    key: str


@dataclass
class Route:
    provider: str
    model: str
    api_key: str


def route_for(role: str) -> Route:
    prefix, provider, model = DEFAULTS[role]
    return Route(provider=os.environ.get(f"{prefix}_PROVIDER") or provider,
                 model=os.environ.get(f"{prefix}_MODEL") or model,
                 api_key=os.environ.get(f"{prefix}_API_KEY", ""))


def ollama_route() -> Route:
    return Route("ollama", os.environ.get("OLLAMA_MODEL", "qwen2.5:3b"), "")


class LLM:
    def __init__(self, transport: Optional[httpx.BaseTransport] = None, cache_dir: Path = CACHE_DIR,
                 allow_fallback: bool = True, timeout: float = 120.0):
        self.http = httpx.Client(transport=transport, timeout=timeout)
        self.cache_dir = cache_dir
        self.allow_fallback = allow_fallback
        self.last_provider: dict[str, str] = {}

    # ------------------------------------------------------------ public

    def complete(self, role: str, system: str, user: str, *, json_mode: bool = True,
                 images: Optional[list[bytes]] = None, independent_of: Optional[str] = None) -> LLMAnswer:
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
                self.last_provider[role] = r.provider
                return LLMAnswer(cached, r.provider, r.model, True, i > 0, key)
            try:
                text = self._call(r, system, user, json_mode, images)
            except LLMUnavailable as exc:
                errors.append(f"{r.provider}: {exc}")
                continue
            self._cache_put(key, r, text)
            self.last_provider[role] = r.provider
            return LLMAnswer(text, r.provider, r.model, False, i > 0, key)
        if independent_of and any("not independent" in e for e in errors):
            raise NotIndependent("; ".join(errors))
        raise LLMUnavailable("; ".join(errors) or "no route")

    # ------------------------------------------------------------ cache

    def _cache_get(self, key: str) -> Optional[str]:
        p = self.cache_dir / f"{key}.json"
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))["text"]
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
        raise LLMUnavailable(f"unknown provider {r.provider}")

    def _groq(self, r, system, user, json_mode, images):
        if not r.api_key:
            raise LLMUnavailable("no API key")
        if images:
            raise LLMUnavailable("vision not routed to groq")
        body = {"model": r.model, "temperature": 0, "messages": [{"role": "system", "content": system},
                                                                  {"role": "user", "content": user}]}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        resp = self.http.post("https://api.groq.com/openai/v1/chat/completions", json=body,
                              headers={"Authorization": f"Bearer {r.api_key}"})
        if resp.status_code != 200:
            raise LLMUnavailable(f"HTTP {resp.status_code}")
        return resp.json()["choices"][0]["message"]["content"]

    def _gemini(self, r, system, user, json_mode, images):
        if not r.api_key:
            raise LLMUnavailable("no API key")
        parts = [{"text": user}] + [{"inline_data": {"mime_type": "image/png",
                                                     "data": base64.b64encode(b).decode()}} for b in images or []]
        body = {"system_instruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": parts}],
                "generationConfig": {"temperature": 0}}
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"
        resp = self.http.post(f"https://generativelanguage.googleapis.com/v1beta/models/{r.model}:generateContent",
                              json=body, headers={"x-goog-api-key": r.api_key})
        if resp.status_code != 200:
            raise LLMUnavailable(f"HTTP {resp.status_code}")
        return resp.json()["candidates"][0]["content"]["parts"][0]["text"]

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
            resp = self.http.post(f"{url}/api/chat", json=body)
        except httpx.ConnectError as exc:
            raise LLMUnavailable("Ollama is not running") from exc
        if resp.status_code != 200:
            raise LLMUnavailable(f"HTTP {resp.status_code}")
        return resp.json()["message"]["content"]


def parse_json(text: str) -> dict:
    """Models sometimes wrap JSON in ``` fences; strip them, then parse strictly."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    return json.loads(t)
