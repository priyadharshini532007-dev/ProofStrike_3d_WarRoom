"""tests_py/test_rules_pack.py - REQ-RULE-001/002/003."""
import pytest
import yaml

from rules import load_rules as L


def test_every_entry_has_source_and_date_rules():
    p = L.load()
    for rid, e in p.entries.items():
        assert e["sources"] and all(s["url"] for s in e["sources"]), rid
        assert e["valid_from"], rid
        if e["status"] == "confirmed":
            assert all(s["read"] for s in e["sources"]), rid
        if e["status"] == "provisional":            # honest: not read yet, so no fake date
            assert all(s["read"] is None for s in e["sources"]), rid


def test_footprints_match_scene_contract():
    assert L.footprint_mismatches(L.load()) == []


def test_contested():
    p = L.load()
    e = p.entries["R-041"]
    assert e["status"] == "contested" and len(e["sources"]) == 3 and e["safe_side"] is False
    assert p.facts["R-041"].status == "contested"


def test_hash_and_staleness(tmp_path):
    p = L.load()
    assert len(p.hash) == 64 and p.stale_banner is None
    assert L.load(latest_game_update="2099-01").stale_banner.startswith("Rules Pack may be out of date")
    assert L.load(latest_game_update=p.game_update_seen).stale_banner is None
    copy = tmp_path / "r.yaml"
    copy.write_text(p.path.read_text(encoding="utf-8").replace("value: 9,", "value: 8,", 1), encoding="utf-8")
    assert L.load(copy).hash != p.hash


def test_lookups():
    p = L.load()
    assert p.range_of("cannon")[0] == 9
    assert p.min_range_of("generic_defense")[0] == 4
    assert p.max_count("inferno_tower", 13)[0] == 3
    assert p.range_of("clan_castle")[2] == "contested"
    assert p.range_of("town_hall")[2] == "unknown"
    assert p.max_count("inferno_tower", 12)[0] == 3
    assert p.max_count("archer_tower", 9)[0] == 6
    assert p.range_of("dragon_statue") == (None, None, "unknown")


def test_bad_pack_rejected(tmp_path):
    bad = {"pack": {"name": "x", "version": "v", "game_update_seen": "2026-11", "valid_from": "2026-12-04"},
           "rules": [{"id": "R-900", "rule": "range", "subject": "x", "value": 1, "status": "confirmed",
                      "valid_from": "2026-12-04", "sources": [{"url": "u", "read": None}]}]}
    f = tmp_path / "bad.yaml"
    f.write_text(yaml.safe_dump(bad), encoding="utf-8")
    with pytest.raises(L.RulesError):
        L.load(f)


def test_record_rules(ledger):
    p = L.load()
    L.record_rules(ledger, p)
    assert ledger.fact("R-010")["status"] == "confirmed"
    assert ledger.fact("R-016")["status"] == "contested"
    n = ledger.seq
    L.record_rules(ledger, p)                       # same file: only the rules_load line is added
    assert ledger.seq == n + 1 and ledger.verify()["ok"]
