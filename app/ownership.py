"""
app/ownership.py - which local profile started a run, so only that profile may read it or record anything against it.

In:   the ledger; a run id and a profile id.
Out:  claim_run writes the owner into the hash chain (kind "profile", ref owner:<run id>); require_owner answers 403
      to any other profile; owners() lists every owned run; ledger_view() hides the content of ledger lines that belong
      to someone else, keeping seq, prev_hash and hash so the chain's links can still be checked.
      Runs recorded before ownership existed have no owner and are open to any signed-in profile.
Used by: app/main.py, app/events.py, app/strategy_api.py, app/agent_stats.py, app/profiles.py.
"""
from __future__ import annotations

import json

from fastapi import HTTPException

from core.ledger import Ledger

PUBLIC_KINDS = ("rules_load",)                       # lines with no run that say nothing about any profile


def claim_run(ledger: Ledger, run_id: str, profile_id: str) -> None:
    """Record in the ledger which profile started a run (written once, before any of the run's events)."""
    ledger.append("profile", {"run": run_id, "owner": profile_id}, ref=f"owner:{run_id}")


def owner_of(ledger: Ledger, run_id: str) -> str | None:
    """The profile that started a run, or None for runs recorded before ownership existed."""
    row = ledger.db.execute("SELECT body FROM ledger WHERE kind='profile' AND ref=? ORDER BY seq LIMIT 1",
                            (f"owner:{run_id}",)).fetchone()
    return json.loads(row["body"])["owner"] if row else None


def owners(ledger: Ledger) -> dict[str, str]:
    """Every run id mapped to the profile that started it, read in one pass over the ledger."""
    out: dict[str, str] = {}
    for r in ledger.db.execute("SELECT ref, body FROM ledger WHERE kind='profile' AND ref LIKE 'owner:%' ORDER BY seq"):
        out.setdefault(r["ref"][len("owner:"):], json.loads(r["body"])["owner"])
    return out


def visible(owned: dict[str, str], run_id: str | None, profile_id: str) -> bool:
    """Whether a profile may see a run: its own runs and runs with no recorded owner."""
    return owned.get(run_id, profile_id) == profile_id


def require_owner(ledger: Ledger, run_id: str, profile: dict) -> None:
    """Refuse (403) when another profile started the run."""
    if owner_of(ledger, run_id) not in (None, profile["id"]):
        raise HTTPException(403, "another profile started this run: only that profile can read or change it")


def ledger_view(ledger: Ledger, profile_id: str) -> list[dict]:
    """The ledger lines a profile may read; other profiles' lines are reduced to their hashes so the chain still verifies."""
    owned = owners(ledger)
    worlds = {r["id"] for r in ledger.db.execute("SELECT id FROM worlds WHERE profile_id=?", (profile_id,))}
    out = []
    for line in ledger.read_lines():
        if line["run_id"]:
            mine = visible(owned, line["run_id"], profile_id)
        else:                                        # no run: shown only when it is public or plainly this profile's
            body = line["body"] if isinstance(line["body"], dict) else {}
            public = line["kind"] in PUBLIC_KINDS or str(body.get("source", "")).startswith("rules_pack@")
            mine = (public or profile_id in (body.get("profile"), body.get("owner"), body.get("id"))
                    or line["ref"] in worlds or line["ref"] == f"village:{profile_id}")
        out.append(line if mine else {"seq": line["seq"], "prev_hash": line["prev_hash"], "hash": line["hash"],
                                      "redacted": True})
    return out
