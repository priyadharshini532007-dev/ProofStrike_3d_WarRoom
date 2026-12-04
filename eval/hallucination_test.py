"""
eval/hallucination_test.py - Test 1: false claims per 100 shown claims, ordinary AI vs Proofstrike (REQ-EVAL-002).

In:   base fixtures (eval/fixtures/*.json; the frozen ~30-base test set once BLK-002 data exists), an LLM.
      Step 1 (--collect): run the baseline and the Proofstrike pipeline (Tactician + gate) on each base and write
      eval/labels/to_label.jsonl - one line per SHOWN statement (baseline: all; Proofstrike: accepted claims only).
      Step 2: two teammates label each line true/false separately into eval/labels/<name>.jsonl.
      Step 3 (--score): eval/results/hallucination.json with N, false per 100 for A (baseline) and B (Proofstrike),
      bootstrap 90% intervals, over-strictness (true claims Proofstrike struck), and label agreement.
"""
import argparse
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
LABELS = ROOT / "eval" / "labels"
RESULTS = ROOT / "eval" / "results"


def collect(llm, bases):
    from agents import tactician as T
    from core.gate import Gate
    from core.ids import RunIds
    from eval.baseline_chatbot import baseline
    from eval.planted_test import load_base
    from rules import load_rules
    rules = load_rules.load()
    rows = []
    for path in bases:
        base, facts = load_base(path, rules)
        b = baseline(facts, llm)
        for i, s in enumerate(b["statements"]):
            rows.append({"base": path.stem, "system": "A_baseline", "item": f"{path.stem}/A/{i}", "text": s})
        ids = RunIds()
        try:
            claims, _ = T.propose(facts, llm, ids)
        except T.TacticianFailed:
            claims = []
        gate = Gate(facts, rules, ids, image_hash=base["image_hash"], now=datetime(2026, 12, 4, 12, tzinfo=timezone.utc),
                    require_vote=False)
        for c in claims:
            v = gate.judge(c, None)
            rows.append({"base": path.stem, "system": "B_proofstrike", "item": f"{path.stem}/B/{c.id}",
                         "text": c.text, "template": v.template_expr, "result": v.result, "shown": v.result == "accepted"})
    LABELS.mkdir(parents=True, exist_ok=True)
    (LABELS / "to_label.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return rows


def bootstrap(values, n=2000, seed=44):
    if not values:
        return None, None
    rng = random.Random(seed)
    stats = sorted(100 * sum(rng.choice(values) for _ in values) / len(values) for _ in range(n))
    return stats[int(0.05 * n)], stats[int(0.95 * n)]


def score(label_files):
    items = {json.loads(l)["item"]: json.loads(l) for l in (LABELS / "to_label.jsonl").read_text().splitlines()}
    labels = [{json.loads(l)["item"]: json.loads(l)["false"] for l in Path(f).read_text().splitlines()} for f in label_files]
    common = set(items) & set.intersection(*(set(x) for x in labels))
    agree = sum(len({lab[i] for lab in labels}) == 1 for i in common) / len(common) if common else None
    first = labels[0]
    out = {"labellers": len(labels), "label_agreement": agree}
    for sys_name in ("A_baseline", "B_proofstrike"):
        shown = [i for i in common if items[i]["system"] == sys_name and items[i].get("shown", True)]
        vals = [1 if first[i] else 0 for i in shown]
        lo, hi = bootstrap(vals)
        out[sys_name] = {"N_shown": len(vals), "false_per_100": 100 * sum(vals) / len(vals) if vals else None,
                         "ci90": [lo, hi]}
    struck_true = [i for i in common if items[i]["system"] == "B_proofstrike" and items[i].get("result") == "struck"
                   and not first[i]]
    out["over_strictness_true_claims_struck"] = len(struck_true)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "hallucination.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--collect", action="store_true")
    ap.add_argument("--score", nargs="+")
    a = ap.parse_args()
    if a.collect:
        from agents.llm import LLM
        bases = sorted((ROOT / "data" / "test_locked" / "bases").glob("*.json")) or sorted((ROOT / "eval" / "fixtures").glob("*.json"))
        print(len(collect(LLM(), bases)), "statements written to eval/labels/to_label.jsonl")
    if a.score:
        print(json.dumps(score(a.score), indent=1))
