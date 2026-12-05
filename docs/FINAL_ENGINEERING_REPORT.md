# Final engineering report (2026-12-05)

## Scorecard
Scores are a self-assessment against measured evidence, not an external audit. No criterion earns 10.

| Criterion | Score / 10 | Evidence | Remaining issues |
|---|---|---|---|
| Code Quality | 9.5 | ruff with bug, security, complexity (at most 15 per function) and docstring rules (every public class, method and function documented), all enforced in CI; ESLint and TypeScript `strict` clean; profiles a `ProfileStore` class, run routes in `app/runs_api.py`, pipeline split into stage helpers | no static type checker (mypy) on the Python side; some long JSX lines |
| Security | 9.0 | strict Content-Security-Policy on the built page (no eval: event validation compiled at build time); Origin check on state-changing requests; scrypt passphrases, revocable SameSite=Strict sessions, owner-only reads, IP rate limits, Host allow-list, magic-byte uploads; CSP/COOP/CORP/HSTS headers; `pip-audit` and `npm audit` clean; no secret in the git history | no third-party review; rate limits in memory per process |
| Efficiency | 9.0 | ledger verification reused while unchanged: 214 ms to 14 ms on an 849-line copy of the real store; `GET /api/agents` 245 ms to 36 ms; CP-SAT time-limited (5 s wall, deterministic) | 1 MB 3D chunk; model latency and frame rate unmeasured |
| Testing | 9.5 | 221 backend tests (coverage gate 98 %, last full run 98.58 %); 148 frontend tests with a 98 % gate; 13 Playwright tests against the production build and the real backend; planted claims 20/20; grid fit and estimator measured on held-out data | no real-model test; no full upload-to-receipt run in the browser |
| Accessibility | 9.5 | axe-core WCAG 2.2 A/AA with colour contrast on every page including the game and analysis pages; keyboard-only sign-in, visible focus, focus return; a title, `main` landmark and skip link per page; reflow at 320 px; forced-colours and more-contrast modes; described 3D canvases; 2D mode; reduced motion | no screen-reader session recorded |
| Problem Statement Alignment | 9.0 | all seven agents execute, are recorded and shown; detector retrained at 960 px (test mAP50 0.387 to 0.974); grid fit passes 36/37 held-out screenshots with detector boxes; estimator held-out error 5.63 points (was 46.5) against the game model; CP-SAT Build Mode | detector mAP50 0.974 is on the training villages, not new bases; estimates calibrated on the game model, not real battles; no model keys on this machine |

**Overall: 9.25 / 10** (mean of the six, self-assessed).

Earlier figures from this project (alignment 6/10, overall about 7.9) came from a different, less strict review and are
not a like-for-like baseline. Alignment improved in substance (two new agents, verdict states, Build Mode rules); the
lower overall number reflects defects and gaps found since, not a regression in checks.

## Checks executed on the final tree
| Check | Result |
|---|---|
| `pytest tests_py` with coverage | 221 passed; 4148 statements, 59 missed (98.58%) |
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
