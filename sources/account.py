"""
sources/account.py - player levels, ownership check and war calendar as F- facts (M2a: REQ-SRC-001..004).

In:   a player tag (+ optional in-game API token for ownership), COC_API_TOKEN from .env, or a typed form.
Out:  lists of Fact (core/schemas.py) with source "official_api:<endpoint>", "typed", "player-entered" or
      "cache:official_api:<endpoint>@<fetched_at>"; a SourceResult with mode live|cache|typed and age_s.
Used by: app/main.py (/prep), agents/loop.py (facts for the Tactician), eval/* (fixed inputs).

Talks to the official Supercell API (https://api.clashofclans.com/v1) directly with httpx - the same endpoints coc.py
wraps: GET /players/{tag}, POST /players/{tag}/verifytoken, GET /clans/{tag}/currentwar,
GET /clans/{tag}/currentwar/leaguegroup. Never asks for the game login; the in-game API token only proves ownership.

Resilience (REQ-SRC-004): every successful player fetch is cached in data/demo/player_<tag>.json with its fetch time;
on any API failure the cached snapshot is used and its age is reported. NOT BUILT: automatic renewal of the IP-bound
developer key (coc.py's email/password login) - the app shows the API error and falls back to the cache instead.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from core.schemas import Fact

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "demo"
API_BASE = "https://api.clashofclans.com/v1"
TAG_RE = re.compile(r"^#[0289PYLQGRJCUV]{3,12}$")


class SourceError(RuntimeError):
    """The official API could not be reached or refused the request, and no usable cached copy exists."""
    pass


class PrivateWarLog(SourceError):
    """The clan's war log is private: the war start must be entered by the player (tagged player-entered)."""


def norm_tag(tag: str) -> str:
    """A player or clan tag in canonical form (#, upper case, letter O read as zero); raises on an invalid tag."""
    t = tag.strip().upper().replace("O", "0")
    t = t if t.startswith("#") else "#" + t
    if not TAG_RE.match(t):
        raise SourceError(f"{tag!r} is not a valid player/clan tag")
    return t


def utcnow() -> datetime:
    """The current UTC time."""
    return datetime.now(UTC)


class FactIds:
    """Allocates F-001, F-002, ... for one run."""

    def __init__(self, start: int = 1, prefix: str = "F"):
        self.n, self.prefix = start - 1, prefix

    def __call__(self) -> str:
        """The next fact id."""
        self.n += 1
        return f"{self.prefix}-{self.n:03d}"


# ---------------------------------------------------------------- API client

