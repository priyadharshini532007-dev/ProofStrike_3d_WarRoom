"""
core/templates.py - the closed set of 7 claim templates and their plain-code recompute (M4: REQ-TPL-001..004).

In:   a Claim (core/schemas.py), a FactView (id -> fact dict as stored by core/ledger.py), the Rules Pack.
Out:  recompute(claim, facts, rules) -> Check(template_expr, recomputed, code_check, checked_facts, reason, grey).
      code_check is one of agree | disagree | not_checkable (contested / stale are decided by core/gate.py first).
Used by: core/gate.py (every claim, every agent), agents/critic.py (path maths), eval/hallucination_test.py.

Templates and what code recomputes from the cited fact VALUES (never from the claim's own text):
  count(cls, zone, n)              how many accepted B- facts of cls lie in zone (top/bottom/left/right/core/all)
  level(subject_fact, op, value)   the level stored in the cited fact compared with op value
  entry_exposure(entry, n[, cls])  how many defences' range circles (Rules Pack) cover the entry tile
  path_crosses(defense, crosses)   whether claim.path_tiles enter that defence's range circle
  rule_allows(rule_id, value)      the Rules Pack value; contested -> safe side, unknown -> not checkable
  hidden_risk(what, likelihood)    must be probabilistic (possible/likely/unlikely); never checkable -> disputed
  opinion(...)                     never checked, shown grey "opinion, not verified", never used for a decision
"""
from __future__ import annotations

import operator
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from vision import grid as G

ZONES = ("top", "bottom", "left", "right", "core", "all")
DEFENCES = ("archer_tower", "cannon", "air_defense", "inferno_tower", "mortar", "wizard_tower", "x_bow", "scattershot",
            "eagle_artillery", "generic_defense")
