"""
core/canonical.py - one way to turn a record into bytes, so every hash in Proofstrike is reproducible.

In:   any JSON-able Python value (dicts, lists, str, int, float, bool, None, datetime, tuples, pydantic models).
Out:  canonical_json(value) -> str, sha256_hex(bytes|str) -> 64 hex chars, hash_record(value) -> sha256 of canonical JSON.
Used by: core/ledger.py (chain hashes), core/receipt.py, rules/load_rules.py (rules hash), agents/scout.py (image hash),
         agents/llm.py (cache keys), frontend/src/ledger/verifyChain.ts (same rules, same test vectors in
         contracts/ledger_vectors.json).

Canonical form: UTF-8 JSON, keys sorted, no spaces (separators "," and ":"), non-ASCII kept as is,
datetimes as ISO-8601 strings, tuples as lists. Numbers are written exactly as JavaScript's JSON.stringify writes them
(90.0 -> "90", 1.5e-07 -> "1.5e-7"), so the browser verifier gets byte-identical text. Integers must stay within
+/-2**53 so JavaScript holds them exactly.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime
from json.encoder import encode_basestring  # json.dumps(s, ensure_ascii=False) without its overhead
from typing import Any

GENESIS_HASH = "0" * 64


def _plain(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return _plain(value.model_dump(mode="json"))
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
        raise ValueError("NaN and infinity cannot be hashed canonically")
    return value


MAX_SAFE_INT = 2 ** 53 - 1


def js_number(x: float | int) -> str:
    """Number.prototype.toString for finite numbers (what JSON.stringify uses)."""
    if isinstance(x, bool):
        raise TypeError("bool is not a number here")
    if isinstance(x, int):
        if abs(x) > MAX_SAFE_INT:
            raise ValueError(f"integer {x} is outside JavaScript's safe range")
        return str(x)
    if x == 0:
        return "0"
    sign = "-" if x < 0 else ""
    s = repr(abs(x))                         # shortest round-trip digits, same digits JS picks
    mant, _, exp = s.partition("e")
    whole, _, frac = mant.partition(".")
    digits = (whole + frac).lstrip("0")
    n = len(whole) + (int(exp) if exp else 0) - (len(whole + frac) - len((whole + frac).lstrip("0")))
    digits = digits.rstrip("0") or "0"
    k = len(digits)
    if k <= n <= 21:
        out = digits + "0" * (n - k)
    elif 0 < n <= 21:
        out = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        out = "0." + "0" * (-n) + digits
    else:
        e = n - 1
        out = digits[0] + ("." + digits[1:] if k > 1 else "") + "e" + ("+" if e > 0 else "-") + str(abs(e))
    return sign + out


def _encode(v: Any) -> str:
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, (int, float)):
        return js_number(v)
    if isinstance(v, str):
        return encode_basestring(v)
    if isinstance(v, list):
        return "[" + ",".join(_encode(i) for i in v) + "]"
    if isinstance(v, dict):
        return "{" + ",".join(encode_basestring(k) + ":" + _encode(v[k]) for k in sorted(v)) + "}"
    raise TypeError(f"cannot hash {type(v).__name__}")


def canonical_json(value: Any) -> str:
    """Canonical JSON (sorted keys, fixed number formatting) so equal records always hash the same."""
    return _encode(_plain(value))


def sha256_hex(data: bytes | str) -> str:
    """SHA-256 of bytes or UTF-8 text, as hex."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def hash_record(value: Any) -> str:
    """SHA-256 of a record's canonical JSON."""
    return sha256_hex(canonical_json(value))
