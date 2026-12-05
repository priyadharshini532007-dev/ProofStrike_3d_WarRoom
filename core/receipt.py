"""
core/receipt.py - one short hash that stands for a reviewed plan's whole proof (REQ-LED-006).

In:   a Ledger, a run id, the fact ids and verdict ids the plan relied on, the Rules Pack hash and the screenshot hash.
Out:  make_receipt(...) -> Receipt (core/schemas.py), appended to the ledger as kind "receipt";
      verify_receipt(ledger, receipt) -> {"ok", "problems"}: re-finds every fact/verdict line, re-hashes it and
      recomputes receipt_hash.
Used by: agents/loop.py (end of a run), app/main.py (/api/receipts/{hash}/verify), eval/*.

receipt_hash = sha256(canonical_json({"run_id", "fact_hashes", "verdict_hashes", "rules_hash", "image_hash"}))
where fact_hashes / verdict_hashes are the ledger line hashes of the latest line for each id, in id order.
Same wording limit as the ledger: it proves the record was not changed, not that the advice is right.
"""

from __future__ import annotations

from core.canonical import hash_record
from core.ledger import Ledger, line_hash
from core.schemas import Receipt


def receipt_hash(run_id: str, fact_hashes: list[str], verdict_hashes: list[str], rules_hash: str,
                 image_hash: str) -> str:
    """The receipt hash: one hash over the run's fact and verdict hashes, the rules hash, image and plan hash."""
    return hash_record({"run_id": run_id, "fact_hashes": fact_hashes, "verdict_hashes": verdict_hashes,
                        "rules_hash": rules_hash, "image_hash": image_hash})


def _latest_hash(ledger: Ledger, table: str, ident: str) -> str:
    row = ledger.db.execute(f"SELECT hash FROM {table} WHERE id=?", (ident,)).fetchone()  # noqa: S608 - table is "facts" or "verdicts" (callers below)
    if row is None:
        raise KeyError(f"{ident} is not in the ledger ({table})")
    return row["hash"]


def make_receipt(ledger: Ledger, run_id: str, fact_ids: list[str], verdict_ids: list[str], rules_hash: str,
                 image_hash: str, *, append: bool = True) -> tuple[Receipt, dict | None]:
    """Build a run's receipt from the latest hash of every fact and verdict it relied on."""
    fact_hashes = [_latest_hash(ledger, "facts", f) for f in sorted(set(fact_ids))]
    verdict_hashes = [_latest_hash(ledger, "verdicts", v) for v in sorted(set(verdict_ids))]
    rh = receipt_hash(run_id, fact_hashes, verdict_hashes, rules_hash, image_hash)
    receipt = Receipt(run_id=run_id, receipt_hash=rh, fact_hashes=fact_hashes, verdict_hashes=verdict_hashes,
                      rules_hash=rules_hash, image_hash=image_hash)
    line = ledger.append("receipt", receipt, run_id=run_id, ref=rh) if append else None
    return receipt, line


def verify_receipt(ledger: Ledger, receipt: Receipt | dict) -> dict:
    """Check that every hash in a receipt is still in the ledger and the receipt hash recomputes."""
    r = receipt if isinstance(receipt, Receipt) else Receipt.model_validate(receipt)
    problems = []
    for h in r.fact_hashes + r.verdict_hashes:
        line = ledger.by_hash(h)
        if line is None:
            problems.append(f"hash {h[:12]}... is not in the ledger")
            continue
        if line_hash({k: line[k] for k in ("seq", "ts", "run_id", "kind", "ref", "body", "prev_hash")}) != h:
            problems.append(f"ledger line {line['seq']} no longer matches its hash")
    if receipt_hash(r.run_id, r.fact_hashes, r.verdict_hashes, r.rules_hash, r.image_hash) != r.receipt_hash:
        problems.append("receipt_hash does not match its parts")
    chain = ledger.verify()
    if not chain["ok"]:
        problems.append(f"ledger chain broken at line {chain['broken_at']}: {chain['reason']}")
    return {"ok": not problems, "problems": problems, "chain": chain}
