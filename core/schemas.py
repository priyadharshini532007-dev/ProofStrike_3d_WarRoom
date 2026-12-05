"""
core/schemas.py - the record types every Proofstrike part reads and writes (M0).

In:   nothing (pure definitions).
Out:  Fact, Claim, Verdict, Plan, Receipt pydantic models, the closed list of claim templates,
      and the ID prefixes.
Used by: sources/account.py (F- facts), rules/load_rules.py (R- facts), agents/scout.py (B- facts),
         sources/timers.py (T- facts, stretch X2), agents/tactician.py (Claim), core/gate.py (Verdict),
         core/receipt.py (Receipt), core/ledger.py (stores all), app/events.py (event payloads).

Shapes follow the guide's "Data shapes, hashes and where they happen" page. Hashes (prev_hash, hash)
are added by core/ledger.py when a record is appended, not stored on the model.
Field names must stay in line with contracts/events.schema.json; tests_py/test_schemas.py checks it.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# ---------------------------------------------------------------- constants

GRID_TILES = 44

# ID prefixes: F- account, B- base map, T- timers, R- rules, C- claims, V- verdicts
FACT_ID_PATTERN = r"^[FBTR]-[0-9]{3,}$"
CLAIM_ID_PATTERN = r"^C-[0-9]{3,}$"
VERDICT_ID_PATTERN = r"^V-[0-9]{3,}$"

# The closed set of claim templates. Agents may only speak in these.
CLAIM_TEMPLATES = ("count", "level", "entry_exposure", "path_crosses", "rule_allows", "hidden_risk", "opinion")
ClaimTemplate = Literal["count", "level", "entry_exposure", "path_crosses", "rule_allows", "hidden_risk", "opinion"]

FactStatus = Literal[
    "confirmed",     # official API / typed / player-confirmed value
    "accepted",      # detection at or above 0.75
    "confirm",       # detection 0.40-0.75, waiting for the player's tap
    "unknown",       # unknown building / unknown rule value
    "contested",     # rule whose sources disagree
    "provisional",   # rule value entered from team knowledge, not yet checked against its source (BLK-006)
    "stale",         # older than its allowed age
    "guessed",       # trap position from the prior (stretch X1)
    "revealed",      # trap revealed by a clanmate replay (stretch X5)
]
FactSource = str  # e.g. "official_api:get_player", "detector:yolo11@<hash>", "typed", "player-corrected", "rules_pack@<hash>"


class Strict(BaseModel):
    """Base class: unknown fields are rejected, so free text cannot sneak into a record."""
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- facts

class Detection(Strict):
    """The detector part of a B- base-map fact."""
    cls: str = Field(min_length=1)
    tile: tuple[int, int]          # top-left tile of the footprint, 0..43
    size: int = Field(ge=1, le=6)  # footprint in tiles
    conf: float = Field(ge=0.0, le=1.0)
    box_px: tuple[float, float, float, float] | None = None

    @model_validator(mode="after")
    def tile_inside_grid(self):
        """A detection's tile must lie on the 44 x 44 grid."""
        x, y = self.tile
        if not (0 <= x < GRID_TILES and 0 <= y < GRID_TILES):
            raise ValueError(f"tile {self.tile} is outside the 44x44 grid")
        return self


class Fact(Strict):
    """One numbered thing Proofstrike knows, with where it came from and when."""
    id: str = Field(pattern=FACT_ID_PATTERN)
    kind: str                      # e.g. "account.hero_level", "base.building", "rule", "timer.builder"
    subject: str                   # e.g. "Archer Queen", "inferno_tower"
    value: Any
    source: FactSource
    fetched_at: datetime
    status: FactStatus
    detection: Detection | None = None   # only for B- facts

    @model_validator(mode="after")
    def detection_only_on_base_facts(self):
        """Base-map facts (B-) carry a detection; other facts do not."""
        if self.id.startswith("B-") and self.detection is None:
            raise ValueError("B- (base map) facts need a detection")
        if not self.id.startswith("B-") and self.detection is not None:
            raise ValueError("only B- facts carry a detection")
        return self


# ---------------------------------------------------------------- claims, verdicts, plans

class Claim(Strict):
    """One statement from an agent, in a fixed template, citing the facts it relies on."""
    id: str = Field(pattern=CLAIM_ID_PATTERN)
    agent: Literal["scout", "tactician", "critic"]
    template: ClaimTemplate
    args: dict
    cites: list[str]
    text: str
    path_tiles: list[tuple[int, int]] | None = None
    revision_of: str | None = Field(default=None, pattern=CLAIM_ID_PATTERN)


class Verdict(Strict):
    """The gate's decision on one claim (written by core/gate.py)."""
    id: str = Field(pattern=VERDICT_ID_PATTERN)
    claim: str = Field(pattern=CLAIM_ID_PATTERN)
    template_expr: str                       # e.g. "count(air_defense, bottom) = 3"
    recomputed: str | None                # e.g. "count(air_defense, bottom) = 0"; None for opinion
    code_check: Literal["agree", "disagree", "not_checkable", "contested", "stale"]
    verifier_vote: Literal["supported", "not_supported", "cant_tell"] | None = None
    verifier_provider: str | None = None
    result: Literal["accepted", "struck", "disputed"]
    reason: str
    checked_facts: list[str]


class Plan(Strict):
    """A whole attack plan: the claims the Tactician made for one run, re-checked as a whole (Layer 4)."""
    run_id: str
    claims: list[str]          # claim ids in order
    revision: int = 0


class Receipt(Strict):
    """Summary hash of one reviewed plan, anchored in the ledger."""
    run_id: str
    receipt_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    fact_hashes: list[str]
    verdict_hashes: list[str]
    rules_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    image_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
