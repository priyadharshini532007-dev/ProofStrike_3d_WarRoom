"""
kb/knowledge.py - the knowledge base: the manual's structure + the sourced Rules Pack + the game model
(REQ-MP-014, REQ-MP-015).

In:   kb/manual_index.json (tools/build_kb.py from the project manual), a RulesPack (rules/load_rules.py), and
      optionally the Proofstrike game catalog (sim/engine.py op "catalog").
Out:  lookup(subject, aspect, th) -> {subject, aspect, status, value, unit, rule_id, sources, manual_refs, model};
      coverage() -> which manual topics have a sourced rule and which are unknown; chapters() for the UI.
Rules kept here:
- A real-game value is only ever a Rules Pack value, with its rule id and sources. Nothing else is a source.
- Anything without one is status "unknown" (never guessed), with the manual sections that ask for it.
- The game model's value (original Proofstrike stats) is returned separately under `model`, labelled, never as the
  real game's value.
Used by: app/kb_api.py (GET /api/kb, /api/kb/lookup), agents/pipeline.py (stage 4, rule lookup).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "kb" / "manual_index.json"

# manual phrasing -> Rules Pack rule name
ASPECTS = {
    "range": "range", "its range": "range", "reach": "range",
    "targets": "targets", "what it attacks": "targets", "whether it attacks ground, air, or both": "targets",
    "size": "footprint", "footprint": "footprint",
    "max count": "max_count", "how many": "max_count", "number available": "max_count",
}
ALIASES = {"air defence": "air_defense", "walls": "wall", "town halls": "town_hall", "clan castle": "clan_castle"}


def slug(name: str) -> str:
    """A subject name as a Rules Pack key (lower case, aliases resolved, underscores)."""
    s = name.lower().strip().rstrip(".")
    s = ALIASES.get(s, s)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s


def aspect_key(aspect: str) -> str | None:
    """The Rules Pack aspect key for a free-text aspect, or None."""
    a = aspect.lower().strip().rstrip(".")
    return ASPECTS.get(a) or (a if a in ("range", "targets", "footprint", "max_count") else None)


class KnowledgeBase:
    """Rules from the Rules Pack, references into the game manual, and the game model's catalogue."""
    def __init__(self, rules, index_path: Path = INDEX, catalog: dict | None = None):
        self.rules = rules
        self.index_path = index_path
        self.index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else None
        self.catalog = catalog

    # ---------------------------------------------------------------- structure
    @property
    def built(self) -> bool:
        """Whether the manual index has been built."""
        return self.index is not None

    def subjects(self) -> set[str]:
        """Every subject the Rules Pack has rules for."""
        return {e.get("subject") for e in self.rules.entries.values() if e.get("subject")}

    def _subject_of_topic(self, topic: str) -> str | None:
        s = slug(topic)
        subs = self.subjects()
        for cand in (s, s[:-1] if s.endswith("s") else None):
            if cand and cand in subs:
                return cand
        return None

    def manual_refs(self, subject: str) -> list[dict]:
        """Manual paragraphs that mention a subject."""
        if not self.index:
            return []
        out = []
        for c in self.index["chapters"]:
            if any(self._subject_of_topic(t) == subject for t in c["topics"]):
                out.append({"id": c["id"], "title": c["title"], "aspects": c["aspects"]})
        return out

    # ---------------------------------------------------------------- lookups
    def _model(self, subject: str) -> dict | None:
        if not self.catalog:
            return None
        own = {"town_hall": "hall"}
        kind = own.get(subject)
        b = None
        for x in self.catalog.get("buildings", []):
            if x["kind"] == kind or (kind is None and x["asset"] == subject):
                b = x
                break
        if not b:
            return None
        return {"kind": b["kind"], "name": b["name"], "size": b["size"], "range": b["range"], "targets": b["targets"],
                "note": "Proofstrike game model (original stats), not the real game's value"}

    def lookup(self, subject: str, aspect: str, th: int | None = None) -> dict:
        """Look up one rule: the sourced value with its source, or "unknown" with the reason; never a guess."""
        subj = slug(subject)
        if subj not in self.subjects():
            subj = self._subject_of_topic(subject) or subj
        key = aspect_key(aspect)
        out: dict[str, Any] = {"subject": subj, "aspect": aspect, "rule": key, "status": "unknown", "value": None,
                               "unit": None, "rule_id": None, "sources": [], "manual_refs": self.manual_refs(subj),
                               "model": self._model(subj)}
        if key is None:
            out["reason"] = "no Rules Pack rule covers this aspect; it is descriptive or not sourced yet"
            return out
        e = self.rules._find("range" if key == "targets" else key, subj)
        if e is None:
            out["reason"] = f"no Rules Pack entry for {key} of {subj}"
            return out
        value = e.get("targets") if key == "targets" else e.get("value")
        if key == "max_count" and isinstance(value, dict):
            value = value.get(str(th)) if th is not None else value
        out.update(status=e["status"] if value is not None else "unknown", value=value, unit=None if key == "targets" else e.get("unit"),
                   rule_id=e["id"], sources=e.get("sources", []))
        if e.get("min") is not None and key == "range":
            out["min"] = e["min"]
        if e.get("note"):
            out["note"] = e["note"]
        if value is None:
            out["reason"] = "the Rules Pack marks this value unknown" if key != "max_count" else f"no value for Town Hall {th}"
        return out

    def coverage(self) -> dict:
        """Per manual chapter: how many topics are backed by a sourced rule and how many are unknown."""
        if not self.index:
            return {"built": False}
        chapters, sourced, unknown = [], 0, 0
        for c in self.index["chapters"]:
            rows = []
            for t in c["topics"]:
                subj = self._subject_of_topic(t)
                rules = sorted(e["id"] for e in self.rules.entries.values() if subj and e.get("subject") == subj)
                rows.append({"topic": t, "subject": subj, "rules": rules, "status": "sourced" if rules else "unknown"})
                sourced += bool(rules)
                unknown += not rules
            chapters.append({"id": c["id"], "title": c["title"], "topics": rows})
        return {"built": True, "sourced": sourced, "unknown": unknown, "chapters": chapters}


@lru_cache(maxsize=1)
def engine_catalog() -> dict | None:
    """The game model's building catalogue, or None when the engine is not available."""
    try:
        from sim import engine as E
        return E.call("catalog") if E.available() else None
    except Exception:  # noqa: BLE001 - the model layer is optional; real-game lookups never depend on it
        return None
