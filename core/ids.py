"""
core/ids.py - per-run id allocation: B-001 (base map), C-001 (claims), V-001 (verdicts), F-001 (account facts).

In:   a Ledger (to continue numbering after facts already recorded) or nothing (fresh numbering).
Out:  RunIds.next("B") -> "B-001", ...
Used by: agents/loop.py, agents/scout.py, agents/tactician.py, agents/critic.py, core/gate.py.
Ids are unique across the whole ledger (facts/claims/verdicts tables), not just one run, so a cited id always names
exactly one record.
"""
from __future__ import annotations

import threading


class RunIds:
    """Sequential ids per run (B-001, C-001, V-001 ...), continuing from what the ledger already holds."""
    TABLE = {"B": "facts", "F": "facts", "T": "facts", "C": "claims", "V": "verdicts"}

    def __init__(self, ledger=None):
        self._n: dict[str, int] = {}
        self._lock = threading.Lock()
        if ledger is not None:
            for p, table in self.TABLE.items():
                rows = ledger.db.execute(f"SELECT id FROM {table} WHERE id LIKE ?", (p + "-%",)).fetchall()  # noqa: S608 - table from the fixed TABLE map
                self._n[p] = max([int(r[0].split("-")[1]) for r in rows] + [0])

    def next(self, prefix: str) -> str:
        """The next id for a prefix, thread-safe."""
        with self._lock:
            self._n[prefix] = self._n.get(prefix, 0) + 1
            return f"{prefix}-{self._n[prefix]:03d}"

    def fn(self, prefix: str):
        """A function that returns the next id for a prefix."""
        return lambda: self.next(prefix)
