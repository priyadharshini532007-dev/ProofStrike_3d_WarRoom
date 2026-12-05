"""
core/ledger.py - the Proof Ledger: SQLite tables for state + an append-only, SHA-256 hash-chained ledger.jsonl (M1).

In:   records from every agent (facts, claims, objections, votes, verdicts, plans, receipts, corrections,
      claim flips, run lifecycle, rules loads, image hashes, verify results), always through Ledger.append().
Out:  store/ledger.jsonl - one JSON object per line:
          {"seq", "ts", "run_id", "kind", "ref", "body", "prev_hash", "hash"}
          hash = sha256(canonical_json(line without "hash")); prev_hash of line 1 = 64 zeros.
      store/proofstrike.db - SQLite: ledger (mirror of every line), facts, claims, verdicts, receipts, runs, events.
      verify_chain(path) -> {"ok", "checked", "broken_at", "reason", "head"}: anyone can re-run it on a copy.
Used by: app/events.py (writes before broadcasting), agents/* (through the event bus), core/receipt.py,
         app/main.py (POST /api/ledger/verify), tools/tamper_demo.py, eval/*.

Write order: the jsonl line is written and fsynced first, then SQLite. On open, any jsonl lines missing from SQLite
(a crash between the two writes) are copied in, so the file is always the source of truth.

What the chain proves (wording used everywhere, guide W20c): the stored record has not been silently changed since it
was written. It does not prove the facts were right, or that whoever recorded them was honest.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.canonical import GENESIS_HASH, canonical_json, hash_record

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STORE = ROOT / "store"

# Must match contracts/events.schema.json $defs.ledger_appended.kind
KINDS = (
    "fact", "claim", "verdict", "receipt", "correction", "claim_flip", "run", "rules_load", "image",
    "objection", "vote", "plan", "ranges", "verify", "approval",
    "stage", "message", "tool", "tracks", "strategy", "simulation", "outcome", "decision", "world", "profile",
)

PROOF_WORDING = ("The hash chain proves the record was not changed after it was written. "
                 "It does not prove the facts were right or that the recorder was honest.")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ledger (
    seq INTEGER PRIMARY KEY, ts TEXT NOT NULL, run_id TEXT, kind TEXT NOT NULL, ref TEXT,
    body TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL UNIQUE);
CREATE INDEX IF NOT EXISTS ledger_run ON ledger(run_id);
CREATE INDEX IF NOT EXISTS ledger_ref ON ledger(ref);
CREATE TABLE IF NOT EXISTS facts (
    id TEXT PRIMARY KEY, run_id TEXT, kind TEXT, subject TEXT, value TEXT, source TEXT, fetched_at TEXT,
    status TEXT, detection TEXT, hash TEXT NOT NULL, seq INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS claims (
    id TEXT PRIMARY KEY, run_id TEXT, agent TEXT, template TEXT, body TEXT, hash TEXT NOT NULL, seq INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS verdicts (
    id TEXT PRIMARY KEY, run_id TEXT, claim_id TEXT, result TEXT, body TEXT, hash TEXT NOT NULL, seq INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS receipts (
    receipt_hash TEXT PRIMARY KEY, run_id TEXT, body TEXT, hash TEXT NOT NULL, seq INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT, mode TEXT, input_hash TEXT, rules_version TEXT,
    status TEXT, receipt_hash TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS events (
    run_id TEXT NOT NULL, seq INTEGER NOT NULL, type TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY (run_id, seq));
"""


class LedgerError(RuntimeError):
    """The ledger cannot be written or its chain is broken."""
    pass


def now_iso() -> str:
    """The current UTC time as an ISO 8601 string with milliseconds and a Z suffix."""
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def line_hash(line: dict) -> str:
    """Hash of one ledger line: everything except the 'hash' field itself."""
    return hash_record({k: v for k, v in line.items() if k != "hash"})