OPS = {"=": operator.eq, ">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt}
CERTAINTY = re.compile(r"\b(will|definitely|certainly|guaranteed|always|surely|100%|for sure|must be)\b", re.I)


class A(BaseModel):
    """Base model for claim arguments: unknown fields are refused."""
    model_config = ConfigDict(extra="forbid")


class CountArgs(A):
    """count: how many buildings of a class are in a zone."""
    cls: str
    zone: Literal["top", "bottom", "left", "right", "core", "all"]
    n: int = Field(ge=0)


class LevelArgs(A):
    """level: a fact's level compared with a value."""
    fact: str
    op: Literal["=", ">=", "<=", ">", "<"]
    value: int


class EntryArgs(A):
    """entry: how many buildings lie near an entry tile."""
    entry: tuple[int, int]
    n: int = Field(ge=0)
    cls: str | None = None


class PathArgs(A):
    """path: whether the troops' path crosses a defence's range."""
    defense: str
    crosses: bool
    phase: int | None = None
    target: str | None = None          # B- id the route heads for (lets the Critic trace its own route)


class RuleArgs(A):
    """rule: a value the Rules Pack holds."""
    rule_id: str
    value: Any


class RiskArgs(A):
    """hidden_risk: a risk the code cannot check (always shown as unverified)."""
    what: str
    likelihood: Literal["possible", "likely", "unlikely"]


class OpinionArgs(A):
    """opinion: free text the code cannot check (always shown as unverified)."""
    model_config = ConfigDict(extra="allow")


ARGS = {"count": CountArgs, "level": LevelArgs, "entry_exposure": EntryArgs, "path_crosses": PathArgs,
        "rule_allows": RuleArgs, "hidden_risk": RiskArgs, "opinion": OpinionArgs}


@dataclass
class Check:
    """What recomputing a claim found: the expression, the recomputed value and whether the code agrees."""
    template_expr: str
    recomputed: str | None
    code_check: str                      # agree | disagree | not_checkable
    checked_facts: list[str]
    reason: str
    grey: bool = False                   # opinion: shown grey, never decides anything
    notes: list[str] = field(default_factory=list)


def parse_args(template: str, args: dict):
    """Validate a claim's arguments against its template."""
    return ARGS[template].model_validate(args)


# ---------------------------------------------------------------- geometry helpers

def zone_of(tile, size) -> str:
    """The zone of the grid a building's centre lies in: core, top, bottom, left or right."""
    cx, cy = tile[0] + size / 2, tile[1] + size / 2
    dx, dy = cx - 22, cy - 22
    if max(abs(dx), abs(dy)) < 8:
        return "core"
    s, r = dx + dy, dx - dy                    # screen-down and screen-right in the isometric view
    if abs(s) >= abs(r):
        return "bottom" if s > 0 else "top"
    return "right" if r > 0 else "left"


def buildings(facts: dict) -> list[dict]:
    """Base-map facts that have a tile."""
    return [f for f in facts.values() if f["id"].startswith("B-") and (f.get("detection") or {}).get("tile")]


def defence_ring(f: dict, rules):
    """(centre, radius, min_radius, rule_id, status) for a building fact; radius None if it is not a known defence.
    Classes without their own range entry (mortar, x_bow, ...) use their asset class (generic_defense)."""
    det = f["detection"]
    key = det["cls"] if rules.range_of(det["cls"])[0] is not None else (f.get("value") or {}).get("asset", "")
    r, rid, status = rules.range_of(key)
    mn, _, _ = rules.min_range_of(key)
    return G.centre(det["tile"], det["size"]), r, (mn or 0.0), rid, status


def pending(f: dict) -> bool:
    """Whether a fact still waits for the player's confirmation."""
    return f["status"] == "confirm"


# ---------------------------------------------------------------- recompute per template

def recompute(claim, facts: dict, rules) -> Check:
    """Recompute what a claim states from the facts and rules."""
    t = claim.template
    try:
        a = parse_args(t, claim.args)
    except ValidationError as exc:
        return Check(f"{t}(?)", None, "disagree", [], f"malformed {t} arguments: {exc.errors()[0]['msg']}")
    return globals()[f"_{t}"](claim, a, facts, rules)


def _count(claim, a: CountArgs, facts, rules) -> Check:
    expr = f"count({a.cls}, {a.zone}) = {a.n}"
    rel = [f for f in buildings(facts) if f["detection"]["cls"] == a.cls
           and (a.zone == "all" or zone_of(f["detection"]["tile"], f["detection"]["size"]) == a.zone)]
    counted = [f for f in rel if f["status"] in ("accepted", "confirmed")]
    waiting = [f["id"] for f in rel if pending(f)]
    got = len(counted)
    checked = sorted({f["id"] for f in rel} | set(claim.cites))
    wrong = [c for c in claim.cites if c.startswith("B-") and c in facts and c not in {f["id"] for f in rel}]
    rec = f"count({a.cls}, {a.zone}) = {got}"
    if wrong:
        return Check(expr, rec, "disagree", checked,
                     f"cites {', '.join(wrong)} which are not {a.cls} in zone '{a.zone}'")
    if got != a.n:
        where = ", ".join(f"{f['id']}@{tuple(f['detection']['tile'])}" for f in counted) or "none"
        return Check(expr, rec, "disagree", checked,
                     f"{got} accepted {a.cls} facts in zone '{a.zone}' (found: {where}), not {a.n}")
    if waiting:
        return Check(expr, rec, "not_checkable", checked,
                     f"count matches but {', '.join(waiting)} still wait for the player's confirmation")
    return Check(expr, rec, "agree", checked, f"{got} accepted {a.cls} facts in zone '{a.zone}'")


def _fact_level(f: dict) -> int | None:
    v = f.get("value")
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, dict) and isinstance(v.get("level"), int):
        return v["level"]
    return None


def _level(claim, a: LevelArgs, facts, rules) -> Check:
    f = facts.get(a.fact)
    expr = f"level({a.fact}) {a.op} {a.value}"
    if f is None:
        return Check(expr, None, "disagree", [a.fact], f"{a.fact} does not exist")
    if a.fact not in claim.cites:
        return Check(expr, None, "disagree", [a.fact], f"{a.fact} is used but not cited")
    lv = _fact_level(f)
    if lv is None:
        return Check(expr, None, "not_checkable", [a.fact], f"{a.fact} has no level value")
    ok = OPS[a.op](lv, a.value)
    return Check(expr, f"level({a.fact}) = {lv}", "agree" if ok else "disagree", [a.fact],
                 f"{f['subject']} is level {lv} ({f['source']})")


