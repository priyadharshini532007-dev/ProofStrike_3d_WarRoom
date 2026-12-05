"""
agents/verifier.py - the second, independent verifier (M7: REQ-REV-002).

In:   one claim, the values of the facts it cites (facts only - never the Tactician's reasoning), an LLM, and the
      provider the Tactician used.
Out:  (vote, provider, model) with vote supported | not_supported | cant_tell, or (None, None, reason) when no
      independent model is available. The vote alone never accepts anything (core/gate.py agreement matrix).
Used by: agents/reviewer.py.
"""
from __future__ import annotations

import json
from pathlib import Path

from agents.llm import LLM, LLMUnavailable, NotIndependent, parse_json
from core.schemas import Claim

PROMPT = (Path(__file__).resolve().parent / "prompts" / "verifier.txt").read_text(encoding="utf-8")
VOTES = ("supported", "not_supported", "cant_tell")


def vote(claim: Claim, facts: dict, llm: LLM, tactician_provider: str | None) -> tuple[str | None, str | None, str]:
    """The independent vote on a claim from a second model: agree, disagree or None, with its provider and reason."""
    cited = {i: {k: facts[i].get(k) for k in ("kind", "subject", "value", "status", "detection")}
             for i in claim.cites if i in facts}
    user = ("FACTS:\n" + json.dumps(cited, sort_keys=True) + "\n\nCLAIM:\n" +
            json.dumps({"template": claim.template, "args": claim.args, "path_tiles": claim.path_tiles,
                        "cites": claim.cites}, sort_keys=True))
    try:
        ans = llm.complete("verifier", PROMPT, user, independent_of=tactician_provider)
    except (NotIndependent, LLMUnavailable) as exc:
        return None, None, f"second verifier unavailable: {exc}"
    try:
        v = parse_json(ans.text).get("vote")
    except (ValueError, AttributeError):
        v = None
    if v not in VOTES:
        v = "cant_tell"
    return v, ans.provider, ans.model
