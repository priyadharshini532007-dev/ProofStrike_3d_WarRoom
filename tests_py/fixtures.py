"""tests_py/fixtures.py - the fixed synthetic eval base (eval/fixtures/showcase_base.json) as a fact view."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = json.loads((ROOT / "eval" / "fixtures" / "showcase_base.json").read_text())
IMAGE_HASH = BASE["image_hash"]


def base_facts(extra=None):
    facts = {f["id"]: json.loads(json.dumps(f)) for f in BASE["facts"]}
    for f in extra or []:
        facts[f["id"]] = f
    return facts


def fact_by(facts, cls, tile=None):
    for f in facts.values():
        if f.get("detection") and f["detection"]["cls"] == cls and (tile is None or tuple(f["detection"]["tile"]) == tile):
            return f
    raise KeyError(cls)
