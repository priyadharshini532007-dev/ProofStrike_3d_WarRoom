"""
tools/tamper_demo.py - the judge demo for REQ-LED-005: edit one line of a COPY of ledger.jsonl and show verify fails there.

In:   --ledger store/ledger.jsonl (default), --line N (default: the middle line), --out (default: a temp copy).
Out:  prints verify_chain on the original (ok) and on the edited copy (broken_at == N). Never touches the original.
Used by: the demo ("edit one line, press Verify"), tests_py/test_ledger.py::test_tamper_copy.
"""
import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.ledger import PROOF_WORDING, verify_chain  # noqa: E402


def tamper(src: Path, line_no: int | None, out: Path) -> dict:
    lines = src.read_text(encoding="utf-8").splitlines()
    if not lines:
        raise SystemExit("ledger is empty; run a pipeline first")
    n = line_no or (len(lines) + 1) // 2
    record = json.loads(lines[n - 1])
    body = record["body"]
    # Change one value inside the body, the way someone "fixing" history would.
    if isinstance(body, dict) and "value" in body and isinstance(body["value"], (int, float)):
        body["value"] = body["value"] + 1
    elif isinstance(body, dict) and "result" in body:
        body["result"] = "accepted" if body["result"] != "accepted" else "struck"
    else:
        record["body"] = {"tampered": True, "was": body}
    lines[n - 1] = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"edited_line": n, "original": verify_chain(src), "tampered": verify_chain(out)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default="store/ledger.jsonl")
    ap.add_argument("--line", type=int)
    ap.add_argument("--out")
    a = ap.parse_args()
    src = Path(a.ledger)
    if not src.exists():
        raise SystemExit(f"{src} does not exist yet: run a pipeline (or tools/record_run.py) first")
    out = Path(a.out) if a.out else Path(tempfile.mkdtemp()) / "ledger_tampered.jsonl"
    if out.resolve() == src.resolve():
        raise SystemExit("refusing to edit the original ledger")
    shutil.copyfile(src, out) if not out.exists() else None
    res = tamper(src, a.line, out)
    print(json.dumps(res, indent=2))
    print(PROOF_WORDING)
    ok = res["original"]["ok"] and not res["tampered"]["ok"] and res["tampered"]["broken_at"] == res["edited_line"]
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
