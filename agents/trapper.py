"""
agents/trapper.py - MINER, the trap predictor: where could hidden traps be?

In:   the run's base facts (B-, only what was seen on the screenshot or confirmed by the player).
Out:  predict(facts) -> {zones, evidence_level, method, note}. Each zone is INFERRED, never observed:
      an empty tile pocket scored from the geometry around it, with the fact ids and reasons behind the score.
Used by: agents/loop.py (event trap.zones, ledger kind "strategy").

Method (a stated heuristic, not a trained or calibrated model - there is no labelled trap data):
  score = 0.45 x enclosure   (how many of 8 directions meet a building within REACH tiles)
        + 0.30 x core pull   (closeness to the Town Hall, or to the middle of the base when no Town Hall is known)
        + 0.25 x guard pull  (closeness to the nearest defence)
The score ranks tiles against each other. It is not the probability that a trap is there.
"""
from __future__ import annotations

from vision import grid as G

REACH = 4                 # tiles looked at in each direction
MIN_BUILDINGS = 4         # fewer than this and the geometry says nothing
MAX_ZONES = 6
SPACING = 5               # minimum tile distance between two reported zones
MIN_ENCLOSURE = 0.5       # a pocket needs buildings on at least half its sides
DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
DEFENCES = ("cannon", "archer_tower", "air_defense", "inferno_tower", "mortar", "x_bow", "scattershot",
            "wizard_tower", "eagle_artillery", "generic_defense", "air_sweeper", "bomb_tower", "tesla")
METHOD = "geometry heuristic: enclosure 45%, closeness to the core 30%, closeness to a defence 25%"
NOTE = ("Inferred threat zones, not observed traps. The score ranks empty pockets against each other; it is not a "
        "probability, and no historical trap data was used.")


def _base(facts: list[dict]) -> list[dict]:
    out = []
    for f in facts:
        det = f.get("detection") or {}
        if str(f.get("id", "")).startswith("B-") and det.get("tile") and f.get("status") != "unknown":
            out.append(f)
    return out


def _centre(f: dict) -> tuple[float, float]:
    d = f["detection"]
    half = (d.get("size") or 1) / 2
    return d["tile"][0] + half, d["tile"][1] + half


def _dist(a, b) -> float:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _owners(base: list[dict]) -> dict[tuple[int, int], str]:
    """Every tile a placed building covers -> that building's fact id."""
    owner: dict[tuple[int, int], str] = {}
    for f in base:
        d = f["detection"]
        size = d.get("size") or 1
        for dx in range(size):
            for dy in range(size):
                owner[(d["tile"][0] + dx, d["tile"][1] + dy)] = f["id"]
    return owner


def _hits(owner: dict, x: int, y: int) -> list[str]:
    """The first building met in each of the eight directions within REACH tiles of an empty tile."""
    hits = []
    for dx, dy in DIRS:
        for step in range(1, REACH + 1):
            o = owner.get((x + dx * step, y + dy * step))
            if o:
                hits.append(o)
                break
    return hits


def _zone(n: int, score: float, x: int, y: int, enclosure: float, core_pull: float, guard_pull: float,
          hits: list[str], near: dict | None, core_id: str | None) -> dict:
    """One inferred zone with the facts and reasons behind its score; never marked observed."""
    evidence = sorted(set(hits) | ({near["id"]} if near and guard_pull else set()))
    reasons = [f"empty pocket with buildings on {round(enclosure * 8)} of 8 sides"]
    if core_pull > 0.5:
        reasons.append(f"close to the {'Town Hall ' + core_id if core_id else 'middle of the base'}")
    if near and guard_pull > 0.3:
        reasons.append(f"next to a defence ({near['id']})")
    return {"id": f"Z-{n:02d}", "tile": [x, y], "score": round(score, 3),
            "level": "high" if score >= 0.7 else "medium" if score >= 0.55 else "low",
            "status": "inferred", "evidence": evidence[:8], "reasons": reasons}


def predict(facts: list[dict], max_zones: int = MAX_ZONES) -> dict:
    """MINER: inferred trap zones (enclosed empty pockets near the core and defences), never marked as observed."""
    base = _base(facts)
    if len(base) < MIN_BUILDINGS:
        return {"zones": [], "evidence_level": "insufficient", "method": METHOD,
                "note": f"Only {len(base)} placed building(s): at least {MIN_BUILDINGS} are needed. " + NOTE}
    owner = _owners(base)
    xs, ys = [t[0] for t in owner], [t[1] for t in owner]
    hall = next((f for f in base if f["detection"]["cls"] == "town_hall"), None)
    core = _centre(hall) if hall else ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    core_id = hall["id"] if hall else None
    guards = [f for f in base if f["detection"]["cls"] in DEFENCES]
    span = max(max(xs) - min(xs), max(ys) - min(ys), 1)

    scored = []
    for x in range(max(0, min(xs)), min(G.TILES, max(xs) + 1)):
        for y in range(max(0, min(ys)), min(G.TILES, max(ys) + 1)):
            if (x, y) in owner:
                continue
            hits = _hits(owner, x, y)
            enclosure = len(hits) / len(DIRS)
            if enclosure < MIN_ENCLOSURE:
                continue
            here = (x + 0.5, y + 0.5)
            core_pull = max(0.0, 1 - _dist(here, core) / span)
            near = min(guards, key=lambda f: _dist(here, _centre(f)), default=None)
            guard_pull = max(0.0, 1 - _dist(here, _centre(near)) / (2 * REACH)) if near else 0.0
            score = 0.45 * enclosure + 0.30 * core_pull + 0.25 * guard_pull
            scored.append((score, x, y, enclosure, core_pull, guard_pull, hits, near))

    zones = []
    for score, x, y, enclosure, core_pull, guard_pull, hits, near in sorted(scored, key=lambda r: (-r[0], r[1], r[2])):
        if any(_dist((x, y), z["tile"]) < SPACING for z in zones):
            continue
        zones.append(_zone(len(zones) + 1, score, x, y, enclosure, core_pull, guard_pull, hits, near, core_id))
        if len(zones) >= max_zones:
            break
    return {"zones": zones, "evidence_level": "heuristic" if zones else "insufficient", "method": METHOD,
            "note": NOTE if zones else "No enclosed empty pocket found. " + NOTE}