def verify_chain(path: str | os.PathLike, seen: list | None = None) -> dict:
    """Re-verify a ledger.jsonl file from scratch. Needs nothing but this function and the file.
    `seen`, when given, collects (seq, hash, prev_hash) of every line that passed.

    broken_at is the 1-based line number of the first line that fails (bad JSON, wrong seq, wrong prev_hash,
    or a hash that does not match its content)."""
    path = Path(path)
    prev = GENESIS_HASH
    checked = 0
    if not path.exists():
        return {"ok": True, "checked": 0, "broken_at": None, "reason": "empty ledger", "head": GENESIS_HASH}
    with path.open("r", encoding="utf-8") as fh:
        for n, raw in enumerate(fh, start=1):
            raw = raw.rstrip("\n")
            try:
                line = json.loads(raw)
            except json.JSONDecodeError as exc:
                return _broken(checked, n, f"line {n} is not valid JSON ({exc.msg})", prev)
            if not isinstance(line, dict) or "hash" not in line:
                return _broken(checked, n, f"line {n} has no hash field", prev)
            if line.get("seq") != n:
                return _broken(checked, n, f"line {n} has seq {line.get('seq')} (lines removed or reordered)", prev)
            if line.get("prev_hash") != prev:
                return _broken(checked, n, f"line {n} prev_hash does not match line {n - 1}'s hash", prev)
            if line_hash(line) != line["hash"]:
                return _broken(checked, n, f"line {n} content does not match its hash (edited after writing)", prev)
            if seen is not None:
                seen.append((n, line["hash"], prev))
            prev = line["hash"]
            checked += 1
    return {"ok": True, "checked": checked, "broken_at": None, "reason": "chain intact", "head": prev}


def _broken(checked: int, n: int, reason: str, head: str) -> dict:
    return {"ok": False, "checked": checked, "broken_at": n, "reason": reason, "head": head}


class _Rows:
    """The result of one statement, already read, so no cursor stays open once the connection is released."""

    def __init__(self, rows: list, rowcount: int, lastrowid: int | None):
        self._rows = iter(rows)
        self.rowcount, self.lastrowid = rowcount, lastrowid

    def __iter__(self):
        return self._rows

    def fetchone(self):
        return next(self._rows, None)

    def fetchall(self) -> list:
        return list(self._rows)


class _SharedDB:
    """The one SQLite connection, used by request threads and run threads. Python's sqlite3 does not make a shared
    connection safe by itself (concurrent reads returned missing rows and errors), so each statement runs and is read
    in full while holding the ledger's lock."""

    def __init__(self, path: Path, lock):
        self._lock = lock
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row

    def execute(self, sql: str, params=()) -> _Rows:
        with self._lock:
            cur = self._conn.execute(sql, params)
            return _Rows(cur.fetchall() if cur.description else [], cur.rowcount, cur.lastrowid)

    def executescript(self, script: str) -> None:
        with self._lock:
            self._conn.executescript(script)

    def commit(self) -> None:
        with self._lock:
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()