class CocApi:
    """A minimal client for the official Clash of Clans API (read-only; needs COC_API_TOKEN)."""
    def __init__(self, token: str | None = None, transport: httpx.BaseTransport | None = None,
                 base: str = API_BASE, timeout: float = 10.0):
        self.token = token if token is not None else os.environ.get("COC_API_TOKEN", "")
        self.client = httpx.Client(base_url=base, transport=transport, timeout=timeout,
                                   headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"})

    def _call(self, method: str, path: str, **kw) -> Any:
        if not self.token:
            raise SourceError("COC_API_TOKEN is not set (use the typed form or the cached snapshot)")
        try:
            r = self.client.request(method, path, **kw)
        except httpx.HTTPError as exc:
            raise SourceError(f"Supercell API unreachable: {exc.__class__.__name__}") from exc
        if r.status_code == 403:
            reason = (r.json() if r.headers.get("content-type", "").startswith("application/json") else {}).get("reason", "")
            if "privateWarLog" in reason or "notInWar" in reason:
                raise PrivateWarLog(reason)
            if reason == "accessDenied.invalidIp":
                raise SourceError("API key is bound to another IP address (renew it at developer.clashofclans.com)")
            raise SourceError(f"Supercell API refused the request ({reason or 403})")
        if r.status_code == 404:
            raise SourceError(f"not found: {path}")
        if r.status_code >= 400:
            raise SourceError(f"Supercell API error {r.status_code}")
        return r.json()

    def get_player(self, tag: str) -> dict:
        """A player's public profile."""
        return self._call("GET", f"/players/{quote(norm_tag(tag))}")

    def verify_player_token(self, tag: str, player_token: str) -> bool:
        """Whether a player's in-game API token matches the tag (proves account ownership without any password)."""
        data = self._call("POST", f"/players/{quote(norm_tag(tag))}/verifytoken", json={"token": player_token})
        return data.get("status") == "ok"

    def get_current_war(self, clan_tag: str) -> dict:
        """A clan's current war."""
        return self._call("GET", f"/clans/{quote(norm_tag(clan_tag))}/currentwar")

    def get_league_group(self, clan_tag: str) -> dict:
        """A clan's Clan War League group."""
        return self._call("GET", f"/clans/{quote(norm_tag(clan_tag))}/currentwar/leaguegroup")

    def get_league_war(self, war_tag: str) -> dict:
        """One Clan War League war."""
        return self._call("GET", f"/clanwarleagues/wars/{quote(norm_tag(war_tag))}")


# ---------------------------------------------------------------- JSON -> facts

def player_facts(player: dict, fetched_at: datetime, source: str, ids: Callable[[], str]) -> list[Fact]:
    """Account facts from a player profile: Town Hall, heroes, troops, spells and equipment levels."""
    status = "confirmed"
    out = [Fact(id=ids(), kind="account.town_hall", subject="Town Hall", value=int(player["townHallLevel"]),
                source=source, fetched_at=fetched_at, status=status)]
    for key, kind in (("heroes", "account.hero_level"), ("troops", "account.troop_level"),
                      ("spells", "account.spell_level"), ("heroEquipment", "account.equipment_level")):
        for item in player.get(key, []):
            if item.get("village", "home") != "home":
                continue
            out.append(Fact(id=ids(), kind=kind, subject=item["name"],
                            value={"level": item["level"], "max": item.get("maxLevel")},
                            source=source, fetched_at=fetched_at, status=status))
    return out


TYPED_KEYS = {"town_hall": "account.town_hall", "heroes": "account.hero_level", "troops": "account.troop_level",
              "spells": "account.spell_level", "equipment": "account.equipment_level"}


def typed_player_facts(form: dict, ids: Callable[[], str], when: datetime | None = None) -> list[Fact]:
    """Fallback when there is no API: the player types levels. Tagged 'typed', never 'official_api'."""
    when = when or utcnow()
    if "town_hall" not in form or not 1 <= int(form["town_hall"]) <= 20:
        raise SourceError("typed form needs town_hall between 1 and 20")
    out = [Fact(id=ids(), kind="account.town_hall", subject="Town Hall", value=int(form["town_hall"]),
                source="typed", fetched_at=when, status="confirmed")]
    for key in ("heroes", "troops", "spells", "equipment"):
        for name, level in (form.get(key) or {}).items():
            if not isinstance(level, int) or level < 1:
                raise SourceError(f"{key}.{name}: level must be a positive integer")
            out.append(Fact(id=ids(), kind=TYPED_KEYS[key], subject=name, value={"level": level, "max": None},
                            source="typed", fetched_at=when, status="confirmed"))
    return out


def war_facts(war: dict, fetched_at: datetime, ids: Callable[[], str], source="official_api:get_current_war") -> list[Fact]:
    """Facts about a clan's current war: state and timing."""
    out = [Fact(id=ids(), kind="war.state", subject="current war", value=war.get("state"), source=source,
                fetched_at=fetched_at, status="confirmed")]
    for key, label in (("preparationStartTime", "war.preparation_start"), ("startTime", "war.start"),
                       ("endTime", "war.end")):
        if war.get(key):
            out.append(Fact(id=ids(), kind=label, subject="current war", value=_coc_time(war[key]), source=source,
                            fetched_at=fetched_at, status="confirmed"))
    return out


def league_facts(group: dict, fetched_at: datetime, ids: Callable[[], str]) -> list[Fact]:
    """Facts about a Clan War League group: state, season and rounds."""
    rounds = group.get("rounds", [])
    return [Fact(id=ids(), kind="cwl.group", subject="Clan War League",
                 value={"state": group.get("state"), "season": group.get("season"), "rounds": len(rounds)},
                 source="official_api:get_league_group", fetched_at=fetched_at, status="confirmed")]


def player_entered_war_start(start: datetime, ids: Callable[[], str]) -> Fact:
    """REQ-SRC-003: private war log -> the player types when the war starts; tagged so nobody mistakes it for API data."""
    if start.tzinfo is None:
        raise SourceError("war start needs a time zone")
    return Fact(id=ids(), kind="war.start", subject="current war", value=start.isoformat(), source="player-entered",
                fetched_at=utcnow(), status="confirmed")


def _coc_time(s: str) -> str:
    """'20261204T151405.000Z' -> ISO-8601."""
    return datetime.strptime(s, "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=UTC).isoformat()


# ---------------------------------------------------------------- live with cache fallback

@dataclass
class SourceResult:
    """Account facts and where they came from: live API, cached copy or typed by the player."""
    facts: list[Fact]
    mode: str                         # live | cache | typed
    fetched_at: datetime
    age_s: float = 0.0
    warnings: list[str] = field(default_factory=list)


def cache_path(tag: str, cache_dir: Path = CACHE_DIR) -> Path:
    """Where the cached copy of a player's profile is kept."""
    return cache_dir / f"player_{norm_tag(tag)[1:]}.json"


def load_player(tag: str, api: CocApi | None = None, ids: Callable[[], str] | None = None,
                cache_dir: Path = CACHE_DIR, now: datetime | None = None) -> SourceResult:
    """A player's account facts from the official API, falling back to the last cached copy (labelled as cached)."""
    ids = ids or FactIds()
    now = now or utcnow()
    path = cache_path(tag, cache_dir)
    try:
        api = api or CocApi()
        player = api.get_player(tag)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"fetched_at": now.isoformat(), "player": player}, indent=1), encoding="utf-8")
        return SourceResult(player_facts(player, now, "official_api:get_player", ids), "live", now)
    except SourceError as exc:
        if not path.exists():
            raise SourceError(f"{exc}; and no cached snapshot for {tag}") from exc
        snap = json.loads(path.read_text(encoding="utf-8"))
        when = datetime.fromisoformat(snap["fetched_at"])
        age = (now - when).total_seconds()
        facts = player_facts(snap["player"], when, f"cache:official_api:get_player@{snap['fetched_at']}", ids)
        return SourceResult(facts, "cache", when, age, [f"live API failed ({exc}); using snapshot from "
                                                        f"{snap['fetched_at']} ({int(age // 60)} min old)"])
