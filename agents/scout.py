"""
agents/scout.py - the Scout: detections -> B- facts on the 44x44 grid, statuses, counts, threats (M3).

In:   redacted screenshot bytes, detector output [{cls, conf, box_px}] + detector name, the Rules Pack, the
      attacker-side Town Hall level of the ENEMY base (from its Town Hall detection or typed), optional two taps,
      optional vision cross-check (vision/crosscheck.py).
Out:  through app/events.EventBus, in order: agent.started, agent.progress, one ledger "fact" line per placed
      detection, scout.detection_done (ledger kind "image"), grid.ranges_ready (kind "ranges"), threat claims as
      tactician.claim events with agent "scout" (kind "claim"), agent.done. Returns ScoutResult.
Used by: agents/loop.py.

Rules (REQ-SCOUT-003/007/008/011/012):
- conf >= 0.75 -> accepted; 0.40-0.75 -> confirm (player taps); < 0.40 -> not placed, counted in hidden_count.
- class "unknown" (or "other_building" below 0.75) -> status unknown.
- VLM disagreement can only move accepted -> confirm.
- count check per class against Rules Pack max_count for the Town Hall level; a shortfall asks for a second screenshot.
- the image bytes are hashed (sha256) and the hash is in every fact's source, so the blueprint is tied to that picture.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from core.canonical import sha256_hex
from core.ids import RunIds
from core.schemas import Claim, Detection, Fact
from vision import grid as G

ACCEPT, CONFIRM = 0.75, 0.40
ASSET_OF = {  # detector class -> scene asset / footprint class (contracts/scene_contract.json asset_footprint_tiles)
    "town_hall": "town_hall", "archer_tower": "archer_tower", "cannon": "cannon", "air_defense": "air_defense",
    "inferno_tower": "inferno_tower", "wall": "wall", "unknown": "unknown",
    "mortar": "generic_defense", "wizard_tower": "generic_defense", "x_bow": "generic_defense",
    "scattershot": "generic_defense", "eagle_artillery": "generic_defense", "clan_castle": "generic_building",
    "other_building": "generic_building",
    "bomb_tower": "generic_defense", "air_sweeper": "generic_defense", "hero_pad": "generic_building",
}
THREATS = ("inferno_tower", "scattershot", "air_defense", "clan_castle")
COUNT_CHECKED = ("town_hall", "air_defense", "inferno_tower", "archer_tower", "cannon")


def status_for(cls: str, conf: float) -> str | None:
    """The status a detection gets from its confidence: accepted, confirm (asks the player), or None (not placed)."""
    if conf < CONFIRM:
        return None
    if cls == "unknown":
        return "unknown"
    return "accepted" if conf >= ACCEPT else "confirm"


def asset_of(cls: str) -> str:
    """The Rules Pack asset a detector class maps to."""
    return ASSET_OF.get(cls, "generic_building")


@dataclass
class ScoutResult:
    """ARCHER's output: image hash, facts, hidden count, grid fit, count warnings and threat claims."""
    image_hash: str
    facts: list[Fact]
    hidden_count: int
    grid_fit: dict
    count_warnings: list[dict]
    needs_second_screenshot: bool
    claims: list[Claim] = field(default_factory=list)
    crosscheck_note: str | None = None
    needs_two_tap: bool = False


class NeedTwoTap(RuntimeError):
    """Grid fit score too low and no taps given: the app asks the player for the two corners."""