class Ledger:
    """One process-wide writer. Thread-safe; every append is one jsonl line + SQLite rows."""

    def __init__(self, store_dir: str | os.PathLike = DEFAULT_STORE):
        self.dir = Path(store_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.jsonl = self.dir / "ledger.jsonl"
        self.db_path = self.dir / "proofstrike.db"
        self._lock = threading.RLock()
        self.db = _SharedDB(self.db_path, self._lock)
        self._verified: tuple[str, dict] | None = None      # (digest of everything verify() reads, its result)
        self.db.executescript(SCHEMA_SQL)
        self.db.commit()
        self._seq, self._head = self._recover()

    # ------------------------------------------------------------ open / recover

    def _recover(self) -> tuple[int, str]:
        """Check the file chain, then copy any lines SQLite is missing. Refuses to open a broken chain."""
        result = verify_chain(self.jsonl)
        if not result["ok"]:
            raise LedgerError(f"ledger.jsonl is broken at line {result['broken_at']}: {result['reason']}")
        db_max = self.db.execute("SELECT COALESCE(MAX(seq), 0) FROM ledger").fetchone()[0]
        if db_max > result["checked"]:
            raise LedgerError(f"SQLite has {db_max} ledger rows but ledger.jsonl has {result['checked']} lines")
        if db_max < result["checked"]:
            for line in self.read_lines(after=db_max):
                self._index(line)
            self.db.commit()
        return result["checked"], result["head"]

    # ------------------------------------------------------------ writing

    def append(self, kind: str, body: Any, *, run_id: str | None = None, ref: str | None = None) -> dict:
        """Append one record. Returns the full line (with seq, prev_hash, hash)."""
        if kind not in KINDS:
            raise LedgerError(f"unknown ledger kind {kind!r}")
        with self._lock:
            line = {
                "seq": self._seq + 1,
                "ts": now_iso(),
                "run_id": run_id,
                "kind": kind,
                "ref": ref,
                "body": json.loads(canonical_json(body)),
                "prev_hash": self._head,
            }
            line["hash"] = line_hash(line)
            text = canonical_json(line)
            with self.jsonl.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(text + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            self._seq, self._head = line["seq"], line["hash"]
            self._index(line)
            self.db.commit()
            return line

    def _index(self, line: dict) -> None:
        body, kind = line["body"], line["kind"]
        self.db.execute(
            "INSERT OR IGNORE INTO ledger(seq, ts, run_id, kind, ref, body, prev_hash, hash) VALUES (?,?,?,?,?,?,?,?)",
            (line["seq"], line["ts"], line["run_id"], kind, line["ref"], canonical_json(body), line["prev_hash"],
             line["hash"]))
        h, s, run = line["hash"], line["seq"], line["run_id"]
        if kind in ("fact", "correction") and isinstance(body, dict) and "id" in body and "kind" in body:
            self.db.execute(
                "INSERT OR REPLACE INTO facts(id, run_id, kind, subject, value, source, fetched_at, status, detection,"
                " hash, seq) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (body["id"], run, body.get("kind"), body.get("subject"), canonical_json(body.get("value")),
                 body.get("source"), body.get("fetched_at"), body.get("status"),
                 canonical_json(body.get("detection")) if body.get("detection") is not None else None, h, s))
        elif kind == "claim":
            self.db.execute(
                "INSERT OR REPLACE INTO claims(id, run_id, agent, template, body, hash, seq) VALUES (?,?,?,?,?,?,?)",
                (body["id"], run, body.get("agent"), body.get("template"), canonical_json(body), h, s))
        elif kind == "verdict":
            self.db.execute(
                "INSERT OR REPLACE INTO verdicts(id, run_id, claim_id, result, body, hash, seq) VALUES (?,?,?,?,?,?,?)",
                (body["id"], run, body.get("claim"), body.get("result"), canonical_json(body), h, s))
        elif kind == "receipt":
            self.db.execute(
                "INSERT OR REPLACE INTO receipts(receipt_hash, run_id, body, hash, seq) VALUES (?,?,?,?,?)",
                (body["receipt_hash"], run, canonical_json(body), h, s))

    # ------------------------------------------------------------ runs and events (state, not chained)

    def upsert_run(self, run_id: str, **fields) -> None:
        """Create or update a run's row (status, hashes, timing)."""
        with self._lock:
            row = self.db.execute("SELECT run_id FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if row is None:
                self.db.execute("INSERT INTO runs(run_id) VALUES (?)", (run_id,))
            for key, value in fields.items():
                if key not in ("started_at", "finished_at", "mode", "input_hash", "rules_version", "status",
                               "receipt_hash", "error"):
                    raise LedgerError(f"unknown run field {key}")
                self.db.execute(f"UPDATE runs SET {key}=? WHERE run_id=?", (value, run_id))  # noqa: S608 - key checked against the allow-list above
            self.db.commit()

    def store_event(self, envelope: dict) -> None:
        """Store a broadcast event so a reconnecting client can replay it."""
        with self._lock:
            self.db.execute("INSERT INTO events(run_id, seq, type, body) VALUES (?,?,?,?)",
                            (envelope["run_id"], envelope["seq"], envelope["type"], canonical_json(envelope)))
            self.db.commit()

    def last_event_seq(self, run_id: str) -> int:
        """The highest event sequence number stored for a run (0 when none)."""
        return self.db.execute("SELECT COALESCE(MAX(seq),0) FROM events WHERE run_id=?", (run_id,)).fetchone()[0]

    def events(self, run_id: str, after: int = 0) -> list[dict]:
        """A run's stored events after a sequence number, in order."""
        rows = self.db.execute("SELECT body FROM events WHERE run_id=? AND seq>? ORDER BY seq", (run_id, after))
        return [json.loads(r["body"]) for r in rows]

    def runs(self) -> list[dict]:
        """All runs, newest first."""
        rows = self.db.execute("SELECT * FROM runs ORDER BY started_at DESC, run_id DESC")
        return [dict(r) for r in rows]

    def run(self, run_id: str) -> dict | None:
        """One run's row, or None."""
        row = self.db.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        return dict(row) if row else None

    # ------------------------------------------------------------ reading

    @property
    def head(self) -> str:
        """The hash of the latest ledger line."""
        return self._head

    @property
    def seq(self) -> int:
        """The sequence number of the latest ledger line."""
        return self._seq

    def read_lines(self, after: int = 0) -> Iterable[dict]:
        """Ledger lines from the JSONL file after a sequence number."""
        if not self.jsonl.exists():
            return []
        out = []
        with self._lock, self.jsonl.open("r", encoding="utf-8") as fh:     # never read a half-written line
            for raw in fh:
                line = json.loads(raw)
                if line["seq"] > after:
                    out.append(line)
        return out

    def line(self, seq: int) -> dict | None:
        """One ledger line by sequence number, or None."""
        row = self.db.execute("SELECT * FROM ledger WHERE seq=?", (seq,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["body"] = json.loads(d["body"])
        return d

    def by_hash(self, h: str) -> dict | None:
        """The ledger line with this hash, or None."""
        row = self.db.execute("SELECT seq FROM ledger WHERE hash=?", (h,)).fetchone()
        return self.line(row["seq"]) if row else None

    def fact(self, fact_id: str) -> dict | None:
        """The latest version of a fact, or None."""
        row = self.db.execute("SELECT * FROM facts WHERE id=?", (fact_id,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["value"] = json.loads(d["value"]) if d["value"] is not None else None
        d["detection"] = json.loads(d["detection"]) if d["detection"] else None
        return d

    def facts(self, run_id: str | None = None, prefix: str | None = None) -> list[dict]:
        """Facts, optionally of one run and one id prefix."""
        q, args = "SELECT id FROM facts WHERE 1=1", []
        if run_id is not None:
            q += " AND (run_id=? OR run_id IS NULL)"
            args.append(run_id)
        if prefix:
            q += " AND id LIKE ?"
            args.append(prefix + "%")
        return [self.fact(r["id"]) for r in self.db.execute(q + " ORDER BY id", args)]

    def verify(self) -> dict:
        """verify_chain on the live file, plus a cross-check that SQLite mirrors the same hashes.

        The result depends only on the file's bytes and SQLite's (seq, hash) pairs, so it is reused while a digest of
        exactly those is unchanged; any edit to either, however it is made, changes the digest and is checked again."""
        with self._lock:
            data = self.jsonl.read_bytes() if self.jsonl.exists() else b""
            mirror = {r["seq"]: r["hash"] for r in self.db.execute("SELECT seq, hash FROM ledger ORDER BY seq")}
            digest = hashlib.sha256(data)
            digest.update(repr(list(mirror.items())).encode())
            key = digest.hexdigest()
            if self._verified is None or self._verified[0] != key:
                lines: list[tuple[int, str, str]] = []
                result = verify_chain(self.jsonl, lines)
                if result["ok"]:
                    for seq, own, prev in lines:
                        if mirror.get(seq) != own:
                            result = _broken(seq - 1, seq, f"SQLite row {seq} differs from the file", prev)
                            break
                result["wording"] = PROOF_WORDING
                self._verified = (key, result)
            return dict(self._verified[1])

    def close(self) -> None:
        """Close the database connection."""
        self.db.close()


if __name__ == "__main__":
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else str(DEFAULT_STORE / "ledger.jsonl")
    print(json.dumps(verify_chain(target), indent=2))
    print(PROOF_WORDING)
