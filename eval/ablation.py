"""
eval/ablation.py - V0..V4: what each part of Proofstrike adds (REQ-EVAL-004).

Variants (guide 6.6):
  V0 single agent          baseline chatbot, no templates, no gate
  V1 two agents            Tactician + Critic objections, free acceptance (no code gate on the result)
  V2 two agents + templates  claims must parse into templates and pass the code gate (no verifier)
  V3 full MVP              code gate + whole-plan check + second verifier required
  V4 full minus verifier   as V3 but require_vote=False
Out:  eval/results/ablation.json: for each variant, planted false claims caught out of 20 (measured now, no LLM
      needed) and false claims per 100 shown (filled from eval/results/hallucination.json labels when present).
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.gate import Gate  # noqa: E402
from core.ids import RunIds  # noqa: E402
from core.schemas import Claim  # noqa: E402
from eval.planted_test import load_base  # noqa: E402
from rules import load_rules  # noqa: E402

VARIANTS = {"V0": "single agent (baseline)", "V1": "2 agents, no gate", "V2": "2 agents + templates + code gate",
            "V3": "full MVP (gate + plan check + 2nd verifier)", "V4": "full MVP minus 2nd verifier"}


def planted_for(variant):
    rules = load_rules.load()
    base, facts = load_base(rules=rules)
    planted = json.loads((ROOT / "eval" / "planted_claims.json").read_text())["claims"]
    caught = held = 0
    for i, p in enumerate(planted, 1):
        c = Claim(id=f"C-{i:03d}", agent="tactician", template=p["template"], args=p["args"], cites=p["cites"],
                  text=p["text"], path_tiles=[tuple(t) for t in p["path_tiles"]] if p["path_tiles"] else None)
        if variant in ("V0", "V1"):
            continue                                  # no code gate: a planted claim with valid ids is shown
        g = Gate(facts, rules, RunIds(), image_hash=base["image_hash"],
                 now=datetime(2026, 12, 4, 12, tzinfo=timezone.utc), require_vote=(variant == "V3"))
        v = g.judge(c, "supported" if variant == "V3" else None)
        caught += v.result == "struck"
        held += v.result == "disputed"
    return {"n": len(planted), "caught": caught, "held": held}


def main():
    hall = ROOT / "eval" / "results" / "hallucination.json"
    hall = json.loads(hall.read_text()) if hall.exists() else None
    out = {}
    for v, name in VARIANTS.items():
        out[v] = {"name": name, "planted": planted_for(v),
                  "false_per_100": (hall or {}).get("A_baseline" if v == "V0" else "B_proofstrike", {}).get("false_per_100")
                  if v in ("V0", "V3") else None}
    (ROOT / "eval" / "results" / "ablation.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for v, r in out.items():
        print(f"{v} {r['name']:<45} planted caught {r['planted']['caught']}/{r['planted']['n']}")


if __name__ == "__main__":
    main()
