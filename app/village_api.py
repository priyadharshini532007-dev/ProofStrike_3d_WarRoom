"""
app/village_api.py - village time (REQ-X2-002, REQ-X2-004): the Upgrade & Economy agent's schedule over HTTP.

POST /api/village/plan   (signed-in profile)  the player's builders, Laboratory, resources, wanted upgrades and war
                         windows -> schedule + GUARDIAN's checks + naive comparison, sealed in the Proof Ledger.
                         With clan_tag, the battle days of the current war - or of every Clan War League round the
                         clan is in - are read from the official API and added as war windows (heroes must be home);
                         without a token or with a private war log it says so (503).
Every input is the player's own (typed, as shown in the game) or the official API's; nothing is estimated.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from agents import economy as EC
from sources import account as ACC


class Cost(BaseModel):
    """The cost of an upgrade in one resource, as the game shows it."""
    res: Literal["gold", "elixir", "dark"]
    amount: float = Field(..., ge=0, le=1e9)


class UpgradeIn(BaseModel):
    """One upgrade to schedule: duration and priority as entered, optional cost, prerequisites and deadline."""
    name: str = Field(..., min_length=1, max_length=60)
    kind: Literal["building", "hero", "lab"]
    hours: float = Field(..., gt=0, le=24 * 30)
    priority: int = Field(3, ge=1, le=5)
    cost: Cost | None = None
    requires: list[str] = Field(default_factory=list, max_length=10)
    due_h: float | None = Field(None, ge=0, le=24 * 120)


class WarIn(BaseModel):
    """A war window during which no hero may be under upgrade."""
    label: str = Field("war", max_length=40)
    start_h: float = Field(..., ge=0, le=24 * 60)
    end_h: float = Field(..., gt=0, le=24 * 60)


class VillageReq(BaseModel):
    """Everything Build Mode plans from: builders, Laboratory, resources, storage caps, war days and upgrades."""
    builders: list[float] = Field(..., min_length=1, max_length=7)       # hours until each builder is free
    lab_h: float = Field(0, ge=0, le=24 * 30)
    resources: dict[Literal["gold", "elixir", "dark"], float] = {}
    wars: list[WarIn] = Field([], max_length=10)
    caps: dict[Literal["gold", "elixir", "dark"], float] = Field(default_factory=dict)
    upgrades: list[UpgradeIn] = Field(..., min_length=1, max_length=40)
    clan_tag: str | None = Field(None, max_length=15)


def _hours_from_now(iso: str, now: datetime) -> float:
    return round((datetime.fromisoformat(iso) - now).total_seconds() / 3600, 2)


def _window(war: dict, label: str, now: datetime) -> dict | None:
    if war.get("state") not in ("preparation", "inWar") or not war.get("startTime") or not war.get("endTime"):
        return None
    start = _hours_from_now(ACC._coc_time(war["startTime"]), now)
    end = _hours_from_now(ACC._coc_time(war["endTime"]), now)
    return {"label": label, "start_h": max(0.0, start), "end_h": end} if end > 0 else None


def war_windows(clan_tag: str, now: datetime, api=None) -> list[dict]:
    """Battle days the heroes must be home for, as hours from now: the current war, and during Clan War League every
    round the clan is in that has not ended (official API). A clan in no war gives an empty list."""
    api = api or ACC.CocApi()
    tag = ACC.norm_tag(clan_tag)
    out = []
    try:
        group = api.get_league_group(tag)
    except ACC.SourceError:
        group = None                      # not in Clan War League (the API answers 404) - fall back to the current war
    if group and group.get("state") in ("preparation", "inWar"):
        for n, rnd in enumerate(group.get("rounds", []), 1):
            for wt in rnd.get("warTags", []):
                if wt == "#0":
                    continue
                war = api.get_league_war(wt)
                if tag in (war.get("clan", {}).get("tag"), war.get("opponent", {}).get("tag")):
                    w = _window(war, f"CWL round {n} battle day (official API)", now)
                    if w:
                        out.append(w)
                    break
        return out
    w = _window(api.get_current_war(tag), "clan war battle day (official API)", now)
    return [w] if w else []


def make_router(ledger, require_profile) -> APIRouter:
    """The Build Mode route: a verified upgrade plan, re-checked by GUARDIAN and sealed in the ledger."""
    router = APIRouter()

    @router.post("/village/plan")
    def plan(req: VillageReq, prof: dict = Depends(require_profile)):
        now = datetime.now(UTC)
        wars = [w.model_dump() for w in req.wars]
        for w in wars:
            if w["end_h"] <= w["start_h"]:
                raise HTTPException(422, f"war window {w['label']!r} must end after it starts")
        source = None
        if req.clan_tag:
            try:
                found = war_windows(req.clan_tag, now)
            except ACC.SourceError as exc:
                raise HTTPException(503, f"could not read the clan's war from the official API: {exc}") from exc
            source = (f"official API: {len(found)} battle day(s)" if found else "official API: the clan is not in a war right now")
            wars.extend(found)
        if len({u.name for u in req.upgrades}) != len(req.upgrades):
            raise HTTPException(422, "every upgrade needs its own name: prerequisites refer to names")
        v = EC.Village(builders=req.builders, lab=req.lab_h, resources=dict(req.resources), wars=wars, caps=dict(req.caps),
                       items=[EC.Item(f"U{i + 1}", u.name, u.kind, u.hours, u.priority, u.cost.model_dump() if u.cost else None,
                                      tuple(u.requires), u.due_h)
                              for i, u in enumerate(req.upgrades)])
        try:
            out = EC.plan_village(v)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        body = {"profile": prof["id"], "planned_at": now.isoformat(), "inputs": req.model_dump(exclude={"clan_tag"}),
                "wars": wars, "plan": out["plan"], "verification": out["verification"], "metrics": out["metrics"]}
        line = ledger.append("plan", body, ref=f"village:{prof['id']}")
        return {**out, "wars": wars, "war_source": source, "planned_at": now.isoformat(),
                "ledger_seq": line["seq"], "ledger_hash": line["hash"]}

    return router
