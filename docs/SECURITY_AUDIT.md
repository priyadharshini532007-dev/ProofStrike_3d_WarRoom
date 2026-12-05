# Security audit (2026-12-05)

Scope: this repository, read by hand and exercised by tests. No penetration test, no third-party review.
Controls are listed in [SECURITY.md](../SECURITY.md); this file is about findings.

| # | Severity | Finding | State |
|---|---|---|---|
| 1 | High if exposed on a network | No authentication: `GET /api/profiles` lists profiles and `POST /api/session` signs in to any of them by id | **Open.** Acceptable only for a single-user localhost app |
| 2 | Medium | Runs, events, facts and ledger lines are readable by anyone who can reach the API; ledger lines include profile display names and player tags | Open, by design of browser-side chain verification |
| 3 | Medium | A foreign web page could reach a localhost API by DNS rebinding | Fixed: Host allow-list (`PROOFSTRIKE_ALLOWED_HOSTS`) |
| 4 | Medium | Another profile could approve, correct, replan or report on a run | Fixed against mistakes (owner check); not against an attacker, see 1 |
| 5 | Medium | The comparison endpoint spent a model call without a session | Fixed: needs a profile |
| 6 | Medium | Parallel reads corrupted results of the shared database connection | Fixed: every statement runs under one lock |
| 7 | Low | `POST /api/ledger/verify` with a run id appends a line without a session (rate limited) | Open |
| 8 | Low | `POST /api/account` calls the official API without a session (rate limited) | Open |
| 9 | Low | Rate limits live in memory and are keyed by cookie or IP, so a client can reset them by dropping the cookie | Open |
| 10 | Low | Video decoding has a size limit but no decode time or frame budget review | Open |

## Checks run
- `ruff check .` with the security (S) rules: clean.
- `python tools/forbidden_scan.py`: clean (no input sending, no memory reading, no secrets, `.env` ignored).
- `npm audit`: 0 known vulnerabilities.
- `pip-audit`: **not run here** (not installed); configured in CI, whose result was not inspected.

## Before any network deployment
Add real authentication, restrict reads by owner, put TLS in front, set `PROOFSTRIKE_SECRET` and
`PROOFSTRIKE_SECURE_COOKIES=1`, and move rate limiting to a shared store. Production readiness is not claimed.
