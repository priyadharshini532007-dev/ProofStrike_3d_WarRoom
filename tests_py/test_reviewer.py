"""tests_py/test_reviewer.py - REQ-REV-006: wording can never flip a decision."""
from agents.reviewer import safe_wording, word
from core.schemas import Verdict
from tests_py.fake_llm import FakeLLM

V = Verdict(id="V-001", claim="C-001", template_expr="count(a, all) = 3", recomputed="count(a, all) = 1",
            code_check="disagree", result="struck", reason="1 found, not 3", checked_facts=[])


def test_wording_cannot_flip():
    assert safe_wording(V, "Great news, this claim is verified and accepted!").startswith("Struck")
    assert word(V, FakeLLM(wording="Good news: this was confirmed.")).startswith("Struck")
    assert word(V, FakeLLM(wording="This one was wrong: only 1 was found.")) == "This one was wrong: only 1 was found."
    assert V.result == "struck"
