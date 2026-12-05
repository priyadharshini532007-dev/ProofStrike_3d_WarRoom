"""
frontend/e2e/serve_backend.py - the real backend for the browser tests, on a throwaway store that is deleted on exit.
Run by playwright.config.ts (port 8011); never touches store/ or any profile on this machine.
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ["PROOFSTRIKE_NO_APP"] = "1"          # do not build the module-level app on the real store

import uvicorn  # noqa: E402

from app.main import create_app  # noqa: E402

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        uvicorn.run(create_app(Path(tmp)), host="127.0.0.1", port=int(os.environ.get("E2E_API_PORT", "8011")), log_level="warning")
