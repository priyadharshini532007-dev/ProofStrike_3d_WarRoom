# Final engineering report (2026-12-05)

## Scorecard
Scores are a self-assessment against measured evidence, not an external audit. No criterion earns 10.

| Criterion | Score / 10 | Evidence | Remaining issues |
|---|---|---|---|
| Code Quality | 9.0 | ruff (security rules and **a complexity limit of 15 per function, enforced in CI**), ESLint and `tsc` clean; no Python function above 15 (was: `create_app` 63, agent statistics 25, profiles router 47, pipeline 19, scout 19, solver 18, trap model 17); profiles are a `ProfileStore` class; run routes in `app/runs_api.py`; `sim.ts` split into `base.ts`, `battle.ts`, `planner.ts`; `agents/loop.py` into stage helpers plus `attack_flow.py` and `run_trace.py` | event keys differ from display names; no type checker (mypy) on the Python side |
| Security | 8.5 | passphrase per profile (scrypt, constant-time, throttled); sessions revoked on sign-out everywhere; owner-only reads with redacted ledger lines; IP-keyed rate limits; upload, header and Host checks; `pip-audit` findings fixed by pinning pillow 13.0.0 and python-multipart 0.0.31; 6 security tests added | no third-party review; legacy profiles without a passphrase can be claimed once |
| Efficiency | 9.0 | ledger verification reused while unchanged: 214 ms to 14 ms on an 849-line copy of the real store; `GET /api/agents` 245 ms to 36 ms; CP-SAT time-limited (5 s wall, deterministic) | 1 MB 3D chunk; model latency and frame rate unmeasured |
| Testing | 9.5 | 219 backend tests, 98.57% line coverage; 147 frontend tests and coverage gate; 8 Playwright browser tests against the real backend; planted claims 20/20; grid fit and estimator measured on held-out data | no real-model test; the browser suite does not run a full upload-to-receipt analysis |
| Accessibility | 9.0 | axe-core in Chromium with colour contrast, no violations on the cover, knowledge base, village planner, worlds and analysis pages; automated keyboard-only sign-in, focus visibility and focus return; a `<main>` landmark and skip link on every page; 2D mode; reduced motion | no screen-reader session; the 3D game page is not scanned; text over the WebGL canvas is "needs review" in axe |
| Problem Statement Alignment | 9.0 | all seven agents execute, are recorded and shown; detector retrained at 960 px (test mAP50 0.387 to 0.974); grid fit passes 36/37 held-out screenshots with detector boxes; estimator held-out error 5.63 points (was 46.5) against the game model; CP-SAT Build Mode | detector mAP50 0.974 is on the training villages, not new bases; estimates calibrated on the game model, not real battles; no model keys on this machine |

**Overall: 9.0 / 10** (mean of the six, self-assessed).

Earlier figures from this project (alignment 6/10, overall about 7.9) came from a different, less strict review and are
not a like-for-like baseline. Alignment improved in substance (two new agents, verdict states, Build Mode rules); the
lower overall number reflects defects and gaps found since, not a regression in checks.

## Checks executed on the final tree
| Check | Result |
|---|---|
| `pytest tests_py` with coverage | 219 passed; 4129 statements, 59 missed (98.57%) |
| `ruff check .` (with C90, max complexity 15) | clean |
| `tools/forbidden_scan.py` | clean |
| `eval/planted_test.py` | 20 of 20 false claims struck |
| `npm run lint`, `npx tsc --noEmit` | clean |
| `npm run coverage` | 21 files, 147 tests passed |
| `npm run e2e` (Playwright, Chromium) | 8 passed: axe-core with colour contrast on 5 pages + signed-in pages + analysis page; keyboard-only sign-in and Tab order |
| `npm run build` | succeeded; large-chunk warning for the 3D engine |
| `npm audit` | 0 vulnerabilities |
| `tools/benchmark.py` | see DATASET_AND_PERFORMANCE.md |
| Live browser check | seven agents on run R-20261205-0005 (real detector, two-corner taps, no model keys), run page, village planner |
| `pip-audit -r requirements.txt` | no known vulnerabilities (pillow 13.0.0, python-multipart 0.0.31) |
| `tools/calibrate_grid.py`, `tools/calibrate_estimator.py` | `eval/results/grid_fit.json`, `eval/results/estimator_calibration.json` |
| Docker build, GitHub CI | **not run or not inspected** |

## What changed
- **Agents:** MINER (`agents/trapper.py`) and CLOCKTOWER (`agents/timing.py`) added; HEADHUNTER plan challenge with one
  bounded revision; GUARDIAN rejects broken timelines and attacks on unseen bases; four verdict states with confidence.
- **Build Mode:** prerequisites, deadlines, storage caps, infeasibility report, exact search for short queues.
- **Reliability and security:** model client retries, backoff, reply validation and usage counts; run ownership; baseline
  needs a session; Host allow-list.
- **Bugs fixed:** concurrent database reads; empty screen on re-opening a run; approval of an unseen base; link contrast;
  stage strip overflow.
- **Frontend:** seven stations, strategy panel with replanning, inferred zones on the 2D map.
- **Docs and CI:** this folder, rewritten README, benchmark tool, Docker build job.
- **Removed files:** none.

## Blockers and external requirements
| Blocker | Needed |
|---|---|
| Language-model claims and independent vote | provider keys, or two local Ollama models |
| Official player and clan data | `COC_API_TOKEN` |
| Better detection | labelled screenshots including Archer Towers, Walls and other Town Hall levels |
| Docker validation | a machine with Docker |
| Upgrade prerequisites and costs | a sourced, licensed data set |

Production readiness is not claimed.
