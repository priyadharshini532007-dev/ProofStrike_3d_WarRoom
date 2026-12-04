"""
agents/roles.py - what each unit of Proofstrike's game model does, and which real Clash of Clans units play that role.

The attack is planned and simulated in Proofstrike's own game model (original units and stats). To make a plan usable
in the real game, every model unit is mapped to its ROLE and to the real units that fill that role. This is a role
table written for Proofstrike, not a sourced rule: it names roles, never claims equal stats. When the player's
account facts (official API or typed) are present, the real units the player owns are listed with their levels.
"""
from __future__ import annotations

ROLE_NOTE = ("Role analogue from Proofstrike's role table: the plan is made in the Proofstrike game model; the real "
             "units named fill the same role and are not claimed to have the same stats.")

# model unit -> (role, real units that fill that role)
ROLES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brute": ("melee fighter", ("Barbarian", "Valkyrie")),
    "ranger": ("ranged attacker", ("Archer", "Wizard")),
    "breaker": ("wall breaker", ("Wall Breaker",)),
    "raider": ("resource raider", ("Goblin",)),
    "titan": ("tank that targets defences", ("Giant", "Golem")),
    "glider": ("air unit that targets defences", ("Balloon",)),
    "wyrm": ("heavy air splash", ("Dragon",)),
    "mender": ("healer", ("Healer",)),
    "warlord": ("melee hero", ("Barbarian King",)),
    "huntress": ("ranged hero", ("Archer Queen",)),
    "ram": ("siege machine to the Town Hall", ("Wall Wrecker",)),
    "bolt": ("damage spell", ("Lightning Spell",)),
    "mend": ("healing spell", ("Healing Spell",)),
    "surge": ("damage-boost spell", ("Rage Spell",)),
    "leap": ("wall-jump spell", ("Jump Spell",)),
    "frost": ("freeze spell", ("Freeze Spell",)),
}


def describe(unit: str, owned: dict[str, int] | None = None) -> dict:
    """Role of one model unit, the real units for that role, and which of them the player owns (name -> level)."""
    role, real = ROLES.get(unit, ("unknown role", ()))
    mine = {n: owned[n] for n in real if owned and n in owned}
    return {"unit": unit, "role": role, "real_units": list(real), "yours": mine}


def army_roles(army: dict, owned: dict[str, int] | None = None) -> list[dict]:
    """Every unit of a model army with its count, role and real-game analogues (the player's own levels if known)."""
    out = []
    for group in ("troops", "heroes", "siege", "spells"):
        for unit, n in (army.get(group) or {}).items():
            if n:
                out.append({**describe(unit, owned), "group": group, "count": n})
    return out


def owned_levels(facts: list[dict]) -> dict[str, int]:
    """name -> level from account facts (kinds account.troop_level / hero_level / spell_level)."""
    out = {}
    for f in facts:
        if str(f.get("kind", "")).startswith("account.") and isinstance(f.get("value"), dict) and f["value"].get("level"):
            out[f["subject"]] = int(f["value"]["level"])
    return out
