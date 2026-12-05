"""tests_py/conftest.py - shared fixtures: repo root on sys.path, a fresh ledger in a temp folder."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PROOFSTRIKE_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")     # TestClient's host

from core.ledger import Ledger  # noqa: E402


@pytest.fixture
def ledger(tmp_path):
    led = Ledger(tmp_path / "store")
    yield led
    led.close()