def run_scout(bus, run_id: str, image_bytes: bytes, dets: list[dict], model_name: str, rules, th_level: int,
              ids: RunIds, *, taps=None, crosscheck=None, now: datetime | None = None) -> ScoutResult:
    """ARCHER: thresholds, optional cross-check, grid fit, then facts written to the ledger before they are shown;
    count checks, range rings and threat claims follow. Raises NeedTwoTap when the grid cannot be found."""
    now = now or datetime.now(UTC)
    bus.emit(run_id, "agent.started", "scout", {"agent": "scout"})
    image_hash = sha256_hex(image_bytes)

    # -- 1. thresholds
    placed, hidden = [], 0
    for d in dets:
        st = status_for(d["cls"], d["conf"])
        if st is None:
            hidden += 1
        else:
            placed.append(dict(d, status=st))
    bus.emit(run_id, "agent.progress", "scout", {"agent": "scout", "stage": "thresholds", "fraction": 0.25})

    # -- 2. VLM cross-check (can only downgrade)
    note = _crosscheck(crosscheck, image_bytes, placed)
    bus.emit(run_id, "agent.progress", "scout", {"agent": "scout", "stage": "crosscheck", "fraction": 0.45})

    # -- 3. grid fit
    sizes, fit = _grid(placed, rules, taps)
    bus.emit(run_id, "agent.progress", "scout", {"agent": "scout", "stage": "grid_fit", "fraction": 0.6})

    # -- 4. facts (ledger lines first)
    facts, payload_facts = [], []
    for d in placed:
        size = sizes[d["cls"]]
        tile = G.place(d["box_px"], size, fit, d["cls"])
        fid = ids.next("B")
        det = Detection(cls=d["cls"], tile=tile, size=size, conf=d["conf"], box_px=tuple(d["box_px"]))
        value = {"asset": asset_of(d["cls"]), "level": d.get("level")}
        if "vlm" in d:
            value["vlm_says"] = d["vlm"]
        f = Fact(id=fid, kind="base.building", subject=d["cls"], value=value,
                 source=f"detector:{model_name}@image:{image_hash[:12]}", fetched_at=now, status=d["status"],
                 detection=det)
        bus.record(run_id, "fact", f, fid)
        facts.append(f)
        pf = {"fact_id": fid, "cls": d["cls"], "level": d.get("level"), "tile": list(tile), "size": size,
              "conf": d["conf"], "status": d["status"], "box_px": list(d["box_px"])}
        payload_facts.append(pf)

    # -- 5. count check
    warnings, short = _count_check(facts, rules, th_level)

    grid_fit = {"score": round(float(fit.score), 4), "method": fit.method}
    bus.emit(run_id, "scout.detection_done", "scout",
             {"facts": payload_facts, "image_hash": image_hash, "model": model_name, "hidden_count": hidden,
              "grid_fit": grid_fit, "count_warnings": warnings},
             record=("image", {"image_hash": image_hash, "model": model_name, "fact_ids": [f.id for f in facts],
                               "hidden_count": hidden, "grid_fit": grid_fit, "count_warnings": warnings,
                               "crosscheck": note, "th_level": th_level}, image_hash))

    # -- 6. range circles
    rings = G.range_rings(payload_facts, rules)
    bus.emit(run_id, "grid.ranges_ready", "scout", {"rings": rings},
             record=("ranges", {"rings": rings, "rules_hash": rules.hash}, None))

    # -- 7. threat list as typed claims for the Tactician
    claims = _threat_claims(bus, run_id, facts, ids)

    bus.emit(run_id, "agent.done", "scout", {"agent": "scout", "outputs": len(facts) + len(claims)},
             record=("run", {"agent_done": "scout", "facts": len(facts), "claims": len(claims)}, None))
    return ScoutResult(image_hash, facts, hidden, grid_fit, warnings, short, claims, note)


def _crosscheck(crosscheck, image_bytes: bytes, placed: list[dict]) -> str | None:
    """The optional VLM cross-check: it can only downgrade an accepted detection to confirm, never upgrade one."""
    if crosscheck is None:
        return "cross-check not configured"
    cc = crosscheck(image_bytes, placed)
    if not cc.ran:
        return cc.error
    for i, r in cc.results.items():
        if not r["agree"] and placed[i]["status"] == "accepted":
            placed[i]["status"] = "confirm"
            placed[i]["vlm"] = r["vlm_cls"]
    return f"cross-check by {cc.model}"


def _grid(placed: list[dict], rules, taps):
    """Footprint sizes from the Rules Pack and the grid fit: two taps, or the automatic lattice fit (or NeedTwoTap)."""
    sizes = {}
    for d in placed:
        n, _, _ = rules.footprint_of(asset_of(d["cls"]))
        sizes[d["cls"]] = int(n or 3)
    if taps:
        return sizes, G.two_tap(*taps)
    fit = G.auto_fit(placed, sizes)
    if fit is None or fit.score < G.FIT_MIN:
        raise NeedTwoTap(f"grid fit score {0 if fit is None else fit.score:.2f} is below {G.FIT_MIN}")
    return sizes, fit


def _count_check(facts: list[Fact], rules, th_level: int) -> tuple[list[dict], bool]:
    """Detected counts against the sourced maximum for this hall level; `short` means fewer seen than can exist."""
    counts: dict[str, int] = {}
    for f in facts:
        if f.status in ("accepted", "confirm"):
            counts[f.subject] = counts.get(f.subject, 0) + 1
    warnings, short = [], False
    for cls in COUNT_CHECKED:
        mx, _rid, _status = rules.max_count(cls, th_level)
        if mx is None:
            continue
        got = counts.get(cls, 0)
        if got != mx:
            warnings.append({"cls": cls, "detected": got, "expected_max": int(mx)})
            short = short or got < mx
    return warnings, short


def _threat_claims(bus, run_id: str, facts: list[Fact], ids: RunIds) -> list[Claim]:
    """The threat list as typed count claims for the Tactician, citing only accepted facts."""
    claims = []
    for cls in THREATS:
        cited = [f.id for f in facts if f.subject == cls and f.status == "accepted"]
        if not cited:
            continue
        c = Claim(id=ids.next("C"), agent="scout", template="count", args={"cls": cls, "zone": "all", "n": len(cited)},
                  cites=cited, text=f"{len(cited)} {cls.replace('_', ' ')} detected (accepted)")
        bus.emit(run_id, "tactician.claim", "scout", _claim_payload(c), record=("claim", c, c.id))
        claims.append(c)
    return claims


def _claim_payload(c: Claim) -> dict:
    p = {"claim_id": c.id, "agent": c.agent, "template": c.template, "args": c.args, "cites": c.cites, "text": c.text}
    if c.path_tiles is not None:
        p["path_tiles"] = [list(t) for t in c.path_tiles]
    if c.revision_of:
        p["revision_of"] = c.revision_of
    return p
