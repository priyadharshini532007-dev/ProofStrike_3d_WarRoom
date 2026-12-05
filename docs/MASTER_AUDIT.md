# Master audit (2026-12-05)

Audit of the repository against the "Seven Specialists. One Verified Strategy." upgrade brief.
Companion files: [ARCHITECTURE.md](ARCHITECTURE.md), [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md),
[SECURITY_AUDIT.md](SECURITY_AUDIT.md), [TESTING_STRATEGY.md](TESTING_STRATEGY.md),
[DATASET_AND_PERFORMANCE.md](DATASET_AND_PERFORMANCE.md), [FINAL_ENGINEERING_REPORT.md](FINAL_ENGINEERING_REPORT.md).

## State at the start of the upgrade
- Five agents. No trap prediction, no timing agent; the critic was shown as GUARDIAN and the ledger as MINER.
- Verdicts had three internal results (accepted, disputed, struck), no public four-state vocabulary.
- Build Mode was a greedy scheduler without prerequisites, deadlines, storage caps or infeasibility reporting.
- Stack: FastAPI, React 19 + TypeScript + React Three Fiber, SQLite + hash-chained JSONL, YOLO11n.

## Defects found by running the system (all fixed, each with a regression test unless noted)
| Defect | How it was found |
|---|---|
| GUARDIAN approved an attack on a base where no building was detected | live run on a blank image |
| Concurrent reads of the shared SQLite connection returned 404, 500 and dropped connections (9 of 320 requests) | concurrency benchmark |
| Following a run a second time left the screen empty | browser check |
| Footer links were browser-default blue on the dark ground (contrast 2.0 to 2.1:1) | browser check (no automated test) |
| Pipeline stage strip overflowed a 1024 px window | browser check (no automated test) |
| The critic crashed on a target without a tile; a run hash link did not follow the run; an air army was mislabelled | earlier in the same work |

## Weaknesses that remain
1. **Detector accuracy on new bases is unknown.** Retrained at 960 px: test mAP50 0.974 (was 0.387), but the 13 test
   images show the same villages as the training images. Archer Towers and Walls are unlabelled.
2. ~~Automatic grid fit failed on the three real test screenshots tried~~ **Fixed:** the fit now reads the tile
   lattice from box positions, calibrated on the training labels; 36 of 37 held-out screenshots pass with the
   detector's boxes (`eval/results/grid_fit.json`).
3. ~~No authentication~~ **Fixed:** passphrase per profile, revocable sessions, owner-only reads. See SECURITY_AUDIT.md.
4. ~~The strategy estimator is poorly calibrated~~ **Fixed against the game model:** it starts from a prior fitted on
   2,816 simulated attacks; held-out error 5.63 points against 46.5 before (`eval/results/estimator_calibration.json`).
5. **No model keys on this machine**, so the language-model path is tested with a test double and mocked HTTP only.
6. **Trap zones are a geometric heuristic**, never compared with real trap layouts.
7. Docker image never built locally; no browser end-to-end suite; no manual screen-reader session.
