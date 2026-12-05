"""
rules/load_rules.py - Rules Pack YAML -> R-xxx Facts, with the file hash and a staleness check (REQ-RULE-001/002/003).

In:   rules/rules_pack.yaml (or another path), optionally the newest game update the app has heard of ("YYYY-MM").
Out:  RulesPack(hash, version, facts {id: Fact}, entries {id: dict}, stale_banner|None, provisional [ids]);
      record_rules(ledger, pack, run_id) appends one "rules_load" line + one "fact" line per rule.
      Helpers: range_of(cls), min_range_of(cls), footprint_of(cls), max_count(cls, th).
Used by: agents/scout.py (count check, range circles), core/templates.py (rule_allows), sim/pathcheck.py,
         agents/critic.py, core/receipt.py (rules_hash), app/main.py (stale banner).

The hash is sha256 of the raw YAML bytes, so the receipt names exactly which rules file was used.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

import yaml

from core.canonical import sha256_hex
from core.schemas import Fact

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "rules" / "rules_pack.yaml"
CONTRACT = ROOT / "contracts" / "scene_contract.json"
STATUSES = ("confirmed", "provisional", "contested", "unknown")
STALE_TEXT = "Rules Pack may be out of date: a newer game update ({latest}) came out after it was written ({seen})."


class RulesError(ValueError):
    """The Rules Pack file is missing, malformed or has an invalid entry."""
    pass


@dataclass
class RulesPack:
    """The loaded Rules Pack: every sourced rule with its status, plus the file's hash and version."""
    path: Path
    hash: str
    version: str
    game_update_seen: str
    entries: dict[str, dict]
    facts: dict[str, Fact]
    stale_banner: str | None = None
    provisional: list[str] = field(default_factory=list)

    # ---- lookups used by templates, Scout and Critic. They return (value, rule_id, status).
    def _find(self, rule: str, subject: str) -> dict | None:
        for e in self.entries.values():
            if e["rule"] == rule and e.get("subject") == subject:
                return e
        return None

    def lookup(self, rule: str, subject: str) -> tuple[Any, str | None, str]:
        """A rule's value, id and status for a subject; (None, None, "unknown") when the pack has no such rule."""
        e = self._find(rule, subject)
        if e is None:
            return None, None, "unknown"
        return e.get("value"), e["id"], e["status"]

    def range_of(self, cls: str):
        """A defence's range in tiles, with the rule id and status."""
        return self.lookup("range", cls)

    def min_range_of(self, cls: str):
        """A defence's minimum range (blind spot) in tiles, with the rule id and status."""
        e = self._find("range", cls)
        return (e.get("min", 0) if e else None), (e["id"] if e else None), (e["status"] if e else "unknown")

    def footprint_of(self, cls: str):
        """A building's footprint in tiles, with the rule id and status."""
        return self.lookup("footprint", cls)

    def max_count(self, cls: str, th: int):
        """How many of a building a Town Hall level allows, with the rule id and status."""
        value, rid, status = self.lookup("max_count", cls)
        if isinstance(value, dict):
            value = value.get(str(th))
        return value, rid, status if value is not None else "unknown"


def _date(v) -> date | None:
    if v is None:
        return None
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v))


def validate_entry(e: dict) -> list[str]:
    """Every problem with one Rules Pack entry: missing keys, bad status or id, no sources, a source without a
    URL, a confirmed rule without a read date, a contested rule without two sources."""
    errs = []
    rid = e.get("id", "?")
    for key in ("id", "rule", "status", "sources", "valid_from"):
        if key not in e:
            errs.append(f"{rid}: missing {key}")
    if e.get("status") not in STATUSES:
        errs.append(f"{rid}: bad status {e.get('status')}")
    if not str(rid).startswith("R-"):
        errs.append(f"{rid}: id must start with R-")
    srcs = e.get("sources") or []
    if not srcs:
        errs.append(f"{rid}: no sources")
    for s in srcs:
        if not s.get("url"):
            errs.append(f"{rid}: source without url")
        if e.get("status") == "confirmed" and s.get("read") is None:
            errs.append(f"{rid}: confirmed but a source has no 'read' date")
    if e.get("status") == "contested":
        if len(srcs) < 2:
            errs.append(f"{rid}: contested needs at least two sources")
        if "safe_side" not in e:
            errs.append(f"{rid}: contested needs a safe_side")
    return errs


def load(path: str | Path = DEFAULT_PATH, latest_game_update: str | None = None) -> RulesPack:
    """Load and validate the Rules Pack. When the given latest game update is newer than the pack was checked
    against, a stale banner says so; provisional entries are listed."""
    path = Path(path)
    raw = path.read_bytes()
    doc = yaml.safe_load(raw)
    meta, rules = doc["pack"], doc["rules"]
    errs, ids = [], set()
    for e in rules:
        errs += validate_entry(e)
        if e.get("id") in ids:
            errs.append(f"duplicate id {e['id']}")
        ids.add(e.get("id"))
    if errs:
        raise RulesError("; ".join(errs))
    h = sha256_hex(raw)
    entries = {e["id"]: e for e in rules}
    facts = {}
    for e in rules:
        when = _date(e["valid_from"])
        facts[e["id"]] = Fact(
            id=e["id"], kind=f"rule.{e['rule'] if e['rule'] in ('footprint', 'range', 'max_count', 'path_model') else 'game'}",
            subject=str(e.get("subject", e["rule"])),
            value=_jsonable({k: e.get(k) for k in ("value", "unit", "min", "targets", "safe_side", "rule") if k in e}),
            source=f"rules_pack@{h[:12]}:" + " | ".join(s["url"] for s in e["sources"]),
            fetched_at=datetime.combine(when, time(0), tzinfo=UTC),
            status=e["status"])
    seen = str(meta.get("game_update_seen", ""))
    banner = STALE_TEXT.format(latest=latest_game_update, seen=seen) if latest_game_update and latest_game_update > seen else None
    return RulesPack(path=path, hash=h, version=meta["version"], game_update_seen=seen, entries=entries, facts=facts,
                     stale_banner=banner, provisional=[e["id"] for e in rules if e["status"] == "provisional"])


def _jsonable(v):
    return json.loads(json.dumps(v, default=str))


def footprint_mismatches(pack: RulesPack) -> list[str]:
    """Buildings whose footprint in the Rules Pack differs from the shared asset contract."""
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))["asset_footprint_tiles"]
    out = []
    for cls, n in contract.items():
        value, rid, _ = pack.footprint_of(cls)
        if value != n:
            out.append(f"{cls}: contract {n}, rules pack {value} ({rid})")
    return out


def record_rules(ledger, pack: RulesPack, run_id: str | None = None) -> dict:
    """One rules_load line, then each rule as a fact line, so verdicts can cite R- ids with a hash."""
    line = ledger.append("rules_load", {"hash": pack.hash, "version": pack.version, "ids": sorted(pack.facts),
                                        "provisional": pack.provisional, "stale_banner": pack.stale_banner},
                         run_id=run_id, ref=pack.version)
    for rid in sorted(pack.facts):
        existing = ledger.fact(rid)
        if existing and existing["source"] == pack.facts[rid].source:
            continue                                # same rules file already recorded
        ledger.append("fact", pack.facts[rid], run_id=None, ref=rid)
    return line


if __name__ == "__main__":
    import sys
    p = load(latest_game_update=sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"{p.version} hash {p.hash}\n{len(p.facts)} rules, {len(p.provisional)} provisional: {p.provisional}")
    print("footprint mismatches:", footprint_mismatches(p) or "none")
    if p.stale_banner:
        print(p.stale_banner)
