"""
tools/event_coverage.py - every one of the 18 contract event types is emitted by backend code (REQ-EVT-006).

Reads the type enum from contracts/events.schema.json, then searches agents/, core/, app/ for an emit of each
type string. Also checks that app/events.py is the only module that publishes to subscribers.
Exit 0 when 18/18 are covered.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def coverage():
    types = json.loads((ROOT / "contracts" / "events.schema.json").read_text())["properties"]["type"]["enum"]
    src = {p: p.read_text(encoding="utf-8") for d in ("agents", "core", "app") for p in (ROOT / d).rglob("*.py")}
    found = {}
    for t in types:
        found[t] = sorted(str(p.relative_to(ROOT)) for p, s in src.items() if f'"{t}"' in s)
    publishers = sorted(str(p.relative_to(ROOT)) for p, s in src.items() if re.search(r"\._publish\(|put_nowait", s))
    return types, found, publishers


if __name__ == "__main__":
    types, found, pubs = coverage()
    missing = [t for t in types if not found[t]]
    for t in types:
        print(f"{'OK ' if found[t] else 'MISSING'} {t:<22} {', '.join(found[t])}")
    print(f"{len(types) - len(missing)}/{len(types)} event types emitted; publishers: {pubs}")
    sys.exit(1 if missing or [Path(x).as_posix() for x in pubs] != ["app/events.py"] else 0)
