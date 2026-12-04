# Security Policy

## Design
- **Read-only.** Proofstrike never taps, automates, overlays or reads game memory, and never asks for a game login.
- **Secrets.** Keys live only in `.env` (git-ignored). `.env.example` lists the names. `tools/forbidden_scan.py` checks the repo for secrets and forbidden behaviour in CI.
- **Integrity.** Every decision is recorded in a SHA-256 hash-linked ledger that anyone can re-verify.
- **Independent review.** A second model from a different provider re-checks claims; deterministic code makes the final call.
- **Untrusted input.** Uploaded screenshots and retrieved text are treated as data, never as instructions.

## Supply chain
CI runs `pip-audit` and `npm audit --audit-level=high` on every push and pull request.

## Reporting a vulnerability
Open a private security advisory on this repository (Security tab, "Report a vulnerability"). Please do not open a public issue for security problems.
