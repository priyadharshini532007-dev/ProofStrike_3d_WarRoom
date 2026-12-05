# Final engineering report (2026-12-05)

## Scorecard
Scores are a self-assessment against measured evidence, not an external audit. No criterion earns 10.

| Criterion | Score / 10 | Evidence | Remaining issues |
|---|---|---|---|
| Code Quality | 8.0 | ruff (with security rules), ESLint and `tsc` clean; typed contracts validated on both sides; requirements register validates | `frontend/src/game/sim.ts` and `agents/loop.py` are large; event keys differ from display names; unclosed SQLite warnings in tests |
| Security | 6.0 | upload, header, rate-limit and Host checks with tests; owner checks on writes; secrets scan clean; `npm audit` 0 | **no authentication**; runs and ledger readable; `pip-audit` not run here; no external review |
| Efficiency | 7.5 | measured API, scheduling, ledger, concurrency and memory figures; 320 of 320 parallel reads succeeded | `GET /api/agents` about 126 ms and ledger verification grow with the ledger; 1 MB 3D chunk; model latency, frame rate unmeasured |
| Testing | 8.5 | 207 backend tests, 98.5% line coverage; 144 frontend tests, 98.6% lines, 90.6% branches; planted claims 20/20 | no browser end-to-end suite; no real-model test; WebGL checked by eye |
| Accessibility | 7.0 | axe-core scan with no violations on three surfaces; 2D mode; keyboard and reduced-motion support; symbols plus words | no screen-reader or keyboard-only audit; contrast not automated (one failure was found by hand); some 3D HUD targets under 44 px |
| Problem Statement Alignment | 7.5 | all seven agents execute, are recorded and shown; Attack and Build Modes work; four verdict states | weak detector (mAP50 0.387); auto grid fit failed on real test screenshots; language-model path not exercised live; trap and strategy estimates uncalibrated; no CP-SAT or sourced upgrade data |

**Overall: 7.4 / 10** (mean of the six).

Earlier figures from this project (alignment 6/10, overall about 7.9) came from a different, less strict review and are
not a like-for-like baseline. Alignment improved in substance (two new agents, verdict states, Build Mode rules); the
lower overall number reflects defects and gaps found since, not a regression in checks.

## Checks executed on the final tree
| Check | Result |
|---|---|
| `pytest tests_py` with coverage | 207 passed; 3774 statements, 56 missed |
| `ruff check .` | clean |
| `tools/forbidden_scan.py` | clean |
| `eval/planted_test.py` | 20 of 20 false claims struck |
| `npm run lint`, `npx tsc --noEmit` | clean |
| `npm run coverage` | 21 files, 144 tests passed |
| `npm run build` | succeeded; large-chunk warning for the 3D engine |
| `npm audit` | 0 vulnerabilities |
| `tools/benchmark.py` | see DATASET_AND_PERFORMANCE.md |
| Live browser check | seven agents on run R-20261205-0005 (real detector, two-corner taps, no model keys), run page, village planner |
| Docker build, `pip-audit`, GitHub CI | **not run or not inspected** |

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
| CP-SAT scheduling, `pip-audit`, browser tests | approval to install OR-Tools, pip-audit, a Playwright browser |
| Docker validation | a machine with Docker |
| Upgrade prerequisites and costs | a sourced, licensed data set |

Production readiness is not claimed.
