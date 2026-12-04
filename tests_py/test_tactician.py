"""tests_py/test_tactician.py - REQ-TAC-001/003: typed claims only; free text rejected; retry once then fail."""
import json

import pytest

from agents import tactician as T
from core.ids import RunIds
from tests_py.fake_llm import FakeLLM
from tests_py.fixtures import base_facts


def test_free_text_rejected():
    with pytest.raises(ValueError):
        T.parse_claims('{"claims": [{"template": "target_order", "args": {}, "cites": [], "text": "go"}]}', RunIds())
    with pytest.raises(ValueError):
        T.parse_claims("Attack from the left with dragons!", RunIds())
    with pytest.raises(ValueError):
        T.parse_claims('{"claims": [{"template": "count", "args": {"cls": "x"}, "cites": []}]}', RunIds())


def test_retry_once_then_fail():
    attempts = []
    bad = FakeLLM(tactician=lambda u, n: attempts.append(u) or "not json")
    with pytest.raises(T.TacticianFailed):
        T.propose(base_facts(), bad, RunIds())
    assert len(attempts) == 2 and "rejected" in attempts[1]
    ok_second = FakeLLM(tactician=lambda u, n: "nope" if n == 1 else json.dumps(
        {"claims": [{"template": "opinion", "args": {"note": "x"}, "cites": [], "text": "x"}]}))
    claims, meta = T.propose(base_facts(), ok_second, RunIds())
    assert meta["attempts"] == 2 and claims[0].template == "opinion"


def test_prompt_file_loaded():
    assert "seven templates" in T.PROMPT
    from agents import reviewer, verifier
    assert verifier.PROMPT and reviewer.PROMPT


def test_missing_text_falls_back_to_the_typed_claim():
    c = T.parse_claims('{"claims": [{"template": "count", "args": {"cls": "cannon", "zone": "all", "n": 2}, "cites": []}]}',
                       RunIds())[0]
    assert c.text == "count(cls=cannon, zone=all, n=2)"
