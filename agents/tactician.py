"""
agents/tactician.py - the Battle Tactician: an LLM that may ONLY speak in typed template claims (M5: REQ-TAC-001..004).

In:   the fact view (account F-, base B-, rule R- facts), the Rules Pack, an agents/llm.LLM, optional objections to
      revise against.
Out:  list[Claim] (core/schemas.py) with ids from core/ids.RunIds; route claims carry path_tiles. Raises
      TacticianFailed after one retry with the validation error (REQ-LOOP-003).
Used by: agents/loop.py (emits tactician.claim events with ledger "claim" lines).
Prompt: agents/prompts/tactician.txt (shown to judges).
"""
from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from agents.llm import LLM, LLMUnavailable, parse_json
from core.ids import RunIds
from core.schemas import CLAIM_TEMPLATES, Claim
from core.templates import parse_args, zone_of

PROMPT = (Path(__file__).resolve().parent / "prompts" / "tactician.txt").read_text(encoding="utf-8")


class TacticianFailed(RuntimeError):
    """The Tactician gave no valid claims after its retry."""
    pass


def facts_brief(facts: dict, limit: int = 160) -> str:
    """The facts as compact lines for the model prompt, capped at `limit` lines."""
    lines = []
    for fid in sorted(facts):
        f = facts[fid]
        if fid.startswith("B-"):
            d = f["detection"]
            if f["status"] not in ("accepted", "confirmed"):
                continue
            lines.append(f"{fid}: {d['cls']} tile ({d['tile'][0]},{d['tile'][1]}) size {d['size']} "
                         f"zone {zone_of(d['tile'], d['size'])}")
        elif fid.startswith("F-"):
            lines.append(f"{fid}: {f['kind']} {f['subject']} = {json.dumps(f['value'])}")
        elif fid.startswith("R-") and f["status"] != "unknown":
            lines.append(f"{fid}: {f['subject']} {json.dumps(f['value'])} ({f['status']})")
    return "\n".join(lines[:limit])


def parse_claims(text: str, ids: RunIds, revision_of: dict | None = None) -> list[Claim]:
    """Parse the model's JSON answer into typed claims with fresh ids; raises ValueError on anything malformed."""
    data = parse_json(text)
    if not isinstance(data, dict) or not isinstance(data.get("claims"), list) or not data["claims"]:
        raise ValueError('answer must be {"claims": [ ... ]} with at least one claim')
    out = []
    for i, raw in enumerate(data["claims"]):
        if not isinstance(raw, dict):
            raise ValueError(f"claim {i} is not an object")
        t = raw.get("template")
        if t not in CLAIM_TEMPLATES:
            raise ValueError(f"claim {i}: template {t!r} is not one of {CLAIM_TEMPLATES}")
        try:
            parse_args(t, raw.get("args") or {})
            path = raw.get("path_tiles")
            c = Claim(id=ids.next("C"), agent="tactician", template=t, args=raw.get("args") or {},
                      cites=[str(x) for x in raw.get("cites") or []], text=(str(raw.get("text") or "").strip()
                            or f"{t}({', '.join(f'{k}={v}' for k, v in (raw.get('args') or {}).items())})")[:300],
                      path_tiles=[tuple(p) for p in path] if path else None,
                      revision_of=(revision_of or {}).get(i))
        except (ValidationError, TypeError) as exc:
            raise ValueError(f"claim {i} ({t}): {exc}") from exc
        out.append(c)
    return out


def propose(facts: dict, llm: LLM, ids: RunIds, objections: list[dict] | None = None,
            previous: list[Claim] | None = None) -> tuple[list[Claim], dict]:
    """Ask the model for typed claims; with objections, ask it to revise the challenged claims."""
    user = "FACTS:\n" + facts_brief(facts)
    if objections:
        prev = {c.id: c for c in previous or []}
        lines = [f"- {o['claim_id']} ({o['kind']}): {o['reason']}" for o in objections]
        user += ("\n\nYour previous plan:\n" + "\n".join(f"{c.id}: {c.template} {json.dumps(c.args)} cites {c.cites}"
                                                       for c in prev.values())
                 + "\n\nThe Critic objected with evidence:\n" + "\n".join(lines)
                 + "\nRevise the plan: fix or drop the objected claims. Keep the same JSON format.")
    meta = {"attempts": 0}
    error = None
    for attempt in range(2):                         # first try + one retry with the error message
        meta["attempts"] = attempt + 1
        msg = user if error is None else user + f"\n\nYour last answer was rejected: {error}\nAnswer again, JSON only."
        try:
            ans = llm.complete("tactician", PROMPT, msg)
        except LLMUnavailable as exc:
            raise TacticianFailed(f"no model available: {exc}") from exc
        meta.update(provider=ans.provider, model=ans.model, cached=ans.cached, fallback=ans.fallback_used)
        try:
            claims = parse_claims(ans.text, ids)
            if objections and previous:
                objected = {o["claim_id"] for o in objections}
                for c in claims:                     # link revisions to the claim of the same template they replace
                    for old in previous:
                        if old.id in objected and old.template == c.template and c.revision_of is None:
                            c.revision_of = old.id
                            break
            return claims, meta
        except (ValueError, json.JSONDecodeError) as exc:
            error = str(exc)[:400]
    raise TacticianFailed(f"answer failed validation twice: {error}")
