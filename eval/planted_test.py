"""
eval/planted_test.py - catch rate of the code gate on 20 planted false claims (REQ-EVAL-003, REQ-TPL-004).

In:   eval/planted_claims.json (valid fact ids, wrong conclusions), eval/fixtures/showcase_base.json, Rules Pack.
Out:  eval/results/planted.json {n: 20, caught, catch_rate, per_claim[{id, result, reason}]}. "Caught" = struck.
Used by: eval/ablation.py (per variant), eval/make_slide.py.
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
from rules import load_rules  # noqa: E402


def load_base(path=ROOT / "eval" / "fixtures" / "showcase_base.json", rules=None):
    base = json.loads(Path(path).read_text())
    facts = {f["id"]: f for f in base["facts"]}
    for rid, rf in (rules or load_rules.load()).facts.items():
        facts[rid] = rf.model_dump(mode="json")
    return base, facts


def run(gate_on=True) -> dict:
    rules = load_rules.load()
    base, facts = load_base(rules=rules)
    planted = json.loads((ROOT / "eval" / "planted_claims.json").read_text())["claims"]
    gate = Gate(facts, rules, RunIds(), image_hash=base["image_hash"], now=datetime(2026, 12, 4, 12, tzinfo=timezone.utc))
    rows = []
    for i, p in enumerate(planted, 1):
        c = Claim(id=f"C-{i:03d}", agent="tactician", template=p["template"], args=p["args"], cites=p["cites"],
                  text=p["text"], path_tiles=[tuple(t) for t in p["path_tiles"]] if p["path_tiles"] else None)
        if gate_on:
            v = gate.judge(c, "supported")            # even with a "supported" vote, the code must strike it
            rows.append({"id": p["id"], "result": v.result, "reason": v.reason})
        else:
            rows.append({"id": p["id"], "result": "accepted", "reason": "no gate in this variant"})
    caught = sum(r["result"] == "struck" for r in rows)
    held = sum(r["result"] == "disputed" for r in rows)
    return {"n": len(rows), "caught": caught, "held_disputed": held, "catch_rate": caught / len(rows),
            "shown_as_true": len(rows) - caught - held, "per_claim": rows}


if __name__ == "__main__":
    r = run()
    out = ROOT / "eval" / "results" / "planted.json"
    out.write_text(json.dumps(r, indent=1), encoding="utf-8")
    print(f"planted false claims: {r['caught']}/{r['n']} struck, {r['held_disputed']} held as disputed, "
          f"{r['shown_as_true']} shown as true")
    for row in r["per_claim"]:
        if row["result"] != "struck":
            print("  NOT STRUCK:", row)
