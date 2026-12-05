# Security

Proofstrike is a local, read-only analysis tool. This page lists what it protects, how, and what it does not claim.

## Never handled
- No game passwords, e-mail one-time codes or game logins are asked for, stored or forwarded. A profile is a local
  display name protected by a local passphrase (never the game's password); a player tag is only a reference id.
- No input events, automation or memory reading against the game (`tools/forbidden_scan.py` checks the code base).

## Controls
| Threat | Control | Where |
|---|---|---|
| Secrets in the repo | Keys only in git-ignored `.env`; session key in git-ignored `store/session.key`; CI scans for secrets | `.gitignore`, `tools/forbidden_scan.py` |
| Signing in as someone else | A passphrase per profile (8-128 characters), stored only as a salted scrypt hash (n=2^14, r=8, p=1), compared in constant time, never logged or written to the ledger; 5 wrong tries a minute pause that profile's sign-in (429) | `app/profiles.py` |
| Session theft / forgery | HMAC-SHA256 signed cookie, HttpOnly, SameSite=Strict, 14-day expiry, `Secure` behind HTTPS (`PROOFSTRIKE_SECURE_COOKIES=1`); signing out ends every session of the profile on every device (session generation), so a copied cookie stops working | `app/profiles.py` |
| Reading others' data | Runs, events, facts, explanations, callouts, receipts, the strategy model and agent statistics need a session and only show the profile's own runs (403 otherwise); other profiles' ledger lines are returned as hashes only, so the chain still verifies in the browser without revealing them | `app/ownership.py`, `app/main.py`, `app/events.py` |
| Cross-site requests | SameSite=Strict cookie; CORS limited to the local web app origin, GET/POST/DELETE, `Content-Type` only | `app/main.py` |
| Changing others' data | Starting runs, comparisons, approvals, corrections, replans, outcomes and worlds need a signed session; worlds are private to their profile; only a run's starter profile can change it | `app/profiles.py`, `app/ownership.py` |
| DNS rebinding | Only listed Host names are answered (`PROOFSTRIKE_ALLOWED_HOSTS`) | `app/security.py` |
| Malicious uploads | Size read-limited (15 MB images, 200 MB video) without buffering more; images checked by magic bytes; names and chat blurred before analysis | `app/security.py`, `vision/redact.py` |
| Malformed input | Pydantic models; untrusted form JSON parsed and shape-checked (422, never 500) | `app/main.py` |
| Flooding | Per-IP sliding-window rate limit on writes (240/min) and analysis runs (20/min), not reset by dropping the cookie; 429 + Retry-After | `app/security.py` |
| Clickjacking, sniffing, caching | `X-Frame-Options: DENY`, CSP `default-src 'none'`, `nosniff`, `no-referrer`, `Cache-Control: no-store` on the API | `app/security.py` |
| Tampering with the record | Append-only SHA-256 hash chain; anyone can re-verify it in the browser | `core/ledger.py` |
| Engine hang / crash | Game engine runs in a separate Node process with a timeout; a hung process is killed, never reused | `sim/engine.py` |
| Vulnerable dependencies | Pinned versions (`requirements.txt`, `package-lock.json`); `pip-audit` and `npm audit` in CI; Dependabot weekly | `.github/workflows/ci.yml` |

## Not claimed
- Profiles made before passphrases existed have none; the first sign-in to such a profile sets it. Anyone who reaches
  the API before the owner could claim it. New profiles always have one. Findings: `docs/SECURITY_AUDIT.md`.
- Local passphrases only: no multi-factor sign-in, no account recovery (a forgotten passphrase means a new profile).
- The ledger proves the record was not changed after it was written, not that the facts were right.
- Rate limits are in memory, per process: fine for one local user, not a multi-tenant service.
- The API is meant for localhost. Exposing it on a network needs HTTPS, `PROOFSTRIKE_SECRET` and
  `PROOFSTRIKE_SECURE_COOKIES=1` set. No penetration test or third-party review has been done.

## Reporting
Open a private security advisory on the repository rather than a public issue.
