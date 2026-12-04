"""
eval/baseline_chatbot.py - the "ordinary AI" we compare against (REQ-EVAL-001).

In:   the same fact list the Tactician sees (same model route "baseline" = Tactician's model), no templates, no gates.
Out:  baseline(facts, llm) -> {"statements": [...], "provider", "model"}; stored in the run's ledger as kind "run"
      when called from a run, and written to eval/results/baseline_<base>.json by hallucination_test.py.
Used by: eval/hallucination_test.py, eval/ablation.py (V0).
"""
from pathlib import Path

from agents.llm import LLM, parse_json
from agents.tactician import facts_brief

PROMPT = (Path(__file__).resolve().parent.parent / "agents" / "prompts" / "baseline.txt").read_text(encoding="utf-8")


def baseline(facts: dict, llm: LLM) -> dict:
    ans = llm.complete("baseline", PROMPT, "What is known:\n" + facts_brief(facts))
    try:
        st = [str(s) for s in parse_json(ans.text).get("statements", [])]
    except (ValueError, AttributeError):
        st = [ans.text.strip()]
    return {"statements": st, "provider": ans.provider, "model": ans.model}
