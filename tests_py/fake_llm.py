"""tests_py/fake_llm.py - a scripted stand-in for agents/llm.LLM in unit tests (never used by the app)."""
import json
import re

from agents.llm import LLMAnswer, LLMUnavailable, NotIndependent

LINE = re.compile(r"(B-\d+): (\w+) tile \((\d+),(\d+)\) size (\d+) zone (\w+)")


class FakeLLM:
    def __init__(self, tactician=None, vote="supported", verifier_provider="gemini", wording=None, fail_roles=()):
        self.tactician = tactician or plan_from_facts
        self.vote, self.verifier_provider, self.wording, self.fail_roles = vote, verifier_provider, wording, fail_roles
        self.calls = []

    def complete(self, role, system, user, *, json_mode=True, images=None, independent_of=None):
        self.calls.append(role)
        if role in self.fail_roles:
            raise LLMUnavailable("scripted failure")
        if role == "tactician":
            return LLMAnswer(self.tactician(user, len([c for c in self.calls if c == "tactician"])), "groq", "fake", False, False, "k")
        if role == "verifier":
            if independent_of == self.verifier_provider:
                raise NotIndependent("same provider")
            return LLMAnswer(json.dumps({"vote": self.vote}), self.verifier_provider, "fake-v", False, False, "k")
        if role == "reviewer_wording":
            return LLMAnswer(json.dumps({"wording": self.wording or "Here is the decision."}), "groq", "fake", False, False, "k")
        if role == "baseline":
            return LLMAnswer(json.dumps({"statements": ["There are 3 air defenses in the bottom."]}), "groq", "fake", False, False, "k")
        raise LLMUnavailable(role)


def parse_brief(user):
    return [dict(id=m[0], cls=m[1], tile=(int(m[2]), int(m[3])), size=int(m[4]), zone=m[5]) for m in LINE.findall(user)]


def plan_from_facts(user, attempt):
    b = parse_brief(user)
    ads = [x["id"] for x in b if x["cls"] == "air_defense"]
    claims = [
        {"template": "count", "args": {"cls": "air_defense", "zone": "all", "n": len(ads)}, "cites": ads,
         "text": "take out the air defenses first"},
        {"template": "count", "args": {"cls": "air_defense", "zone": "all", "n": len(ads) + 2}, "cites": ads,
         "text": "planted wrong count"},
        {"template": "opinion", "args": {"note": "air attack feels good"}, "cites": [], "text": "I like air"},
    ]
    if "Critic objected" in user:
        claims = [claims[0], claims[2]]          # revision drops the wrong claim
    return json.dumps({"claims": claims})
