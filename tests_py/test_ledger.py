"""tests_py/test_ledger.py - REQ-LED-001/002/003/005/006: storage, chain links, verify, tamper on a copy, receipts."""
import json
from datetime import datetime, timezone

import pytest

from core.canonical import GENESIS_HASH, canonical_json, hash_record
from core.ledger import Ledger, LedgerError, line_hash, verify_chain
from core.receipt import make_receipt, verify_receipt
from core.schemas import Fact, Verdict
from tools.tamper_demo import tamper

T0 = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)


def fact(i, value=90):
    return Fact(id=f"F-{i:03d}", kind="account.hero_level", subject="Archer Queen", value=value,
                source="typed", fetched_at=T0, status="confirmed")


def verdict(i, claim="C-001", result="struck"):
    return Verdict(id=f"V-{i:03d}", claim=claim, template_expr="count(air_defense, bottom) = 3",
                   recomputed="count(air_defense, bottom) = 0", code_check="disagree", result=result,
                   reason="no air_defense facts in 'bottom'", checked_facts=["B-112"])


def test_sqlite_stores_every_record_kind(ledger):
    ledger.append("fact", fact(1), run_id="R-20261204-0001", ref="F-001")
    ledger.append("claim", {"id": "C-001", "agent": "tactician", "template": "count", "args": {}, "cites": [],
                            "text": "x"}, run_id="R-20261204-0001", ref="C-001")
    ledger.append("verdict", verdict(1), run_id="R-20261204-0001", ref="V-001")
    assert ledger.fact("F-001")["value"] == 90
    assert ledger.db.execute("SELECT COUNT(*) FROM claims").fetchone()[0] == 1
    assert ledger.db.execute("SELECT result FROM verdicts WHERE id='V-001'").fetchone()[0] == "struck"


def test_chain_links(ledger):
    lines = [ledger.append("fact", fact(i)) for i in range(1, 6)]
    assert lines[0]["prev_hash"] == GENESIS_HASH
    for a, b in zip(lines, lines[1:]):
        assert b["prev_hash"] == a["hash"]
        assert b["seq"] == a["seq"] + 1
    for raw, line in zip(ledger.jsonl.read_text(encoding="utf-8").splitlines(), lines):
        stored = json.loads(raw)
        assert stored == line
        assert line_hash(stored) == stored["hash"]


def test_verify_ok_and_tamper(ledger):
    for i in range(1, 8):
        ledger.append("fact", fact(i))
    assert ledger.verify()["ok"] and ledger.verify()["checked"] == 7
    rows = ledger.jsonl.read_text(encoding="utf-8").splitlines()
    rec = json.loads(rows[3])
    rec["body"]["value"] = 99                       # hand edit of line 4
    rows[3] = json.dumps(rec)
    ledger.jsonl.write_text("\n".join(rows) + "\n", encoding="utf-8")
    res = verify_chain(ledger.jsonl)
    assert not res["ok"] and res["broken_at"] == 4 and res["checked"] == 3


def test_verify_catches_deleted_and_recomputed_line(ledger):
    for i in range(1, 5):
        ledger.append("fact", fact(i))
    rows = ledger.jsonl.read_text(encoding="utf-8").splitlines()
    del rows[1]                                     # remove line 2
    ledger.jsonl.write_text("\n".join(rows) + "\n", encoding="utf-8")
    assert verify_chain(ledger.jsonl)["broken_at"] == 2


def test_edit_with_recomputed_hash_breaks_next_link(tmp_path):
    led = Ledger(tmp_path / "s")
    for i in range(1, 5):
        led.append("fact", fact(i))
    led.close()
    path = tmp_path / "s" / "ledger.jsonl"
    rows = [json.loads(r) for r in path.read_text(encoding="utf-8").splitlines()]
    rows[1]["body"]["value"] = 120
    rows[1]["hash"] = line_hash(rows[1])
    path.write_text("\n".join(canonical_json(r) for r in rows) + "\n", encoding="utf-8")
    res = verify_chain(path)
    assert res["broken_at"] == 3 and "prev_hash" in res["reason"]


def test_refuses_to_open_broken_chain_and_sqlite_mismatch(tmp_path):
    led = Ledger(tmp_path / "s")
    led.append("fact", fact(1))
    led.append("fact", fact(2))
    led.db.execute("UPDATE ledger SET hash='x' WHERE seq=2")
    led.db.commit()
    assert not led.verify()["ok"]
    led.close()
    path = tmp_path / "s" / "ledger.jsonl"
    path.write_text(path.read_text(encoding="utf-8").replace('"value":90', '"value":91', 1), encoding="utf-8")
    with pytest.raises(LedgerError):
        Ledger(tmp_path / "s")


def test_recovers_lines_missing_from_sqlite(tmp_path):
    led = Ledger(tmp_path / "s")
    led.append("fact", fact(1))
    led.append("fact", fact(2))
    led.db.execute("DELETE FROM ledger WHERE seq=2")
    led.db.execute("DELETE FROM facts WHERE id='F-002'")
    led.db.commit()
    led.close()
    led = Ledger(tmp_path / "s")
    assert led.seq == 2 and led.fact("F-002") is not None and led.verify()["ok"]
    led.close()


def test_unknown_kind_rejected(ledger):
    with pytest.raises(LedgerError):
        ledger.append("gossip", {})


def test_tamper_copy(ledger, tmp_path):
    for i in range(1, 10):
        ledger.append("fact", fact(i))
    out = tmp_path / "copy.jsonl"
    original_text = ledger.jsonl.read_text(encoding="utf-8")
    res = tamper(ledger.jsonl, 6, out)
    assert res["original"]["ok"]
    assert res["tampered"]["broken_at"] == 6
    assert ledger.jsonl.read_text(encoding="utf-8") == original_text    # original untouched


def test_receipt_roundtrip_and_tamper(ledger):
    run = "R-20261204-0001"
    for i in range(1, 4):
        ledger.append("fact", fact(i), run_id=run, ref=f"F-{i:03d}")
    ledger.append("verdict", verdict(1), run_id=run, ref="V-001")
    rules_hash, image_hash = hash_record("rules"), hash_record("image")
    receipt, line = make_receipt(ledger, run, ["F-001", "F-002", "F-003"], ["V-001"], rules_hash, image_hash)
    assert line["kind"] == "receipt" and len(receipt.fact_hashes) == 3
    assert verify_receipt(ledger, receipt)["ok"]
    bad = receipt.model_copy(update={"rules_hash": hash_record("other rules")})
    assert not verify_receipt(ledger, bad)["ok"]


def test_vectors_file_matches(tmp_path):
    """contracts/ledger_vectors.json is shared with the browser verifier (REQ-LED-004); keep it in step."""
    from pathlib import Path
    vec = json.loads((Path(__file__).resolve().parent.parent / "contracts" / "ledger_vectors.json").read_text("utf-8"))
    for case in vec["canonical"]:
        assert canonical_json(case["value"]) == case["json"]
        assert hash_record(case["value"]) == case["sha256"]
    prev = GENESIS_HASH
    for line in vec["chain"]:
        assert line["prev_hash"] == prev and line_hash(line) == line["hash"]
        prev = line["hash"]
