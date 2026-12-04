"""tests_py/test_verifier.py - REQ-REV-002: provider differs from the Tactician's, or no vote at all."""
from agents.verifier import vote
from core.schemas import Claim
from tests_py.fake_llm import FakeLLM
from tests_py.fixtures import base_facts

C = Claim(id="C-001", agent="tactician", template="count", args={"cls": "cannon", "zone": "all", "n": 6},
          cites=["B-001"], text="x")


def test_provider_differs():
    v, provider, model = vote(C, base_facts(), FakeLLM(verifier_provider="gemini"), "groq")
    assert v == "supported" and provider == "gemini" != "groq"
    v, provider, why = vote(C, base_facts(), FakeLLM(verifier_provider="groq"), "groq")
    assert v is None and "unavailable" in why
