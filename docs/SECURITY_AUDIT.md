# Security audit (2026-12-05)

Scope: this repository, read by hand and exercised by tests. No penetration test, no third-party review.
Controls are listed in [SECURITY.md](../SECURITY.md); this file is about findings.

| # | Severity | Finding | State |
|---|---|---|---|
| 1 | High if exposed on a network | No authentication: `GET /api/profiles` lists profiles and `POST /api/session` signs in to any of them by id | **Fixed:** a passphrase per profile (scrypt hash, constant-time check, 5 wrong tries a minute); the profile list no longer shows player tags (`tests_py/test_security.py`) |
| 2 | Medium | Runs, events, facts and ledger lines are readable by anyone who can reach the API; ledger lines include profile display names and player tags | **Fixed:** every read needs a session and shows only the profile's own runs (403); other profiles' ledger lines are returned as hashes only, so the chain still verifies (`test_nobody_else_can_read_a_run`) |
| 3 | Medium | A foreign web page could reach a localhost API by DNS rebinding | Fixed: Host allow-list (`PROOFSTRIKE_ALLOWED_HOSTS`) |
| 4 | Medium | Another profile could approve, correct, replan or report on a run | Fixed: owner check, now backed by passphrase sign-in |
| 5 | Medium | The comparison endpoint spent a model call without a session | Fixed: needs a profile |
| 6 | Medium | Parallel reads corrupted results of the shared database connection | Fixed: every statement runs under one lock |
| 7 | Low | `POST /api/ledger/verify` with a run id appends a line without a session (rate limited) | Fixed: needs a session, and the run's owner |
| 8 | Low | `POST /api/account` calls the official API without a session (rate limited) | Fixed: needs a session |
| 9 | Low | Rate limits live in memory and are keyed by cookie or IP, so a client can reset them by dropping the cookie | Fixed: keyed by IP (`test_rate_limit_is_not_reset_by_dropping_the_cookie`); still in memory, per process |
| 10 | Low | Video decoding had a size limit but no frame-size or time budget: a crafted clip with huge frames could hold gigabytes in memory | Fixed: frames larger than 4096 px a side are refused before decoding, sampling stops at a 20 s budget (said in the provenance), frames are kept only when tracking needs them (`test_oversized_frames_are_refused_before_decoding`, `test_decoding_stops_at_the_time_budget_and_says_so`) |
| 11 | Medium | Signing out only deleted the cookie: a copied cookie stayed valid for 14 days | Fixed: signing out bumps the profile's session generation (`test_signing_out_ends_the_session_everywhere`) |
| 12 | Low | Profiles made before passphrases existed are claimed by whoever signs in to them first | Fixed: the web sign-in refuses such a profile (403) and sets nothing; its owner sets the passphrase on the computer that runs Proofstrike with `python -m tools.set_passphrase <id>`, which also resets a forgotten one and signs out every session (`test_profiles_need_their_passphrase_and_old_ones_are_claimed_only_on_this_computer`, `test_the_passphrase_tool_changes_nothing_unless_every_check_passes`) |
| 13 | Medium | pillow 12.1.1 and python-multipart 0.0.22 had known vulnerabilities (`pip-audit`: 87 advisories) | Fixed in `requirements.txt` (pillow 13.0.0, python-multipart 0.0.31); CI's `pip-audit` checks it |
| 15 | Info | Agent profiles (`GET /api/agents`, `/api/agents/{key}`) had to be readable before sign-in so the cover page can describe the seven agents | By design: without a session only the fixed descriptions are returned (`signed_in: false`, 0 runs, no history); activity, counts and history come only from the signed-in profile's own runs (`test_nobody_else_can_read_a_run`) |
| 16 | Low | The built frontend had no Content-Security-Policy, and the event validator compiled code at run time (`new Function`), so a strict policy would have broken it | Fixed: a strict CSP is written into the built page (no eval, no inline script, same origin only); the validator is generated at build time (`scripts/build_validator.mjs`); the browser tests fail on any CSP violation |
| 17 | Low | Cross-site request forgery relied on SameSite=Strict cookies alone | Fixed (defence in depth): state-changing requests with a foreign `Origin` are refused (`test_cross_site_writes_are_refused`); COOP header; HSTS over HTTPS |
| 14 | Medium | `POST /api/runs/{id}/baseline` checked the session but not the run's owner: another profile could spend a model call on a run and see an answer built from its facts | Fixed: owner check (`test_nobody_else_can_read_a_run`) |

## Checks run
- `ruff check .` with the security (S) rules and a complexity limit of 15 per function (C90): clean.
- `python tools/forbidden_scan.py`: clean (no input sending, no memory reading, no secrets, `.env` ignored).
- `npm audit`: 0 known vulnerabilities.
- Bandit rules over every Python file with no exclusions: no findings in application code; in developer scripts only
  seeded `random.Random` generators for scenery and statistics, and `subprocess` calls with fixed argument lists.
- Git history scanned for API keys, tokens, private keys and `.env` files: none.
- `pip-audit -r requirements.txt` (2026-12-05): 87 advisories in pillow 12.1.1 and python-multipart 0.0.22, the two
  packages pinned to the fixed releases since. CI runs it on every push.

## Before any network deployment
Put TLS in front, set `PROOFSTRIKE_SECRET` and `PROOFSTRIKE_SECURE_COOKIES=1`, move rate limiting to a shared store,
and have the code reviewed by someone else. Production readiness is not claimed.
