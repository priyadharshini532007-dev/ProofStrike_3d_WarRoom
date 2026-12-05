"""
tools/set_passphrase.py - set a profile's passphrase on the computer that runs Proofstrike.

The web sign-in refuses a profile made before passphrases existed (docs/SECURITY_AUDIT.md, finding 12), so nobody can
claim one over the network: its owner sets the passphrase here, which needs access to the store. With --replace it also
resets a forgotten passphrase. The passphrase is typed at a hidden prompt (never a command-line argument, so it stays
out of shell history) and stored only as a salted scrypt hash; every existing session of the profile is signed out.
It opens only the SQLite database, never the ledger, so it is safe while the server runs.

Run: python -m tools.set_passphrase P-0123456789 [--store store] [--replace]
"""
import argparse
import getpass
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.profiles import MIN_PASSPHRASE, set_passphrase  # noqa: E402


def main(argv: list[str] | None = None, ask=getpass.getpass) -> int:
    """Prompt twice for the new passphrase and store it. Returns 0 when set, 2 when nothing changed."""
    ap = argparse.ArgumentParser(description="Set a profile's passphrase on the computer that runs Proofstrike.")
    ap.add_argument("profile_id", help="the profile's id, e.g. P-0123456789 (shown in the sign-in error)")
    ap.add_argument("--store", type=Path, default=ROOT / "store", help="the store folder (default: ./store)")
    ap.add_argument("--replace", action="store_true", help="replace a passphrase the profile already has")
    a = ap.parse_args(argv)
    db_path = a.store / "proofstrike.db"
    if not db_path.is_file():
        print(f"no Proofstrike database at {db_path}", file=sys.stderr)
        return 2
    db = sqlite3.connect(db_path)
    try:
        try:
            row = db.execute("SELECT name, pass_hash FROM profiles WHERE id=?", (a.profile_id,)).fetchone()
        except sqlite3.OperationalError as e:      # a store older than passphrases: the server upgrades it when it starts
            print(f"this store needs upgrading first ({e}): start Proofstrike once, then run this again", file=sys.stderr)
            return 2
        if not row:
            print(f"no profile {a.profile_id} in {a.store}", file=sys.stderr)
            return 2
        if row[1] and not a.replace:
            print(f"{row[0]} already has a passphrase; add --replace to change it", file=sys.stderr)
            return 2
        first = ask(f"New passphrase for {row[0]} ({MIN_PASSPHRASE} characters or more): ")
        if len(first) < MIN_PASSPHRASE:
            print(f"too short: a passphrase needs at least {MIN_PASSPHRASE} characters; nothing changed", file=sys.stderr)
            return 2
        if ask("Type it again: ") != first:
            print("the two entries differ; nothing changed", file=sys.stderr)
            return 2
        set_passphrase(db, a.profile_id, first)
    finally:
        db.close()
    print(f"passphrase set for {row[0]}; every session it had is signed out")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
