"""tests_py/test_account.py + test_player_source - REQ-SRC-001..004 with a mocked API transport (no network)."""
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from sources import account as A

NOW = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)
PLAYER = {"tag": "#2PP", "name": "test", "townHallLevel": 14,
          "heroes": [{"name": "Archer Queen", "level": 90, "maxLevel": 95, "village": "home"},
                     {"name": "Battle Machine", "level": 30, "maxLevel": 35, "village": "builderBase"}],
          "troops": [{"name": "Balloon", "level": 9, "maxLevel": 10, "village": "home"}],
          "spells": [{"name": "Rage Spell", "level": 6, "maxLevel": 6, "village": "home"}],
          "heroEquipment": [{"name": "Giant Gauntlet", "level": 15, "maxLevel": 27}]}


def api_with(handler):
    return A.CocApi(token="test-token", transport=httpx.MockTransport(handler))


def ok_handler(req: httpx.Request):
    assert req.headers["Authorization"] == "Bearer test-token"
    p = req.url.raw_path.decode()
    if p.startswith("/v1/players/%232PP/verifytoken"):
        return httpx.Response(200, json={"status": "ok" if json.loads(req.content)["token"] == "good" else "invalid"})
    if p.startswith("/v1/players/%232PP"):
        return httpx.Response(200, json=PLAYER)
    if p.endswith("/currentwar/leaguegroup"):
        return httpx.Response(200, json={"state": "inWar", "season": "2026-12", "rounds": [{}, {}]})
    if p.endswith("/currentwar"):
        return httpx.Response(200, json={"state": "preparation", "preparationStartTime": "20261204T120000.000Z",
                                         "startTime": "20261205T120000.000Z", "endTime": "20261206T120000.000Z"})
    return httpx.Response(404)


def test_player_levels_from_api(tmp_path):
    res = A.load_player("#2pp", api_with(ok_handler), cache_dir=tmp_path, now=NOW)
    assert res.mode == "live"
    by = {(f.kind, f.subject): f for f in res.facts}
    assert by[("account.town_hall", "Town Hall")].value == 14
    assert by[("account.hero_level", "Archer Queen")].value["level"] == 90
    assert ("account.hero_level", "Battle Machine") not in by          # builder base is ignored
    assert all(f.source == "official_api:get_player" and f.id.startswith("F-") for f in res.facts)
    assert len({f.id for f in res.facts}) == len(res.facts)


def test_typed_fallback_tagged():
    facts = A.typed_player_facts({"town_hall": 13, "heroes": {"Archer Queen": 80}}, A.FactIds())
    assert {f.source for f in facts} == {"typed"} and facts[1].value["level"] == 80
    with pytest.raises(A.SourceError):
        A.typed_player_facts({"town_hall": 99}, A.FactIds())


def test_verify_player_token():
    api = api_with(ok_handler)
    assert api.verify_player_token("#2PP", "good") is True
    assert api.verify_player_token("#2PP", "bad") is False


def test_war_and_cwl_facts():
    api = api_with(ok_handler)
    ids = A.FactIds()
    w = A.war_facts(api.get_current_war("#2PP"), NOW, ids)
    assert [f.kind for f in w] == ["war.state", "war.preparation_start", "war.start", "war.end"]
    assert w[2].value == "2026-12-05T12:00:00+00:00"
    g = A.league_facts(api.get_league_group("#2PP"), NOW, ids)
    assert g[0].value["rounds"] == 2


def test_private_warlog():
    api = api_with(lambda r: httpx.Response(403, json={"reason": "accessDenied.privateWarLog"}))
    with pytest.raises(A.PrivateWarLog):
        api.get_current_war("#2PP")
    f = A.player_entered_war_start(datetime(2026, 12, 5, 12, tzinfo=timezone.utc), A.FactIds())
    assert f.source == "player-entered" and f.kind == "war.start"


def test_cache_fallback(tmp_path):
    A.load_player("#2PP", api_with(ok_handler), cache_dir=tmp_path, now=NOW)
    dead = api_with(lambda r: httpx.Response(403, json={"reason": "accessDenied.invalidIp"}))
    res = A.load_player("#2PP", dead, cache_dir=tmp_path, now=NOW + timedelta(hours=2))
    assert res.mode == "cache" and res.age_s == 7200
    assert res.facts[0].source.startswith("cache:official_api:get_player@") and "IP" in res.warnings[0]
    with pytest.raises(A.SourceError):
        A.load_player("#2PQ", dead, cache_dir=tmp_path, now=NOW)


def test_no_token_never_calls_network(tmp_path):
    calls = []
    api = A.CocApi(token="", transport=httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(200, json={})))
    with pytest.raises(A.SourceError):
        A.load_player("#2PP", api, cache_dir=tmp_path)
    assert calls == []
