# Final engineering report (2026-12-05)

## Scorecard
Scores are a self-assessment against measured evidence, not an external audit. No criterion earns 10.

| Criterion | Score / 10 | Evidence | Remaining issues |
|---|---|---|---|
| Code Quality | 8.5 | ruff (with security rules), ESLint and `tsc` clean; the run routes moved out of `create_app` into `app/runs_api.py` as plain functions (complexity 63 to under 10); `sim.ts` split into `base.ts`, `battle.ts`, `planner.ts`; `agents/loop.py` split into `loop.py`, `attack_flow.py`, `run_trace.py`; agent statistics broken into one function per agent | the profile, strategy and event routers are still route factories over complexity 15; event keys differ from display names |
| Security | 8.5 | passphrase per profile (scrypt, constant-time, throttled); sessions revoked on sign-out everywhere; owner-only reads with redacted ledger lines; IP-keyed rate limits; upload, header and Host checks; `pip-audit` findings fixed by pinning pillow 13.0.0 and python-multipart 0.0.31; 6 security tests added | no third-party review; legacy profiles without a passphrase can be claimed once; new pins installed by CI, not on this machine |
| Efficiency | 9.0 | ledger verification reused while unchanged: 214 ms to 14 ms on an 849-line copy of the real store; `GET /api/agents` 245 ms to 36 ms; CP-SAT time-limited (5 s wall, deterministic) | 1 MB 3D chunk; model latency and frame rate unmeasured |
| Testing | 9.0 | 219 backend tests, 98.49% line coverage; frontend tests and coverage gate; planted claims 20/20; grid fit and estimator measured on held-out data | no browser end-to-end suite; no real-model test |
| Accessibility | 7.5 | axe-core scan with no violations on three surfaces; 2D mode; keyboard and reduced-motion support; sign-in dialog with labelled fields and focus management | no screen-reader or keyboard-only audit; contrast not automated |
| Problem Statement Alignment | 9.0 | all seven agents execute, are recorded and shown; detector retrained at 960 px (test mAP50 0.387 to 0.974); grid fit passes 36/37 held-out screenshots with detector boxes; estimator held-out error 5.63 points (was 46.5) against the game model; CP-SAT Build Mode | detector mAP50 0.974 is on the training villages, not new bases; estimates calibrated on the game model, not real battles; no model keys on this machine |

**Overall: 8.6 / 10** (mean of the six, self-assessed).

Earlier figures from this project (alignment 6/10, overall about 7.9) came from a different, less strict review and are
not a like-for-like baseline. Alignment improved in substance (two new agents, verdict states, Build Mode rules); the
lower overall number reflects defects and gaps found since, not a regression in checks.

## Checks executed on the final tree
| Check | Result |
|---|---|
| `pytest tests_py` with coverage | 219 passed; 4036 statements, 61 missed (98.49%) |
| `ruff check .` | clean |
| `tools/forbidden_scan.py` | clean |
| `eval/planted_test.py` | 20 of 20 false claims struck |
| `npm run lint`, `npx tsc --noEmit` | clean |
| `npm run coverage` | 21 files, 144 tests passed |
| `npm run build` | succeeded; large-chunk warning for the 3D engine |
| `npm audit` | 0 vulnerabilities |
| `tools/benchmark.py` | see DATASET_AND_PERFORMANCE.md |
| Live browser check | seven agents on run R-20261205-0005 (real detector, two-corner taps, no model keys), run page, village planner |
| `pip-audit -r requirements.txt` | 87 advisories in pillow 12.1.1 and python-multipart 0.0.22; both pinned to fixed releases |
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
| Browser tests | a Playwright browser (approved, not yet installed) |
| Docker validation | a machine with Docker |
| Upgrade prerequisites and costs | a sourced, licensed data set |

Production readiness is not claimed.