def _entry_exposure(claim, a: EntryArgs, facts, rules) -> Check:
    expr = f"exposure(entry={tuple(a.entry)}{', ' + a.cls if a.cls else ''}) = {a.n}"
    covering, checked, notes = [], [], []
    for f in buildings(facts):
        cls = f["detection"]["cls"]
        if f["status"] not in ("accepted", "confirmed", "confirm"):
            continue
        if a.cls and cls != a.cls:
            continue
        c, r, mn, rid, status = defence_ring(f, rules)
        if r is None:
            continue
        checked.append(f["id"])
        if G.in_range(a.entry, c, r, mn):
            covering.append(f)
            if status == "provisional":
                notes.append(f"{rid} provisional")
    got = len(covering)
    rec = f"exposure(entry={tuple(a.entry)}{', ' + a.cls if a.cls else ''}) = {got}"
    ids = ", ".join(f["id"] for f in covering) or "none"
    if got != a.n:
        return Check(expr, rec, "disagree", sorted(set(checked)), f"{got} defences cover tile {tuple(a.entry)} ({ids})",
                     notes=sorted(set(notes)))
    if any(pending(f) for f in covering):
        return Check(expr, rec, "not_checkable", sorted(set(checked)), "a covering defence is still unconfirmed")
    return Check(expr, rec, "agree", sorted(set(checked)), f"{got} defences cover tile {tuple(a.entry)} ({ids})",
                 notes=sorted(set(notes)))


def _path_crosses(claim, a: PathArgs, facts, rules) -> Check:
    expr = f"crosses(path, {a.defense}) = {str(a.crosses).lower()}"
    f = facts.get(a.defense)
    if f is None or not f.get("detection"):
        return Check(expr, None, "disagree", [a.defense], f"{a.defense} is not a detected building")
    if not claim.path_tiles:
        return Check(expr, None, "disagree", [a.defense], "path_crosses needs path_tiles")
    c, r, mn, rid, status = defence_ring(f, rules)
    if r is None:
        return Check(expr, None, "not_checkable", [a.defense], f"no known range for {f['detection']['cls']}")
    hits = [t for t in claim.path_tiles if G.in_range(t, c, r, mn)]
    got = bool(hits)
    rec = f"crosses(path, {a.defense}) = {str(got).lower()}"
    reason = (f"path enters {a.defense}'s range ({r} tiles, {rid}) at {len(hits)} tiles, first {tuple(hits[0])}"
              if hits else f"path stays outside {a.defense}'s range ({r} tiles, {rid})")
    notes = [f"{rid} provisional"] if status == "provisional" else []
    return Check(expr, rec, "agree" if got == a.crosses else "disagree", [a.defense], reason, notes=notes)


def _rule_allows(claim, a: RuleArgs, facts, rules) -> Check:
    expr = f"rule({a.rule_id}) = {a.value!r}"
    e = rules.entries.get(a.rule_id)
    if e is None:
        return Check(expr, None, "disagree", [a.rule_id], f"{a.rule_id} is not in the Rules Pack")
    if e["status"] == "contested":
        return Check(expr, f"rule({a.rule_id}) = contested (safe side {e.get('safe_side')!r})", "not_checkable",
                     [a.rule_id], f"sources disagree on '{e['rule']}'; plans must assume {e.get('safe_side')!r}")
    if e["status"] == "unknown" or e.get("value") is None:
        return Check(expr, None, "not_checkable", [a.rule_id], f"{a.rule_id} has no known value")
    ok = e["value"] == a.value
    notes = [f"{a.rule_id} provisional"] if e["status"] == "provisional" else []
    return Check(expr, f"rule({a.rule_id}) = {e['value']!r}", "agree" if ok else "disagree", [a.rule_id],
                 f"Rules Pack {rules.version}: {e['rule']} = {e['value']!r}", notes=notes)


def _hidden_risk(claim, a: RiskArgs, facts, rules) -> Check:
    expr = f"hidden_risk({a.what}) is {a.likelihood}"
    if CERTAINTY.search(claim.text) or CERTAINTY.search(a.what):
        return Check(expr, None, "disagree", list(claim.cites),
                     "hidden risks can only be stated as possible/likely/unlikely, never as certain")
    return Check(expr, None, "not_checkable", list(claim.cites),
                 f"a hidden risk cannot be checked from facts; shown as {a.likelihood}, not verified")


def _opinion(claim, a, facts, rules) -> Check:
    return Check("opinion", None, "not_checkable", [], "opinion, not verified", grey=True)
