"""
app/ownership.py - which local profile started a run, so only that profile may change what is recorded against it.

In:   the ledger; a run id and a profile id.
Out:  claim_run writes the owner into the hash chain (kind "profile", ref owner:<run id>); require_owner answers 403
      when another profile tries to approve, correct, replan or report an outcome for that run. Runs recorded before
      ownership existed have no owner and stay open. Reading a run is not restricted: this is a local, single-machine app. Profiles have no password, so this guards
      against one profile changing another's run by mistake; it is not protection against someone who can reach the API.
Used by: app/main.py, app/strategy_api.py.
"""
from __future__ import annotations

import json

from fastapi import HTTPException

from core.ledger import Ledger


def claim_run(ledger: Ledger, run_id: str, profile_id: str) -> None:
    ledger.append("profile", {"run": run_id, "owner": profile_id}, ref=f"owner:{run_id}")


def require_owner(ledger: Ledger, run_id: str, profile: dict) -> None:
    row = ledger.db.execute("SELECT body FROM ledger WHERE kind='profile' AND ref=? ORDER BY seq LIMIT 1",
                            (f"owner:{run_id}",)).fetchone()
    if row and json.loads(row["body"])["owner"] != profile["id"]:
        raise HTTPException(403, "another profile started this run: only that profile can change it")
